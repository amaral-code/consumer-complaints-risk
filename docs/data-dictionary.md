# Data dictionary

## Source: one CSV per month, one line per closed complaint

| Column | Meaning | Used by the model |
|---|---|---|
| `uf`, `sexo`, `faixa_etaria` | State, sex and age group of the customer | yes |
| `data_finalizacao` | Day the complaint was closed | only for time |
| `tempo_resposta` | Days until the company answered | no: unknown at opening |
| `nome_fantasia`, `segmento_de_mercado` | Company and segment | yes |
| `assunto` | Product or service | yes |
| `grupo_problema`, `problema` | Kind of problem | yes |
| `como_comprou_contratou` | How the customer bought | yes |
| `procurou_empresa` | Contacted the company before | yes |
| `respondida` | Company answered | no: unknown at opening |
| `avaliacao_reclamacao` | Resolved, not resolved, or not evaluated | result to predict |
| `nota_do_consumidor` | Score from 1 to 5 | no: after the end |

## `crm/risk_table.csv`

Pairs of company and problem with at least 30 evaluations in the last six months.

| Column | Meaning |
|---|---|
| `complaints`, `evaluated` | Complaints closed and evaluated |
| `risk` | Expected share not resolved, pulled towards the company's average when there are few cases |
| `queue` | `high`: riskiest 10% of the volume; `medium`: next 30%; `standard`: the rest |

## `results/ranking.csv`

| Column | Meaning |
|---|---|
| `rate` | Share not resolved among the evaluated |
| `adjusted`, `low`, `high` | Same, if the company received the problems of its segment, with the 95% interval |
| `verdict` | `worse`, `same` or `better` than the segment |
