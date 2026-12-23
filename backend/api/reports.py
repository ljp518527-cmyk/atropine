"""Evaluation Reports Archive & Standalone HTML / PDF Export Blueprint (/api/v1/reports/*, Spec §8.10)."""
from __future__ import annotations

import html
import io
import json
from typing import Any, Dict
from flask import Blueprint, Response, request

from backend.core.envelope import api_error, api_success, current_mode
from backend.hardware.monitor import get_hardware_monitor
from backend.storage.database import get_db

reports_bp = Blueprint("reports_api", __name__, url_prefix="/api/v1/reports")


def _render_standalone_html(rpt: Dict[str, Any], payload: Dict[str, Any], integrity: Dict[str, Any]) -> str:
    m = payload.get("model", {})
    d = payload.get("device", {})
    mqs = payload.get("mqs", {})
    lps = payload.get("lps", {})
    perf = payload.get("performance_run") or {}
    bms = payload.get("benchmark_results") or []
    advice = payload.get("deployment_advice") or {}
    bal = (payload.get("scenarios") or {}).get("balanced") or {}

    bm_rows = "".join(
        f"<tr><td>{html.escape(str(b.get('dataset_id')))}</td>"
        f"<td>{html.escape(str(b.get('dataset_version')))}</td>"
        f"<td>{html.escape(str(b.get('mode')))}</td>"
        f"<td>{b.get('normalized_score')}</td>"
        f"<td>±{b.get('stderr') or 'N/A'}</td>"
        f"<td>{b.get('questions_completed')}/{b.get('questions_total')}</td></tr>"
        for b in bms
    ) or "<tr><td colspan='6'>No capability benchmarks recorded in this report.</td></tr>"

    advice_items = "".join(f"<li>{html.escape(str(x))}</li>" for x in (advice.get("bullets") or []))
    lims_items = "".join(f"<li>{html.escape(line)}</li>" for line in str(rpt.get("limitations_text") or "").splitlines() if line.strip())

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<title>{html.escape(str(rpt['title']))} — Atropine 1.0 Report</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif; background: #0b0d11; color: #eef2f6; max-width: 980px; margin: 28px auto; padding: 0 20px; line-height: 1.6; }}
  .card {{ background: #141820; border: 1px solid #232a36; border-radius: 6px; padding: 18px 20px; margin-bottom: 16px; }}
  h1 {{ font-size: 22px; margin: 0 0 6px; }}
  h2 {{ font-size: 15px; color: #93c5fd; margin: 0 0 12px; border-bottom: 1px solid #232a36; padding-bottom: 6px; }}
  .meta {{ color: #94a3b8; font-size: 12.5px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 16px; }}
  .kpi {{ background: #1b202b; border: 1px solid #232a36; border-radius: 6px; padding: 14px; }}
  .kpi .lbl {{ font-size: 11px; color: #94a3b8; text-transform: uppercase; }}
  .kpi .val {{ font-size: 24px; font-weight: 700; font-family: "SF Mono", monospace; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #232a36; }}
  th {{ color: #94a3b8; background: #1b202b; }}
  .warn {{ color: #f59e0b; font-size: 12px; }}
</style>
</head>
<body>
  <div class="card">
    <h1>{html.escape(str(rpt['title']))}</h1>
    <div class="meta">
      Report ID: <code>{html.escape(str(rpt['report_id']))}</code> · Generated: {html.escape(str(rpt['created_at']))} ·
      Scoring Profile: <code>{html.escape(str(payload.get('scoring_profile', {}).get('profile_id')))} (v{html.escape(str(payload.get('scoring_profile', {}).get('version')))})</code>
    </div>
  </div>

  <div class="grid">
    <div class="kpi">
      <div class="lbl">Model Quality Score (MQS)</div>
      <div class="val">{mqs.get('mqs_display') if mqs.get('mqs_display') is not None else 'N/A'}</div>
      <div class="warn">{'PARTIAL / QUICK SUBSET' if (mqs.get('is_partial') or mqs.get('is_quick_mode')) else 'Complete Official 5-Domain'} ({mqs.get('domains_completed', 0)}/{mqs.get('domains_total', 5)} domains)</div>
    </div>
    <div class="kpi">
      <div class="lbl">Local Performance Score (LPS)</div>
      <div class="val">{lps.get('lps_score') if lps.get('lps_score') is not None else 'N/A'}</div>
      <div class="meta">TPS: {perf.get('output_tps_median') or 'N/A'} tok/s · TTFT: {perf.get('ttft_median_ms') or 'N/A'} ms</div>
    </div>
    <div class="kpi">
      <div class="lbl">Balanced Suitability</div>
      <div class="val">{bal.get('suitability_score') if bal.get('suitability_score') is not None else 'N/A'}</div>
      <div class="meta">{html.escape(str(bal.get('explanation', '')))}</div>
    </div>
  </div>

  <div class="card">
    <h2>1. Model & Hardware Environment</h2>
    <p class="meta">
      <strong>Model:</strong> {html.escape(str(m.get('name')))} · Params: {html.escape(str(m.get('parameter_size')))} · Quantization: {html.escape(str(m.get('quantization')))} · Digest: <code>{html.escape(str(m.get('digest')))}</code><br/>
      <strong>Device:</strong> {html.escape(str(d.get('display_name')))} · Platform: {html.escape(str(d.get('platform')))} {html.escape(str(d.get('os_version')))} ({html.escape(str(d.get('architecture')))}) · Accel: {html.escape(str((d.get('gpu') or {}).get('acceleration')))} · Cooling: {html.escape(str(d.get('cooling_type')))}
    </p>
  </div>

  <div class="card">
    <h2>2. Traceable Benchmark Scores</h2>
    <table>
      <thead><tr><th>Dataset</th><th>Version</th><th>Mode</th><th>Score (0-100)</th><th>StdErr</th><th>Completed</th></tr></thead>
      <tbody>{bm_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>3. Standardized Performance & Hardware Telemetry</h2>
    <p class="meta">
      Load Time: <code>{perf.get('load_time_ms') or 'N/A'} ms</code> ·
      Median Output TPS: <code>{perf.get('output_tps_median') or 'N/A'} ± {perf.get('output_tps_std') or 0} tok/s</code> ·
      Median TTFT: <code>{perf.get('ttft_median_ms') or 'N/A'} ms</code><br/>
      Peak Temp: <code>{perf.get('peak_temp_c') or 'N/A'} °C</code> ·
      Avg Power: <code>{perf.get('avg_power_w') or 'N/A'} W</code> ·
      Energy: <code>{perf.get('energy_joules') or 'N/A'} J</code> ·
      TPS Degradation: <code>{perf.get('tps_degradation_pct') if perf.get('tps_degradation_pct') is not None else 'N/A'} %</code> ·
      Thermal State: <code>{perf.get('thermal_pressure_max') or 'nominal'}</code>
    </p>
  </div>

  <div class="card">
    <h2>4. Explainable Deployment Advice</h2>
    <ul>{advice_items}</ul>
  </div>

  <div class="card">
    <h2>5. Data Integrity & Evaluation Limitations</h2>
    <p class="meta">Integrity Check: <code>{html.escape(json.dumps(integrity, ensure_ascii=False))}</code></p>
    <ul>{lims_items}</ul>
  </div>
</body>
</html>"""


def _render_pdf_bytes(rpt: Dict[str, Any], payload: Dict[str, Any], integrity: Dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        cjk_font = "STSong-Light"
    except Exception:
        cjk_font = "Helvetica"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("AtTitle", parent=styles["Heading1"], fontName=cjk_font, fontSize=16, leading=22)
    h2_style = ParagraphStyle("AtH2", parent=styles["Heading2"], fontName=cjk_font, fontSize=12, leading=16, textColor=colors.HexColor("#1d4ed8"))
    body_style = ParagraphStyle("AtBody", parent=styles["Normal"], fontName=cjk_font, fontSize=9.5, leading=14)

    m = payload.get("model", {})
    d = payload.get("device", {})
    mqs = payload.get("mqs", {})
    lps = payload.get("lps", {})
    perf = payload.get("performance_run") or {}
    bal = (payload.get("scenarios") or {}).get("balanced") or {}

    story = [
        Paragraph(f"Atropine 1.0 Evaluation Report: {html.escape(str(m.get('name')))}", title_style),
        Paragraph(
            f"Report ID: {rpt['report_id']} | Created: {rpt['created_at']} | Scoring Profile: {payload.get('scoring_profile', {}).get('version')}",
            body_style,
        ),
        Spacer(1, 12),
        Paragraph("1. Summary Scores", h2_style),
    ]

    score_tbl = Table([
        ["Metric", "Score (0-100)", "Status / Details"],
        [
            "MQS (Model Quality Score)",
            str(mqs.get("mqs_display") if mqs.get("mqs_display") is not None else "N/A"),
            f"{'Partial/Quick' if (mqs.get('is_partial') or mqs.get('is_quick_mode')) else 'Official Full'} ({mqs.get('domains_completed', 0)}/{mqs.get('domains_total', 5)} domains)",
        ],
        [
            "LPS (Local Performance Score)",
            str(lps.get("lps_score") if lps.get("lps_score") is not None else "N/A"),
            f"Median TPS: {perf.get('output_tps_median') or 'N/A'} tok/s | TTFT: {perf.get('ttft_median_ms') or 'N/A'} ms",
        ],
        [
            "Balanced Suitability",
            str(bal.get("suitability_score") if bal.get("suitability_score") is not None else "N/A"),
            str(bal.get("explanation") or ""),
        ],
    ], colWidths=[140, 85, 290])
    score_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), cjk_font),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([score_tbl, Spacer(1, 12)])

    story.append(Paragraph("2. Hardware & Environment", h2_style))
    story.append(Paragraph(
        f"Device: {d.get('display_name')} | OS: {d.get('platform')} {d.get('os_version')} ({d.get('architecture')}) | "
        f"Acceleration: {(d.get('gpu') or {}).get('acceleration')} | Cooling: {d.get('cooling_type')}",
        body_style,
    ))
    story.append(Spacer(1, 10))

    story.append(Paragraph("3. Benchmark Breakdown", h2_style))
    bm_data = [["Dataset", "Version", "Mode", "Score", "Completed"]]
    for b in (payload.get("benchmark_results") or []):
        bm_data.append([
            str(b.get("dataset_id")),
            str(b.get("dataset_version")),
            str(b.get("mode")),
            str(b.get("normalized_score")),
            f"{b.get('questions_completed')}/{b.get('questions_total')}",
        ])
    if len(bm_data) > 1:
        t2 = Table(bm_data, colWidths=[130, 90, 80, 90, 125])
        t2.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), cjk_font),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(t2)
    else:
        story.append(Paragraph("No benchmark datasets recorded in this report.", body_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph("4. Telemetry & Limitations", h2_style))
    story.append(Paragraph(
        f"Peak Temp: {perf.get('peak_temp_c') or 'N/A'} C | Avg Power: {perf.get('avg_power_w') or 'N/A'} W | "
        f"Energy: {perf.get('energy_joules') or 'N/A'} J | TPS Degradation: {perf.get('tps_degradation_pct') or 0}%",
        body_style,
    ))
    for line in str(rpt.get("limitations_text") or "").splitlines():
        if line.strip():
            story.append(Paragraph(f"• {html.escape(line)}", body_style))

    doc.build(story)
    return buf.getvalue()


@reports_bp.route("", methods=["GET"])
def list_reports():
    if current_mode() == "demo":
        return api_success({"count": 0, "reports": [], "note": "Demo Mode 不混合正式评测归档报告"}, mode="demo")
    rows = get_db().query_all(
        """
        SELECT report_id, title, device_id, model_id, model_name, benchmark_run_id,
               perf_run_id, scoring_profile_id, limitations_text, created_at
        FROM reports
        ORDER BY created_at DESC LIMIT 50
        """
    )
    return api_success({"count": len(rows), "reports": rows})


@reports_bp.route("/<report_id>", methods=["GET"])
def get_report_detail(report_id: str):
    row = get_db().query_one("SELECT * FROM reports WHERE report_id = ?", (report_id,))
    if not row:
        return api_error("REPORT_NOT_FOUND", f"Report not found: {report_id}", status_code=404)

    payload = json.loads(row["report_payload_json"])
    integrity = json.loads(row["integrity_check_json"])
    task_id = row.get("perf_run_id") or row.get("benchmark_run_id")
    sensor_curves = (
        get_hardware_monitor().query_history(task_run_id=task_id, max_points=300)
        if task_id
        else {"series": []}
    )

    return api_success(
        {
            "report_id": row["report_id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "payload": payload,
            "integrity": integrity,
            "limitations": row["limitations_text"].splitlines(),
            "sensor_curves": sensor_curves,
        }
    )


@reports_bp.route("/<report_id>/export", methods=["GET"])
def export_report(report_id: str):
    fmt = (request.args.get("format") or "html").strip().lower()
    row = get_db().query_one("SELECT * FROM reports WHERE report_id = ?", (report_id,))
    if not row:
        return api_error("REPORT_NOT_FOUND", f"Report not found: {report_id}", status_code=404)

    payload = json.loads(row["report_payload_json"])
    integrity = json.loads(row["integrity_check_json"])

    if fmt == "html":
        html_doc = _render_standalone_html(row, payload, integrity)
        return Response(
            html_doc,
            mimetype="text/html; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={report_id}.html"},
        )
    if fmt == "pdf":
        pdf_bytes = _render_pdf_bytes(row, payload, integrity)
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={report_id}.pdf"},
        )
    return api_error("UNSUPPORTED_FORMAT", "Supported formats: html, pdf")
