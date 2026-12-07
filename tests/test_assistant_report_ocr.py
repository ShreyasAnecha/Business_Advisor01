from copy import deepcopy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import urllib.error

import pandas as pd
import pdfplumber
from PIL import Image, ImageDraw, ImageFont
import pytest
from reportlab.pdfgen.canvas import Canvas

from udyog.assistant import local_answer, ollama_answer
from udyog.finance import kpis, recommendations
from udyog.forecasting import forecast_series
from udyog.ocr import extract_text, invoice_candidates
from udyog.reporting import build_report


def test_offline_answers_follow_uploaded_numbers(financials, config):
    forecasts = {"revenue": forecast_series(financials.date, financials.revenue, {**config["forecast"], "models": ["Last value", "Linear trend"]})}
    answer = local_answer("why did profit change", financials, forecasts, None, None, 0, "INR")
    difference = (financials.revenue - financials.expenses).diff().iloc[-1]
    assert f"{difference:,.2f}" in answer
    answer = local_answer("revenue in 2022-02", financials, forecasts, None, None, 0, "INR")
    assert f"{financials.revenue.iloc[1]:,.2f}" in answer
    assert "no uploaded history" in local_answer("revenue in 2099-01", financials, forecasts, None, None, 0, "INR")


def test_ollama_request_is_local_and_does_not_execute_code(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "test-installed-model")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    captured = {}
    class Response(io.BytesIO):
        pass
    def fake_open(request, timeout):
        captured["url"] = request.full_url
        captured["body"] = json.loads(request.data)
        return Response(json.dumps({"message": {"content": "Test model explanation"}}).encode())
    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    assert ollama_answer("explain revenue", {"revenue": 10}) == "Test model explanation"
    assert captured["body"]["stream"] is False
    assert captured["body"]["model"] == "test-installed-model"
    monkeypatch.setenv("OLLAMA_HOST", "https://external.example")
    with pytest.raises(ValueError):
        ollama_answer("q", {})


def test_report_contains_current_forecast_and_escapes_labels(financials, config):
    forecast = {"revenue": forecast_series(financials.date, financials.revenue, {**config["forecast"], "models": ["Last value", "Linear trend"]})}
    alerts = recommendations(financials, forecast)
    content = build_report("A & B <shop>", "abc123", kpis(financials), {"forecast": config["forecast"]}, forecast, alerts)
    assert content.startswith(b"%PDF")
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert "A & B <shop>" in text
    assert "Untouched holdout MAE" in text
    assert f"{forecast['revenue'].forecast.prediction.iloc[0]:,.2f}" in text


def test_text_pdf_invoice_extraction(config):
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    for i, text in enumerate(["Invoice No: INV-105", "Due Date: 15/10/2026", "Grand Total: INR 1180.00"]):
        canvas.drawString(50, 750 - i * 24, text)
    canvas.save()
    text, _ = extract_text(buffer.getvalue(), "invoice.pdf", config["ocr"])
    assert invoice_candidates(text)["amount"] == 1180


def test_image_ocr_with_installed_tesseract(config):
    import shutil
    if not shutil.which("tesseract"):
        pytest.skip("Native Tesseract not installed")
    image = Image.new("RGB", (1200, 360), "white")
    draw = ImageDraw.Draw(image)
    font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not font_path.exists():
        pytest.skip("OCR test fixture font not installed")
    font = ImageFont.truetype(str(font_path), 38)
    draw.text((40, 50), "Invoice No: INV-105", fill="black", font=font)
    draw.text((40, 130), "Grand Total: INR 1180.00", fill="black", font=font)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    text, _ = extract_text(buf.getvalue(), "invoice.png", config["ocr"])
    assert invoice_candidates(text)["amount"] == 1180
