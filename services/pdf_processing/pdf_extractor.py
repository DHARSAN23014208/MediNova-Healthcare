"""Native PDF text extractor with page-level OCR fallback and table parsing."""

import io
import logging
import os
from typing import Any, Dict, List
from PIL import Image

from services.ocr.adapters import OCRPageResult, get_best_ocr_adapter

logger = logging.getLogger("medinova.pdf_processing")

MAX_UNIVERSAL_PDF_PAGES = int(os.environ.get("MAX_UNIVERSAL_PDF_PAGES", "10"))


def extract_pdf_pages(file_bytes: bytes, max_pages: int = MAX_UNIVERSAL_PDF_PAGES) -> Dict[str, Any]:
    """
    1. Checks whether each PDF page has embedded native text (via PyMuPDF if available, else pypdf).
    2. Extracts native text directly without unnecessary OCR.
    3. Falls back to OCR only for scanned/image-only pages.
    4. Retains per-page provenance and confidence.
    """
    pages_output: List[Dict[str, Any]] = []
    warnings: List[str] = []
    total_pages = 0

    # Prefer PyMuPDF (fitz) if installed, otherwise use pypdf
    try:
        import fitz  # type: ignore

        doc = fitz.open(stream=file_bytes, filetype="pdf")
        total_pages = len(doc)
        if total_pages > max_pages:
            warnings.append(f"PDF has {total_pages} pages; processed first {max_pages} pages.")
        adapter = None

        for idx in range(min(total_pages, max_pages)):
            page = doc.load_page(idx)
            native_text = (page.get_text("text") or "").strip()
            if len(native_text) >= 40:
                pages_output.append(
                    {
                        "page": idx + 1,
                        "method": "native_pdf_pymupdf",
                        "text": native_text,
                        "confidence": 0.99,
                        "blocks": [],
                        "warnings": [],
                    }
                )
            else:
                if adapter is None:
                    adapter = get_best_ocr_adapter()
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_res: OCRPageResult = adapter.extract_page(img, page_num=idx + 1)
                pages_output.append(
                    {
                        "page": idx + 1,
                        "method": f"ocr_{ocr_res.engine}",
                        "text": ocr_res.text,
                        "confidence": ocr_res.confidence,
                        "blocks": [b.__dict__ for b in ocr_res.blocks[:200]],
                        "warnings": ocr_res.warnings,
                    }
                )
        doc.close()
    except ImportError:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(io.BytesIO(file_bytes))
        total_pages = len(reader.pages)
        if total_pages > max_pages:
            warnings.append(f"PDF has {total_pages} pages; processed first {max_pages} pages.")
        adapter = None

        for idx in range(min(total_pages, max_pages)):
            page = reader.pages[idx]
            native_text = (page.extract_text() or "").strip()
            if len(native_text) >= 20:
                pages_output.append(
                    {
                        "page": idx + 1,
                        "method": "native_pdf_pypdf",
                        "text": native_text,
                        "confidence": 0.98,
                        "blocks": [],
                        "warnings": [],
                    }
                )
            else:
                # Extract embedded page images for OCR if available
                ocr_text_parts: List[str] = []
                confs: List[float] = []
                page_warnings: List[str] = []
                if hasattr(page, "images") and page.images:
                    if adapter is None:
                        adapter = get_best_ocr_adapter()
                    for img_obj in page.images[:3]:
                        try:
                            img = Image.open(io.BytesIO(img_obj.data))
                            ocr_res = adapter.extract_page(img, page_num=idx + 1)
                            if ocr_res.text:
                                ocr_text_parts.append(ocr_res.text)
                            confs.append(ocr_res.confidence)
                            page_warnings.extend(ocr_res.warnings)
                        except Exception:
                            continue
                else:
                    page_warnings.append("Page contains no extractable native text or embedded raster images.")

                pages_output.append(
                    {
                        "page": idx + 1,
                        "method": "ocr_embedded_image" if ocr_text_parts else "empty_or_scanned_page",
                        "text": "\n".join(ocr_text_parts),
                        "confidence": round(sum(confs) / len(confs), 4) if confs else 0.0,
                        "blocks": [],
                        "warnings": page_warnings,
                    }
                )

    combined_text = "\n\n".join(p["text"] for p in pages_output if p["text"])
    all_confs = [p["confidence"] for p in pages_output if p["confidence"] > 0]
    overall_conf = round(sum(all_confs) / len(all_confs), 4) if all_confs else 0.0

    return {
        "page_count": total_pages,
        "processed_pages": len(pages_output),
        "pages": pages_output,
        "text": combined_text,
        "confidence": overall_conf,
        "warnings": warnings,
    }
