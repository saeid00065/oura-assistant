"""Synthetic Oura data in the real API v2 shape, for trying the dashboard without a ring.

The generator encodes realistic relationships (late bedtimes hurt sleep, hard
training raises next-day fatigue, a short illness raises temperature and resting
heart rate) so the analysis and ML models have real structure to find.
"""

from datetime import date, datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import records
from .models import User

TZ = timezone(timedelta(hours=4))


def _clip(x: float, lo: float, hi: float) -> float:
    return float(min(max(x, lo), hi))


def _score(x: float) -> int:
    return int(round(_clip(x, 30, 100)))


def generate(days: int = 180, seed: int = 7) -> dict[str, list[dict]]:
    rng = np.random.default_rng(seed)
    start = date.today() - timedelta(days=days - 1)
    sick_start = days - 70
    out: dict[str, list[dict]] = {k: [] for k in
                                  ("daily_sleep", "daily_readiness", "daily_activity", "sleep",
                                   "daily_stress", "daily_spo2", "daily_resilience",
                                   "daily_cardiovascular_age", "vO2_max", "workout")}

    fatigue = 0.0
    prev_high_min = 30.0
    prev_activity_score = 80
    for i in range(days):
        day = start + timedelta(days=i)
        ds = day.isoformat()
        sick = 1.0 if sick_start <= i < sick_start + 6 else (0.4 if sick_start + 6 <= i < sick_start + 9 else 0.0)
        # The night ending on `day` started the evening before; Fri/Sat nights run late.
        weekend_night = (day - timedelta(days=1)).weekday() in (4, 5)

        bedtime = 23.1 + 0.9 * weekend_night + rng.normal(0, 0.55)  # decimal hours, >24 is after midnight
        duration = _clip(7.35 - 0.55 * (bedtime - 23.1) + 0.7 * weekend_night - 0.6 * sick
                         + rng.normal(0, 0.45), 4.3, 9.6)
        fatigue = 0.65 * fatigue + 0.035 * (prev_high_min - 30) - 0.45 * (duration - 7.2) + rng.normal(0, 0.45)

        hrv = _clip(48 - 3.2 * fatigue + 3.5 * (duration - 7.2) - 14 * sick + rng.normal(0, 3.5), 15, 110)
        lowest_hr = _clip(52 + 1.1 * fatigue + 7 * sick + rng.normal(0, 1.4), 38, 80)
        avg_hr = lowest_hr + 5 + rng.normal(0, 1)
        breath = _clip(14.6 + 1.6 * sick + rng.normal(0, 0.3), 10, 22)
        temp_dev = round(0.75 * sick + rng.normal(0, 0.14), 2)
        deep = _clip(duration * (0.18 + 0.004 * (prev_high_min - 30) / 10) + rng.normal(0, 0.12), 0.3, 2.6)
        rem = _clip(duration * 0.22 - 0.12 * max(bedtime - 24, 0) + rng.normal(0, 0.12), 0.3, 2.8)
        light = max(duration - deep - rem, 1.0)
        awake = _clip(0.45 + 0.25 * sick + rng.normal(0, 0.12), 0.1, 1.8)
        latency = _clip(13 - 2 * (bedtime - 23.1) + rng.normal(0, 5), 2, 60)
        efficiency = _score(100 * duration / (duration + awake))

        sleep_score = _score(76 + 7 * (duration - 7.2) - 3.5 * abs(bedtime - 23.0)
                             + 0.15 * (hrv - 45) - 6 * sick + rng.normal(0, 2.5))
        readiness = _score(79 + 0.3 * (sleep_score - 75) + 0.35 * (hrv - 45) - 0.9 * (lowest_hr - 52)
                           - 2.5 * fatigue - 12 * sick + rng.normal(0, 2.5))

        training = day.weekday() in (0, 2, 4, 6) and rng.random() > 0.15 and sick == 0
        high_min = _clip((48 if training else 8) * (1 + 0.006 * (readiness - 75)) + rng.normal(0, 9), 0, 140)
        medium_min = _clip(45 + rng.normal(0, 15), 0, 200)
        steps = int(_clip(6500 + 4200 * training + 900 * (day.weekday() >= 5) - 3000 * sick
                          + rng.normal(0, 1800), 900, 30000))
        active_cal = int(steps * 0.045 + high_min * 7 + rng.normal(0, 40))
        sedentary_h = _clip(9.5 - 1.5 * training + rng.normal(0, 1.2), 3, 15)
        activity_score = _score(72 + 0.0012 * (steps - 7000) + 0.08 * high_min - 0.6 * (sedentary_h - 9)
                                + rng.normal(0, 4))
        stress_min = _clip(95 + 25 * (day.weekday() < 5) - 1.2 * (readiness - 75) + 40 * sick
                           + rng.normal(0, 25), 0, 400)
        recovery_min = _clip(140 + 1.5 * (readiness - 75) + rng.normal(0, 30), 0, 400)

        bed_start = datetime.combine(day - timedelta(days=1), datetime.min.time(), TZ) + timedelta(hours=bedtime)
        bed_end = bed_start + timedelta(hours=duration + awake + latency / 60)

        out["daily_sleep"].append({
            "id": f"demo-ds-{ds}", "day": ds, "score": sleep_score,
            "contributors": {
                "deep_sleep": _score(70 + 30 * (deep - 1.3)), "efficiency": efficiency,
                "latency": _score(100 - abs(latency - 15) * 2), "rem_sleep": _score(70 + 30 * (rem - 1.6)),
                "restfulness": _score(85 - 30 * (awake - 0.4)), "timing": _score(100 - 15 * abs(bedtime - 23)),
                "total_sleep": _score(60 + 12 * (duration - 6)),
            },
            "timestamp": f"{ds}T00:00:00+04:00",
        })
        out["daily_readiness"].append({
            "id": f"demo-dr-{ds}", "day": ds, "score": readiness,
            "temperature_deviation": temp_dev, "temperature_trend_deviation": round(temp_dev * 0.6, 2),
            "contributors": {
                "activity_balance": _score(85 - 0.2 * (prev_high_min - 30)),
                "body_temperature": _score(100 - 60 * abs(temp_dev)),
                "hrv_balance": _score(75 + 0.8 * (hrv - 45)), "previous_day_activity": prev_activity_score,
                "previous_night": sleep_score, "recovery_index": _score(85 - 3 * fatigue),
                "resting_heart_rate": _score(100 - 4 * max(lowest_hr - 50, 0)),
                "sleep_balance": _score(70 + 10 * (duration - 7)),
            },
            "timestamp": f"{ds}T00:00:00+04:00",
        })
        out["daily_activity"].append({
            "id": f"demo-da-{ds}", "day": ds, "score": activity_score, "steps": steps,
            "active_calories": active_cal, "total_calories": active_cal + 1850,
            "equivalent_walking_distance": int(steps * 0.78),
            "high_activity_time": int(high_min * 60), "medium_activity_time": int(medium_min * 60),
            "low_activity_time": int(_clip(250 + rng.normal(0, 50), 0, 600) * 60),
            "sedentary_time": int(sedentary_h * 3600), "inactivity_alerts": int(sedentary_h > 10),
            "timestamp": f"{ds}T04:00:00+04:00",
        })
        out["sleep"].append({
            "id": f"demo-s-{ds}", "day": ds, "type": "long_sleep",
            "bedtime_start": bed_start.isoformat(), "bedtime_end": bed_end.isoformat(),
            "total_sleep_duration": int(duration * 3600), "deep_sleep_duration": int(deep * 3600),
            "rem_sleep_duration": int(rem * 3600), "light_sleep_duration": int(light * 3600),
            "awake_time": int(awake * 3600), "time_in_bed": int((bed_end - bed_start).total_seconds()),
            "efficiency": efficiency, "latency": int(latency * 60),
            "average_heart_rate": round(avg_hr, 1), "lowest_heart_rate": int(round(lowest_hr)),
            "average_hrv": int(round(hrv)), "average_breath": round(breath, 1),
        })
        out["daily_stress"].append({
            "id": f"demo-st-{ds}", "day": ds, "stress_high": int(stress_min * 60),
            "recovery_high": int(recovery_min * 60),
            "day_summary": "stressful" if stress_min > 150 else ("restored" if recovery_min > 170 else "normal"),
        })
        out["daily_spo2"].append({
            "id": f"demo-o2-{ds}", "day": ds,
            "spo2_percentage": {"average": round(_clip(97.2 - 0.8 * sick + rng.normal(0, 0.5), 90, 100), 1)},
            "breathing_disturbance_index": int(_clip(4 + 6 * sick + rng.normal(0, 2), 0, 40)),
        })
        resilience = int(_clip(round(3.2 - 0.4 * fatigue - 1.5 * sick + rng.normal(0, 0.4)), 1, 5))
        out["daily_resilience"].append({
            "id": f"demo-res-{ds}", "day": ds,
            "level": ["limited", "adequate", "solid", "strong", "exceptional"][resilience - 1],
            "contributors": {"sleep_recovery": _score(sleep_score), "daytime_recovery": _score(recovery_min / 3),
                             "stress": _score(stress_min / 3)},
        })
        if i % 7 == 0:
            out["daily_cardiovascular_age"].append({
                "id": f"demo-cva-{ds}", "day": ds, "vascular_age": int(round(34 - i / 90 + rng.normal(0, 0.6))),
                "pulse_wave_velocity": round(6.8 + rng.normal(0, 0.1), 2)})
            out["vO2_max"].append({
                "id": f"demo-vo2-{ds}", "day": ds, "timestamp": f"{ds}T08:00:00+04:00",
                "vo2_max": int(round(42 + i / 60 + rng.normal(0, 0.5)))})
        if training:
            w_start = datetime.combine(day, datetime.min.time(), TZ) + timedelta(hours=18)
            out["workout"].append({
                "id": f"demo-w-{ds}", "day": ds, "activity": "running", "intensity": "hard",
                "calories": round(high_min * 11, 1), "distance": round(high_min * 160, 1), "label": None,
                "source": "autodetected", "start_datetime": w_start.isoformat(),
                "end_datetime": (w_start + timedelta(minutes=high_min)).isoformat()})
        prev_high_min, prev_activity_score = high_min, activity_score
    return out


def create_demo_user(db: Session, days: int = 180) -> User:
    """A throwaway account pre-filled with synthetic data, for visitors without a ring."""
    # Demo accounts expire after a day; clean up old ones (records cascade).
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)
    for old in db.scalars(select(User).where(User.is_demo.is_(True), User.created_at < cutoff)):
        db.delete(old)
    user = User(is_demo=True, last_login_at=datetime.now(timezone.utc))
    db.add(user)
    db.flush()
    for kind, docs in generate(days, seed=int(rng_seed())).items():
        records.upsert(db, user, kind, docs)
    db.commit()
    return user


def rng_seed() -> int:
    return np.random.default_rng().integers(0, 10_000)
