"""Centralized configurable risk scoring service (R = 0.35S + 0.25I + 0.20C + 0.20E)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.base import utc_now
from backend.models.entities import SecurityPolicy

DEFAULT_WEIGHTS = {
    "severity": 0.35,
    "impact": 0.25,
    "confidence": 0.20,
    "exposure": 0.20,
}

DEFAULT_THRESHOLDS = {
    "low": [0, 24],
    "medium": [25, 49],
    "high": [50, 74],
    "critical": [75, 100],
}


def clamp_score(value: float) -> float:
    """Normalize any factor strictly to [0.0, 100.0]."""
    return round(max(0.0, min(100.0, float(value))), 2)


@dataclass(slots=True)
class RiskScoreResult:
    """Complete risk scoring calculation with normalized factors and metadata."""

    severity_score: float
    impact_score: float
    confidence_score: float
    exposure_score: float
    risk_score: float
    classification: str
    scoring_version: str
    weights_used: dict[str, float]
    thresholds_used: dict[str, list[int]]
    calculated_at: datetime
    disclaimer: str = "Risk score reflects signal severity and exposure heuristics; it is not proof that an attack succeeded."


def classify_risk_score(score: float, thresholds: dict[str, Any] | None = None) -> str:
    """Map normalized risk score [0, 100] to LOW/MEDIUM/HIGH/CRITICAL classification."""
    bands = thresholds or DEFAULT_THRESHOLDS
    rounded = int(round(score))
    for level in ("critical", "high", "medium", "low"):
        bounds = bands.get(level)
        if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
            if int(bounds[0]) <= rounded <= int(bounds[1]):
                return level
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


async def load_risk_policy_config(db: AsyncSession) -> tuple[dict[str, float], dict[str, list[int]]]:
    """Fetch active SecurityPolicy risk weights and classification thresholds."""
    policy = (
        await db.execute(
            select(SecurityPolicy).where(SecurityPolicy.is_enabled.is_(True), SecurityPolicy.policy_type == "global")
        )
    ).scalar_one_or_none()

    if policy is None or not policy.risk_thresholds_json:
        return dict(DEFAULT_WEIGHTS), dict(DEFAULT_THRESHOLDS)

    rt = policy.risk_thresholds_json
    raw_weights = rt.get("weights", {})
    weights = {
        "severity": float(raw_weights.get("severity", DEFAULT_WEIGHTS["severity"])),
        "impact": float(raw_weights.get("impact", DEFAULT_WEIGHTS["impact"])),
        "confidence": float(raw_weights.get("confidence", DEFAULT_WEIGHTS["confidence"])),
        "exposure": float(raw_weights.get("exposure", DEFAULT_WEIGHTS["exposure"])),
    }
    thresholds = {
        level: list(rt.get(level, DEFAULT_THRESHOLDS[level]))
        for level in ("low", "medium", "high", "critical")
    }
    return weights, thresholds


def calculate_risk_score(
    *,
    severity: float,
    impact: float,
    confidence: float,
    exposure: float,
    weights: dict[str, float] | None = None,
    thresholds: dict[str, list[int]] | None = None,
    scoring_version: str = "1.0.0",
) -> RiskScoreResult:
    """Calculate centralized risk score R = 0.35S + 0.25I + 0.20C + 0.20E."""
    s = clamp_score(severity)
    i = clamp_score(impact)
    c = clamp_score(confidence)
    e = clamp_score(exposure)

    w = weights or DEFAULT_WEIGHTS
    raw = (w["severity"] * s) + (w["impact"] * i) + (w["confidence"] * c) + (w["exposure"] * e)
    final_score = clamp_score(raw)
    classification = classify_risk_score(final_score, thresholds)

    return RiskScoreResult(
        severity_score=s,
        impact_score=i,
        confidence_score=c,
        exposure_score=e,
        risk_score=final_score,
        classification=classification,
        scoring_version=scoring_version,
        weights_used=dict(w),
        thresholds_used=dict(thresholds or DEFAULT_THRESHOLDS),
        calculated_at=utc_now(),
    )
