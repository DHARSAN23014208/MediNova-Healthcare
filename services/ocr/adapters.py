"""Modular OCR engine adapters: PaddleOCR 3.x (primary), Tesseract (fallback), and Safe No-OCR."""

import logging
import os
import shutil
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import numpy as np
from PIL import Image

from services.ocr.preprocessor import preprocess_image_for_ocr

logger = logging.getLogger("medinova.ocr.adapters")


@dataclass
class OCRBlock:
    text: str
    confidence: float
    bbox: List[List[float]] = field(default_factory=list)
    page: int = 1
    block_type: str = "text"


@dataclass
class OCRPageResult:
    page: int
    engine: str
    text: str
    confidence: float
    blocks: List[OCRBlock] = field(default_factory=list)
    tables: List[List[List[str]]] = field(default_factory=list)
    preprocessing: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


class BaseOCRAdapter:
    name: str = "base"

    def is_available(self) -> bool:
        return False

    def extract_page(self, image: Image.Image, page_num: int = 1) -> OCRPageResult:
        raise NotImplementedError


class PaddleOCRAdapter(BaseOCRAdapter):
    """Adapter for PaddleOCR 3.x / PP-OCRv5/v6 & PP-StructureV3 when installed."""

    name = "paddleocr"
    _instance: Any = None

    def is_available(self) -> bool:
        try:
            import paddleocr  # type: ignore  # noqa: F401
            return True
        except ImportError:
            return False

    def _get_engine(self):
        if PaddleOCRAdapter._instance is None:
            from paddleocr import PaddleOCR  # type: ignore

            PaddleOCRAdapter._instance = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
        return PaddleOCRAdapter._instance

    def extract_page(self, image: Image.Image, page_num: int = 1) -> OCRPageResult:
        proc_img, prep_meta = preprocess_image_for_ocr(image)
        engine = self._get_engine()
        arr = np.array(proc_img)
        raw = engine.ocr(arr, cls=True)

        blocks: List[OCRBlock] = []
        lines_text: List[str] = []
        confs: List[float] = []

        for page_items in (raw or []):
            if not page_items:
                continue
            for item in page_items:
                if not item or len(item) < 2:
                    continue
                bbox = item[0]
                text_val, conf = item[1][0], float(item[1][1])
                blocks.append(OCRBlock(text=str(text_val), confidence=round(conf, 4), bbox=bbox, page=page_num))
                lines_text.append(str(text_val))
                confs.append(conf)

        avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
        return OCRPageResult(
            page=page_num,
            engine=self.name,
            text="\n".join(lines_text),
            confidence=avg_conf,
            blocks=blocks,
            preprocessing=prep_meta,
        )


class TesseractOCRAdapter(BaseOCRAdapter):
    """Open-source Tesseract OCR adapter with word bounding boxes & confidence."""

    name = "tesseract"

    def is_available(self) -> bool:
        try:
            import pytesseract  # type: ignore  # noqa: F401
            return shutil.which("tesseract") is not None or bool(os.environ.get("TESSERACT_CMD"))
        except ImportError:
            return False

    def extract_page(self, image: Image.Image, page_num: int = 1) -> OCRPageResult:
        import pytesseract  # type: ignore

        cmd = os.environ.get("TESSERACT_CMD")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

        proc_img, prep_meta = preprocess_image_for_ocr(image)
        data = pytesseract.image_to_data(proc_img, output_type=pytesseract.Output.DICT)

        blocks: List[OCRBlock] = []
        confs: List[float] = []
        line_groups: Dict[tuple, List[str]] = {}

        n = len(data.get("text", []))
        for i in range(n):
            word = (data["text"][i] or "").strip()
            conf_raw = float(data["conf"][i]) if str(data["conf"][i]).lstrip("-").isdigit() else -1.0
            if not word:
                continue
            conf = max(0.0, min(1.0, conf_raw / 100.0)) if conf_raw >= 0 else 0.0
            confs.append(conf)
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            bbox = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
            blocks.append(OCRBlock(text=word, confidence=round(conf, 4), bbox=bbox, page=page_num))
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            line_groups.setdefault(key, []).append(word)

        ordered_lines = [" ".join(words) for _, words in sorted(line_groups.items())]
        avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
        return OCRPageResult(
            page=page_num,
            engine=self.name,
            text="\n".join(ordered_lines),
            confidence=avg_conf,
            blocks=blocks,
            preprocessing=prep_meta,
        )


class SafeFallbackOCRAdapter(BaseOCRAdapter):
    """Graceful fallback when no local OCR binary/model is installed on the host."""

    name = "unavailable_ocr_fallback"

    def is_available(self) -> bool:
        return True

    def extract_page(self, image: Image.Image, page_num: int = 1) -> OCRPageResult:
        _, prep_meta = preprocess_image_for_ocr(image)
        return OCRPageResult(
            page=page_num,
            engine=self.name,
            text="",
            confidence=0.0,
            blocks=[],
            preprocessing=prep_meta,
            warnings=[
                "No OCR engine binary (PaddleOCR or Tesseract) is installed on this host. "
                "Native digital PDFs remain fully readable; scanned images require Tesseract or PaddleOCR."
            ],
        )


def get_best_ocr_adapter(preferred: Optional[str] = None) -> BaseOCRAdapter:
    choice = (preferred or os.environ.get("OCR_ENGINE", "auto")).lower().strip()
    adapters: List[BaseOCRAdapter] = [PaddleOCRAdapter(), TesseractOCRAdapter(), SafeFallbackOCRAdapter()]
    if choice == "paddle":
        adapters = [PaddleOCRAdapter(), TesseractOCRAdapter(), SafeFallbackOCRAdapter()]
    elif choice == "tesseract":
        adapters = [TesseractOCRAdapter(), PaddleOCRAdapter(), SafeFallbackOCRAdapter()]

    for adapter in adapters:
        if adapter.is_available():
            return adapter
    return SafeFallbackOCRAdapter()
