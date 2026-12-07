"""Self-contained vector PDF reports; no browser or Kaleido installation required."""
from datetime import datetime, timezone
from html import escape
import io
import math
import os
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.graphics.shapes import Drawing, Line, String, Circle


def report_font():
    paths = [os.environ.get("REPORT_FONT_PATH", ""),
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"]
    for path in paths:
        if path and Path(path).is_file():
            if "ReportFont" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("ReportFont", path))
            return "ReportFont"
    return "Helvetica"


def line_chart(series, labels, font):
    width, height = 480, 210
    drawing = Drawing(width, height)
    left, bottom, right, top = 70, 34, 468, 186
    values = [float(v) for _, ys in series for v in ys if math.isfinite(float(v))]
    if not values:
        return drawing
    low, high = min(values), max(values)
    pad = max((high - low) * 0.12, abs(high) * 0.01, 1.0)
    low, high = low - pad, high + pad
    palette = [colors.HexColor("#2563eb"), colors.HexColor("#db2777"), colors.HexColor("#16a34a")]
    x = lambda i: left + (right - left) * i / max(1, len(labels) - 1)
    y = lambda v: bottom + (top - bottom) * (float(v) - low) / (high - low)
    for i in range(5):
        value = low + (high - low) * i / 4
        yy = y(value)
        drawing.add(Line(left, yy, right, yy, strokeColor=colors.HexColor("#e2e8f0")))
        drawing.add(String(left - 7, yy - 2, f"{value:,.0f}", textAnchor="end", fontName=font, fontSize=7))
    for idx in sorted(set([0, len(labels) // 2, len(labels) - 1])):
        drawing.add(String(x(idx), 17, str(labels[idx]), textAnchor="middle", fontName=font, fontSize=8))
    for j, (name, ys) in enumerate(series):
        colour = palette[j % len(palette)]
        for i in range(1, len(ys)):
            drawing.add(Line(x(i - 1), y(ys[i - 1]), x(i), y(ys[i]), strokeColor=colour, strokeWidth=1.8))
        for i, value in enumerate(ys):
            drawing.add(Circle(x(i), y(value), 2, fillColor=colour, strokeColor=colour))
        drawing.add(String(72 + j * 140, height - 8, name, fillColor=colour, fontName=font, fontSize=8))
    return drawing


def build_report(business, digest, summary, settings, forecasts, alerts, baseline=None, scenario=None,
                 loan=None, quality_notes=(), anomaly_summary=None):
    buffer = io.BytesIO()
    font = report_font()
    styles = getSampleStyleSheet()
    for key in ("Normal", "Title", "Heading1", "Heading2"):
        styles[key].fontName = font
    styles["Normal"].fontSize, styles["Normal"].leading = 9, 13
    styles["Heading2"].keepWithNext = True
    styles.add(ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8, leading=11))
    styles.add(ParagraphStyle("Small", parent=styles["Normal"], fontSize=7, leading=10,
                              textColor=colors.HexColor("#64748b")))
    p = lambda value, style="Normal": Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style])

    def table(headers, rows, widths=None):
        matrix = [[p(h, "Cell") for h in headers]] + [[p(v, "Cell") for v in row] for row in rows]
        t = Table(matrix, colWidths=widths, repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbeafe")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#93c5fd")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        return t

    story = [p("UDYOG MITRA", "Title"), p(business, "Heading2"),
             p(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} | Analysis {digest[:12]}", "Small"), Spacer(1, 12)]
    story.append(table(["Metric", "Value"], [[k, ("None in horizon" if k == "First month below buffer" else "Unavailable") if v is None else f"{v:,.2f}" if isinstance(v, (int, float)) else v] for k, v in summary.items()], [240, 240]))
    story.extend([Spacer(1, 12), p("Inputs and assumptions", "Heading2")])
    assumption_rows = []
    for section, values in settings.items():
        if isinstance(values, dict):
            assumption_rows.extend([[f"{section} / {k}", str(v)] for k, v in values.items()])
        else:
            assumption_rows.append([section, str(values)])
    story.append(table(["Setting", "Selected value"], assumption_rows, [240, 240]))
    for note in quality_notes:
        story.append(p(note, "Small"))
    for name, result in forecasts.items():
        labels = result.forecast.date.dt.strftime("%Y-%m").tolist()
        story.append(KeepTogether([p(f"{name.replace('_', ' ').title()} forecast", "Heading2"),
            p(f"Selected model: {result.model}"),
            line_chart([("Forecast", result.forecast.prediction.tolist())], labels, font)]))
        rows = [[r.date.strftime("%Y-%m"), f"{r.prediction:,.2f}",
            "Unavailable" if not math.isfinite(r.lower) else f"{r.lower:,.2f} to {r.upper:,.2f}", r.calibration_n]
            for r in result.forecast.itertuples()]
        story.append(table(["Month", "Forecast", "Empirical error band", "Error samples"], rows, [80, 110, 200, 90]))
        if not result.comparison.empty:
            rows = [[r["Model"], r["Status"], "-" if not math.isfinite(r["CV MAE"]) else f"{r['CV MAE']:,.2f}",
                    "-" if not math.isfinite(r["CV RMSE"]) else f"{r['CV RMSE']:,.2f}"] for _, r in result.comparison.iterrows()]
            story.append(Spacer(1, 8))
            story.append(table(["Candidate", "Validation status", "CV MAE", "CV RMSE"], rows, [125, 175, 90, 90]))
        if not result.holdout.empty:
            errors = result.holdout.actual - result.holdout.prediction
            observed = result.holdout.covered.dropna()
            coverage = f"{observed.astype(float).mean():.0%} ({len(observed)} points)" if len(observed) else "Unavailable"
            story.append(p(f"Untouched holdout MAE: {errors.abs().mean():,.2f}; RMSE: {(errors.pow(2).mean())**0.5:,.2f}; observed band coverage: {coverage}.", "Small"))
        for note in result.notes:
            story.append(p(note, "Small"))
    if baseline is not None:
        story.append(p("Projected cash balances", "Heading2"))
        series = [("Baseline", baseline.closing_cash.tolist())]
        if scenario is not None:
            series.append(("Scenario", scenario.closing_cash.tolist()))
        if loan is not None:
            series.append(("Scenario + loan", loan.closing_cash.tolist()))
        story.append(line_chart(series, baseline.date.dt.strftime("%Y-%m").tolist(), font))
        rows = [[r.date.strftime("%Y-%m"), f"{r.closing_cash:,.2f}",
                 "-" if scenario is None else f"{scenario.iloc[i].closing_cash:,.2f}",
                 "-" if loan is None else f"{loan.iloc[i].closing_cash:,.2f}"] for i, r in enumerate(baseline.itertuples())]
        story.append(table(["Month", "Baseline", "Scenario", "Scenario + loan"], rows, [90, 130, 130, 130]))
    story.append(p("Findings and actions", "Heading2"))
    for row in alerts.to_dict("records"):
        story.append(KeepTogether([p(row["Finding"], "Heading2"), p(row["Evidence"]), p(row["Action"]), Spacer(1, 8)]))
    if anomaly_summary:
        story.append(p(anomaly_summary))
    story.append(p("Forecasts depend on uploaded history and the displayed assumptions. Scenario changes are user assumptions, not measured causal effects. Loan values are repayment calculations, not approval predictions. No peer benchmarks or fabricated confidence percentages are used.", "Small"))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont(font, 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(1.7 * cm, 1.0 * cm, f"Udyog Mitra | {digest[:12]}")
        canvas.drawRightString(A4[0] - 1.7 * cm, 1.0 * cm, f"Page {document.page}")
        canvas.restoreState()
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm,
                                  topMargin=1.6 * cm, bottomMargin=1.7 * cm, title=f"Udyog Mitra - {business}")
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
