"""Farm, Plot, and Regional Summary PDF (Playwright Chromium + Noto fonts) and Excel/CSV report generator."""

from __future__ import annotations

import html
import io
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from playwright.sync_api import sync_playwright
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.models import (
    Alert,
    Farm,
    FertilizerPlan,
    CropSuggestion,
    PatrolSession,
    Plot,
    PlotCell,
    CellStatus,
    ReportRecord,
    Scan,
    SensorReading,
    SoilTest,
    User,
)
from apps.api.services.geo_service import area_conversions

REPORT_TITLES = {
    "en": "GE-BOT-1 Farm Agronomy & Health Report",
    "hi": "GE-BOT-1 खेत स्वास्थ्य एवं कृषि रिपोर्ट",
    "mr": "GE-BOT-1 शेत आरोग्य आणि कृषी अहवाल",
    "gu": "GE-BOT-1 ખેતર આરોગ્ય અને કૃષિ અહેવાલ",
    "pa": "GE-BOT-1 ਖੇਤ ਸਿਹਤ ਅਤੇ ਖੇਤੀ ਰਿਪੋਰਟ",
    "bn": "GE-BOT-1 খামার স্বাস্থ্য ও কৃষি প্রতিবেদন",
    "ta": "GE-BOT-1 பண்ணை ஆரோக்கியம் மற்றும் வேளாண் அறிக்கை",
    "te": "GE-BOT-1 పొలం ఆరోగ్యం మరియు వ్యవసాయ నివేదిక",
    "kn": "GE-BOT-1 ಕೃಷಿ ಮತ್ತು ಬೆಳೆ ಆರೋಗ್ಯ ವರದಿ",
    "ml": "GE-BOT-1 കൃഷിയിട ആരോഗ്യ റിപ്പോർട്ട്",
    "or": "GE-BOT-1 କ୍ଷେତ ସ୍ୱାସ୍ଥ୍ୟ ଓ କୃଷି ବିବରଣୀ",
}


def _collect_noto_font_css() -> str:
    """Embed local @fontsource woff2 fonts so headless Chromium shapes Gujarati, Hindi, Marathi & all Indic scripts natively."""
    settings = get_settings()
    nm = settings.ml_dir.parent / "apps" / "web" / "node_modules" / "@fontsource"
    css_parts = []
    if nm.exists():
        for pkg in nm.iterdir():
            if not pkg.name.startswith("noto-sans"):
                continue
            files_dir = pkg / "files"
            if not files_dir.exists():
                continue
            fam = pkg.name.replace("noto-sans-", "Noto Sans ").replace("noto-sans", "Noto Sans").title()
            for wf in files_dir.glob("*-400-normal.woff2"):
                # Embed core script subsets to keep CSS clean & ensure zero tofu
                if any(sub in wf.name for sub in ("gujarati", "devanagari", "latin", "gurmukhi", "bengali", "tamil", "telugu", "kannada", "malayalam", "oriya")):
                    uri = wf.resolve().as_uri()
                    css_parts.append(
                        f"@font-face {{ font-family: '{fam}'; font-style: normal; font-weight: 400; src: url('{uri}') format('woff2'); }}"
                    )
                    break
    return "\n".join(css_parts)


def build_farm_report_html(
    db: Session,
    farm: Farm,
    farmer: User | None,
    language: str = "en",
    report_id: str = "rep_demo",
) -> str:
    title = REPORT_TITLES.get(language, REPORT_TITLES["en"])
    plots = db.query(Plot).filter(Plot.farm_id == farm.id).all()
    scans = db.query(Scan).filter(Scan.user_id == farm.user_id).order_by(Scan.created_at.desc()).limit(10).all()
    patrols = db.query(PatrolSession).filter(PatrolSession.farm_id == farm.id).order_by(PatrolSession.started_at.desc()).limit(5).all()
    readings = db.query(SensorReading).filter(SensorReading.farm_id == farm.id).order_by(SensorReading.ts.desc()).limit(8).all()
    alerts = db.query(Alert).filter(Alert.farm_id == farm.id).order_by(Alert.created_at.desc()).limit(10).all()
    conv = area_conversions(farm.area_m2)

    plot_rows_html = ""
    soil_rows_html = ""
    fert_html = ""
    rot_html = ""
    zone_summary_html = ""

    for p in plots:
        pc = area_conversions(p.area_m2)
        cells = db.query(CellStatus).filter(CellStatus.plot_id == p.id).all()
        counts = {"green": 0, "yellow": 0, "red": 0, "grey": 0}
        total_cells = db.query(PlotCell).filter(PlotCell.plot_id == p.id).count()
        for cs in cells:
            counts[cs.status] = counts.get(cs.status, 0) + 1
        counts["grey"] = max(counts["grey"], total_cells - sum(counts.get(k, 0) for k in ("green", "yellow", "red")))

        plot_rows_html += (
            f"<tr><td>{html.escape(p.name)}</td><td>{html.escape(p.crop_id or 'Unassigned')}</td>"
            f"<td>{pc['acres']} ac ({pc['hectares']} ha)</td><td>{html.escape(p.sowing_date or '—')}</td>"
            f"<td>{html.escape(p.stage)}</td></tr>"
        )
        zone_summary_html += (
            f"<tr><td>{html.escape(p.name)}</td><td style='color:#2E9E5B'>{counts['green']}</td>"
            f"<td style='color:#D98E04'>{counts['yellow']}</td><td style='color:#C8453B'>{counts['red']}</td>"
            f"<td style='color:#66706A'>{counts['grey']}</td></tr>"
        )

        st = db.query(SoilTest).filter(SoilTest.plot_id == p.id).order_by(SoilTest.created_at.desc()).first()
        if st:
            soil_rows_html += (
                f"<tr><td>{html.escape(p.name)}</td><td>{html.escape(st.sample_date)}</td>"
                f"<td>{st.n_kg_ha or '—'} / {st.p_kg_ha or '—'} / {st.k_kg_ha or '—'}</td>"
                f"<td>pH {st.ph or '—'} | EC {st.ec_dsm or '—'} | OC {st.oc_pct or '—'}%</td></tr>"
            )

        fp = db.query(FertilizerPlan).filter(FertilizerPlan.plot_id == p.id).order_by(FertilizerPlan.version.desc()).first()
        if fp:
            fdata = json.loads(fp.results_json)
            fert_html += f"<h4>{html.escape(p.name)} — Organic Plan v{fp.version} ({fdata['source_type']}, {fdata['organic_share_pct']}%)</h4>"
            fert_html += f"<p>Total Cost: <strong>{html.escape(fdata['totals']['cost_formatted'])}</strong> ({fdata['totals']['bags']} bags / {fdata['totals']['kg']} kg)</p>"

        csug = db.query(CropSuggestion).filter(CropSuggestion.plot_id == p.id).order_by(CropSuggestion.computed_at.desc()).first()
        if csug:
            cdata = json.loads(csug.results_json)
            top = cdata.get("top_3", [])
            top_txt = ", ".join(f"{t['name_en']} ({t['score']})" for t in top)
            rot_html += f"<p><strong>{html.escape(p.name)}:</strong> Top candidates ({cdata.get('target_season')}): {html.escape(top_txt)}</p>"

    scan_rows_html = ""
    for s in scans:
        scan_rows_html += (
            f"<tr><td>{(s.created_at.isoformat()[:10] if s.created_at else '')}</td>"
            f"<td>{html.escape(s.crop_id or '—')}</td><td>{html.escape(s.decision_state)}</td>"
            f"<td>{html.escape(s.top_threat_id or 'healthy')}</td><td>{html.escape(s.source)}</td></tr>"
        )

    reading_rows_html = ""
    for r in readings:
        reading_rows_html += (
            f"<tr><td>{r.ts.isoformat()[:16]}</td><td>{r.soil_moisture_raw or '—'} (pct: {r.soil_moisture_pct or 'uncalibrated'})</td>"
            f"<td>{r.air_temp_c or '—'} C</td><td>{r.humidity_pct or '—'}%</td><td>{html.escape(r.source)}</td></tr>"
        )

    font_css = _collect_noto_font_css()
    sim_badge = "<span style='background:#FEF3C7;color:#92400E;padding:3px 8px;border-radius:6px;font-weight:bold;'>INCLUDES SIMULATED DATA</span>" if farm.simulated else ""

    return f"""<!doctype html>
<html lang="{html.escape(language)}">
<head>
<meta charset="utf-8"/>
<style>
{font_css}
body {{ font-family: 'Noto Sans', 'Noto Sans Devanagari', 'Noto Sans Gujarati', sans-serif; color: #1F2A24; background: #fff; margin: 24px; font-size: 12px; line-height: 1.45; }}
h1 {{ color: #1F5A41; font-size: 20px; margin-bottom: 4px; }}
h2 {{ color: #2F7D5B; font-size: 14px; margin-top: 18px; border-bottom: 1px solid #E7E4DC; padding-bottom: 4px; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
th, td {{ border: 1px solid #E7E4DC; padding: 6px 8px; text-align: left; }}
th {{ background: #F7F6F2; font-weight: bold; }}
.meta {{ color: #66706A; font-size: 11px; margin-bottom: 12px; }}
</style>
</head>
<body>
  <h1>{html.escape(title)} {sim_badge}</h1>
  <div class="meta">
    Report ID: <strong>{html.escape(report_id)}</strong> | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} |
    Farmer: <strong>{html.escape(farmer.name if farmer else 'Owner')}</strong> ({html.escape(farmer.phone or '')})
  </div>

  <h2>1. Farm Profile &amp; Mapped Area</h2>
  <p>
    <strong>Farm:</strong> {html.escape(farm.name)} | <strong>Location:</strong> {html.escape(farm.village or '')}, {html.escape(farm.taluka or '')}, {html.escape(farm.district)}, {html.escape(farm.state)} |
    <strong>Geodesic Area:</strong> {conv['acres']} Acres ({conv['hectares']} ha / {conv['guntha']} Guntha) |
    <strong>Practice:</strong> {html.escape(farm.practice)} ({html.escape(farm.irrigation_method)})
  </p>

  <h2>2. Plots, Crops &amp; Zone Health Summary</h2>
  <table>
    <thead><tr><th>Plot</th><th>Crop</th><th>Area</th><th>Sowing Date</th><th>Stage</th></tr></thead>
    <tbody>{plot_rows_html or '<tr><td colspan="5">No plots drawn yet.</td></tr>'}</tbody>
  </table>
  <table>
    <thead><tr><th>Plot</th><th>Green Cells</th><th>Yellow Cells</th><th>Red Cells</th><th>Grey (No Data)</th></tr></thead>
    <tbody>{zone_summary_html or '<tr><td colspan="5">No zone cells generated.</td></tr>'}</tbody>
  </table>

  <h2>3. Recent Robot Sensor Readings &amp; Leaf Scans</h2>
  <table>
    <thead><tr><th>Timestamp</th><th>Soil Moisture</th><th>Air Temp</th><th>Humidity</th><th>Source</th></tr></thead>
    <tbody>{reading_rows_html or '<tr><td colspan="5">No robot readings recorded.</td></tr>'}</tbody>
  </table>
  <table>
    <thead><tr><th>Date</th><th>Crop</th><th>Decision State</th><th>Threat</th><th>Source</th></tr></thead>
    <tbody>{scan_rows_html or '<tr><td colspan="5">No scans recorded.</td></tr>'}</tbody>
  </table>

  <h2>4. Soil Health Card, Next-Crop &amp; Organic Fertilizer Plans</h2>
  <table>
    <thead><tr><th>Plot</th><th>Sample Date</th><th>Available N / P / K (kg/ha)</th><th>pH / EC / OC</th></tr></thead>
    <tbody>{soil_rows_html or '<tr><td colspan="4">No Soil Health Card entered.</td></tr>'}</tbody>
  </table>
  {rot_html or '<p>No next-crop suggestion saved yet.</p>'}
  {fert_html or '<p>No fertilizer plan saved yet.</p>'}

  <h2>5. Data Sources, Open Alerts &amp; Limitations</h2>
  <p>Open alerts on farm: <strong>{len(alerts)}</strong>. Patrol sessions logged: <strong>{len(patrols)}</strong>.</p>
  <p class="meta">
    Agronomy rules sourced from ICAR, CIB&amp;RC, TNAU Agritech Portal, Soil Health Card (soilhealth.dac.gov.in), and Weather data by Open-Meteo.com.
    Confirm serious outbreaks and major crop changes with your local Agriculture Officer or KVK.
  </p>
</body>
</html>"""


def render_pdf_from_html(html_text: str, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html_text, wait_until="load")
        page.pdf(path=str(out_path), format="A4", print_background=True, margin={"top": "12mm", "bottom": "12mm", "left": "10mm", "right": "10mm"})
        browser.close()
    return out_path


def generate_farm_pdf_report(db: Session, farm: Farm, actor_id: str, language: str = "en") -> ReportRecord:
    settings = get_settings()
    rid = f"rep_{uuid.uuid4().hex[:10]}"
    farmer = db.query(User).filter(User.id == farm.user_id).first()
    html_doc = build_farm_report_html(db, farm, farmer, language=language, report_id=rid)
    out_path = settings.reports_dir / f"{rid}_{farm.id}_{language}.pdf"
    render_pdf_from_html(html_doc, out_path)

    rec = ReportRecord(
        id=rid,
        user_id=farm.user_id,
        farm_id=farm.id,
        report_type="farm_pdf",
        language=language,
        file_path=str(out_path),
        created_by=actor_id,
    )
    db.add(rec)
    db.commit()
    return rec


def export_table_xlsx(sheet_title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
