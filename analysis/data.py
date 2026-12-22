"""Loads the complaints and builds what is known about a complaint on the day it is opened."""

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
PRIOR = 50  # evaluated complaints that the segment average weighs in a company's history
CATEGORIES = ["company", "segment", "subject", "problem_group", "problem", "channel", "state", "sex", "age"]
HISTORY = ["company_rate", "company_problem_rate", "company_answered", "company_volume", "problem_rate"]
FEATURES = [*CATEGORIES, "contacted_before", *HISTORY]


class QualityError(Exception):
    pass


def warehouse(clean: Path = CLEAN) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("set enable_progress_bar = false")
    con.execute(f"""create table complaints as select
        date_trunc('month', data_finalizacao)::date as month, uf as state,
        coalesce(sexo, '?') as sex, coalesce(faixa_etaria, '?') as age, nome_fantasia as company, segmento_de_mercado as segment,
        assunto as subject, grupo_problema as problem_group, problema as problem, como_comprou_contratou as channel, procurou_empresa as contacted_before, respondida as answered,
        case when tempo_resposta between 0 and 15 then tempo_resposta end as answer_days, -- up to 10 days, 5 more when extended; anything else is an error
        avaliacao_reclamacao <> 'Não Avaliada' as evaluated, avaliacao_reclamacao = 'Não Resolvida' as unresolved
        from read_parquet('{clean.as_posix()}/*.parquet') where avaliacao_reclamacao is not null""")
    check(con)
    return con


def check(con: duckdb.DuckDBPyConnection) -> None:
    """Each query must return no rows."""
    checks = {
        "month missing": "select 1 from (select count(distinct month) n, date_diff('month', min(month), max(month)) + 1 m from complaints) where n <> m",
        "month with less than half of the month before": "select month from (select month, count(*) n, lag(count(*)) over (order by month) b from complaints group by 1) where n < 0.5 * b",
        "state that does not exist": "select state from complaints where length(state) <> 2 or state is null limit 1",
        "company, segment or problem empty": "select 1 from complaints where company is null or segment is null or problem is null limit 1",
        "share evaluated outside 10% to 70%": "select month from complaints group by 1 having avg(evaluated::int) not between 0.1 and 0.7",
    }
    failed = [name for name, sql in checks.items() if con.execute(sql).fetchone()]
    if failed:
        raise QualityError("; ".join(failed))


def history(con: duckdb.DuckDBPyConnection) -> None:
    """Record of each company in the six months that end two months before.

    The file has the closing date, not the opening date. A complaint closed in September may have been opened in August, when
    the results of August were not known, so the record stops in July.
    """
    con.execute(f"""
        create or replace table months as select distinct month from complaints;
        create or replace temp table monthly as select month, company, segment, problem, count(*) n, sum(evaluated::int) ev,
            sum((evaluated and unresolved)::int) bad, sum(answered::int) ans from complaints group by all;
        create or replace temp table window_sum as
            select m.month, company, segment, problem, sum(n) n, sum(ev) ev, sum(bad) bad, sum(ans) ans
            from months m join monthly x on x.month >= m.month - interval 7 month and x.month <= m.month - interval 2 month group by all;
        create or replace table h_all as select month, sum(bad) / sum(ev) as rate from window_sum group by 1;
        create or replace table h_segment as select month, segment, sum(bad) / nullif(sum(ev), 0) as rate from window_sum group by all;
        create or replace table h_problem as select month, problem, sum(bad) / nullif(sum(ev), 0) as rate from window_sum group by all;
        create or replace table h_company as
            select w.month, w.company, w.segment, (sum(bad) + {PRIOR} * any_value(s.rate)) / (sum(ev) + {PRIOR}) as rate, sum(ans) / sum(n) as answered, sum(n) as volume
            from window_sum w join h_segment s using (month, segment) group by all;
        create or replace table h_company_problem as
            select w.month, w.company, w.segment, w.problem, (sum(w.bad) + {PRIOR} * any_value(c.rate)) / (sum(w.ev) + {PRIOR}) as rate
            from window_sum w join h_company c using (month, company, segment) group by all;
    """)


def cases(con: duckdb.DuckDBPyConnection, first: str, last: str) -> pd.DataFrame:
    """Evaluated complaints with everything known at opening. Unknown company: the segment average."""
    df = con.execute("""
        select c.month, c.company, c.segment, c.subject, c.problem_group, c.problem, c.channel, c.state, c.sex, c.age, c.contacted_before::int as contacted_before,
            coalesce(hc.rate, s.rate, a.rate) as company_rate, coalesce(hcp.rate, hc.rate, s.rate, a.rate) as company_problem_rate,
            hc.answered as company_answered, coalesce(hc.volume, 0)::double as company_volume,
            coalesce(p.rate, a.rate) as problem_rate, c.unresolved::int as unresolved
        from complaints c
        left join h_all a on a.month = c.month
        left join h_segment s on s.month = c.month and s.segment = c.segment
        left join h_problem p on p.month = c.month and p.problem = c.problem
        left join h_company hc on hc.month = c.month and hc.company = c.company and hc.segment = c.segment
        left join h_company_problem hcp on hcp.month = c.month and hcp.company = c.company and hcp.segment = c.segment and hcp.problem = c.problem
        where c.evaluated and c.month between $first::date and $last::date
        order by all""", {"first": f"{first}-01", "last": f"{last}-01"}).df()
    for c in CATEGORIES:
        df[c] = df[c].astype("category")
    return df
