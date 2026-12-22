"""PDF (ReportLab) and CSV report exporter for Agent 05."""

from __future__ import annotations

import csv
from datetime import timedelta
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import Settings, get_settings
from backend.database.base import new_uuid, utc_now
from backend.models.entities import Agent, Application, MonitoringEvent, Threat, Vulnerability
from backend.services.intelligence_service import build_security_intelligence_summary
from backend.services.monitoring_service import compute_monitoring_overview

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection in spreadsheet tools like Excel."""
    text = "" if value is None else str(value)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


async def _collect_report_rows(
    db: AsyncSession,
    *,
    report_type: str,
    period_days: int,
) -> tuple[str, list[str], list[list[Any]], dict[str, Any]]:
    intel = await build_security_intelligence_summary(db, period_days=period_days)
    cutoff = utc_now() - timedelta(days=period_days)

    if report_type in {"daily_security", "weekly_security", "threat_summary"}:
        threats = list(
            (await db.execute(select(Threat).where(Threat.detected_at >= cutoff).order_by(Threat.risk_score.desc())))
            .scalars()
            .all()
        )
        headers = ["Threat Name", "Type", "Severity", "Risk Score", "Confidence", "Status", "Detected At"]
        rows = [
            [t.threat_name, t.threat_type, t.severity.upper(), t.risk_score, t.confidence_score, t.status, t.detected_at.isoformat()]
            for t in threats
        ]
        summary = intel["executive_summary"]
        return summary, headers, rows, intel

    if report_type == "vulnerability_report":
        vulns = list((await db.execute(select(Vulnerability).order_by(Vulnerability.detected_at.desc()))).scalars().all())
        headers = ["Rule ID", "Title", "Category", "Severity", "Status", "Scanner", "Detected At"]
        rows = [
            [v.rule_id, v.title, v.category, v.severity.upper(), v.status, v.scanner_source, v.detected_at.isoformat()]
            for v in vulns
        ]
        summary = f"Vulnerability posture report covering {len(vulns)} recorded findings."
        return summary, headers, rows, intel

    if report_type == "agent_performance":
        agents = list((await db.execute(select(Agent).order_by(Agent.code.asc()))).scalars().all())
        headers = ["Agent Code", "Name", "Enabled", "Status", "Total Runs", "Successes", "Failures"]
        rows = [
            [a.code, a.name, a.is_enabled, a.status, a.total_runs, a.success_count, a.failure_count]
            for a in agents
        ]
        summary = f"Performance and reliability breakdown across {len(agents)} core SENTINEL AI agents."
        return summary, headers, rows, intel

    # application_health
    overview = await compute_monitoring_overview(db, start_date=cutoff, end_date=utc_now())
    headers = ["Application", "Environment", "Health", "Requests", "Errors", "Avg Latency (ms)", "Total Tokens"]
    rows = [
        [
            h.application_name,
            h.environment,
            h.health_status.upper(),
            h.request_count,
            h.error_count,
            h.avg_latency_ms,
            h.total_tokens,
        ]
        for h in overview.application_health
    ]
    summary = f"Application health and telemetry summary across {len(overview.application_health)} AI applications."
    return summary, headers, rows, intel


def _write_csv_file(target_path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with target_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([_safe_csv_cell(h) for h in headers])
        for row in rows:
            writer.writerow([_safe_csv_cell(cell) for cell in row])


def _write_pdf_file(
    target_path: Path,
    *,
    title: str,
    report_type: str,
    summary_text: str,
    headers: list[str],
    rows: list[list[Any]],
    recommendations: list[str],
) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(target_path), pagesize=letter, title=title)
    styles = getSampleStyleSheet()
    elements: list[Any] = [
        Paragraph(f"SENTINEL AI — {title}", styles["Title"]),
        Paragraph(f"Report Type: {report_type} | Generated: {utc_now().isoformat()}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Executive Summary", styles["Heading2"]),
        Paragraph(summary_text, styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Detailed Findings & Metrics", styles["Heading2"]),
    ]

    table_data = [headers] + ([ [str(c)[:60] for c in r] for r in rows[:40] ] if rows else [["No records in period"] + [""] * (len(headers) - 1)])
    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1120")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ]
        )
    )
    elements.append(table)
    elements.append(Spacer(1, 14))
    elements.append(Paragraph("Security Recommendations", styles["Heading2"]))
    for rec in recommendations:
        elements.append(Paragraph(f"• {rec}", styles["Normal"]))

    doc.build(elements)


async def generate_report_file(
    db: AsyncSession,
    *,
    report_type: str,
    report_format: str,
    period_days: int,
    title: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Collect real database intelligence and write a downloadable PDF or CSV report file."""
    cfg = settings or get_settings()
    resolved_title = title or f"{report_type.replace('_', ' ').title()} ({period_days}d)"
    summary_text, headers, rows, intel = await _collect_report_rows(
        db,
        report_type=report_type,
        period_days=period_days,
    )

    report_id = new_uuid()
    ts = utc_now().strftime("%Y%m%dT%H%M%SZ")
    filename = f"sentinel-{report_type}-{ts}-{report_id[:8]}.{report_format}"
    target_path = cfg.reports_dir / filename

    if report_format == "csv":
        _write_csv_file(target_path, headers, rows)
    else:
        _write_pdf_file(
            target_path,
            title=resolved_title,
            report_type=report_type,
            summary_text=summary_text,
            headers=headers,
            rows=rows,
            recommendations=intel.get("recommendations", []),
        )

    return {
        "report_id": report_id,
        "title": resolved_title,
        "file_path": str(target_path),
        "filename": filename,
        "row_count": len(rows),
        "summary_json": {
            "executive_summary": summary_text,
            "row_count": len(rows),
            "metrics": intel.get("metrics", {}),
            "recommendations": intel.get("recommendations", []),
        },
    }
