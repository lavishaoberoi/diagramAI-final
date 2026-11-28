"""CNN tensor dimension calculator, layer catalog, and architecture builder."""

from __future__ import annotations

import math
from typing import Any

from database.models import DiagramEdge, DiagramNode

CNN_LAYER_CATALOG: dict[str, dict[str, Any]] = {
    "input_image": {
        "display": "Input Image",
        "operation": "RGB / Tensor Ingestion",
        "explanation": "Raw input tensor fed into the network with spatial dimensions (Height × Width) and color channels (e.g., 3 for RGB).",
    },
    "conv2d": {
        "display": "Conv2D",
        "operation": "2D Spatial Convolution",
        "explanation": "Slides learnable K×K filters across the feature map to detect local spatial patterns such as edges, textures, and motifs.",
    },
    "batchnorm": {
        "display": "BatchNorm2D",
        "operation": "Channel-wise Normalization",
        "explanation": "Normalizes activations per channel (zero mean, unit variance) with learnable scale (γ) and shift (β) to stabilize training.",
    },
    "relu": {
        "display": "ReLU",
        "operation": "Element-wise f(x) = max(0, x)",
        "explanation": "Introduces non-linearity without altering tensor shape, enabling the network to model complex decision boundaries.",
    },
    "maxpool2d": {
        "display": "MaxPool2D",
        "operation": "Spatial Max Downsampling",
        "explanation": "Retains the maximum activation within each pooling window, reducing spatial resolution and introducing local translation invariance.",
    },
    "avgpool2d": {
        "display": "AvgPool2D",
        "operation": "Spatial Average Downsampling",
        "explanation": "Computes the mean within each pooling window to smoothly downsample spatial dimensions while preserving background context.",
    },
    "resblock": {
        "display": "Residual Block",
        "operation": "Conv + Skip Addition F(x) + x",
        "explanation": "Combines stacked convolutions with an identity skip connection, easing gradient flow in deep architectures.",
    },
    "flatten": {
        "display": "Flatten",
        "operation": "3D Tensor → 1D Vector",
        "explanation": "Reshapes the spatial feature volume (H×W×C) into a 1D feature vector of length H·W·C for dense classification.",
    },
    "gap": {
        "display": "Global Avg Pool",
        "operation": "Spatial Collapse (H×W → 1×1)",
        "explanation": "Averages each feature map channel over its entire H×W spatial plane, drastically reducing parameters before the classifier.",
    },
    "dense": {
        "display": "Fully Connected",
        "operation": "Matrix Multiply y = Wx + b",
        "explanation": "Connects every input feature to each output neuron to combine global high-level representations.",
    },
    "softmax": {
        "display": "Softmax Output",
        "operation": "Class Probability Normalization",
        "explanation": "Converts output logits into normalized class probabilities summing to 1.0 across all target classes.",
    },
}


def format_shape(shape: list[int] | tuple[int, int, int]) -> str:
    h, w, c = int(shape[0]), int(shape[1]), int(shape[2])
    if h == 1 and w == 1:
        return f"1 × 1 × {c}"
    return f"{h} × {w} × {c}"


def _conv_out_dim(dim: int, kernel: int, stride: int, padding: str | int) -> int:
    stride = max(1, int(stride))
    kernel = max(1, int(kernel))
    if isinstance(padding, str) and padding.lower() == "same":
        return max(1, math.ceil(dim / stride))
    if isinstance(padding, str) and padding.lower() == "valid":
        pad = 0
    else:
        try:
            pad = max(0, int(padding))
        except (TypeError, ValueError):
            pad = kernel // 2
    return max(1, ((dim + 2 * pad - kernel) // stride) + 1)


def _pool_out_dim(dim: int, pool_size: int, stride: int) -> int:
    pool_size = max(1, int(pool_size))
    stride = max(1, int(stride))
    return max(1, ((dim - pool_size) // stride) + 1)


def compute_cnn_nodes_and_edges(
    layer_specs: list[dict[str, Any]],
    skip_links: list[tuple[str, str]] | None = None,
) -> tuple[list[DiagramNode], list[DiagramEdge]]:
    """Compute exact input/output tensor shapes & parameter counts across a CNN sequence."""
    if not layer_specs:
        return [], []

    cur_h, cur_w, cur_c = 224, 224, 3
    nodes: list[DiagramNode] = []

    for idx, raw in enumerate(layer_specs):
        ltype = str(raw.get("layer_type") or "conv2d").lower()
        info = CNN_LAYER_CATALOG.get(ltype, CNN_LAYER_CATALOG["conv2d"])
        nid = str(raw.get("id") or f"C{idx + 1}")
        label = str(raw.get("label") or info["display"]).strip()

        if ltype == "input_image":
            cur_h = max(1, int(raw.get("height", 224)))
            cur_w = max(1, int(raw.get("width", 224)))
            cur_c = max(1, int(raw.get("channels", 3)))
            in_shape = [cur_h, cur_w, cur_c]
            out_shape = [cur_h, cur_w, cur_c]
            params = 0
            kernel_size = None
            stride = None
            padding = None
            pool_size = None
            activation = "None"
        elif ltype in {"conv2d", "resblock"}:
            in_shape = [cur_h, cur_w, cur_c]
            filters = max(1, int(raw.get("channels", raw.get("filters", cur_c))))
            kernel_size = max(1, int(raw.get("kernel_size", 3)))
            stride = max(1, int(raw.get("stride", 1)))
            padding = raw.get("padding", "same")
            activation = str(raw.get("activation") or "ReLU")
            out_h = _conv_out_dim(cur_h, kernel_size, stride, padding)
            out_w = _conv_out_dim(cur_w, kernel_size, stride, padding)
            out_shape = [out_h, out_w, filters]
            if ltype == "resblock":
                # Two 3x3 convs in standard residual block + optional projection
                p1 = (kernel_size * kernel_size * cur_c + 1) * filters
                p2 = (kernel_size * kernel_size * filters + 1) * filters
                proj = (cur_c + 1) * filters if (cur_c != filters or stride != 1) else 0
                params = p1 + p2 + proj
            else:
                params = (kernel_size * kernel_size * cur_c + 1) * filters
            pool_size = None
            cur_h, cur_w, cur_c = out_h, out_w, filters
        elif ltype in {"batchnorm", "relu"}:
            in_shape = [cur_h, cur_w, cur_c]
            out_shape = [cur_h, cur_w, cur_c]
            params = (4 * cur_c) if ltype == "batchnorm" else 0
            kernel_size = None
            stride = None
            padding = None
            pool_size = None
            activation = "ReLU" if ltype == "relu" else "Linear"
        elif ltype in {"maxpool2d", "avgpool2d"}:
            in_shape = [cur_h, cur_w, cur_c]
            pool_size = max(1, int(raw.get("pool_size", 2)))
            stride = max(1, int(raw.get("stride", pool_size)))
            out_h = _pool_out_dim(cur_h, pool_size, stride)
            out_w = _pool_out_dim(cur_w, pool_size, stride)
            out_shape = [out_h, out_w, cur_c]
            params = 0
            kernel_size = pool_size
            padding = "valid"
            activation = "None"
            cur_h, cur_w = out_h, out_w
        elif ltype == "flatten":
            in_shape = [cur_h, cur_w, cur_c]
            flat_dim = cur_h * cur_w * cur_c
            out_shape = [1, 1, flat_dim]
            params = 0
            kernel_size = None
            stride = None
            padding = None
            pool_size = None
            activation = "None"
            cur_h, cur_w, cur_c = 1, 1, flat_dim
        elif ltype == "gap":
            in_shape = [cur_h, cur_w, cur_c]
            out_shape = [1, 1, cur_c]
            params = 0
            kernel_size = None
            stride = None
            padding = None
            pool_size = None
            activation = "None"
            cur_h, cur_w = 1, 1
        elif ltype in {"dense", "softmax"}:
            in_features = cur_h * cur_w * cur_c
            in_shape = [1, 1, in_features] if (cur_h == 1 and cur_w == 1) else [cur_h, cur_w, cur_c]
            units = max(1, int(raw.get("units", raw.get("channels", 1000 if ltype == "softmax" else 256))))
            out_shape = [1, 1, units]
            params = (in_features + 1) * units
            kernel_size = None
            stride = None
            padding = None
            pool_size = None
            activation = "Softmax" if ltype == "softmax" else str(raw.get("activation") or "ReLU")
            cur_h, cur_w, cur_c = 1, 1, units
        else:
            in_shape = [cur_h, cur_w, cur_c]
            out_shape = [cur_h, cur_w, cur_c]
            params = 0
            kernel_size = None
            stride = None
            padding = None
            pool_size = None
            activation = "None"

        role = "terminal" if ltype in {"input_image", "softmax"} else "layer"
        meta = {
            "layer_type": ltype,
            "display_type": info["display"],
            "input_shape": in_shape,
            "output_shape": out_shape,
            "input_shape_str": format_shape(in_shape),
            "output_shape_str": format_shape(out_shape),
            "channels": out_shape[2],
            "kernel_size": kernel_size,
            "stride": stride,
            "padding": padding,
            "pool_size": pool_size,
            "activation": activation,
            "params_count": params,
            "operation": info["operation"],
            "explanation": info["explanation"],
        }
        nodes.append(
            DiagramNode(
                id=nid,
                label=label,
                shape="layer",
                role=role,
                node_type=ltype,
                metadata=meta,
            )
        )

    edges: list[DiagramEdge] = []
    for i in range(len(nodes) - 1):
        src = nodes[i]
        dst = nodes[i + 1]
        tensor_lbl = src.metadata.get("output_shape_str", "")
        edges.append(
            DiagramEdge(
                source=src.id,
                target=dst.id,
                label=tensor_lbl,
                style="solid",
                metadata={"connection_type": "sequential", "tensor_shape": tensor_lbl},
            )
        )

    valid_ids = {n.id for n in nodes}
    node_map = {n.id: n for n in nodes}
    for s_id, t_id in skip_links or []:
        if s_id in valid_ids and t_id in valid_ids and s_id != t_id:
            shape_lbl = node_map[s_id].metadata.get("output_shape_str", "Skip")
            edges.append(
                DiagramEdge(
                    source=s_id,
                    target=t_id,
                    label=f"Skip ({shape_lbl})",
                    style="dashed",
                    metadata={"connection_type": "skip", "tensor_shape": shape_lbl},
                )
            )

    return nodes, edges
