"""Optional local document extraction with explicit review before use."""
import io
import os
import re

import pandas as pd

from .data import money


def extract_text(content, filename, settings):
    notes = []
    if filename.lower().endswith(".pdf"):
        import pdfplumber
        import pypdfium2 as pdfium
        with pdfplumber.open(io.BytesIO(content)) as document:
            if len(document.pages) > settings["max_pages"]:
                raise ValueError(f"PDF exceeds the configured {settings['max_pages']}-page limit.")
            texts = [page.extract_text() or "" for page in document.pages]
        scanned = [i for i, text in enumerate(texts) if len(text.strip()) < 20]
        if scanned:
            with pdfium.PdfDocument(content) as document:
                for i in scanned:
                    page = document[i]
                    bitmap = page.render(scale=settings["dpi"] / 72)
                    image = bitmap.to_pil()
                    texts[i] = image_ocr(image, settings["language"])
                    bitmap.close()
                    page.close()
            notes.append(f"Local OCR used for {len(scanned)} scanned page(s).")
        return "\n\n".join(texts), notes
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(content)) as image:
        return image_ocr(ImageOps.exif_transpose(image), settings["language"]), ["Local image OCR used."]


def image_ocr(image, language):
    import pytesseract
    from PIL import ImageOps
    configured = os.environ.get("TESSERACT_CMD", "").strip()
    if configured:
        pytesseract.pytesseract.tesseract_cmd = configured
    try:
        return pytesseract.image_to_string(ImageOps.autocontrast(image.convert("L")), lang=language, timeout=40)
    except pytesseract.TesseractNotFoundError as exc:
        raise ValueError("Install the Tesseract OCR application and set TESSERACT_CMD if it is not on PATH. See README.") from exc


def invoice_candidates(text, dayfirst=True):
    """Conservative label extraction. Unknown fields remain blank for review."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    amount = None
    for pattern in (r"(?:grand\s+total|amount\s+due|balance\s+due|total\s+amount)\s*[:\-]?\s*(.+)$",
                    r"^total\s*[:\-]?\s+(.+)$"):
        for line in lines:
            match = re.search(pattern, line, re.I)
            if match:
                parsed = money(match.group(1))
                if pd.notna(parsed):
                    amount = parsed
        if amount is not None:
            break
    invoice = re.search(r"(?:invoice|bill)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Za-z0-9/._-]+)", text, re.I)
    date_match = re.search(r"(?:due\s+date)\s*[:\-]?\s*([^\n]+)", text, re.I)
    date = pd.to_datetime(date_match.group(1).strip(), errors="coerce", dayfirst=dayfirst) if date_match else pd.NaT
    return {"invoice_id": invoice.group(1) if invoice else "", "due_date": "" if pd.isna(date) else date.strftime("%Y-%m-%d"),
            "amount": amount, "description": ""}
