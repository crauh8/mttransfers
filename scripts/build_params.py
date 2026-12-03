"""Build the parameter catalogue for the Guner-Rauh-Ventura transfer functions.

Reads the estimate files of the replication package (tables/yearly_{gamma,ricker}_*.tex)
and writes:
  docs/api/v1/parameters.json   full catalogue
  docs/api/v1/parameters.csv    same, flat
  docs/api/v1/specs/<id>.json   one spec + evaluated grid
  docs/api/v1/index.json        catalogue index (ids + dimensions)

Column layout of each estimate file:
  yearly_*_{share,avg,receive,receive_m}_wave2014: wic ssi snap tanf housing medicaid nonmedical total
  yearly_*_marital*/family*:   {share receive receive_m avg} x {nonmedical total}
  yearly_gamma_income_wealth_composite:  {share avg receive receive_m} x {nonmedical total}
  yearly_ricker_income_wealth_composite: {share receive receive_m avg} x {nonmedical total}
"""
import argparse, csv, json, math, re
from pathlib import Path

PROGRAMS8 = ["wic", "ssi", "snap", "tanf", "housing", "medicaid", "nonmedical", "total"]
OUT_CODE = {"share": "amount", "avg": "cond_amount", "receive": "receipt_year", "receive_m": "receipt_month"}
ORDER_SUBGROUP = [(k, p) for k in ["share", "receive", "receive_m", "avg"] for p in ["nonmedical", "total"]]
ORDER_COMPOSITE_GAMMA = [(k, p) for k in ["share", "avg", "receive", "receive_m"] for p in ["nonmedical", "total"]]

MEAN_INCOME_2016 = 82060
FIT_WINDOW_INCOME = {"lower": 0.0, "upper": 0.5, "note": "Fitted on income-percentile means with 0 < I <= 0.5."}
FIT_WINDOW_COMPOSITE = {"lower": 0.0, "upper": None, "note": "Fitted on composite percentiles 1-50."}

HOUSEHOLD_LABEL = {"all": "All households", "married": "Married", "single_men": "Single men", "single_women": "Single women"}
CHILD_LABEL = {"any": "Any number of children", "0": "No children", "1": "One child", "2plus": "Two or more children"}
PROGRAM_LABEL = {"wic": "WIC", "ssi": "SSI", "snap": "SNAP", "tanf": "TANF", "housing": "Housing assistance",
                 "medicaid": "Medicaid", "nonmedical": "Non-medical transfers", "total": "All transfers (incl. Medicaid)"}
OUTCOME_LABEL = {"amount": "Transfer amount, unconditional (share of mean HH income)",
                 "cond_amount": "Transfer amount conditional on receipt (share of mean HH income)",
                 "receipt_year": "Probability of receiving in any month of the year",
                 "receipt_month": "Share of months with receipt"}


def read_gamma(path):
    txt = path.read_text().replace("\\\\", "")
    return [float(x) for x in txt.strip().split("&")]


def read_ricker(path):
    rows = {}
    lines = [l for l in path.read_text().splitlines() if l.strip()]
    nums = lambda l: [float(x) for x in re.findall(r"-?\d+\.\d+", l)]
    for i, name in enumerate(["alpha", "beta0", "beta1"]):
        rows[name] = nums(lines[2 * i])
        rows[name + "_se"] = nums(lines[2 * i + 1])
    return rows


def T(p, I):
    if I <= 0:
        return p["gamma"]
    return math.exp(p["alpha"] + p["beta0"] * I) * I ** p["beta1"]


def make(specs, *, inp, hh, ch, prog, kind, gamma, ricker, j, table, file_g, file_r):
    out = OUT_CODE[kind]
    sid = f"{inp}.{hh}.{ch}.{prog}.{out}"
    s = {
        "id": sid, "input": inp, "household": hh, "children": ch, "program": prog, "outcome": out,
        "gamma": gamma, "alpha": ricker["alpha"][j], "beta0": ricker["beta0"][j], "beta1": ricker["beta1"][j],
        "se": {"alpha": ricker["alpha_se"][j], "beta0": ricker["beta0_se"][j], "beta1": ricker["beta1_se"][j]},
        "units": "probability" if out.startswith("receipt") else "share_of_mean_income",
        "fit_window": FIT_WINDOW_COMPOSITE if inp == "composite" else FIT_WINDOW_INCOME,
        "source": {"table": table, "files": [file_g, file_r]},
        "label": f"{PROGRAM_LABEL[prog]} | {OUTCOME_LABEL[out]} | {HOUSEHOLD_LABEL[hh]}, {CHILD_LABEL[ch].lower()}"
                 + (" | income-wealth composite (theta = 0.37)" if inp == "composite" else ""),
    }
    assert sid not in specs, sid
    specs[sid] = s


def main(root, out):
    t = Path(root)
    specs = {}
    # Baseline: Table 12 (share, avg) and Online Appendix C15 (receive, receive_m)
    for kind, table in [("share", "12A"), ("avg", "12B"), ("receive", "C15A"), ("receive_m", "C15B")]:
        fg, fr = f"yearly_gamma_{kind}_wave2014.tex", f"yearly_ricker_{kind}_wave2014.tex"
        g, r = read_gamma(t / fg), read_ricker(t / fr)
        assert len(g) == 8 and all(len(r[k]) == 8 for k in r)
        for j, prog in enumerate(PROGRAMS8):
            make(specs, inp="income", hh="all", ch="any", prog=prog, kind=kind, gamma=g[j], ricker=r, j=j,
                 table=table, file_g=fg, file_r=fr)
    # Marital status: C10
    for hh, gname, rnum in [("married", "married", 0), ("single_men", "single_men", 1), ("single_women", "single_women", 2)]:
        fg, fr = f"yearly_gamma_marital_{gname}_wave2014.tex", f"yearly_ricker_marital{rnum}_wave2014.tex"
        g, r = read_gamma(t / fg), read_ricker(t / fr)
        for j, (kind, prog) in enumerate(ORDER_SUBGROUP):
            make(specs, inp="income", hh=hh, ch="any", prog=prog, kind=kind, gamma=g[j], ricker=r, j=j,
                 table="C10", file_g=fg, file_r=fr)
    # Children: C11 (all), C12 (married), C13 (single women), C14 (single men)
    fam = [("all", 3, "C11"), ("married", 0, "C12"), ("single_women", 2, "C13"), ("single_men", 1, "C14")]
    for hh, f, table in fam:
        for x, ch in enumerate(["0", "1", "2plus"]):
            fg, fr = f"yearly_gamma_family{f}_kids{x}_wave2014.tex", f"yearly_ricker_family{f}_kids{x}_wave2014.tex"
            g, r = read_gamma(t / fg), read_ricker(t / fr)
            for j, (kind, prog) in enumerate(ORDER_SUBGROUP):
                make(specs, inp="income", hh=hh, ch=ch, prog=prog, kind=kind, gamma=g[j], ricker=r, j=j,
                     table=table, file_g=fg, file_r=fr)
    # Income-wealth composite: Table 13 (gamma and ricker rows in different orders)
    fg, fr = "yearly_gamma_income_wealth_composite_wave0.tex", "yearly_ricker_income_wealth_composite_wave0.tex"
    g, r = read_gamma(t / fg), read_ricker(t / fr)
    gmap = {kp: g[i] for i, kp in enumerate(ORDER_COMPOSITE_GAMMA)}
    for j, (kind, prog) in enumerate(ORDER_SUBGROUP):
        make(specs, inp="composite", hh="all", ch="any", prog=prog, kind=kind, gamma=gmap[(kind, prog)], ricker=r, j=j,
             table="13", file_g=fg, file_r=fr)

    o = Path(out)
    (o / "specs").mkdir(parents=True, exist_ok=True)
    meta = {
        "paper": "Guner, N., Rauh, C. and Ventura, G. Means-Tested Transfers in the U.S.: Facts and Parametric Estimates. Review of Economic Dynamics (in press).",
        "functional_form": "T(I) = exp(alpha) * exp(beta0 * I) * I**beta1 for I > 0;  T(0) = gamma",
        "income_definition": "I = pre-tax, pre-transfer household income divided by mean household income (households with heads aged 25-54, SIPP 2014 panel, 2013-2016).",
        "composite_definition": "I_tilde = I**theta * W**(1 - theta), theta = 0.37, with I and W (net worth, W >= 0) both divided by mean household income. I_tilde = 0 if I = 0 or W = 0.",
        "mean_household_income_2016_usd": MEAN_INCOME_2016,
        "theta": 0.37,
        "dimensions": {"input": ["income", "composite"], "household": list(HOUSEHOLD_LABEL), "children": list(CHILD_LABEL),
                       "program": PROGRAMS8, "outcome": list(OUTCOME_LABEL)},
        "labels": {"household": HOUSEHOLD_LABEL, "children": CHILD_LABEL, "program": PROGRAM_LABEL, "outcome": OUTCOME_LABEL},
        "notes": [
            "Amounts are shares of mean household income; multiply by mean income for dollars. Receipt outcomes are probabilities.",
            "Standard errors are NLS standard errors across income percentiles, as reported in the paper; gamma is the sample mean at zero income.",
        ],
        "version": "1.0.0",
    }
    (o / "parameters.json").write_text(json.dumps({"meta": meta, "specs": list(specs.values())}, indent=1))
    (o / "index.json").write_text(json.dumps({"meta": meta, "ids": list(specs)}, indent=1))
    with open(o / "parameters.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "input", "household", "children", "program", "outcome", "gamma", "alpha", "beta0", "beta1",
                    "se_alpha", "se_beta0", "se_beta1", "units", "source_table"])
        for s in specs.values():
            w.writerow([s["id"], s["input"], s["household"], s["children"], s["program"], s["outcome"], s["gamma"],
                        s["alpha"], s["beta0"], s["beta1"], s["se"]["alpha"], s["se"]["beta0"], s["se"]["beta1"],
                        s["units"], s["source"]["table"]])
    grid = [round(i * 0.01, 2) for i in range(0, 201)]
    for s in specs.values():
        d = dict(s, grid={"I": grid, "T": [round(T(s, I), 6) for I in grid]})
        (o / "specs" / f"{s['id']}.json").write_text(json.dumps(d))
    print(len(specs), "specs written to", o)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/mnt/user-data/uploads/tables")
    ap.add_argument("--out", default="docs/api/v1")
    a = ap.parse_args()
    main(a.root, a.out)
