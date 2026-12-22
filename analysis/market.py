"""Ranking of companies, effect of the answer time and reasons for the change in the unresolved rate."""

import numpy as np
import pandas as pd

BUCKET = "case when answer_days <= 1 then '0-1' when answer_days <= 4 then '2-4' when answer_days <= 7 then '5-7' when answer_days <= 10 then '8-10' else '11-15' end"


def wilson(bad: pd.Series, n: pd.Series, z: float = 1.96) -> tuple[pd.Series, pd.Series]:
    """95% interval of a rate. It stays inside 0 to 1 and is honest with few cases."""
    p = bad / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z / (1 + z**2 / n) * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    return centre - half, centre + half


def ranking(con, months: int = 6, least: int = 200) -> pd.DataFrame:
    """Unresolved rate by company inside its segment.

    `adjusted` answers: what would the rate be if the company received the same problems as its segment?
    It is the segment's rate times observed / expected, with the expected taken from each problem's rate in the segment.
    """
    d = con.execute(f"""
        with recent as (select * from complaints where month > (select max(month) from complaints) - interval {months} month),
        p as (select segment, problem, avg(unresolved::int) as rate from recent where evaluated group by all),
        s as (select segment, avg(unresolved::int) as segment_rate from recent where evaluated group by 1),
        c as (select segment, company, count(*) as complaints, avg(answered::int) as answered from recent group by all),
        e as (select r.segment, r.company, count(*) as evaluated, sum(r.unresolved::int) as unresolved, sum(p.rate) as expected
              from recent r join p using (segment, problem) where r.evaluated group by all)
        select segment, company, complaints, answered, evaluated, unresolved, expected, segment_rate from e join c using (segment, company) join s using (segment)
        where evaluated >= {least}""").df()
    low, high = wilson(d.unresolved, d.evaluated)
    factor = d.segment_rate * d.evaluated / d.expected
    d["rate"] = d.unresolved / d.evaluated
    d["adjusted"], d["low"], d["high"] = (np.minimum(x * factor, 1) for x in (d.rate, low, high))
    d["verdict"] = np.select([d.low > d.segment_rate, d.high < d.segment_rate], ["worse", "better"], "same")
    return d.sort_values(["segment", "adjusted", "company"], ascending=[True, False, True], ignore_index=True)


def answer_time(con, months: int = 12, least: int = 30) -> pd.DataFrame:
    """Unresolved rate by answer time: raw, and comparing only complaints with the same company and the same problem."""
    return con.execute(f"""
        with b as (select company, problem, unresolved::int as y, {BUCKET} as days from complaints
                   where evaluated and answered and answer_days is not null and month > (select max(month) from complaints) - interval {months} month),
        g as (select company, problem, avg(y) as mean from b group by all having count(*) >= {least})
        select days, count(*) as complaints, avg(y) as raw, avg(y - mean) + (select avg(y) from b join g using (company, problem)) as same_company_and_problem
        from b join g using (company, problem) group by 1 order by min(case days when '0-1' then 0 when '2-4' then 2 when '5-7' then 5 when '8-10' then 8 else 11 end)""").df()


def change(con) -> dict:
    """First twelve months against the last twelve. Split into: other companies in the mix, and the same companies doing worse."""
    d = con.execute("""
        with x as (select *, case when month < (select min(month) from complaints) + interval 12 month then 'a' 
                   when month > (select max(month) from complaints) - interval 12 month then 'b' end as period
                   from complaints)
        select company, count(*) filter (period = 'a') as na, count(*) filter (period = 'b') as nb, sum(unresolved::int) filter (period = 'a' and evaluated) as ba,
            sum(unresolved::int) filter (period = 'b' and evaluated) as bb,
            count(*) filter (period = 'a' and evaluated) as ea, count(*) filter (period = 'b' and evaluated) as eb from x where period is not null group by 1""").df().fillna(0)
    first, last = d.ba.sum() / d.ea.sum(), d.bb.sum() / d.eb.sum()
    both = d[(d.ea >= 30) & (d.eb >= 30)]
    share = both.ea / both.ea.sum()
    same = float((share * (both.bb / both.eb - both.ba / both.ea)).sum())
    return {"complaints_first": int(d.na.sum()), "complaints_last": int(d.nb.sum()), "rate_first": float(first), "rate_last": float(last), "change": float(last - first), "same_companies": same,
            "evaluated_last": float(d.eb.sum() / d.nb.sum()), "unresolved_of_all_last": float(d.bb.sum() / d.nb.sum()), "companies_compared": len(both), "coverage": float(both.eb.sum() / d.eb.sum())}


def by_month(con) -> pd.DataFrame:
    return con.execute("select month, count(*) as complaints, avg(evaluated::int) as evaluated, avg(unresolved::int) filter (evaluated) as unresolved from complaints group by 1 order by 1").df()


def problems(con, months: int = 6) -> pd.DataFrame:
    """Problems that leave the most people unsatisfied."""
    return con.execute(f"""select problem, problem_group, count(*) as complaints, avg(unresolved::int) filter (evaluated) as unresolved, sum((evaluated and unresolved)::int) as total
        from complaints where month > (select max(month) from complaints) - interval {months} month group by all order by total desc limit 15""").df()


def concentration(con, problems: int = 3, months: int = 6) -> float:
    """Share of all unresolved complaints held by the largest problems."""
    return float(con.execute(f"""with p as (select problem, sum((evaluated and unresolved)::int) as bad from complaints
        where month > (select max(month) from complaints) - interval {months} month group by 1)
        select (select sum(bad) from (select bad from p order by bad desc limit {problems})) / sum(bad) from p""").fetchone()[0])


def risk_table(con, months: int = 6, least: int = 30, prior: int = 50) -> pd.DataFrame:
    """The simple rule, ready for a CRM: one line for each company and problem, with the queue it goes to.

    High is the riskiest 10% of the complaints received, medium the next 30%.
    """
    d = con.execute(f"""
        with r as (select * from complaints where month > (select max(month) from complaints) - interval {months} month),
        c as (select company, segment, avg(unresolved::int) as rate from r where evaluated group by all)
        select r.segment, r.company, r.problem, count(*) as complaints, count(*) filter (evaluated) as evaluated,
            (sum((evaluated and unresolved)::int) + {prior} * any_value(c.rate)) / (count(*) filter (evaluated) + {prior}) as risk
        from r join c using (company, segment) group by all having count(*) filter (evaluated) >= {least}""").df()
    d = d.sort_values(["risk", "company", "problem"], ascending=[False, True, True], ignore_index=True)
    before = (d.complaints.cumsum() - d.complaints) / d.complaints.sum()
    d["queue"] = np.select([before < 0.1, before < 0.4], ["high", "medium"], "standard")
    return d
