"""Descriptive analytics: KPIs, trends, sleep statistics, weekday patterns, correlations."""

import math
from typing import Any

import numpy as np
import pandas as pd

from .dataset import METRICS

KPI_METRICS = ["readiness_score", "sleep_score", "activity_score", "avg_hrv", "lowest_hr",
               "total_sleep_h", "steps", "temp_deviation", "resilience_level", "vascular_age", "vo2_max"]

# Pairs worth explaining to the user: (behaviour, outcome, outcome lag in days).
# Oura dates a night by the morning it ends, so a lag of 1 links today's behaviour to tonight's sleep.
CORRELATION_PAIRS = [
    ("bedtime_hour", "sleep_score", 0),
    ("total_sleep_h", "readiness_score", 0),
    ("avg_hrv", "readiness_score", 0),
    ("lowest_hr", "readiness_score", 0),
    ("steps", "sleep_score", 1),
    ("high_activity_min", "readiness_score", 1),
    ("high_activity_min", "deep_sleep_h", 1),
    ("stress_high_min", "sleep_score", 1),
    ("sedentary_h", "sleep_score", 1),
    ("bedtime_hour", "readiness_score", 0),
    ("sleep_latency_min", "sleep_score", 0),
    ("stress_high_min", "avg_hrv", 1),
]

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def clean(value: Any) -> Any:
    """Make numpy / NaN values JSON-safe."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, (np.floating, float)):
        return None if math.isnan(value) else round(float(value), 3)
    if isinstance(value, np.integer):
        return int(value)
    return value


def window(df: pd.DataFrame, days: int | None) -> pd.DataFrame:
    return df if not days else df[df.index > df.index.max() - pd.Timedelta(days=days)]


def overview(df: pd.DataFrame) -> list[dict[str, Any]]:
    kpis = []
    for key in KPI_METRICS:
        s = df[key].dropna()
        if s.empty:
            continue
        last7 = s[s.index > df.index.max() - pd.Timedelta(days=7)]
        prev7 = s[(s.index <= df.index.max() - pd.Timedelta(days=7)) &
                  (s.index > df.index.max() - pd.Timedelta(days=14))]
        last30 = s[s.index > df.index.max() - pd.Timedelta(days=30)]
        label, unit = METRICS[key]
        kpis.append({
            "key": key, "label": label, "unit": unit,
            "latest": clean(s.iloc[-1]), "latest_date": s.index[-1].date().isoformat(),
            "avg7": clean(last7.mean()), "prev7": clean(prev7.mean()), "avg30": clean(last30.mean()),
            "delta7": clean(last7.mean() - prev7.mean()) if len(prev7) else None,
            "sparkline": [clean(v) for v in df[key].iloc[-30:]],
        })
    return kpis


def timeseries(df: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    for ts, values in df.iterrows():
        rec = {"date": ts.date().isoformat()}
        rec.update({k: clean(v) for k, v in values.items()})
        out.append(rec)
    return out


def sleep_stats(df: pd.DataFrame) -> dict[str, Any]:
    d = df.dropna(subset=["total_sleep_h"])
    if d.empty:
        return {}
    stages = d[["deep_sleep_h", "rem_sleep_h", "light_sleep_h"]].mean()
    total = stages.sum() or 1
    return {
        "avg_total_h": clean(d["total_sleep_h"].mean()),
        "avg_bedtime": clean(d["bedtime_hour"].mean()),
        "avg_wake": clean(d["wake_hour"].mean()),
        "bedtime_std_min": clean(d["bedtime_hour"].std() * 60),
        "nights_under_7h_pct": clean((d["total_sleep_h"] < 7).mean() * 100),
        "avg_efficiency": clean(d["sleep_efficiency"].mean()),
        "avg_latency_min": clean(d["sleep_latency_min"].mean()),
        "stage_pct": {
            "deep": clean(stages["deep_sleep_h"] / total * 100),
            "rem": clean(stages["rem_sleep_h"] / total * 100),
            "light": clean(stages["light_sleep_h"] / total * 100),
        },
    }


def weekday_pattern(df: pd.DataFrame) -> list[dict[str, Any]]:
    cols = ["readiness_score", "sleep_score", "activity_score", "total_sleep_h", "steps", "bedtime_hour"]
    grouped = df[cols].groupby(df.index.weekday).mean()
    return [{"weekday": WEEKDAYS[i], **{c: clean(grouped.loc[i, c]) if i in grouped.index else None for c in cols}}
            for i in range(7)]


def _describe(behaviour: str, outcome: str, r: float, lag: int) -> str:
    name, unit = METRICS[behaviour]
    if behaviour == "bedtime_hour":
        subject = "A later bedtime"
    else:
        subject = f"{'More' if unit in ('h', 'min', 'steps', 'kcal') else 'Higher'} {name if name.isupper() else name.lower()}"
    direction = "higher" if r > 0 else "lower"
    when = "the next night/morning" if lag else "the same day"
    strength = "strongly" if abs(r) >= 0.5 else ("moderately" if abs(r) >= 0.3 else "weakly")
    outcome_name = METRICS[outcome][0]
    outcome_name = outcome_name if outcome_name.isupper() else outcome_name.lower()
    return f"{subject} is {strength} linked to {direction} {outcome_name} {when}."


def correlations(df: pd.DataFrame, min_points: int = 20) -> dict[str, Any]:
    insights = []
    for behaviour, outcome, lag in CORRELATION_PAIRS:
        pair = pd.DataFrame({"x": df[behaviour], "y": df[outcome].shift(-lag)}).dropna()
        if len(pair) < min_points or pair["x"].std() == 0 or pair["y"].std() == 0:
            continue
        r = pair["x"].corr(pair["y"])
        if math.isnan(r):
            continue
        insights.append({
            "behaviour": behaviour, "outcome": outcome, "lag": lag, "r": clean(r), "n": len(pair),
            "behaviour_label": METRICS[behaviour][0], "outcome_label": METRICS[outcome][0],
            "text": _describe(behaviour, outcome, r, lag),
        })
    insights.sort(key=lambda x: abs(x["r"]), reverse=True)

    matrix_cols = ["readiness_score", "sleep_score", "activity_score", "total_sleep_h", "deep_sleep_h",
                   "avg_hrv", "lowest_hr", "bedtime_hour", "steps", "stress_high_min", "temp_deviation"]
    available = [c for c in matrix_cols if df[c].notna().sum() >= min_points]
    corr = df[available].corr()
    return {
        "insights": insights,
        "matrix": {
            "labels": [METRICS[c][0] for c in available],
            "keys": available,
            "values": [[clean(corr.loc[a, b]) for b in available] for a in available],
        },
    }
