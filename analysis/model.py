"""Predicts, at opening, which complaints will end as "not resolved"."""

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from analysis.data import CATEGORIES, FEATURES

PARAMS = {"objective": "binary", "learning_rate": 0.08, "num_leaves": 63, "min_data_in_leaf": 200, "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1,
          "cat_smooth": 50, "cat_l2": 20, "max_cat_threshold": 64, "seed": 7, "deterministic": True, "force_row_wise": True, "verbosity": -1}


def shift(month: str, by: int) -> str:
    return str(pd.Period(month, "M") + by)


def periods(test: str) -> dict:
    """Six months to train, one to decide when to stop, one left out because its results were not known, then the test."""
    return {"train": (shift(test, -8), shift(test, -3)), "stop": (shift(test, -2), shift(test, -2)), "test": (test, test)}


def between(df: pd.DataFrame, span: tuple[str, str]) -> pd.DataFrame:
    return df[(df.month >= f"{span[0]}-01") & (df.month <= f"{span[1]}-01")]


def fit(df: pd.DataFrame, test: str) -> lgb.Booster:
    p = periods(test)
    train, stop = between(df, p["train"]), between(df, p["stop"])
    data = lgb.Dataset(train[FEATURES], train.unresolved, categorical_feature=CATEGORIES, free_raw_data=False)
    return lgb.train(PARAMS, data, 600, valid_sets=[lgb.Dataset(stop[FEATURES], stop.unresolved, reference=data)], callbacks=[lgb.early_stopping(30, verbose=False)])


def top(score: np.ndarray, y: np.ndarray, share: float = 0.1) -> dict:
    """The riskiest 10%: how many end unresolved, and how much of the total they hold. Ties are broken at random."""
    k = int(np.ceil(len(y) * share))
    order = np.lexsort((np.random.default_rng(0).random(len(y)), -np.asarray(score)))[:k]
    hit = np.asarray(y)[order]
    return {"precision": float(hit.mean()), "captured": float(hit.sum() / np.sum(y)), "possible": float(min(1, share / np.mean(y)))}


def evaluate(score: np.ndarray, y: np.ndarray) -> dict:
    return {"auc": float(roc_auc_score(y, score)), **top(score, y)}


def inside_companies(d: pd.DataFrame, score: str, least: int = 300) -> dict:
    """The view of one company: it can only rank its own complaints. Average weighted by volume."""
    rows = []
    for _, g in d.groupby("company", observed=True):
        if len(g) >= least and 0 < g.unresolved.mean() < 1:
            rows.append((len(g), top(g[score].to_numpy(), g.unresolved.to_numpy())["precision"], g.unresolved.mean(), roc_auc_score(g.unresolved, g[score])))
    n, precision, base, auc = map(np.array, zip(*rows, strict=True))
    return {"companies": len(n), "precision": float(np.average(precision, weights=n)), "base": float(np.average(base, weights=n)), "auc": float(np.average(auc, weights=n))}


def reasons(model: lgb.Booster, d: pd.DataFrame, n: int = 20000) -> pd.DataFrame:
    """Exact SHAP values from LightGBM: average effect of each field, in log-odds."""
    sample = d.sample(min(n, len(d)), random_state=0)
    shap = model.predict(sample[FEATURES], pred_contrib=True)[:, :-1]
    return pd.DataFrame({"field": FEATURES, "effect": np.abs(shap).mean(axis=0)}).sort_values("effect", ascending=False, ignore_index=True)
