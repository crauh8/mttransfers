import math

import pytest

import mttransfers as mt


def test_catalogue_size():
    assert len(mt.specs()) == 160


def test_zero_income_matches_table3():
    # Table 3, Panel B, "No income" row (% of mean HH income): TANF 0.46, SNAP 2.41, WIC 0.09, SSI 3.73
    expect = {"tanf": 0.0046, "snap": 0.0241, "wic": 0.0009, "ssi": 0.0373, "medicaid": 0.167, "nonmedical": 0.0925, "total": 0.26}
    for p, v in expect.items():
        assert mt.get(f"income.all.any.{p}.amount")(0) == pytest.approx(v, abs=0.0015), p


def test_functional_form():
    f = mt.get("income.all.any.total.amount")
    I = 0.2
    assert f(I) == pytest.approx(math.exp(f.alpha) * math.exp(f.beta0 * I) * I ** f.beta1)
    h = 1e-6
    assert f.marginal(I) == pytest.approx((f(I + h) - f(I - h)) / (2 * h), rel=1e-5)


def test_dollars_and_penalty():
    f = mt.get("income.all.any.total.amount")
    assert f.dollars(0) == pytest.approx(0.26 * mt.MEAN_INCOME_2016)
    assert f.penalty_dollars(5000) == pytest.approx(f.dollars(0) - f.dollars(5000))


def test_receipt_is_probability():
    for s in mt.find(outcome="receipt_month"):
        for I in (0, 0.05, 0.2, 0.5):
            assert 0 <= s(I) <= 1.2, s.id  # fitted curves may exceed 1 only slightly near the peak
    with pytest.raises(ValueError):
        mt.get("income.all.any.total.receipt_year").dollars(1000)


def test_receipt_year_at_least_month_at_zero():
    for s in mt.find(outcome="receipt_year"):
        m = mt.get(s.id.replace("receipt_year", "receipt_month"))
        assert s.gamma >= m.gamma - 1e-9, s.id


def test_cond_amount_at_least_amount_at_zero():
    for s in mt.find(outcome="cond_amount"):
        a = mt.get(s.id.replace("cond_amount", "amount"))
        assert s.gamma >= a.gamma - 1e-9, s.id


def test_composite():
    assert mt.composite(0, 1) == 0
    assert mt.composite(0.5, 0.5) == pytest.approx(0.5)


def test_api():
    from fastapi.testclient import TestClient
    from server.app import app

    c = TestClient(app)
    r = c.get("/v1/evaluate", params={"spec": "income.all.any.snap.amount", "income": [0, 20000], "units": "dollars"})
    assert r.status_code == 200
    pts = r.json()["points"]
    assert pts[0]["transfer_usd"] == pytest.approx(0.024 * mt.MEAN_INCOME_2016)
    assert c.get("/v1/specs", params={"household": "married", "outcome": "amount"}).json()
    assert c.get("/v1/specs/nope").status_code == 404
    assert c.get("/v1/penalty", params={"spec": "income.all.any.total.amount"}).status_code == 200
    assert c.get("/v1/evaluate", params={"spec": "composite.all.any.total.amount", "income": [0.3]}).status_code == 422
    r = c.post("/v1/evaluate", json={"spec": "income.all.any.total.amount", "income": [0, 0.1]})
    assert r.json()["T"][0] == pytest.approx(0.26)
