"""Bundled synthetic businesses. Invented by scripts/generate_samples.py; no real company data."""
import base64
import json

from .config import ROOT

FOLDER = ROOT / "sample_data"
FILES = {"financials": "monthly_financials.csv", "invoices": "invoices.csv", "transactions": "bank_statement.csv"}


def catalogue():
    return json.loads((FOLDER / "catalogue.json").read_text(encoding="utf-8"))


def load(sample_id):
    item = next((s for s in catalogue() if s["id"] == sample_id), None)
    if item is None:  # ids come only from the catalogue, so no path can be injected
        raise ValueError("Unknown sample dataset.")
    files = {key: {"filename": f"{item['id']}_{name}",
                   "content_b64": base64.b64encode((FOLDER / item["id"] / name).read_bytes()).decode()}
             for key, name in FILES.items()}
    return {**item, "files": files}
