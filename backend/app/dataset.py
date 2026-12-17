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
    "resilience_level": ("Resilience", "level"),
    "vascular_age": ("Cardiovascular age", "years"),
    "vo2_max": ("VO2 max", "ml/kg/min"),
    "workout_min": ("Workout time", "min"),
}

# Oura's long-term resilience levels, mapped to 1-5 so they can be charted and modelled.
RESILIENCE_LEVELS = {"limited": 1, "adequate": 2, "solid": 3, "strong": 4, "exceptional": 5}


def _clock_hours(iso: str | None) -> float | None:
    """Local clock time as decimal hours; times after midnight continue past 24 (00:30 -> 24.5)."""
    if not iso:
        return None
    t = datetime.fromisoformat(iso)
    h = t.hour + t.minute / 60
    return h + 24 if h < 15 else h


MIN_MAIN_SLEEP_S = 3 * 3600


def _pick_main_sleep(periods: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The night's main sleep: the longest `long_sleep` period, else a `sleep` period of 3 h or more.

    Short `sleep`, `late_nap` and `rest` periods are naps and must not count as the night.
    """
    by_day: dict[str, dict[str, Any]] = {}
    for p in periods:
        day, kind = p.get("day"), p.get("type")
        duration = p.get("total_sleep_duration") or 0
        if not day or kind not in (None, "long_sleep", "sleep"):
            continue
        if kind != "long_sleep" and duration < MIN_MAIN_SLEEP_S:
            continue
        current = by_day.get(day)
        rank = (kind == "long_sleep", duration)
        if current is None or rank > (current.get("type") == "long_sleep", current.get("total_sleep_duration") or 0):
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

    for r in records.load(db, user_id, "daily_resilience"):
        row(r["day"])["resilience_level"] = RESILIENCE_LEVELS.get(r.get("level"))
    for r in records.load(db, user_id, "daily_cardiovascular_age"):
        row(r["day"])["vascular_age"] = r.get("vascular_age")
    for r in records.load(db, user_id, "vO2_max"):
        row(r["day"])["vo2_max"] = r.get("vo2_max")
    for r in records.load(db, user_id, "workout"):
        if r.get("day") and r.get("start_datetime") and r.get("end_datetime"):
            minutes = (datetime.fromisoformat(r["end_datetime"]) - datetime.fromisoformat(r["start_datetime"])).total_seconds() / 60
            day_row = row(r["day"])
            day_row["workout_min"] = (day_row.get("workout_min") or 0) + minutes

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
