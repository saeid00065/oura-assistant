"""Turn analysis and model output into prioritized, research-backed suggestions.

Every suggestion combines evidence from the user's own data with the
peer-reviewed studies in evidence.py. Thresholds follow those studies
(e.g. 7 h minimum sleep, caffeine cut-off 6 h before bed). These are general
wellness suggestions, not medical advice.
"""

from typing import Any

import pandas as pd



def _fmt_clock(h: float) -> str:
    total = int(round((h % 24) * 60))
    return f"{total // 60 % 24:02d}:{total % 60:02d}"


def _recent(df: pd.DataFrame, col: str, days: int) -> pd.Series:
    return df[col][df.index > df.index.max() - pd.Timedelta(days=days)].dropna()


def generate(df: pd.DataFrame, ml: dict[str, Any], stats: dict[str, Any],
             age: int | None = None) -> list[dict[str, Any]]:
    """Return suggestions; `references` holds paper slugs, resolved against the research_papers table."""
    tips: list[dict[str, Any]] = []

    def add(priority: str, category: str, title: str, detail: str, evidence: str, refs: list[str]) -> None:
        tips.append({"priority": priority, "category": category, "title": title, "detail": detail,
                     "evidence": evidence, "references": refs})

    # --- Recovery / illness signals ------------------------------------------------
    temp = _recent(df, "temp_deviation", 3)
    rhr7, rhr30 = _recent(df, "lowest_hr", 7), _recent(df, "lowest_hr", 30)
    if len(temp) and temp.max() >= 0.5:
        add("high", "Recovery", "Your body temperature is elevated",
            "Ring studies show that a rise in finger temperature, especially together with a higher resting "
            "heart rate, can signal an infection before symptoms appear. Keep today light, drink plenty of "
            "water, sleep early, and see a doctor if you feel unwell.",
            f"Temperature deviation reached +{temp.max():.2f} °C in the last 3 days.",
            ["smarr2020", "mishra2020"])

    hrv7, hrv30 = _recent(df, "avg_hrv", 7), _recent(df, "avg_hrv", 30)
    if len(hrv7) >= 4 and len(hrv30) >= 14 and hrv7.mean() < hrv30.mean() * 0.9:
        drop = (1 - hrv7.mean() / hrv30.mean()) * 100
        add("high", "Recovery", "HRV is trending below your baseline",
            "A 7-day HRV average well below your personal baseline is a recognised marker of accumulated "
            "fatigue. HRV-guided training studies replaced hard sessions with easy ones on such days and "
            "got better results. Do easy training only until your 7-day HRV recovers.",
            f"7-day HRV {hrv7.mean():.0f} ms vs 30-day {hrv30.mean():.0f} ms ({drop:.0f}% lower).",
            ["plews2013", "kiviniemi2007", "shaffer2017"])

    if len(rhr7) >= 4 and len(rhr30) >= 14 and rhr7.mean() - rhr30.mean() >= 3:
        add("medium", "Recovery", "Resting heart rate is creeping up",
            "An overnight heart rate above your baseline is linked to alcohol, illness and stress. Alcohol "
            "raises sleeping heart rate and lowers HRV in a dose-dependent way. Try a week without alcohol "
            "and with earlier dinners, and see if it settles.",
            f"7-day lowest HR {rhr7.mean():.1f} bpm vs 30-day {rhr30.mean():.1f} bpm.",
            ["pietila2018", "ebrahim2013", "mishra2020"])

    anomalies = ml.get("anomalies", {})
    if anomalies.get("available") and anomalies["events"]:
        latest = anomalies["events"][0]
        if pd.Timestamp(latest["date"]) >= df.index.max() - pd.Timedelta(days=2):
            signals = ", ".join(f"{s['label']} ({s['z']:+.1f}σ)" for s in latest["signals"])
            add("high", "Recovery", "Unusual night detected by the anomaly model",
                "Your body signals were well outside your personal normal range. Deviations like this "
                "from an individual baseline have been shown to come before illness. Treat today as a "
                "recovery day until your signals return to normal.",
                f"{latest['date']}: {signals}.",
                ["mishra2020", "smarr2020"])

    # --- Training plan from the forecast ------------------------------------------
    fc = ml.get("forecast", {})
    if fc.get("available"):
        p = fc["prediction"]
        rng = f"80% range {fc['interval'][0]:.0f}-{fc['interval'][1]:.0f}"
        if p < 70:
            add("high", "Training", f"Tomorrow looks like a recovery day (forecast {p:.0f})",
                "Plan easy movement such as walking, mobility or yoga instead of intense training. Matching "
                "training load to daily recovery signals gave better fitness gains than a fixed plan.",
                f"Forecast {p:.0f} ({rng}) from {fc['model']}, average error ±{fc['mae']:.1f} points.",
                ["kiviniemi2007"])
        elif p >= 82:
            add("low", "Training", f"Good window for a hard session tomorrow (forecast {p:.0f})",
                "Your recovery trend supports intense training. In HRV-guided training, hard sessions were "
                "scheduled on days like this.",
                f"Forecast {p:.0f} ({rng}).",
                ["kiviniemi2007"])

    # --- Sleep habits ---------------------------------------------------------------
    if stats:
        if stats.get("avg_total_h") and stats["avg_total_h"] < 7:
            add("high", "Sleep", "You are not getting enough sleep",
                "The AASM/SRS consensus recommends 7 or more hours for adults. Chronic 6-hour sleep builds "
                "up cognitive deficits that people don't notice in themselves. Move your bedtime 30 minutes "
                "earlier for two weeks. Sleep extension has improved performance and mood in trials.",
                f"Average {stats['avg_total_h']:.1f} h; {stats['nights_under_7h_pct']:.0f}% of nights under 7 h.",
                ["watson2015", "hirshkowitz2015", "vandongen2003", "prather2015", "cappuccio2010"])
        elif stats.get("nights_under_7h_pct") and stats["nights_under_7h_pct"] > 30:
            add("medium", "Sleep", "Too many short nights",
                "Your average is fine, but frequent nights under 7 h still add up to sleep debt.",
                f"{stats['nights_under_7h_pct']:.0f}% of nights under 7 h in the last 30 days.",
                ["watson2015", "vandongen2003"])
        if stats.get("bedtime_std_min") and stats["bedtime_std_min"] > 45:
            add("medium", "Sleep", "Make your bedtime more consistent",
                f"Pick a fixed bedtime around {_fmt_clock(stats['avg_bedtime'])} (±30 min), weekends "
                "included. In large studies, sleep regularity predicted health outcomes better than sleep "
                "duration, and irregular sleepers had delayed body clocks.",
                f"Your bedtime varies by ±{stats['bedtime_std_min']:.0f} min.",
                ["windred2024", "phillips2017"])
        if stats.get("avg_latency_min") and stats["avg_latency_min"] > 20:
            add("high" if stats["avg_latency_min"] > 30 else "medium", "Sleep", "Falling asleep takes a long time",
                "Finish coffee at least 9 hours before bed (a meta-analysis puts the cut-off at 8.8 h), and "
                "swap screens for a printed book or dim light in the last hour. Go to bed only when sleepy "
                "(CBT-I stimulus control).",
                f"Average sleep latency {stats['avg_latency_min']:.0f} min. Good sleep quality means 30 min "
                "or less, ideally 15 or less.",
                ["ohayon2017", "gardiner2023", "drake2013", "chang2015", "trauer2015"])
        deep = (stats.get("stage_pct") or {}).get("deep")
        if deep is not None and deep < 13:
            add("medium", "Sleep", "Deep sleep is on the low side",
                "Regular exercise improves sleep quality, while late caffeine, alcohol and a warm bedroom "
                "reduce deep (slow-wave) sleep. Exercise during the day, cut caffeine after midday, avoid "
                "alcohol close to bedtime and keep the bedroom cool.",
                f"Deep sleep is {deep:.0f}% of total sleep (typical adult range 13-23%, lower with age).",
                ["kredlow2015", "gardiner2023", "ebrahim2013", "okamoto2012", "ohayon2004"])
        if stats.get("avg_efficiency") and stats["avg_efficiency"] < 85:
            add("medium", "Sleep", "Sleep efficiency is below 85%",
                "You spend a lot of time in bed awake. CBT-I techniques (getting up if you are awake for "
                "more than 20 minutes and a fixed wake time) are the best-proven way to improve efficiency.",
                f"Average efficiency {stats['avg_efficiency']:.0f}% (good sleep quality is 85% or more).",
                ["ohayon2017", "trauer2015"])

    drivers = ml.get("sleep_drivers", {})
    if drivers.get("available"):
        for d in drivers["drivers"][:3]:
            if d["importance"] < 0.02:
                continue
            ev = f"{d['label']}: model importance {d['importance']:.2f}, Spearman ρ = {d['spearman']:.2f}."
            if d["feature"] == "bedtime_hour" and d["direction"] == "negative":
                add("medium", "Sleep", "Earlier bedtimes improve your sleep score",
                    "Your personal sleep model ranks bedtime as one of the strongest influences on your sleep "
                    "score: later nights consistently score lower. Fixed, earlier bedtimes help keep your body "
                    "clock aligned.", ev, ["phillips2017", "windred2024"])
            elif d["feature"] == "prev_stress" and d["direction"] == "negative":
                add("medium", "Stress", "Stressful days are costing you sleep",
                    "On high-stress days, do 5-10 minutes of slow breathing (about 6 breaths per minute) in "
                    "the evening. This measurably increases HRV and calms the nervous system.",
                    ev, ["zaccaro2018", "ma2017"])
            elif d["feature"] in ("prev_steps", "prev_high_activity") and d["direction"] == "positive":
                add("low", "Activity", "Active days lead to better nights",
                    "Your data shows that more movement during the day improves your sleep score. Finish "
                    "vigorous exercise at least 1 hour before bed.",
                    ev, ["kredlow2015", "stutz2019"])
            elif d["feature"] == "prev_high_activity" and d["direction"] == "negative":
                add("low", "Activity", "Hard training days lower your next night's score",
                    "Check when you train. Vigorous exercise that ends less than 1 hour before bed can delay "
                    "sleep, so move hard sessions earlier in the day.",
                    ev, ["stutz2019"])

    # --- Activity -------------------------------------------------------------------
    steps = _recent(df, "steps", 14)
    target = 7000 if age and age >= 60 else 8000
    if len(steps) >= 7 and steps.mean() < target:
        add("medium" if steps.mean() < target - 2000 else "low", "Activity", "Increase your daily steps",
            "A meta-analysis of 15 cohorts found that mortality risk keeps falling up to about 8,000-10,000 "
            "steps per day (6,000-8,000 for people over 60). A 20-minute walk after one meal adds about "
            "2,000-2,500 steps.",
            f"14-day average {steps.mean():,.0f} steps; your target is {target:,}+.",
            ["paluch2022", "saintmaurice2020"])
    sedentary = _recent(df, "sedentary_h", 14)
    if len(sedentary) >= 7 and sedentary.mean() > 9:
        add("low", "Activity", "Break up long sitting periods",
            "Short walking breaks of 2-3 minutes every 20-30 minutes reduce blood sugar and insulin spikes "
            "after meals compared with uninterrupted sitting.",
            f"14-day average {sedentary.mean():.1f} h sedentary per day.",
            ["dunstan2012"])

    stress = _recent(df, "stress_high_min", 14)
    if len(stress) >= 7 and stress.mean() > 120:
        add("medium", "Stress", "High daytime stress load",
            "Build short slow-breathing breaks into your day (5 minutes at about 6 breaths per minute). This "
            "shifts the nervous system toward recovery and raises HRV. For quick relief in the moment, try 1-3 "
            "'physiological sighs': two inhales through the nose, then one long exhale (Huberman Lab).",
            f"14-day average {stress.mean():.0f} min of high stress per day.",
            ["zaccaro2018", "ma2017", "hl_stress"])

    order = {"high": 0, "medium": 1, "low": 2}
    tips.sort(key=lambda t: order[t["priority"]])
    return tips
