"""Routes for file conversion, samples, transaction screening, customers, invoices, reminders and PDF."""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field

from . import advice, analysis, customers, imports, samples, schemes
from .ai import RateLimiter, read_analysis
from .anomalies import reviewed_metrics, screen_transactions
from .config import load_config
from .data import validate_transactions


class Upload(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_b64: str = Field(min_length=1, max_length=40_000_000)


class ConvertIn(BaseModel):
    files: list[Upload] = Field(min_length=1, max_length=6)


class InvoicesIn(Upload):
    as_of: date | None = None


class ReportIn(Upload):
    business: str = Field(min_length=1, max_length=120)
    mapping: dict[str, str | None]
    options: dict[str, Any] = Field(default_factory=dict)


class SchemeProfile(BaseModel):
    activity: Literal["manufacturing", "food_processing", "services", "trading", "artisan"]
    udyam: bool = False
    women_sc_st: bool = False
    new_venture: bool = False
    need: float = Field(default=0, ge=0, le=1e12, allow_inf_nan=False)
    annual_rate: float = Field(default=12, ge=0, le=100, allow_inf_nan=False)
    months: int = Field(default=36, ge=1, le=600)


class SchemesIn(BaseModel):
    analysis: dict[str, Any]
    profile: SchemeProfile


def add_tools(app, current_user, guarded, set_session):
    def upload(body):
        return analysis.decode(body.content_b64)

    guests = RateLimiter(per_minute=20, per_day=1000)

    @app.post("/api/auth/demo", status_code=201)
    def demo(response: Response):
        if not guests.allow("demo"):
            raise HTTPException(429, "Many people are trying the demo right now. Wait a minute or create an account.")
        user = app.state.store.create_demo([s["name"] for s in samples.catalogue()])
        set_session(response, user["id"])
        return {"user": user}

    @app.get("/api/samples")
    def list_samples(user: dict = Depends(current_user)):
        return {"samples": samples.catalogue()}

    @app.get("/api/samples/{sample_id}")
    def get_sample(sample_id: str, user: dict = Depends(current_user)):
        return guarded(lambda: samples.load(sample_id))

    @app.post("/api/tools/convert")
    def convert(body: ConvertIn, user: dict = Depends(current_user)):
        def call():
            try:
                out = imports.convert([{"filename": f.filename, "content": upload(f)} for f in body.files], load_config()["app"])
            except imports.Unrecognised:
                if len(body.files) == 1:
                    return {"kind": "unknown"}
                raise
            table = out.pop("table")
            return {**out, "csv": table.to_csv(index=False)}
        return guarded(call)

    @app.post("/api/tools/customers")
    def customer_insights(body: InvoicesIn, user: dict = Depends(current_user)):
        def call():
            table, meta = imports.invoices_table(upload(body), body.filename, load_config()["app"])
            return analysis.jsonable(customers.analyse(table, meta, analysis.pd.Timestamp(body.as_of) if body.as_of else None))
        return guarded(call)

    @app.post("/api/businesses/{business_id}/transactions")
    def transactions(business_id: int, body: Upload, user: dict = Depends(current_user)):
        def call():
            config = load_config()
            decisions = app.state.store.reviews(user["id"], business_id)
            raw, mapping, notes = imports.transactions_table(upload(body), body.filename, config["app"])
            checked = validate_transactions(raw, mapping, invalid_policy="Exclude")
            if not checked.ok:
                raise ValueError(" ".join(checked.errors))
            screened, note = screen_transactions(checked.data, config["anomaly"])
            rows = screened[screened.flagged].assign(
                rule=lambda d: d.possible_duplicate | d.review_reason.str.contains("only once or twice")
            ).sort_values(["rule", "unusualness_percentile"], ascending=False, na_position="last").head(200)
            columns = [c for c in ("row_id", "date", "amount", "description", "vendor", "category",
                                   "unusualness_percentile", "possible_duplicate", "review_reason") if c in rows]
            rows = rows[columns].copy()
            if "date" in rows:
                rows["date"] = rows["date"].dt.strftime("%Y-%m-%d")
            listed = analysis.jsonable(rows)
            for row in listed:
                row.update(decisions.get(row["row_id"], {"decision": "Unreviewed", "notes": ""}))
            return {"total": len(screened), "flagged": int(screened.flagged.sum()),
                    "duplicates": int(screened.possible_duplicate.sum()), "rows": listed,
                    "metrics": analysis.jsonable(reviewed_metrics(screened, {k: v["decision"] for k, v in decisions.items()})),
                    "notes": [*notes, *checked.warnings, note]}
        return guarded(call)

    @app.post("/api/tools/invoice")
    def read_invoice(body: Upload, user: dict = Depends(current_user)):
        if not body.filename.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp")):
            raise HTTPException(400, "Upload a PDF, PNG, JPG or WEBP invoice.")
        def call():
            from .ocr import extract_text, invoice_candidates
            config = load_config()
            content = upload(body)
            if len(content) > config["app"]["max_upload_mb"] * 1024 * 1024:
                raise ValueError("Upload exceeds the configured file-size limit.")
            try:
                text, notes = extract_text(content, body.filename, config["ocr"])
            except ValueError:
                raise
            except Exception:
                raise ValueError("This file could not be read as an invoice. Try a clearer scan or a PDF.") from None
            return {"text": text[:20000], "notes": notes, "fields": analysis.jsonable(invoice_candidates(text))}
        return guarded(call)

    @app.get("/api/tools/reminders")
    def reminder_list(gst: Literal["monthly", "quarterly", "none"] = "monthly", state_group: Literal["22", "24"] = "22",
                      tds: bool = True, advance_tax: Literal["regular", "presumptive", "none"] = "regular",
                      user: dict = Depends(current_user)):
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()  # Indian calendar day, wherever hosted
        return {"today": today.isoformat(), "items": advice.reminders(
            today, gst=gst, state_group=int(state_group), tds=tds, advance_tax=advance_tax)}

    @app.post("/api/tools/schemes")
    def scheme_list(body: SchemesIn, user: dict = Depends(current_user)):
        return guarded(lambda: analysis.jsonable(schemes.suggest(read_analysis(body.analysis), body.profile.model_dump())))

    @app.post("/api/tools/report")
    def report(body: ReportIn, user: dict = Depends(current_user)):
        pdf = guarded(lambda: analysis.report(body.business, body.filename, body.content_b64, body.mapping,
                                              body.options, load_config()))
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="udyog_mitra_report.pdf"'})
