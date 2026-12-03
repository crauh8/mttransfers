"""REST API for the Guner-Rauh-Ventura effective transfer functions.

Run locally:   uvicorn server.app:app --reload
Docs:          http://localhost:8000/docs  (OpenAPI / Swagger UI)
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import mttransfers as mt

app = FastAPI(
    title="Means-Tested Transfer Functions API",
    version=mt.__version__,
    description=(
        "Parametric effective transfer functions from Guner, Rauh and Ventura, "
        "'Means-Tested Transfers in the U.S.: Facts and Parametric Estimates', Review of Economic Dynamics.\n\n"
        "T(I) = exp(alpha) exp(beta0 I) I^beta1 for I > 0, T(0) = gamma, with I = household income / mean household income."
    ),
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])

Units = Literal["normalized", "dollars"]


def _spec(spec_id: str) -> mt.TransferFunction:
    try:
        return mt.get(spec_id)
    except KeyError as e:
        raise HTTPException(404, str(e))


def _point(f: mt.TransferFunction, I: float, mean_income: float) -> dict:
    out = {"I": I, "T": f(I), "in_fit_window": f.in_fit_window(I)}
    if I > 0:
        out["dT_dI"] = f.marginal(I)
    if f.is_amount:
        out["income_usd"] = I * mean_income
        out["transfer_usd"] = f(I) * mean_income
    return out


@app.get("/v1/meta", summary="Paper, functional form, definitions")
def meta():
    return mt.META


@app.get("/v1/specs", summary="List specifications, optionally filtered")
def list_specs(
    input: Optional[Literal["income", "composite"]] = None,
    household: Optional[Literal["all", "married", "single_men", "single_women"]] = None,
    children: Optional[Literal["any", "0", "1", "2plus"]] = None,
    program: Optional[Literal["wic", "ssi", "snap", "tanf", "housing", "medicaid", "nonmedical", "total"]] = None,
    outcome: Optional[Literal["amount", "cond_amount", "receipt_year", "receipt_month"]] = None,
):
    filt = {k: v for k, v in dict(input=input, household=household, children=children, program=program, outcome=outcome).items() if v}
    return [s.to_dict() for s in mt.find(**filt)]


@app.get("/v1/specs/{spec_id}", summary="One specification's parameters")
def get_spec(spec_id: str):
    return _spec(spec_id).to_dict()


@app.get("/v1/evaluate", summary="Evaluate T at one or more income levels")
def evaluate(
    spec: str = Query(..., examples=["income.all.any.total.amount"]),
    income: list[float] = Query(..., description="Income values (repeat the parameter for several)"),
    units: Units = "normalized",
    mean_income: float = Query(mt.MEAN_INCOME_2016, gt=0, description="Mean household income used for dollar conversion"),
    wealth: Optional[list[float]] = Query(None, description="Net worth (composite specs only), same units and length as income"),
):
    f = _spec(spec)
    if f.input == "composite" and (wealth is None or len(wealth) != len(income)):
        raise HTTPException(422, "composite specs need one wealth value per income value")
    pts = []
    for i, x in enumerate(income):
        if x < 0:
            raise HTTPException(422, "income must be >= 0")
        I = x / mean_income if units == "dollars" else x
        if f.input == "composite":
            W = wealth[i] / mean_income if units == "dollars" else wealth[i]
            I = mt.composite(I, W)
        pts.append(_point(f, I, mean_income))
    return {"spec": f.id, "label": f.label, "units": f.units, "mean_income": mean_income, "points": pts}


@app.get("/v1/grid", summary="T on an evenly spaced grid of normalized income")
def grid(spec: str, lo: float = Query(0.0, ge=0), hi: float = Query(1.0, gt=0, le=10), n: int = Query(101, ge=2, le=2001)):
    f = _spec(spec)
    xs = [lo + (hi - lo) * k / (n - 1) for k in range(n)]
    return {"spec": f.id, "I": xs, "T": [f(x) for x in xs]}


@app.get("/v1/penalty", summary="Transfers lost when income rises from $0 (first-dollar penalty)")
def penalty(spec: str, d_income: list[float] = Query([1000, 5000, 10000]), mean_income: float = Query(mt.MEAN_INCOME_2016, gt=0)):
    f = _spec(spec)
    if not f.is_amount:
        raise HTTPException(422, "penalty is defined for amount outcomes")
    return {
        "spec": f.id,
        "mean_income": mean_income,
        "rows": [
            {"d_income_usd": d, "lost_usd": f.penalty_dollars(d, mean_income), "avg_implicit_tax_rate": f.implicit_tax_rate(d, mean_income)}
            for d in d_income
        ],
    }


class Batch(BaseModel):
    spec: str
    income: list[float] = Field(..., description="Normalized income values (I >= 0)")


@app.post("/v1/evaluate", summary="Batch evaluation on normalized income")
def evaluate_batch(body: Batch):
    f = _spec(body.spec)
    if any(x < 0 for x in body.income):
        raise HTTPException(422, "income must be >= 0")
    return {"spec": f.id, "T": [f(x) for x in body.income]}
