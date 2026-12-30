"""
MediNova Grad-CAM Neural Attention Visualizer
=============================================
Generates real gradient-weighted class activation mapping (Grad-CAM) heatmaps
for Keras/TensorFlow CNN and MobileNetV2 medical imaging models without altering
model weights, preprocessing, or prediction thresholds.

Uses pure NumPy + Pillow for colormap synthesis and overlay blending so it runs
with zero extra dependencies beyond TensorFlow/Keras and Pillow.
"""

import base64
import io
import logging
from typing import Any, Dict, Optional, Tuple

import numpy as np
from PIL import Image

logger = logging.getLogger("medinova.gradcam")

# Cache resolved Grad-CAM layer topology & nested sub-models per loaded Keras model
# so repeated requests avoid rebuilding tf.keras.Model graphs (cuts CPU & RAM overhead).
_GRADCAM_CACHE: Dict[int, Dict[str, Any]] = {}


def _apply_medical_colormap(heatmap_01: np.ndarray) -> np.ndarray:
    """
    Maps a normalized [0, 1] 2D float array to an RGB uint8 heatmap using a
    smooth perceptual cyan -> blue -> yellow -> red gradient suitable for
    clinical overlays (no matplotlib/cv2 dependency required).
    """
    x = np.clip(heatmap_01, 0.0, 1.0)
    # 5-stop perceptual palette (dark navy -> cyan -> emerald -> yellow -> crimson)
    stops = np.array([0.0, 0.25, 0.50, 0.75, 1.0], dtype=np.float32)
    r = np.interp(x, stops, [10.0, 14.0, 52.0, 250.0, 239.0])
    g = np.interp(x, stops, [18.0, 165.0, 211.0, 204.0, 68.0])
    b = np.interp(x, stops, [60.0, 233.0, 153.0, 21.0, 68.0])
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def _find_last_conv_layer(model: Any) -> Tuple[Optional[Any], Optional[str], Optional[Any]]:
    """
    Locates the last 4D feature-map layer in a Keras model (supporting both
    flat Sequential/Functional models and nested MobileNetV2 backbones).

    Returns (parent_model_or_none, layer_name, is_nested).
    """
    layers = getattr(model, "layers", [])
    for layer in reversed(layers):
        # First check nested sub-models (e.g., MobileNetV2 backbone inside Sequential)
        sub_layers = getattr(layer, "layers", None)
        if sub_layers:
            for sub in reversed(sub_layers):
                sub_name = getattr(sub, "name", "")
                if "Conv" in type(sub).__name__ or "conv" in sub_name.lower():
                    try:
                        out_shape = getattr(sub, "output_shape", None) or getattr(sub.output, "shape", None)
                        if out_shape is not None and len(out_shape) == 4:
                            return layer, sub_name, True
                    except Exception:
                        continue
        # Otherwise check direct layer
        cls_name = type(layer).__name__
        layer_name = getattr(layer, "name", "")
        if "Conv" in cls_name or "conv" in layer_name.lower():
            try:
                out_shape = getattr(layer, "output_shape", None) or getattr(layer.output, "shape", None)
                if out_shape is not None and len(out_shape) == 4:
                    return model, layer_name, False
            except Exception:
                continue
    return None, None, None


def _summarize_attention(heatmap_01: np.ndarray) -> Dict[str, Any]:
    """Computes human-readable spatial focus metadata from a [0, 1] heatmap."""
    h, w = heatmap_01.shape
    cy, cx = h // 2, w // 2
    quadrants = {
        "Superior-Left": float(np.mean(heatmap_01[:cy, :cx])),
        "Superior-Right": float(np.mean(heatmap_01[:cy, cx:])),
        "Inferior-Left": float(np.mean(heatmap_01[cy:, :cx])),
        "Inferior-Right": float(np.mean(heatmap_01[cy:, cx:])),
    }
    peak_quadrant = max(quadrants, key=quadrants.get)
    active_coverage_pct = round(float(np.mean(heatmap_01 >= 0.45)) * 100.0, 1)
    peak_val = round(float(np.max(heatmap_01)), 3)
    return {
        "peak_region": peak_quadrant,
        "active_coverage_pct": active_coverage_pct,
        "peak_intensity": peak_val,
    }


def generate_gradcam_overlay(
    model: Any,
    img_array: np.ndarray,
    image_path: str,
    alpha: float = 0.45,
    output_size: Tuple[int, int] = (320, 320),
) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    Computes a real Grad-CAM heatmap overlay for a single preprocessed image.

    Args:
        model: Loaded Keras/TensorFlow vision model.
        img_array: Preprocessed input batch of shape (1, H, W, 3).
        image_path: Path to the original uploaded/sample image on disk.
        alpha: Blend weight for the heatmap overlay (0.0 = original, 1.0 = heatmap).
        output_size: Display PNG resolution (width, height).

    Returns:
        (overlay_data_uri, metadata_dict) or (None, None) on safe fallback.
    """
    try:
        import tensorflow as tf

        model_key = id(model)
        cached = _GRADCAM_CACHE.get(model_key)
        if cached is None or cached.get("model_ref") is not model:
            target_container, conv_layer_name, is_nested = _find_last_conv_layer(model)
            if target_container is None or not conv_layer_name:
                logger.info("[GRAD-CAM] No 4D convolutional layer found for model.")
                return None, None
            cached = {
                "model_ref": model,
                "target_container": target_container,
                "conv_layer_name": conv_layer_name,
                "is_nested": is_nested,
            }
            if is_nested:
                backbone = target_container
                conv_layer = backbone.get_layer(conv_layer_name)
                cached["backbone_grad_model"] = tf.keras.Model(
                    inputs=backbone.inputs,
                    outputs=[conv_layer.output, backbone.output],
                )
                backbone_idx = model.layers.index(backbone)
                cached["head_layers"] = model.layers[backbone_idx + 1 :]
            _GRADCAM_CACHE[model_key] = cached

        conv_layer_name = cached["conv_layer_name"]
        is_nested = cached["is_nested"]
        img_tensor = tf.convert_to_tensor(img_array, dtype=tf.float32)

        if is_nested:
            backbone_grad_model = cached["backbone_grad_model"]
            head_layers = cached["head_layers"]

            with tf.GradientTape() as tape:
                conv_outputs, x = backbone_grad_model(img_tensor, training=False)
                tape.watch(conv_outputs)
                for head_layer in head_layers:
                    x = head_layer(x, training=False)
                preds = x
                target_score = preds[:, 0] if preds.shape[-1] == 1 else preds[:, tf.argmax(preds[0])]
        else:
            # Keras 3 Sequential-safe forward pass inside GradientTape (avoids
            # "layer sequential has never been called and thus has no defined output")
            with tf.GradientTape() as tape:
                x = img_tensor
                conv_outputs = None
                for layer in model.layers:
                    x = layer(x, training=False)
                    if getattr(layer, "name", "") == conv_layer_name:
                        conv_outputs = x
                        tape.watch(conv_outputs)
                if conv_outputs is None:
                    logger.info(f"[GRAD-CAM] Could not capture activations for {conv_layer_name}.")
                    return None, None
                preds = x
                if isinstance(preds, (list, tuple)):
                    preds = preds[0]
                target_score = preds[:, 0] if preds.shape[-1] == 1 else preds[:, tf.argmax(preds[0])]

        grads = tape.gradient(target_score, conv_outputs)
        if grads is None:
            logger.info("[GRAD-CAM] Gradient was None; skipping overlay.")
            return None, None

        # Global average pooling over spatial dims -> channel importance weights
        pooled_grads = tf.reduce_mean(grads, axis=(0, 1, 2))
        conv_map = conv_outputs[0]
        heatmap = tf.reduce_sum(conv_map * pooled_grads, axis=-1)
        heatmap = tf.nn.relu(heatmap).numpy()

        max_val = float(np.max(heatmap))
        if max_val <= 1e-8:
            # Uniform/zero activation fallback: still safe, don't fake attention
            logger.info("[GRAD-CAM] Degenerate zero heatmap; skipping overlay.")
            return None, None

        heatmap_norm = heatmap / max_val
        meta = _summarize_attention(heatmap_norm)
        meta["layer_name"] = conv_layer_name
        meta["method"] = "Grad-CAM (TensorFlow GradientTape)"

        # Resize heatmap smoothly and blend onto original RGB image
        orig_img = Image.open(image_path).convert("RGB").resize(output_size, Image.Resampling.BILINEAR)
        orig_np = np.asarray(orig_img, dtype=np.float32)

        heat_img = Image.fromarray((heatmap_norm * 255.0).astype(np.uint8), mode="L").resize(
            output_size, Image.Resampling.BICUBIC
        )
        heat_resized = np.asarray(heat_img, dtype=np.float32) / 255.0
        colored_heat = _apply_medical_colormap(heat_resized).astype(np.float32)

        # Modulate blend strength by local activation so background stays clear
        weight_map = np.clip(alpha * (0.25 + 0.75 * heat_resized), 0.0, 0.78)[..., np.newaxis]
        blended = np.clip((1.0 - weight_map) * orig_np + weight_map * colored_heat, 0.0, 255.0).astype(np.uint8)

        buf = io.BytesIO()
        Image.fromarray(blended, mode="RGB").save(buf, format="PNG", compress_level=1)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        data_uri = f"data:image/png;base64,{b64}"

        return data_uri, meta

    except Exception as exc:
        logger.warning(f"[GRAD-CAM] Unable to generate heatmap overlay: {exc}")
        return None, None
