"""Runs the study and writes results/."""

import json

import numpy as np
import pandas as pd

from analysis import market, model
from analysis.data import FEATURES, ROOT, cases, history, warehouse

RESULTS = ROOT / "results"
TESTS = ["2026-09", "2026-10", "2026-11"]
RULES = {"model": "LightGBM", "company_problem_rate": "Table: company and problem", "company_rate": "Table: company"}


def rounded(value, digits: int = 4):
    if isinstance(value, dict):
        return {k: rounded(v, digits) for k, v in value.items()}
    return round(value, digits) if isinstance(value, float) else value


def main() -> None:
    con = warehouse()
    history(con)
    df = cases(con, model.shift(TESTS[0], -8), TESTS[-1])
    parts, scores = [], []
    for month in TESTS:
        booster = model.fit(df, month)
        test = model.between(df, (month, month)).copy()
        test["model"] = booster.predict(test[FEATURES])
        parts.append(test)
        for rule in RULES:
            inside = model.inside_companies(test, rule)
            overall = model.evaluate(test[rule].to_numpy(), test.unresolved.to_numpy())
            scores.append({"month": month, "rule": rule, "cases": len(test), "base": float(test.unresolved.mean()), **overall, **{f"inside_{k}": v for k, v in inside.items()}})
        print(month, "tested", flush=True)
    scores = pd.DataFrame(scores)
    tested = pd.concat(parts)
    average = scores.drop(columns="month").groupby("rule").mean().loc[list(RULES)]
    deciles = tested.assign(decile=np.ceil(tested.model.rank(pct=True) * 10).astype(int)).groupby("decile").agg(
        predicted=("model", "mean"), unresolved=("unresolved", "mean"), cases=("unresolved", "size")).reset_index()

    speed, ranking, trend = market.answer_time(con), market.ranking(con), market.by_month(con)
    best = speed.loc[speed.same_company_and_problem.idxmin()]
    slow = speed[speed.days == "8-10"].iloc[0]
    numbers = {
        "complaints": int(trend.complaints.sum()), "months": len(trend), "last_month": f"{trend.month.max():%Y-%m}",
        "change": market.change(con),
        "test": {r: {k: float(average.loc[r, k]) for k in ("precision", "captured", "possible", "auc", "inside_precision", "inside_base", "inside_auc")} for r in RULES},
        "test_cases": len(tested), "base": float(tested.unresolved.mean()), "companies_inside": float(average.loc["model", "inside_companies"]),
        "speed": {"raw_first_day": float(speed.raw.iloc[0]), "best_days": best.days, "best": float(best.same_company_and_problem), "slow": float(slow.same_company_and_problem),
                  "gain_pp": 100 * float(slow.same_company_and_problem - best.same_company_and_problem), "slow_share": float(slow.complaints / speed.complaints.sum()),
                  "total_gain_pp": 100 * float((slow.same_company_and_problem - best.same_company_and_problem) * slow.complaints / speed.complaints.sum())},
        "top_three_problems": market.concentration(con),
        "ranking": {"companies": len(ranking), **{v: int((ranking.verdict == v).sum()) for v in ("worse", "same", "better")}},
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "numbers.json").write_text(json.dumps(rounded(numbers), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    tables = {"scores": scores, "deciles": deciles, "reasons": model.reasons(booster, test), "ranking": ranking, "answer_time": speed, "by_month": trend, "problems": market.problems(con)}
    (ROOT / "crm").mkdir(exist_ok=True)
    market.risk_table(con).to_csv(ROOT / "crm" / "risk_table.csv", index=False, lineterminator="\n", float_format="%.4f", encoding="utf-8")
    for name, table in tables.items():
        table.to_csv(RESULTS / f"{name}.csv", index=False, lineterminator="\n", date_format="%Y-%m", float_format="%.4f", encoding="utf-8")
    print("results written")


if __name__ == "__main__":
    main()
