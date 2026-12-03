# mttransfers: U.S. means-tested transfer functions

Effective transfer functions for U.S. households, from

> Guner, N., Rauh, C. and Ventura, G. *Means-Tested Transfers in the U.S.: Facts and Parametric Estimates.* Review of Economic Dynamics (in press).

```
T(I) = exp(alpha) * exp(beta0 * I) * I**beta1    for I > 0
T(0) = gamma
```

`I` is pre-tax, pre-transfer household income divided by mean household income ($82,060 in 2016). For amount outcomes, `T` is the transfer as a share of mean household income. For receipt outcomes, `T` is a probability.

The repository contains:

| folder | contents |
|---|---|
| `mttransfers/` | Python library with all 160 parameter sets built in |
| `server/` | REST API (FastAPI) and the `Dockerfile` in the repository root |
| `docs/` | interactive dashboard and static JSON/CSV endpoints, served by GitHub Pages |
| `scripts/build_params.py` | rebuilds the parameter catalogue from the replication package's estimate tables |
| `tests/` | test suite |

## Specifications

Specification ids look like `input.household.children.program.outcome`:

| field | values |
|---|---|
| input | `income`, `composite` (income–wealth composite, θ = 0.37) |
| household | `all`, `married`, `single_men`, `single_women` |
| children | `any`, `0`, `1`, `2plus` |
| program | `wic`, `ssi`, `snap`, `tanf`, `housing`, `medicaid`, `nonmedical`, `total` (individual programs only for `income.all.any`) |
| outcome | `amount`, `cond_amount`, `receipt_year`, `receipt_month` |

## Python

```bash
pip install "git+https://github.com/OWNER/mttransfers"
```

```python
import mttransfers as mt

f = mt.get("income.all.any.total.amount")
f(0.25)                    # T at a quarter of mean income
f.marginal(0.25)           # dT/dI
f.dollars(20_000)          # $ transfers at $20,000 income (mean income $82,060)
f.penalty_dollars(5_000)   # transfers lost moving from $0 to $5,000
mt.find(household="single_women", outcome="amount")
I_tilde = mt.composite(I=0.2, W=0.5)   # input for composite.* specifications
```

## Static API (GitHub Pages)

The `docs/` folder is published at `https://crauh8.github.io/mttransfers/`:

* `api/v1/parameters.json`: every specification with γ, α, β₀, β₁, standard errors and source table
* `api/v1/parameters.csv`: the same as a flat file
* `api/v1/specs/<id>.json`: one specification, with T evaluated on I = 0, 0.01, …, 2

## REST API

```bash
pip install ".[server]" && uvicorn server.app:app --port 8000
# or
docker build -t mttransfers . && docker run -p 8000:8000 mttransfers
```

Interactive documentation is served at `/docs`.

| method | path | purpose |
|---|---|---|
| GET | `/v1/meta` | functional form and definitions |
| GET | `/v1/specs?household=&children=&program=&outcome=&input=` | list or filter specifications |
| GET | `/v1/specs/{id}` | parameters for one specification |
| GET | `/v1/evaluate?spec=&income=&units=normalized\|dollars&mean_income=&wealth=` | T, dT/dI and $ values |
| POST | `/v1/evaluate` `{"spec":..., "income":[...]}` | batch evaluation on normalized income |
| GET | `/v1/grid?spec=&lo=&hi=&n=` | T on a grid |
| GET | `/v1/penalty?spec=&d_income=1000&d_income=5000` | transfers lost from $0 and the average implicit tax rate |

## Notes

* Income-based curves were fitted on income-percentile means with 0 < I ≤ 0.5. Values above 0.5 are extrapolations, and `in_fit_window` flags them.
* Composite curves were fitted on composite percentiles 1–50. The composite is zero when income or net worth is zero, and then `gamma` applies.
* Standard errors are NLS standard errors. Parameter covariances are not included.

## Citation

Please cite the paper above when using these functions.

## Tests

```bash
pip install ".[test]" && pytest
```
