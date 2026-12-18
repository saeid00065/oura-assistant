"""Personal analysis: statistically tested findings from the user's own data and a ranked action plan.

Every finding compares two groups of the user's own days (Welch's t-test), so the
report says what *this person's* data shows, with effect sizes and confidence,
instead of generic advice. The plan ranks levers by the improvement the user's
own data predicts for closing the gap to a research-based target.

Row alignment (Oura convention): row D holds the night that ended on the morning
of D, that morning's readiness, and activity/stress/workouts during D. So daytime
behaviour on D affects the sleep and readiness stored in row D+1.
"""

import math
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .analysis import clean

MIN_N = 8  # minimum days per group for a comparison


def fmt_clock(h: float) -> str:
    total = int(round((h % 24) * 60))
    return f"{total // 60 % 24:02d}:{total % 60:02d}"


def fmt_hours(h: float) -> str:
    m = int(round(h * 60))
    return f"{m // 60}h {m % 60:02d}m"


def _compare(a: pd.Series, b: pd.Series) -> dict[str, Any] | None:
    a, b = a.dropna(), b.dropna()
    if len(a) < MIN_N or len(b) < MIN_N or (a.std() == 0 and b.std() == 0):
        return None
    test = stats.ttest_ind(a, b, equal_var=False)
    sd = math.sqrt((a.var() + b.var()) / 2) or 1.0
    diff = a.mean() - b.mean()
    return {"a": float(a.mean()), "b": float(b.mean()), "diff": float(diff), "p": float(test.pvalue),
            "d": float(diff / sd), "n_a": len(a), "n_b": len(b)}


def _slope(x: pd.Series, y: pd.Series) -> dict[str, float] | None:
    pair = pd.DataFrame({"x": x, "y": y}).dropna()
    if len(pair) < 20 or pair["x"].std() == 0:
        return None
    res = stats.linregress(pair["x"], pair["y"])
    return {"slope": float(res.slope), "p": float(res.pvalue), "r": float(res.rvalue), "n": len(pair)}


def _confidence(p: float) -> str:
    return "high" if p < 0.01 else "medium" if p < 0.05 else "low"


def _finding(fid: str, category: str, title: str, summary: str, cmp: dict[str, Any], label_a: str,
             label_b: str, unit: str, refs: list[str], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": fid, "category": category, "title": title, "summary": summary,
        "confidence": _confidence(cmp["p"]), "p_value": clean(cmp["p"]), "effect_size": clean(cmp["d"]),
        "comparison": {"label_a": label_a, "value_a": clean(cmp["a"]), "n_a": cmp["n_a"],
                       "label_b": label_b, "value_b": clean(cmp["b"]), "n_b": cmp["n_b"],
                       "diff": clean(cmp["diff"]), "unit": unit},
        "references": refs, **(extra or {}),
    }


# ----------------------------------------------------------------------------- findings

def bedtime_effect(df: pd.DataFrame) -> dict[str, Any] | None:
    bt = df["bedtime_hour"].dropna()
    if len(bt) < 2 * MIN_N:
        return None
    early_cut, late_cut = bt.quantile(0.3), bt.quantile(0.7)
    cmp = _compare(df.loc[df["bedtime_hour"] <= early_cut, "sleep_score"],
                   df.loc[df["bedtime_hour"] >= late_cut, "sleep_score"])
    if not cmp or cmp["diff"] <= 0:
        return None
    slope = _slope(df["bedtime_hour"], df["sleep_score"])
    ready = _compare(df.loc[df["bedtime_hour"] <= early_cut, "readiness_score"],
                     df.loc[df["bedtime_hour"] >= late_cut, "readiness_score"])
    per_hour = f" Each hour later costs you about {abs(slope['slope']):.1f} sleep-score points." if slope and slope["slope"] < 0 else ""
    ready_txt = f" Your next-morning readiness is {ready['diff']:+.0f} points different too." if ready and ready["p"] < 0.05 else ""
    return _finding(
        "bedtime", "Sleep timing", "Going to bed earlier is your biggest sleep lever",
        f"On nights you are in bed by {fmt_clock(early_cut)}, your sleep score averages {cmp['a']:.0f}. "
        f"After {fmt_clock(late_cut)} it averages {cmp['b']:.0f}, which is {cmp['diff']:.0f} points lower.{per_hour}{ready_txt}",
        cmp, f"Bed by {fmt_clock(early_cut)}", f"Bed after {fmt_clock(late_cut)}", "sleep score",
        ["phillips2017", "windred2024"],
        {"lever": {"metric": "bedtime_hour", "points_per_hour": clean(-slope["slope"]) if slope and slope["slope"] < 0 else None,
                   "early_cut": clean(early_cut)}})


def duration_effect(df: pd.DataFrame) -> dict[str, Any] | None:
    short_mask = df["total_sleep_h"] < 6
    long_mask = df["total_sleep_h"] >= 7
    if short_mask.sum() < MIN_N or long_mask.sum() < MIN_N:
        q30, q70 = df["total_sleep_h"].quantile([0.3, 0.7])
        short_mask, long_mask = df["total_sleep_h"] <= q30, df["total_sleep_h"] >= q70
        short_label, long_label = f"Under {fmt_hours(q30)}", f"Over {fmt_hours(q70)}"
    else:
        short_label, long_label = "Under 6h", "7h or more"
    cmp = _compare(df.loc[long_mask, "readiness_score"], df.loc[short_mask, "readiness_score"])
    if not cmp or cmp["diff"] <= 0:
        return None
    slope = _slope(df["total_sleep_h"], df["readiness_score"])
    hrv = _compare(df.loc[long_mask, "avg_hrv"], df.loc[short_mask, "avg_hrv"])
    hrv_txt = f" Your HRV is {hrv['diff']:+.0f} ms on those mornings." if hrv and hrv["p"] < 0.05 else ""
    return _finding(
        "duration", "Sleep duration", "More sleep directly raises your readiness",
        f"After nights of {long_label.lower()}, your readiness averages {cmp['a']:.0f} vs {cmp['b']:.0f} "
        f"after nights {short_label.lower()} ({cmp['diff']:+.0f} points).{hrv_txt}"
        + (f" Each extra hour of sleep is worth about {slope['slope']:.1f} readiness points." if slope and slope["slope"] > 0 else ""),
        cmp, long_label, short_label, "readiness", ["watson2015", "vandongen2003"],
        {"lever": {"metric": "total_sleep_h", "points_per_hour": clean(slope["slope"]) if slope and slope["slope"] > 0 else None}})


def regularity_effect(df: pd.DataFrame) -> dict[str, Any] | None:
    bt = df["bedtime_hour"]
    deviation = (bt - bt.rolling(14, min_periods=5).median().shift(1)).abs()
    cmp = _compare(df.loc[deviation <= 0.75, "readiness_score"], df.loc[deviation >= 1.5, "readiness_score"])
    if not cmp or cmp["diff"] <= 0:
        return None
    sd_min = bt.tail(30).std() * 60
    return _finding(
        "regularity", "Sleep regularity", "A consistent schedule pays off",
        f"When you go to bed within 45 minutes of your usual time, your readiness averages {cmp['a']:.0f}. "
        f"When you are 90 minutes or more off schedule, it averages {cmp['b']:.0f} ({cmp['diff']:+.0f}). "
        f"Over the last 30 days your bedtime varied by ±{sd_min:.0f} min.",
        cmp, "On schedule (±45 min)", "Off schedule (90+ min)", "readiness", ["windred2024", "phillips2017"],
        {"lever": {"metric": "bedtime_std_min", "current": clean(sd_min)}})


def social_jetlag(df: pd.DataFrame) -> dict[str, Any] | None:
    mid = (df["bedtime_hour"] + df["wake_hour"]) / 2
    weekend_night = pd.Series(df.index.weekday.isin([5, 6]), index=df.index)  # nights ending Sat/Sun
    cmp = _compare(mid[weekend_night], mid[~weekend_night])
    if not cmp or abs(cmp["diff"]) < 0.75:
        return None
    return _finding(
        "social_jetlag", "Sleep regularity", "Your weekends shift your body clock",
        f"The midpoint of your sleep is {abs(cmp['diff']) * 60:.0f} min {'later' if cmp['diff'] > 0 else 'earlier'} on "
        f"weekends ({fmt_clock(cmp['a'])}) than on weekdays ({fmt_clock(cmp['b'])}). This 'social jetlag' "
        "works like flying across time zones every week.",
        cmp, "Weekend midpoint", "Weekday midpoint", "clock", ["phillips2017", "windred2024"])


def activity_effect(df: pd.DataFrame) -> dict[str, Any] | None:
    steps, next_sleep = df["steps"], df["sleep_score"].shift(-1)
    lo, hi = steps.quantile([0.33, 0.67])
    cmp = _compare(next_sleep[steps >= hi], next_sleep[steps <= lo])
    if not cmp:
        return None
    if cmp["diff"] > 0:
        title = "Active days give you better nights"
        summary = (f"On days with {hi:,.0f}+ steps, your sleep score that night averages {cmp['a']:.0f} vs "
                   f"{cmp['b']:.0f} on days under {lo:,.0f} steps ({cmp['diff']:+.0f}).")
    else:
        title = "Very active days are followed by weaker nights"
        summary = (f"On days with {hi:,.0f}+ steps your sleep score averages {cmp['a']:.0f} vs {cmp['b']:.0f} on "
                   f"quieter days. Check whether those days end with late exercise or late meals.")
    return _finding("activity", "Activity", title, summary, cmp, f"{hi:,.0f}+ steps", f"Under {lo:,.0f} steps",
                    "sleep score", ["kredlow2015", "stutz2019"])


def workout_effect(df: pd.DataFrame) -> dict[str, Any] | None:
    workout, next_ready = df["workout_min"].fillna(0), df["readiness_score"].shift(-1)
    hard = workout >= max(45, workout[workout > 0].median() if (workout > 0).any() else 45)
    cmp = _compare(next_ready[hard], next_ready[workout == 0])
    if not cmp:
        return None
    hrv = _compare(df["avg_hrv"].shift(-1)[hard], df["avg_hrv"].shift(-1)[workout == 0])
    hrv_txt = f" and HRV {hrv['diff']:+.0f} ms" if hrv and hrv["p"] < 0.05 else ""
    return _finding(
        "workout", "Training", "How your workouts affect the next morning",
        f"After long workout days your next-morning readiness averages {cmp['a']:.0f} vs {cmp['b']:.0f} after "
        f"rest days ({cmp['diff']:+.0f}{hrv_txt}). "
        + ("Plan an easy day after hard sessions." if cmp["diff"] < -3 else "You recover well from training."),
        cmp, "After long workout", "After rest day", "readiness", ["kiviniemi2007", "plews2013"])


DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _night_name(weekday: int) -> str:
    """Row D's sleep is the night before D, so name it by the evening it started."""
    return DAY_NAMES[(weekday - 1) % 7]


def weekly_swing(df: pd.DataFrame) -> dict[str, Any] | None:
    sleep = df["total_sleep_h"].dropna()
    if len(sleep) < 8 * 7:
        return None
    by_day = sleep.groupby(sleep.index.weekday).mean()
    groups = [sleep[sleep.index.weekday == d] for d in range(7)]
    if by_day.max() - by_day.min() < 1.0 or stats.f_oneway(*groups).pvalue >= 0.05:
        return None
    long_days = [d for d in by_day.index if by_day[d] >= by_day.min() + 0.6 * (by_day.max() - by_day.min())]
    is_long = pd.Series(df.index.weekday.isin(long_days), index=df.index)
    cmp = _compare(df.loc[is_long, "total_sleep_h"], df.loc[~is_long, "total_sleep_h"])
    if not cmp:
        return None
    nights = " and ".join(_night_name(d) for d in long_days)
    ready = _compare(df.loc[is_long, "readiness_score"], df.loc[~is_long, "readiness_score"])
    ready_txt = (f" Readiness after those nights averages {ready['a']:.0f} vs {ready['b']:.0f}."
                 if ready and ready["p"] < 0.05 else "")
    return _finding(
        "weekly_swing", "Sleep pattern", "You sleep short most nights, then catch up",
        f"On {nights} nights you sleep {fmt_hours(cmp['a'])} on average; every other night only "
        f"{fmt_hours(cmp['b'])}, {cmp['diff'] * 60:.0f} min less.{ready_txt} Long catch-up nights are a sign of "
        "sleep debt building up during the week, and catching up does not undo its effects.",
        cmp, f"{nights} nights", "Other nights", "hours", ["depner2019", "vandongen2003", "windred2024"],
        {"by_night": [{"night": _night_name(d), "hours": clean(by_day[d])} for d in [1, 2, 3, 4, 5, 6, 0]]})


def sleep_debt(df: pd.DataFrame) -> dict[str, Any] | None:
    short = (df["total_sleep_h"] < 6).astype(int)
    streak = short.groupby((short != short.shift()).cumsum()).cumsum() * short
    r = df["readiness_score"]
    cmp = _compare(r[streak == 0], r[streak >= 1])
    if not cmp or cmp["diff"] <= 0:
        return None
    multi = r[streak >= 2].dropna()
    multi_txt = (f" After two or more short nights in a row it averages {multi.mean():.0f}."
                 if len(multi) >= 5 else "")
    return _finding(
        "sleep_debt", "Sleep duration", "Each night under 6 hours costs you the next day",
        f"After a night of 6 hours or more your readiness averages {cmp['a']:.0f}; after a night under 6 hours it "
        f"averages {cmp['b']:.0f} ({cmp['diff']:+.0f}).{multi_txt} You had {int(short.sum())} nights under 6 hours "
        f"({short.mean() * 100:.0f}% of nights).",
        cmp, "After 6h+", "After under 6h", "readiness", ["vandongen2003", "watson2015"])


def progress(df: pd.DataFrame) -> dict[str, Any] | None:
    if len(df) < 90:
        return None
    first = df[df.index < df.index.min() + pd.Timedelta(days=60)]
    last = df[df.index > df.index.max() - pd.Timedelta(days=30)]
    cmp = _compare(last["sleep_score"], first["sleep_score"])
    if not cmp or cmp["p"] >= 0.05:
        return None
    changes = []
    for col, label, fmt, good_up in [
            ("bedtime_hour", "bedtime", fmt_clock, False), ("avg_hrv", "HRV", lambda v: f"{v:.0f} ms", True),
            ("total_sleep_h", "sleep", fmt_hours, True), ("deep_sleep_h", "deep sleep", fmt_hours, True),
            ("stress_high_min", "high-stress time", lambda v: f"{v:.0f} min", False)]:
        c = _compare(last[col], first[col])
        if c and c["p"] < 0.05 and (c["diff"] > 0) == good_up:
            changes.append(f"{label} {fmt(c['b'])} → {fmt(c['a'])}")
    better = cmp["diff"] > 0
    summary = (f"Your sleep score went from {cmp['b']:.0f} in your first 60 days to {cmp['a']:.0f} in the last 30"
               + (f" ({', '.join(changes)})." if changes else ".")
               + (" Whatever you changed is working: keep it." if better else " Look at what changed in your routine."))
    return _finding("progress", "Progress", "You are improving" if better else "Your sleep has slipped",
                    summary, cmp, "Last 30 days", "First 60 days", "sleep score", [])


def best_vs_worst(df: pd.DataFrame) -> dict[str, Any] | None:
    r = df["readiness_score"]
    if r.notna().sum() < 40:
        return None
    top, bottom = r >= r.quantile(0.8), r <= r.quantile(0.2)
    profile = {
        "Bedtime (night before)": df["bedtime_hour"],
        "Total sleep": df["total_sleep_h"],
        "HRV": df["avg_hrv"],
        "Lowest heart rate": df["lowest_hr"],
        "Steps (day before)": df["steps"].shift(1),
        "Workout minutes (day before)": df["workout_min"].fillna(0).shift(1),
        "High stress (day before)": df["stress_high_min"].shift(1),
    }
    rows = []
    for label, s in profile.items():
        cmp = _compare(s[top], s[bottom])
        if cmp:
            rows.append({"label": label, "best": clean(cmp["a"]), "worst": clean(cmp["b"]),
                         "effect_size": clean(cmp["d"]), "p_value": clean(cmp["p"]),
                         "format": "clock" if "Bedtime" in label else "hours" if label == "Total sleep" else "number"})
    if not rows:
        return None
    rows.sort(key=lambda x: abs(x["effect_size"] or 0), reverse=True)
    top_row = rows[0]
    best_v = fmt_clock(top_row["best"]) if top_row["format"] == "clock" else fmt_hours(top_row["best"]) if top_row["format"] == "hours" else f"{top_row['best']:,.0f}"
    worst_v = fmt_clock(top_row["worst"]) if top_row["format"] == "clock" else fmt_hours(top_row["worst"]) if top_row["format"] == "hours" else f"{top_row['worst']:,.0f}"
    return {
        "id": "best_vs_worst", "category": "Pattern", "title": "What your best days have in common",
        "summary": (f"Comparing your top 20% readiness days ({int(top.sum())}) with your bottom 20% ({int(bottom.sum())}), "
                    f"the biggest difference is {top_row['label'].lower()}: {best_v} on your best days vs {worst_v} on your worst."),
        "confidence": _confidence(1.0 if top_row["p_value"] is None else top_row["p_value"]), "p_value": top_row["p_value"],
        "effect_size": top_row["effect_size"], "profile": rows, "references": [],
    }


def trends(df: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    end = df.index.max()
    recent = df[df.index > end - pd.Timedelta(days=30)]
    before = df[(df.index <= end - pd.Timedelta(days=30)) & (df.index > end - pd.Timedelta(days=60))]
    for col, label, good_up, unit in [("readiness_score", "Readiness", True, "pts"), ("sleep_score", "Sleep score", True, "pts"),
                                      ("avg_hrv", "HRV", True, "ms"), ("lowest_hr", "Resting heart rate", False, "bpm"),
                                      ("total_sleep_h", "Sleep duration", True, "h")]:
        cmp = _compare(recent[col], before[col])
        if not cmp or cmp["p"] >= 0.05:
            continue
        improving = (cmp["diff"] > 0) == good_up
        val = f"{cmp['diff'] * 60:+.0f} min" if unit == "h" else f"{cmp['diff']:+.1f} {unit}"
        out.append({"metric": col, "label": label, "change": val, "improving": improving,
                    "recent": clean(cmp["a"]), "previous": clean(cmp["b"]), "p_value": clean(cmp["p"])})
    return out


# ----------------------------------------------------------------------------- plan

def _round_quarter(h: float) -> float:
    return round(h * 4) / 4


def build_plan(df: pd.DataFrame, findings: dict[str, dict[str, Any]], age: int | None) -> list[dict[str, Any]]:
    last30 = df[df.index > df.index.max() - pd.Timedelta(days=30)]
    levers = []

    median_bt = last30["bedtime_hour"].median()
    bt = findings.get("bedtime")
    if bt and not math.isnan(median_bt) and median_bt > 24.0:
        target = max(_round_quarter(median_bt - 1.0), 23.0)
        pph = bt["lever"]["points_per_hour"] or bt["comparison"]["diff"] / 2
        gain = pph * (median_bt - target)
        levers.append({
            "id": "bedtime", "title": f"Be in bed by {fmt_clock(target)}",
            "target": f"Lights out by {fmt_clock(target)} on at least 5 nights a week",
            "current": f"Median bedtime {fmt_clock(median_bt)} (last 30 days)",
            "expected": f"About +{gain:.0f} sleep-score points, based on your own data",
            "expected_points": clean(gain), "why": bt["summary"],
            "steps": [f"Set a phone alarm for {fmt_clock(target - 1)}: screens off, lights dimmed.",
                      "Move bedtime 15 minutes earlier every 3 days instead of all at once.",
                      "Go outside for 10-15 min of daylight within an hour of waking, and again before sunset. "
                      "This shifts your body clock earlier (Huberman Lab protocol).",
                      "After 22:00 use low, dim lamps instead of bright overhead lights.",
                      "No caffeine after 13:00. Its effect lasts 8-9 hours."],
            "measure": "Bedtime on the Sleep page, and your sleep score 7-day average",
            "references": ["phillips2017", "windred2024", "gardiner2023", "chang2015", "hl_sleep_toolkit", "hl_light"],
        })

    avg_dur = last30["total_sleep_h"].mean()
    dur = findings.get("duration")
    # The cost is in the short nights, so use the average shortfall below 7h rather than the mean gap.
    shortfall = (7 - last30["total_sleep_h"]).clip(lower=0).mean()
    short_share = (last30["total_sleep_h"] < 7).mean()
    if dur and (avg_dur < 7 or short_share > 0.4):
        pph = dur["lever"]["points_per_hour"] or dur["comparison"]["diff"]
        r, h = df["readiness_score"], df["total_sleep_h"]
        per_night = _compare(r[h >= 7], r[h < 7])
        per_night_gain = (per_night["diff"] if per_night and per_night["diff"] > 0
                          else pph * shortfall / max(short_share, 0.01))
        gain = per_night_gain * short_share  # average daily gain, used to rank levers
        levers.append({
            "id": "duration", "title": "Get 7+ hours of sleep",
            "target": "7h 00m or more of actual sleep every night, measured by your ring",
            "current": f"Average {fmt_hours(avg_dur)}; {(last30['total_sleep_h'] < 7).mean() * 100:.0f}% of nights under 7h",
            "expected": f"About +{per_night_gain:.0f} readiness on each morning after a night you lift to 7h+, "
                        "based on your own data",
            "expected_points": clean(gain), "why": dur["summary"],
            "steps": ["Keep your wake time fixed and gain the extra time by going to bed earlier.",
                      "Plan for 7h 45m in bed: you lose 30-45 minutes awake during the night.",
                      "If you wake at night and can't fall back asleep, play a 10-20 min NSDR or yoga nidra "
                      "recording instead of reaching for your phone (Huberman Lab protocol).",
                      "Keep the bedroom cool and dark. No alcohol in the 3 hours before bed."],
            "measure": "Total sleep 7-day average, and readiness",
            "references": ["watson2015", "hirshkowitz2015", "vandongen2003", "depner2019", "prather2015", "okamoto2012",
                           "hl_sleep_toolkit", "hl_walker"],
        })

    sd_min = last30["bedtime_hour"].std() * 60
    reg = findings.get("regularity")
    if reg and sd_min > 45 and reg["p_value"] < 0.1:
        gain = reg["comparison"]["diff"] * 0.6
        levers.append({
            "id": "regularity", "title": "Keep the same schedule every day, weekends included",
            "target": "Bedtime and wake time within ±30 min, 7 days a week",
            "current": f"Bedtime varies by ±{sd_min:.0f} min",
            "expected": f"About +{gain:.0f} readiness points on days you stay on schedule",
            "expected_points": clean(gain), "why": reg["summary"],
            "steps": ["Pick one wake time and keep it on weekends (±30 min).",
                      "Get outdoor light within 30 minutes of waking. It anchors your body clock."],
            "measure": "Bedtime consistency on the Sleep page",
            "references": ["windred2024", "phillips2017", "hl_sleep_toolkit", "hl_jetlag"],
        })

    steps_target = 7000 if age and age >= 60 else 8000
    avg_steps = last30["steps"].mean()
    if avg_steps < steps_target:
        act = findings.get("activity")
        gain = act["comparison"]["diff"] * 0.5 if act and act["comparison"]["diff"] > 0 and act["p_value"] < 0.1 else 1.0
        levers.append({
            "id": "steps", "title": f"Walk {steps_target:,}+ steps a day",
            "target": f"{steps_target:,} steps on most days",
            "current": f"Average {avg_steps:,.0f} steps (last 30 days)",
            "expected": "Long-term: lower mortality risk"
                        + (f"; short-term about +{gain:.0f} sleep-score points, based on your own data" if gain > 1 else ""),
            "expected_points": clean(gain),
            "why": (act["summary"] if act else "")
                   + f" Large studies show risk keeps falling up to {steps_target:,}-10,000 steps per day.",
            "steps": ["Take a 20-minute walk after lunch or dinner (about 2,000-2,500 steps).",
                      "Take calls and meetings standing or walking where possible."],
            "measure": "Steps 7-day average on the Activity page",
            "references": ["paluch2022", "saintmaurice2020"],
        })

    wk = findings.get("workout")
    if wk and wk["comparison"]["diff"] < -3 and wk["p_value"] < 0.1:
        levers.append({
            "id": "recovery", "title": "Schedule an easy day after hard workouts",
            "target": "After any workout of 45+ min, keep the next day light and sleep 30 min longer",
            "current": f"Readiness drops {abs(wk['comparison']['diff']):.0f} points after long workouts",
            "expected": f"Up to +{abs(wk['comparison']['diff']):.0f} readiness points the day after training",
            "expected_points": clean(abs(wk["comparison"]["diff"]) * 0.5), "why": wk["summary"],
            "steps": ["Check the readiness forecast before planning a hard session.",
                      "Finish hard training at least 3 hours before bed."],
            "measure": "Next-day readiness after workouts",
            "references": ["kiviniemi2007", "plews2013", "stutz2019"],
        })

    levers = [lv for lv in levers if lv["id"] == "steps" or (lv["expected_points"] or 0) >= 1]
    levers.sort(key=lambda lv: lv["expected_points"] or 0, reverse=True)
    for i, lv in enumerate(levers, 1):
        lv["rank"] = i
    return levers


def build_experiment(df: pd.DataFrame, plan: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not plan:
        return None
    top = plan[0]
    last14 = df[df.index > df.index.max() - pd.Timedelta(days=14)]
    baseline = {
        "sleep_score": clean(last14["sleep_score"].mean()),
        "readiness_score": clean(last14["readiness_score"].mean()),
        "total_sleep_h": clean(last14["total_sleep_h"].mean()),
        "bedtime_hour": clean(last14["bedtime_hour"].median()),
        "avg_hrv": clean(last14["avg_hrv"].mean()),
    }
    return {
        "title": f"14-day experiment: {top['title'].lower()}",
        "lever": top["id"],
        "duration_days": 14,
        "rule": top["target"],
        "baseline": baseline,
        "success": "Your sleep score and readiness 14-day averages beat the baseline. Hitting the target on "
                   "10 of 14 nights counts as a fair test.",
        "note": "Change one thing at a time so the result is clear. Afterwards, keep what worked and move to lever #2.",
    }


def scorecard(df: pd.DataFrame, age: int | None) -> list[dict[str, Any]]:
    last14 = df[df.index > df.index.max() - pd.Timedelta(days=14)]
    base = df[df.index > df.index.max() - pd.Timedelta(days=60)]
    steps_target = 7000 if age and age >= 60 else 8000

    def item(label, value, target, status, note=""):
        return {"label": label, "value": value, "target": target, "status": status, "note": note}

    out = []
    d = last14["total_sleep_h"].mean()
    if not math.isnan(d):
        out.append(item("Sleep duration", fmt_hours(d), "7h+", "good" if d >= 7 else "watch" if d >= 6.5 else "bad"))
    bt = last14["bedtime_hour"].median()
    if not math.isnan(bt):
        out.append(item("Bedtime", fmt_clock(bt), "before 00:00", "good" if bt <= 24 else "watch" if bt <= 25 else "bad"))
    sd = last14["bedtime_hour"].std() * 60
    if not math.isnan(sd):
        out.append(item("Schedule consistency", f"±{sd:.0f} min", "±30 min", "good" if sd <= 30 else "watch" if sd <= 60 else "bad"))
    st = last14["steps"].mean()
    if not math.isnan(st):
        out.append(item("Daily steps", f"{st:,.0f}", f"{steps_target:,}+", "good" if st >= steps_target else "watch" if st >= steps_target - 2000 else "bad"))
    hrv, hrv_base = last14["avg_hrv"].mean(), base["avg_hrv"].mean()
    if not math.isnan(hrv) and not math.isnan(hrv_base):
        ratio = hrv / hrv_base
        out.append(item("HRV vs your baseline", f"{hrv:.0f} ms", f"≥ {hrv_base:.0f} ms (60-day avg)",
                        "good" if ratio >= 0.97 else "watch" if ratio >= 0.9 else "bad"))
    rhr, rhr_base = last14["lowest_hr"].mean(), base["lowest_hr"].mean()
    if not math.isnan(rhr) and not math.isnan(rhr_base):
        delta = rhr - rhr_base
        out.append(item("Resting HR vs baseline", f"{rhr:.0f} bpm", f"≤ {rhr_base:.0f} bpm (60-day avg)",
                        "good" if delta <= 1 else "watch" if delta <= 3 else "bad"))
    return out


def build_report(df: pd.DataFrame, ml_results: dict[str, Any], age: int | None) -> dict[str, Any]:
    finders = [bedtime_effect, duration_effect, sleep_debt, weekly_swing, regularity_effect, social_jetlag,
               activity_effect, workout_effect, best_vs_worst, progress]
    findings = [f for f in (fn(df) for fn in finders) if f]
    by_id = {f["id"]: f for f in findings}
    # A low-confidence result with a negligible effect tells the user nothing; keep it for the plan only.
    findings = [f for f in findings if not (f["confidence"] == "low" and abs(f.get("effect_size") or 0) < 0.2)]
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda f: (order[f["confidence"]], -abs(f.get("effect_size") or 0)))
    plan = build_plan(df, by_id, age)
    top = plan[0] if plan else None
    headline = (f"Your biggest opportunity: {top['title'].lower()}. {top['expected']}."
                if top else "Your key habits are on target. Focus on keeping them consistent.")
    return {
        "generated": date.today().isoformat(),
        "period": {"first_day": df.index.min().date().isoformat(), "last_day": df.index.max().date().isoformat(),
                   "days": int(df["readiness_score"].notna().sum())},
        "headline": headline,
        "scorecard": scorecard(df, age),
        "plan": plan,
        "experiment": build_experiment(df, plan),
        "findings": findings,
        "trends": trends(df),
        "forecast": {k: ml_results.get("forecast", {}).get(k) for k in ("available", "prediction", "interval", "target_date")},
        "method": ("Findings compare groups of your own days with Welch's t-test. Confidence: high = p < 0.01, "
                   "medium = p < 0.05, low = suggestive only. Expected gains are estimates from your history, "
                   "not guarantees. Associations in your data are not proof of cause, which is why the plan "
                   "includes a 14-day experiment to test the top change."),
    }
