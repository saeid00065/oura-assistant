"""Flatten stored Oura documents into one analysis-ready row per day."""

from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from . import records

# Column -> (label, unit). Used by analysis, ML and the API for display names.
METRICS: dict[str, tuple[str, str]] = {
    "readiness_score": ("Readiness", "score"),
    "sleep_score": ("Sleep score", "score"),
    "activity_score": ("Activity score", "score"),
    "total_sleep_h": ("Total sleep", "h"),
    "deep_sleep_h": ("Deep sleep", "h"),
    "rem_sleep_h": ("REM sleep", "h"),
    "light_sleep_h": ("Light sleep", "h"),
    "awake_h": ("Awake time", "h"),
    "sleep_efficiency": ("Sleep efficiency", "%"),
    "sleep_latency_min": ("Sleep latency", "min"),
    "bedtime_hour": ("Bedtime", "clock"),
    "wake_hour": ("Wake time", "clock"),
    "avg_hrv": ("HRV", "ms"),
    "lowest_hr": ("Lowest heart rate", "bpm"),
    "avg_hr_sleep": ("Avg sleeping HR", "bpm"),
    "avg_breath": ("Respiratory rate", "br/min"),
    "temp_deviation": ("Temperature deviation", "°C"),
    "steps": ("Steps", "steps"),
    "active_calories": ("Active calories", "kcal"),
    "high_activity_min": ("High activity", "min"),
    "medium_activity_min": ("Medium activity", "min"),
    "sedentary_h": ("Sedentary time", "h"),
    "stress_high_min": ("High stress", "min"),
    "recovery_high_min": ("Restored time", "min"),
    "spo2_avg": ("SpO2", "%"),
    "breathing_disturbance": ("Breathing disturbance index", "index"),
}


def _clock_hours(iso: str | None) -> float | None:
    """Local clock time as decimal hours; times after midnight continue past 24 (00:30 -> 24.5)."""
    if not iso:
        return None
    t = datetime.fromisoformat(iso)
    h = t.hour + t.minute / 60
    return h + 24 if h < 15 else h


def _pick_main_sleep(periods: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_day: dict[str, dict[str, Any]] = {}
    for p in periods:
        day = p.get("day")
        if not day or p.get("type") not in (None, "long_sleep", "sleep"):
            continue
        if day not in by_day or (p.get("total_sleep_duration") or 0) > (by_day[day].get("total_sleep_duration") or 0):
            by_day[day] = p
    return by_day


def build_daily_frame(db: Session, user_id: int) -> pd.DataFrame:
    rows: dict[str, dict[str, Any]] = {}

    def row(day: str) -> dict[str, Any]:
        return rows.setdefault(day, {"date": day})

    for r in records.load(db, user_id, "daily_readiness"):
        row(r["day"]).update(readiness_score=r.get("score"), temp_deviation=r.get("temperature_deviation"))
    for r in records.load(db, user_id, "daily_sleep"):
        row(r["day"])["sleep_score"] = r.get("score")
    for r in records.load(db, user_id, "daily_activity"):
        row(r["day"]).update(
            activity_score=r.get("score"),
            steps=r.get("steps"),
            active_calories=r.get("active_calories"),
            high_activity_min=(r.get("high_activity_time") or 0) / 60,
            medium_activity_min=(r.get("medium_activity_time") or 0) / 60,
            sedentary_h=(r.get("sedentary_time") or 0) / 3600,
        )
    for day, p in _pick_main_sleep(records.load(db, user_id, "sleep")).items():
        row(day).update(
            total_sleep_h=(p.get("total_sleep_duration") or 0) / 3600 or None,
            deep_sleep_h=(p.get("deep_sleep_duration") or 0) / 3600,
            rem_sleep_h=(p.get("rem_sleep_duration") or 0) / 3600,
            light_sleep_h=(p.get("light_sleep_duration") or 0) / 3600,
            awake_h=(p.get("awake_time") or 0) / 3600,
            sleep_efficiency=p.get("efficiency"),
            sleep_latency_min=(p.get("latency") or 0) / 60,
            bedtime_hour=_clock_hours(p.get("bedtime_start")),
            wake_hour=_clock_hours(p.get("bedtime_end")),
            avg_hrv=p.get("average_hrv"),
            lowest_hr=p.get("lowest_heart_rate"),
            avg_hr_sleep=p.get("average_heart_rate"),
            avg_breath=p.get("average_breath"),
        )
    for r in records.load(db, user_id, "daily_stress"):
        row(r["day"]).update(
            stress_high_min=(r.get("stress_high") or 0) / 60,
            recovery_high_min=(r.get("recovery_high") or 0) / 60,
        )
    for r in records.load(db, user_id, "daily_spo2"):
        row(r["day"]).update(
            spo2_avg=(r.get("spo2_percentage") or {}).get("average"),
            breathing_disturbance=r.get("breathing_disturbance_index"),
        )

    if not rows:
        return pd.DataFrame(columns=list(METRICS))
    df = pd.DataFrame(rows.values())
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    # Reindex to a continuous calendar so shifts mean "previous day", not "previous row".
    df = df.reindex(pd.date_range(df.index.min(), df.index.max(), freq="D"))
    for col in METRICS:
        if col not in df:
            df[col] = pd.NA
    return df[list(METRICS)].apply(pd.to_numeric, errors="coerce")
