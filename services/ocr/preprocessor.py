"""OpenCV & Pillow image preprocessing for noisy, rotated, skewed, or low-contrast scans."""

import logging
from typing import Dict, Any, Tuple
import numpy as np
from PIL import Image, ImageOps, ImageEnhance

logger = logging.getLogger("medinova.ocr.preprocessor")


def preprocess_image_for_ocr(image: Image.Image) -> Tuple[Image.Image, Dict[str, Any]]:
    """
    Applies rotation (EXIF), grayscale conversion, denoising, skew correction,
    and CLAHE contrast enhancement using OpenCV/Pillow.
    """
    meta: Dict[str, Any] = {
        "exif_transposed": False,
        "skew_angle_deg": 0.0,
        "denoised": False,
        "contrast_enhanced": False,
    }

    img = ImageOps.exif_transpose(image)
    meta["exif_transposed"] = True
    if img.mode != "RGB":
        img = img.convert("RGB")

    try:
        import cv2  # type: ignore

        arr = np.array(img)
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)

        # Upscale small/low-res scans for better OCR legibility
        h, w = gray.shape
        if max(h, w) < 1200:
            scale = min(2.0, 1200.0 / max(1, max(h, w)))
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        # Mild denoising
        denoised = cv2.fastNlMeansDenoising(gray, None, h=8, templateWindowSize=7, searchWindowSize=21)
        meta["denoised"] = True

        # Estimate skew angle from foreground pixels
        coords = np.column_stack(np.where(denoised < 200))
        if len(coords) > 200:
            rect = cv2.minAreaRect(coords)
            angle = rect[-1]
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle
            if 0.5 < abs(angle) < 15.0:
                (ch, cw) = denoised.shape[:2]
                center = (cw // 2, ch // 2)
                m = cv2.getRotationMatrix2D(center, angle, 1.0)
                denoised = cv2.warpAffine(
                    denoised, m, (cw, ch), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
                )
                meta["skew_angle_deg"] = round(float(angle), 2)

        # CLAHE contrast normalization
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        meta["contrast_enhanced"] = True

        return Image.fromarray(enhanced).convert("RGB"), meta
    except Exception as exc:
        logger.debug("OpenCV preprocessing fallback to Pillow (%s)", type(exc).__name__)
        gray_pil = ImageOps.grayscale(img)
        enhanced_pil = ImageOps.autocontrast(gray_pil, cutoff=1)
        enhanced_pil = ImageEnhance.Sharpness(enhanced_pil).enhance(1.4)
        meta["contrast_enhanced"] = True
        return enhanced_pil.convert("RGB"), meta
