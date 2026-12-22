"""Turns results/ into dashboard/data.json, the only file the web page reads."""

import json

import pandas as pd

from analysis.data import ROOT

RESULTS = ROOT / "results"
OUT = ROOT / "dashboard" / "data.json"
PCT = {"d": 1, "suf": "%"}
SEGMENTS = {
    "Bancos, Financeiras e Administradoras de Cartão": "Banks and cards", "Operadoras de Telecomunicações (Telefonia, Internet, TV por assinatura)": "Telecom", "Comércio Eletrônico": "Online retail",
    "Seguros, Capitalização e Previdência": "Insurance", "Transporte Aéreo": "Airlines", "Energia Elétrica": "Electricity", "Empresas de Recuperação de Crédito": "Debt collection", "Empresas de Pagamento Eletrônico": "Payments",
}
PROBLEMS = {
    "Cálculo de juros, saldo devedor (contestação, solicitação de histórico, dúvidas)": "Interest or balance due", "Cobrança indevida / abusiva para alterar ou cancelar o contrato": "Improper charge to change or cancel a contract",
    "Renegociação / parcelamento de dívida": "Debt renegotiation", "Suspensão ou desligamento indevido do serviço": "Service suspended or cut off improperly",
    "Dificuldade / atraso na devolução de valores pagos / reembolso / retenção de valores": "Refund late or refused", "Cobrança por serviço/produto não contratado / não reconhecido / não solicitado": "Charge for something not bought",
    "Oferta não cumprida / serviço não fornecido/ venda enganosa / publicidade enganosa": "Offer not honoured", "Cobrança de tarifas, taxas, valores não previstos / não informados": "Fees not informed",
}
FIELDS = {"company_problem_rate": "Company's record in this problem", "company": "Company", "problem": "Problem", "subject": "Product or service", "company_rate": "Company's overall record", "channel": "How it was bought",
          "contacted_before": "Contacted the company before", "age": "Age", "state": "State", "company_volume": "Company's volume"}


def pct(v) -> float:
    return round(float(v) * 100, 1)


def build() -> dict:
    n = json.loads((RESULTS / "numbers.json").read_text(encoding="utf-8"))
    t = {k: pd.read_csv(RESULTS / f"{k}.csv") for k in ("ranking", "deciles", "reasons", "answer_time", "by_month", "problems")}
    ch, sp, test = n["change"], n["speed"], n["test"]
    m, table = test["model"], test["company_problem_rate"]
    companies = {}
    for name, label in SEGMENTS.items():
        d = t["ranking"][t["ranking"].segment == name].nlargest(12, "complaints").sort_values("adjusted", ascending=False)
        companies[label] = {"ref": {"y": pct(d.segment_rate.iloc[0]), "label": "segment"}, "rows": [
            {"label": r.company.split(" (")[0], "v": [pct(r.adjusted)], "lo": pct(r.low), "hi": pct(r.high), "note": f"{r.complaints:,} complaints, {r.evaluated:,} evaluated"} for r in d.itertuples()]}
    problems = t["problems"][t["problems"].problem.isin(PROBLEMS)]
    return {
        "title": "Which complaints will end badly, and what would change it",
        "question": "A company receives thousands of complaints a month. The head of customer service decides which ones go to the best agents; the metric is the share of customers who say the problem was not resolved.",
        "answer": f"Answering faster changes little: {sp['total_gain_pp']:.1f} point at most. Three problems hold {n['top_three_problems']:.0%} of the unresolved cases, so fix those causes first. "
                  f"To choose who to serve first, a simple table by company and problem is right in {table['precision']:.0%} of the riskiest cases, the same as the machine learning model.",
        "kpis": [
            {"label": "Complaints in 12 months", "value": f"{ch['complaints_last'] / 1e6:.1f} mi", "note": f"{ch['complaints_last'] / ch['complaints_first']:.1f} times two years before"},
            {"label": "Not resolved", "value": f"{ch['rate_last']:.0%}", "note": f"of those evaluated; it was {ch['rate_first']:.0%}"},
            {"label": "Riskiest 10% that end badly", "value": f"{m['precision']:.0%}", "note": f"all companies together; average is {n['base']:.0%}"},
            {"label": "Same, inside one company", "value": f"{m['inside_precision']:.0%}", "note": f"average is {m['inside_base']:.0%}"},
        ],
        "filters": [{"key": "segment", "label": "Segment", "options": list(companies), "value": "Banks and cards"}],
        "charts": [
            {"title": "Companies compared with equal problems", "subtitle": "Not resolved, 6 months, 12 companies with most complaints. The line is the 95% interval", "type": "bar", "by": "segment", "format": PCT, "data": companies,
             "note": "The rate is corrected for the kind of problem each company receives. It is the opinion of customers who evaluated."},
            {"title": "Problems that leave most people unsatisfied", "subtitle": "Share not resolved, 6 months, all companies. First: the problem with most unhappy customers", "type": "bar", "format": PCT, "data": {"rows": [{"label": PROBLEMS[r.problem], "v": [pct(r.unresolved)], "note": f"{r.complaints:,} complaints"} for r in problems.itertuples()]}},
            {"title": "Speed explains little", "subtitle": "Not resolved by days until the answer, 12 months", "type": "bar", "format": PCT,
             "data": {"names": ["As it is", "Same company and problem"], "rows": [{"label": f"{r.days} days", "v": [pct(r.raw), pct(r.same_company_and_problem)]} for r in t["answer_time"].itertuples()]}},
            {"title": "Share not resolved", "subtitle": "Of the complaints evaluated by the customer, by closing month", "type": "line", "format": PCT, "zero": False, "data": {"x": t["by_month"].month.tolist(), "series": [{"name": "Not resolved", "y": [pct(v) for v in t["by_month"].unresolved]}]}},
            {"title": "The risk score separates well", "subtitle": f"Real result by risk group, {n['test_cases']:,} complaints the model had not seen", "type": "bar", "format": PCT,
             "data": {"names": ["What happened", "Predicted"], "rows": [{"label": f"{r.decile * 10 - 10}–{r.decile * 10}%", "v": [pct(r.unresolved), pct(r.predicted)]} for r in t["deciles"].itertuples()]}},
            {"title": "What the model looks at", "subtitle": "Average effect on the score (SHAP, log-odds)", "type": "bar", "format": {"d": 2}, "data": {"rows": [{"label": FIELDS[r.field], "v": [round(r.effect, 3)]} for r in t["reasons"].head(10).itertuples()]}},
            {"title": "In your company", "subtitle": "Send the riskiest 10% to a senior team: how many are chosen well", "type": "calc", "wide": True,
             "data": {"slider": {"label": "Complaints a month", "min": 500, "max": 30000, "step": 500, "value": 5000, "format": {"d": 0}},
                      "outputs": [{"label": "Complaints for the senior team", "a": 0, "b": 0.1, "format": {"d": 0}}, {"label": "Would end badly: chosen by the model", "a": 0, "b": round(m["inside_precision"] / 10, 5), "format": {"d": 0}},
                                  {"label": "Chosen by the simple table", "a": 0, "b": round(table["inside_precision"] / 10, 5), "format": {"d": 0}}, {"label": "Chosen at random", "a": 0, "b": round(m["inside_base"] / 10, 5), "format": {"d": 0}}]}},
        ],
        "source": f"Consumidor.gov.br open data (Ministry of Justice), {n['complaints'] / 1e6:.1f} million complaints closed until {n['last_month']}. Only {ch['evaluated_last']:.0%} of customers evaluate the result.",
        "repo": "https://github.com/amaral-code/consumer-complaints-risk",
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print("dashboard/data.json written")


if __name__ == "__main__":
    main()
