"""Machine-learning models trained on the user's own history.

- Readiness forecast: predicts tomorrow's readiness score from today's data.
- Sleep drivers: learns which daytime behaviours explain the next night's sleep score.
- Anomaly detection: flags nights whose physiology departs from the personal baseline.
- Day types: clusters days into recurring patterns (peak, balanced, run-down...).
"""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .analysis import clean
from .dataset import METRICS

MIN_TRAIN_DAYS = 30

ENGINEERED_LABELS = {
    "hrv_vs_30d": "HRV vs 30-day baseline",
    "rhr_vs_30d": "Resting HR vs 30-day baseline",
    "readiness_3d": "Readiness 3-day average",
    "sleep_debt_7d": "Sleep debt (7 days)",
    "high_activity_3d": "High activity 3-day total",
    "next_weekday": "Day of week",
    "prev_steps": "Previous day steps",
    "prev_high_activity": "Previous day high activity",
    "prev_stress": "Previous day stress",
    "prev_sedentary": "Previous day sedentary time",
    "prev_activity_score": "Previous day activity score",
    "prev_readiness": "Previous day readiness",
}


def label(key: str) -> str:
    return ENGINEERED_LABELS.get(key) or METRICS.get(key, (key,))[0]


def _models() -> dict[str, Any]:
    return {
        "Gradient boosting": HistGradientBoostingRegressor(
            max_iter=250, learning_rate=0.04, max_depth=3, min_samples_leaf=8, l2_regularization=1.0,
            random_state=0),
        "Ridge regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                          RidgeCV(alphas=np.logspace(-2, 3, 20))),
    }


# ---------------------------------------------------------------- readiness forecast

def forecast_features(df: pd.DataFrame) -> pd.DataFrame:
    X = df[["readiness_score", "sleep_score", "activity_score", "avg_hrv", "lowest_hr", "total_sleep_h",
            "temp_deviation", "steps", "high_activity_min", "stress_high_min", "bedtime_hour"]].copy()
    X["hrv_vs_30d"] = df["avg_hrv"] - df["avg_hrv"].rolling(30, min_periods=7).mean()
    X["rhr_vs_30d"] = df["lowest_hr"] - df["lowest_hr"].rolling(30, min_periods=7).mean()
    X["readiness_3d"] = df["readiness_score"].rolling(3, min_periods=1).mean()
    X["sleep_debt_7d"] = (8 - df["total_sleep_h"]).clip(lower=0).rolling(7, min_periods=3).sum()
    X["high_activity_3d"] = df["high_activity_min"].rolling(3, min_periods=1).sum()
    X["next_weekday"] = (df.index + pd.Timedelta(days=1)).weekday
    return X


def _cross_validate(X: pd.DataFrame, y: pd.Series) -> tuple[str, dict[str, Any], pd.Series]:
    splits = TimeSeriesSplit(n_splits=min(5, max(2, len(X) // 25)))
    results, oof_by_model = {}, {}
    for name, model in _models().items():
        oof = pd.Series(np.nan, index=X.index)
        for train_idx, test_idx in splits.split(X):
            model.fit(X.iloc[train_idx], y.iloc[train_idx])
            oof.iloc[test_idx] = model.predict(X.iloc[test_idx])
        mask = oof.notna()
        results[name] = {"mae": clean(mean_absolute_error(y[mask], oof[mask])),
                         "r2": clean(r2_score(y[mask], oof[mask]))}
        oof_by_model[name] = oof
    best = min(results, key=lambda n: results[n]["mae"])
    return best, results, oof_by_model[best]


def readiness_forecast(df: pd.DataFrame) -> dict[str, Any]:
    X_all = forecast_features(df)
    y_all = df["readiness_score"].shift(-1)
    train = y_all.notna() & df["readiness_score"].notna()
    X, y = X_all[train], y_all[train]
    if len(X) < MIN_TRAIN_DAYS:
        return {"available": False, "reason": f"Needs at least {MIN_TRAIN_DAYS} days of data (have {len(X)})."}

    best, comparison, oof = _cross_validate(X, y)
    mask = oof.notna()
    baseline = X.loc[mask, "readiness_score"]  # "tomorrow equals today"
    baseline_mae = mean_absolute_error(y[mask], baseline)
    comparison["Baseline (same as today)"] = {"mae": clean(baseline_mae), "r2": clean(r2_score(y[mask], baseline))}

    model = _models()[best]
    split = int(len(X) * 0.8)
    model.fit(X.iloc[:split], y.iloc[:split])
    perm = permutation_importance(model, X.iloc[split:], y.iloc[split:], n_repeats=15, random_state=0,
                                  scoring="neg_mean_absolute_error")
    importance = sorted(
        ({"feature": c, "label": label(c), "importance": clean(max(perm.importances_mean[i], 0))}
         for i, c in enumerate(X.columns)),
        key=lambda d: d["importance"], reverse=True)

    model.fit(X, y)
    latest = X_all.iloc[[-1]]
    prediction = float(np.clip(model.predict(latest)[0], 0, 100))
    resid_sd = float((y[mask] - oof[mask]).std())
    tomorrow = (df.index[-1] + pd.Timedelta(days=1)).date().isoformat()

    return {
        "available": True,
        "model": best,
        "target_date": tomorrow,
        "prediction": clean(prediction),
        "interval": [clean(max(prediction - 1.28 * resid_sd, 0)), clean(min(prediction + 1.28 * resid_sd, 100))],
        "mae": comparison[best]["mae"],
        "baseline_mae": clean(baseline_mae),
        "improvement_pct": clean((baseline_mae - comparison[best]["mae"]) / baseline_mae * 100),
        "comparison": [{"model": k, **v} for k, v in comparison.items()],
        "importance": importance[:10],
        "history": [{"date": d.date().isoformat(), "actual": clean(y[d]), "predicted": clean(oof[d])}
                    for d in oof[mask].index[-60:]],
        "train_days": len(X),
    }


# ---------------------------------------------------------------- sleep drivers

def sleep_drivers(df: pd.DataFrame) -> dict[str, Any]:
    X = pd.DataFrame({
        "prev_steps": df["steps"].shift(1),
        "prev_high_activity": df["high_activity_min"].shift(1),
        "prev_stress": df["stress_high_min"].shift(1),
        "prev_sedentary": df["sedentary_h"].shift(1),
        "prev_readiness": df["readiness_score"].shift(1),
        "bedtime_hour": df["bedtime_hour"],
        "sleep_latency_min": df["sleep_latency_min"],
    }, index=df.index)
    y = df["sleep_score"]
    train = y.notna() & X.notna().sum(axis=1).gt(3)
    X, y = X[train], y[train]
    if len(X) < MIN_TRAIN_DAYS:
        return {"available": False, "reason": f"Needs at least {MIN_TRAIN_DAYS} nights of data (have {len(X)})."}

    best, comparison, _ = _cross_validate(X, y)
    if (comparison[best]["r2"] or 0) < 0.05:
        return {"available": False, "reason": (
            "Your daytime behaviour doesn't predict your sleep score reliably yet (out-of-sample "
            f"R² {comparison[best]['r2']:.2f}), so drivers aren't shown. See the personal analysis instead.")}
    model = _models()[best].fit(X, y)
    perm = permutation_importance(model, X, y, n_repeats=15, random_state=0, scoring="r2")
    drivers = []
    for i, col in enumerate(X.columns):
        rho = X[col].corr(y, method="spearman")
        drivers.append({
            "feature": col, "label": label(col), "importance": clean(max(perm.importances_mean[i], 0)),
            "direction": "positive" if rho > 0 else "negative", "spearman": clean(rho),
        })
    drivers.sort(key=lambda d: d["importance"], reverse=True)
    return {"available": True, "model": best, "r2": comparison[best]["r2"], "drivers": drivers,
            "train_days": len(X)}


# ---------------------------------------------------------------- anomalies

ANOMALY_COLS = ["avg_hrv", "lowest_hr", "temp_deviation", "avg_breath", "readiness_score"]


def anomalies(df: pd.DataFrame) -> dict[str, Any]:
    cols = [c for c in ANOMALY_COLS if df[c].notna().sum() >= MIN_TRAIN_DAYS]
    if len(cols) < 2:
        return {"available": False, "reason": "Not enough physiological data yet."}

    # Personal baseline: trailing 30-day median and MAD, excluding the day itself.
    z = pd.DataFrame(index=df.index)
    for c in cols:
        past = df[c].shift(1).rolling(30, min_periods=10)
        med = past.median()
        mad = past.apply(lambda s: np.nanmedian(np.abs(s - np.nanmedian(s))), raw=True) * 1.4826
        z[c] = (df[c] - med) / mad.replace(0, np.nan)
    z = z.clip(-8, 8)
    valid = z.notna().sum(axis=1) >= 2
    Z = z[valid].fillna(0)
    if len(Z) < MIN_TRAIN_DAYS:
        return {"available": False, "reason": "Not enough history to build a personal baseline yet."}

    forest = IsolationForest(n_estimators=300, contamination=0.06, random_state=0).fit(Z)
    score = pd.Series(-forest.score_samples(Z), index=Z.index)
    flagged = forest.predict(Z) == -1

    events = []
    for day in Z.index[flagged]:
        top = z.loc[day].abs().sort_values(ascending=False).dropna().index[:3]
        events.append({
            "date": day.date().isoformat(),
            "score": clean(score[day]),
            "signals": [{"metric": c, "label": METRICS[c][0], "z": clean(z.loc[day, c]),
                         "value": clean(df.loc[day, c])} for c in top if abs(z.loc[day, c]) >= 1.5],
        })
    events.sort(key=lambda e: e["date"], reverse=True)
    threshold = float(np.quantile(score, 0.94))
    return {
        "available": True,
        "events": [e for e in events if e["signals"]][:20],
        "series": [{"date": d.date().isoformat(), "score": clean(score[d])} for d in score.index[-120:]],
        "threshold": clean(threshold),
    }


# ---------------------------------------------------------------- day types

CLUSTER_COLS = ["readiness_score", "sleep_score", "activity_score", "total_sleep_h", "avg_hrv", "steps"]
CLUSTER_NAMES = ["Run-down", "Below par", "Balanced", "Peak"]


def day_types(df: pd.DataFrame, k: int = 4) -> dict[str, Any]:
    data = df[CLUSTER_COLS].dropna()
    if len(data) < MIN_TRAIN_DAYS:
        return {"available": False, "reason": "Not enough complete days yet."}

    scaler = StandardScaler().fit(data)
    km = KMeans(n_clusters=k, n_init=20, random_state=0).fit(scaler.transform(data))
    centers = pd.DataFrame(scaler.inverse_transform(km.cluster_centers_), columns=CLUSTER_COLS)
    # Name clusters by how recovered they are, so labels are stable across retrains.
    order = centers["readiness_score"].add(centers["sleep_score"]).rank(method="first").astype(int) - 1
    name_of = {i: CLUSTER_NAMES[order[i]] for i in range(k)}
    labels = pd.Series(km.labels_, index=data.index).map(name_of)

    clusters = []
    for i in range(k):
        members = labels[labels == name_of[i]]
        clusters.append({
            "name": name_of[i], "days": len(members), "share_pct": clean(len(members) / len(labels) * 100),
            "profile": {c: clean(centers.loc[i, c]) for c in CLUSTER_COLS},
        })
    clusters.sort(key=lambda c: CLUSTER_NAMES.index(c["name"]), reverse=True)
    return {
        "available": True,
        "clusters": clusters,
        "latest": {"date": labels.index[-1].date().isoformat(), "type": labels.iloc[-1]},
        "recent": [{"date": d.date().isoformat(), "type": t} for d, t in labels.iloc[-60:].items()],
    }


def run_all(df: pd.DataFrame) -> dict[str, Any]:
    return {
        "forecast": readiness_forecast(df),
        "sleep_drivers": sleep_drivers(df),
        "anomalies": anomalies(df),
        "day_types": day_types(df),
    }
