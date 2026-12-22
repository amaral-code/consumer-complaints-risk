"""What is published must be what was calculated."""

import json
from pathlib import Path

import pandas as pd
import pytest

from dashboard.build import build

ROOT = Path(__file__).resolve().parents[1]
N = json.loads((ROOT / "results/numbers.json").read_text(encoding="utf-8"))
README = (ROOT / "README.md").read_text(encoding="utf-8")
CH, T, SP = N["change"], N["test"], N["speed"]
M, TABLE = T["model"], T["company_problem_rate"]


def test_dashboard_file_is_current():
    assert json.loads((ROOT / "dashboard/data.json").read_text(encoding="utf-8")) == json.loads(json.dumps(build()))


@pytest.mark.parametrize("text", [
    f"{N['complaints'] / 1e6:.1f} million", f"{CH['complaints_last'] / 1e6:.1f} million",
    f"{CH['rate_first']:.0%} to {CH['rate_last']:.0%}", f"{CH['same_companies'] * 100:.0f} of the {CH['change'] * 100:.0f} points",
    f"{CH['evaluated_last']:.0%}", f"{CH['unresolved_of_all_last']:.0%}", f"{SP['total_gain_pp']:.1f} points", f"{SP['gain_pp']:.1f} points", f"{N['top_three_problems']:.0%}",
    *[f"| {v[a]:.1%} | {v[b]:.1%} |" for v in (M, TABLE) for a, b in (("precision", "inside_precision"),)], f"{M['captured']:.1%}", f"{M['possible']:.1%}", f"{M['inside_base']:.1%}",
])
def test_readme_numbers_come_from_the_results(text):
    assert text in README


def test_crm_table_is_usable():
    t = pd.read_csv(ROOT / "crm/risk_table.csv")
    assert not t.duplicated(["segment", "company", "problem"]).any()
    assert set(t.queue) == {"high", "medium", "standard"}
    assert t[t.queue == "high"].risk.min() >= t[t.queue == "medium"].risk.max() >= t[t.queue == "standard"].risk.max()
    assert 0.08 < t[t.queue == "high"].complaints.sum() / t.complaints.sum() < 0.15
