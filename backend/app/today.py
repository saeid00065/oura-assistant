"""The Today view: how you are this morning and at most three things to do, each from your own data.

Every action is a personal rule found in the user's last 90 days (falling back to all history),
tested with the same Welch comparison as the report, plus one source for the advice behind it.
"""

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from .analysis import clean
from .report import _compare, _night_name, fmt_clock, fmt_hours

MIN_GROUP = 10  # nights per side before a personal rule is trusted


def _recent(df: pd.DataFrame) -> pd.DataFrame:
    last90 = df[df.index > df.index.max() - pd.Timedelta(days=90)]
    return last90 if last90["sleep_score"].count() >= 3 * MIN_GROUP else df


def _trusted(cmp: dict[str, Any] | None) -> bool:
    return bool(cmp) and min(cmp["n_a"], cmp["n_b"]) >= MIN_GROUP and cmp["p"] < 0.05


def best_bedtime(df: pd.DataFrame) -> dict[str, Any] | None:
    """The half-hour bedtime cutoff that separates this person's good nights from bad ones most."""
    best = None
    for cut in np.arange(22.5, 27.01, 0.5):
        early, late = df["bedtime_hour"] <= cut, df["bedtime_hour"] > cut
        cmp = _compare(df.loc[early, "sleep_score"], df.loc[late, "sleep_score"])
        if _trusted(cmp) and cmp["diff"] >= 5 and (best is None or cmp["diff"] > best["cmp"]["diff"]):
            best = {"cut": float(cut), "cmp": cmp, "hours_early": df.loc[early, "total_sleep_h"].mean(),
                    "hours_late": df.loc[late, "total_sleep_h"].mean()}
    return best


def bedtime_action(df: pd.DataFrame, last: pd.Series) -> dict[str, Any] | None:
    best = best_bedtime(df)
    if best:
        cut, cmp = best["cut"], best["cmp"]
        why = (f"On nights you were in bed by {fmt_clock(cut)} you slept {fmt_hours(best['hours_early'])} and scored "
               f"{cmp['a']:.0f}. Later nights: {fmt_hours(best['hours_late'])} and {cmp['b']:.0f}.")
        bt = last["bedtime_hour"]
        if not pd.isna(bt):
            why += (f" Your last night: {fmt_clock(bt)}. You made it, do it again." if bt <= cut
                    else f" Your last night: {fmt_clock(bt)}.")
        return {"id": "bedtime", "title": f"Be in bed by {fmt_clock(cut)} tonight", "why": why,
                "source": "watson2015", "target": cut}
    wake = df["wake_hour"].median()
    if pd.isna(wake):
        return None
    cut = round((wake - 7.75) * 2) / 2
    return {"id": "bedtime", "title": f"Be in bed by {fmt_clock(cut)} tonight",
            "why": f"You usually wake at {fmt_clock(wake)}. Bed by {fmt_clock(cut)} leaves room for 7 hours of real sleep.",
            "source": "watson2015", "target": cut}


def wake_action(df: pd.DataFrame) -> dict[str, Any] | None:
    """Do earlier mornings pull that night's bedtime earlier for this person?"""
    wake, next_bed = df["wake_hour"], df["bedtime_hour"].shift(-1)
    cut = np.floor(wake.median() * 2) / 2
    cmp = _compare(next_bed[wake > cut], next_bed[wake <= cut])
    if not _trusted(cmp) or cmp["diff"] < 1 / 3:
        return None
    return {"id": "wake", "title": f"Get up by {fmt_clock(cut)} and go outside for 10 minutes",
            "why": f"On days you were up by {fmt_clock(cut)}, you went to bed {cmp['diff'] * 60:.0f} min earlier "
                   "that night. Morning daylight moves your body clock earlier.",
            "source": "hl_light"}


def steps_action(df: pd.DataFrame, last: pd.Series, last_day: date) -> dict[str, Any] | None:
    steps, next_sleep = df["steps"], df["sleep_score"].shift(-1)
    best = None
    for t in (5000, 6000, 7000, 8000, 10000):
        cmp = _compare(next_sleep[steps >= t], next_sleep[steps < t])
        if _trusted(cmp) and cmp["diff"] >= 3 and (best is None or cmp["diff"] > best[1]["diff"]):
            best = (t, cmp)
    target = best[0] if best else 8000
    if df["steps"].tail(14).mean() >= target:
        return None
    done = "so far today" if last_day == date.today() else f"on {last_day:%b} {last_day.day}"
    why = (f"On days with {target:,}+ steps you slept better that night ({best[1]['a']:.0f} vs {best[1]['b']:.0f})."
           if best else "Each extra 1,000 steps a day lowers long-term health risk, with benefits up to 8,000-10,000.")
    if not pd.isna(last["steps"]):
        why += f" You walked {last['steps']:,.0f} steps {done}."
    return {"id": "steps", "title": f"Walk {target:,} steps today", "why": why, "source": "paluch2022"}


def status(df: pd.DataFrame, last: pd.Series) -> dict[str, Any]:
    base = df.tail(30)
    usual_r, usual_h = base["readiness_score"].median(), base["total_sleep_h"].median()
    r, h = last["readiness_score"], last["total_sleep_h"]
    if pd.isna(r):
        mood, advice = "normal", "No readiness score yet for this morning."
    elif r >= usual_r + 5:
        mood, advice = "good", "You're well recovered. A good day for a hard workout or demanding work."
    elif r <= usual_r - 5:
        mood, advice = "low", "You're below your normal. Keep today light and protect tonight's sleep."
    else:
        mood, advice = "normal", "A normal day for you."
    return {"mood": mood, "advice": advice, "readiness": clean(r), "usual_readiness": clean(usual_r),
            "sleep": fmt_hours(h) if not pd.isna(h) else None,
            "sleep_vs_usual_min": clean(round((h - usual_h) * 60)) if not pd.isna(h) else None}


def build_today(df: pd.DataFrame) -> dict[str, Any]:
    rows = df.dropna(subset=["sleep_score", "readiness_score"], how="all")
    last_day, last = rows.index.max().date(), rows.iloc[-1]
    recent = _recent(df)
    actions = [a for a in (bedtime_action(recent, last), wake_action(recent), steps_action(recent, last, last_day)) if a]
    week = []
    target = actions[0].get("target") if actions and actions[0]["id"] == "bedtime" else None
    if target is not None:
        for day, bt in df["bedtime_hour"].tail(7).items():
            week.append({"night": _night_name(day.weekday())[:3], "hit": None if pd.isna(bt) else bool(bt <= target)})
    return {"day": last_day.isoformat(), "fresh": last_day >= date.today(), "status": status(df, last),
            "actions": actions, "week": week}
