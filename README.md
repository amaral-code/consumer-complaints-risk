# Consumer complaints: which ones will end badly, and what would change it

**Which complaints should a company send to its best agents, and is it worth paying for faster answers?** The head of customer service decides. The metric that moves is the share of customers who say the problem was not resolved.

[**Open the dashboard**](https://amaral-code.github.io/consumer-complaints-risk/) · [Use it in a CRM](docs/crm.md) · [Decisions and limits](docs/decisions.md) · [Resumo em português](#resumo-em-português)

[![CI](https://github.com/amaral-code/consumer-complaints-risk/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/consumer-complaints-risk/actions/workflows/ci.yml)

![Dashboard: companies compared with equal problems](docs/images/dashboard.png)

## Executive summary

7.9 million complaints from the Brazilian government's Consumidor.gov.br, December 2023 to November 2026.

1. **Complaints tripled and the result got worse.** There were 4.3 million in the last 12 months. The share not resolved went from 46% to 62% of the evaluated ones. New companies in the mix do not explain it: 11 of the 17 points come from the same companies doing worse.
2. **Speed is not the lever.** Comparing the same company and the same problem, an answer in 5 to 7 days is only 3.1 points better than one in 8 to 10 days. Moving all slow answers to that range would cut the unresolved share by 1.2 points at most.
3. **The cause of the complaint is.** Three problems hold 23% of the unresolved cases: interest and balance due, improper charges to change or cancel a contract, and debt renegotiation.

**Recommendation:** put the money in fixing those three causes, not in a shorter answer time. To choose who the best agents serve first, start with a table of risk by company and problem ([ready to use](crm/risk_table.csv)). Machine learning adds little to it.

## Model against a simple table

Tested on September, October and November 2026, each month predicted with what was known before it.

| | Riskiest 10%, all companies | Riskiest 10%, inside each company |
|---|---|---|
| LightGBM, 15 fields | 94.0% | 77.6% |
| Table: company and problem | 93.8% | 74.9% |
| Average (no choice) | 61.6% | 62.2% |

- Read as: of the riskiest 10%, how many ended unresolved.
- Those 10% hold 15.3% of all unresolved complaints. The most that any method could reach is 16.2%, because most complaints already end badly.
- The first column looks impressive because companies are very different from each other. A company can only choose among its own complaints, so the second column is the one that matters to it.

## How it works

```
Consumidor.gov.br zips → 3 layouts made equal → Parquet → DuckDB (history by company) → LightGBM → dashboard, CRM table
```

| Folder | What is there |
|---|---|
| `extract/` | Download with retries; date, column and compression formats; checks |
| `analysis/` | History without future information, model, ranking, answer time |
| `crm/` | Risk and queue for each company and problem |
| `dashboard/` | Static page published on GitHub Pages |
| `results/` | Every number quoted here |

## Run it

Python 3.13, no login. The site is slow: the first download (290 MB) can take half an hour. After it, about three minutes.

```
pip install -r requirements.txt
python run.py
pytest
```

## Limits

- **Only 31% of customers evaluate the result.** The others are unknown, and unhappy people may answer more. Counting only what is known, 19% of all complaints ended as not resolved. The model learns from those who evaluated.
- **No text.** The public file has the category of the problem, not the words of the customer. A company has the words and can probably do better.
- **The file has the closing date, not the opening date.** The history used by the model stops two months before, so that it never contains a result that was unknown at opening.
- The effect of the answer time is a comparison, not an experiment. Difficult cases may take longer.
- Rates are the opinion of customers on this site. They do not measure a company's whole service.

## Data

Ministry of Justice, [Consumidor.gov.br open data](https://www.consumidor.gov.br/pages/dadosabertos/externo/), extracted on 2026-12-22. Columns: [data dictionary](docs/data-dictionary.md).

## Resumo em português

**Pergunta:** quais reclamações uma empresa deve mandar para os melhores atendentes, e vale a pena pagar por resposta mais rápida?

- As reclamações triplicaram em dois anos (4,3 milhões em 12 meses) e a parte não resolvida subiu de 46% para 62% das avaliadas.
- Responder mais rápido muda pouco: no máximo 1,2 ponto.
- Três problemas concentram 23% dos casos não resolvidos: juros e saldo devedor, cobrança para alterar ou cancelar contrato e renegociação de dívida.

**Recomendação:** investir na causa desses três problemas. Para escolher quem atender primeiro, uma tabela simples por empresa e problema acerta 93,8% nos 10% de maior risco, quase igual ao modelo (94,0%). Dentro de uma empresa só, o modelo acerta 77,6%, contra 62,2% sem escolha.
