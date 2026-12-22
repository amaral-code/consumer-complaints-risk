"""Made-up complaints with a known answer."""

import numpy as np
import pandas as pd
import pytest

from analysis import market, model
from analysis.data import FEATURES, QualityError, cases, history, warehouse

MONTHS = pd.period_range("2025-10", "2026-11", freq="M")
# unresolved rate by company and problem: Good is good at both; Bad only fails at charges
RATE = {("Good", "charge"): 0.3, ("Good", "delivery"): 0.1, ("Bad", "charge"): 0.9, ("Bad", "delivery"): 0.1}


def fake(folder, n=700, seed=0, edit=None):
    rng = np.random.default_rng(seed)
    for m in MONTHS:
        d = pd.DataFrame({"nome_fantasia": rng.choice(["Good", "Bad"], n), "problema": rng.choice(["charge", "delivery"], n)})
        d["bad"] = rng.random(n) < [RATE[k] for k in zip(d.nome_fantasia, d.problema, strict=True)]
        d["data_finalizacao"] = pd.Timestamp(m.start_time)
        d["uf"], d["sexo"], d["faixa_etaria"], d["segmento_de_mercado"], d["assunto"], d["grupo_problema"], d["como_comprou_contratou"] = "SP", "F", "x", "Shops", "a", "g", "Internet"
        d["procurou_empresa"], d["respondida"], d["tempo_resposta"] = True, True, rng.integers(0, 11, n)
        d["avaliacao_reclamacao"] = np.where(rng.random(n) < 0.6, "Não Avaliada", np.where(d.bad, "Não Resolvida", "Resolvida"))
        if edit:
            d = edit(m, d)
        d.drop(columns="bad").to_parquet(folder / f"{m}.parquet")
    return folder


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    c = warehouse(fake(tmp_path_factory.mktemp("clean"), n=4000))
    history(c)
    return c


def test_history_stops_two_months_before(tmp_path):
    """From September on, Good fails always. In October nobody can know it yet; in November the record shows it."""
    def edit(m, d):
        if str(m) >= "2026-09":
            d.loc[(d.nome_fantasia == "Good") & (d.avaliacao_reclamacao != "Não Avaliada"), "avaliacao_reclamacao"] = "Não Resolvida"
        return d

    c = warehouse(fake(tmp_path, edit=edit))
    history(c)
    rate = cases(c, "2026-08", "2026-11").query("company == 'Good'").groupby("month").company_rate.first()
    assert rate["2026-10-01"] < 0.3 < rate["2026-11-01"]


def test_model_only_receives_what_is_known_at_opening():
    assert not {"answer_days", "answered", "evaluated", "unresolved", "month"} & set(FEATURES)


def test_periods_leave_a_month_out():
    assert model.periods("2026-11") == {"train": ("2026-03", "2026-08"), "stop": ("2026-09", "2026-09"), "test": ("2026-11", "2026-11")}


def test_model_finds_the_planted_pattern(con):
    df = cases(con, "2026-03", "2026-11")
    test = model.between(df, ("2026-11", "2026-11")).copy()
    booster = model.fit(df, "2026-11")
    test["score"] = booster.predict(test[FEATURES])
    out = model.evaluate(test.score.to_numpy(), test.unresolved.to_numpy())
    assert out["precision"] > 0.8
    assert out["auc"] > 0.75
    assert model.reasons(booster, test).field.iloc[0] in ("company_problem_rate", "company", "problem")


def test_top_picks_the_highest_scores():
    out = model.top(np.arange(100), np.r_[np.zeros(90), np.ones(10)])
    assert (out["precision"], out["captured"]) == (1.0, 1.0)


def test_random_ties_do_not_favour_the_first_rows():
    y = np.r_[np.ones(500), np.zeros(500)]
    assert 0.35 < model.top(np.zeros(1000), y)["precision"] < 0.65


def test_adjusted_rate_removes_the_problem_mix(tmp_path):
    """Two companies equal in each problem, but one receives almost only the hard one."""
    def edit(m, d):
        rng = np.random.default_rng(int(m.strftime("%Y%m")))
        d["problema"] = np.where(rng.random(len(d)) < np.where(d.nome_fantasia == "Bad", 0.9, 0.2), "charge", "delivery")
        bad = rng.random(len(d)) < np.where(d.problema == "charge", 0.8, 0.2)
        d["avaliacao_reclamacao"] = np.where(rng.random(len(d)) < 0.6, "Não Avaliada", np.where(bad, "Não Resolvida", "Resolvida"))
        return d

    r = market.ranking(warehouse(fake(tmp_path, n=5000, edit=edit))).set_index("company")
    assert r.rate["Bad"] - r.rate["Good"] > 0.3
    assert abs(r.adjusted["Bad"] - r.adjusted["Good"]) < 0.05


def test_answer_time_has_no_effect_when_there_is_none(con):
    d = market.answer_time(con)
    assert d.same_company_and_problem.max() - d.same_company_and_problem.min() < 0.05


def test_wilson_is_wider_with_few_cases():
    low, high = market.wilson(pd.Series([5, 500]), pd.Series([10, 1000]))
    assert high[0] - low[0] > 0.5 > 0.1 > high[1] - low[1]


def test_risk_table_sends_the_worst_pair_to_the_high_queue(con):
    t = market.risk_table(con)
    assert t.iloc[0][["company", "problem", "queue"]].tolist() == ["Bad", "charge", "high"]
    assert not t.duplicated(["company", "problem"]).any()


def test_checks_catch_a_missing_month(tmp_path):
    fake(tmp_path)
    (tmp_path / "2026-03.parquet").unlink()
    with pytest.raises(QualityError, match="month missing"):
        warehouse(tmp_path)
