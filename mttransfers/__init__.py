"""Effective means-tested transfer functions for the U.S.

Guner, Rauh and Ventura, "Means-Tested Transfers in the U.S.: Facts and
Parametric Estimates", Review of Economic Dynamics (in press).

    T(I) = exp(alpha) * exp(beta0 * I) * I**beta1   for I > 0
    T(0) = gamma

I is household income relative to mean household income. Amount outcomes
return transfers relative to mean household income; receipt outcomes return
probabilities.

>>> import mttransfers as mt
>>> f = mt.get("income.all.any.total.amount")
>>> round(f(0.25), 4)                 # share of mean income
>>> f.dollars(20_000)                 # 2016 USD, using mean income $82,060
>>> f.penalty_dollars(5_000)          # transfers lost moving from $0 to $5,000
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from importlib import resources
from typing import Iterable, Sequence

__all__ = ["TransferFunction", "get", "specs", "find", "MEAN_INCOME_2016", "THETA", "composite"]
__version__ = "1.0.0"

MEAN_INCOME_2016 = 82060.0
THETA = 0.37

_DATA = json.loads(resources.files(__package__).joinpath("parameters.json").read_text())
META = _DATA["meta"]


@dataclass(frozen=True)
class TransferFunction:
    id: str
    input: str
    household: str
    children: str
    program: str
    outcome: str
    gamma: float
    alpha: float
    beta0: float
    beta1: float
    se: dict = field(default_factory=dict, compare=False)
    units: str = ""
    fit_window: dict = field(default_factory=dict, compare=False)
    source: dict = field(default_factory=dict, compare=False)
    label: str = ""

    # --- core -----------------------------------------------------------
    def __call__(self, I):
        """T(I) on normalized income (scalar or iterable; numpy arrays work too)."""
        try:
            import numpy as np  # optional

            if isinstance(I, np.ndarray):
                x = np.asarray(I, dtype=float)
                pos = np.where(x > 0, x, 1.0)
                out = np.exp(self.alpha + self.beta0 * pos) * pos ** self.beta1
                return np.where(x > 0, out, self.gamma)
        except ImportError:  # pragma: no cover
            pass
        if isinstance(I, Iterable):
            return [self(float(x)) for x in I]
        I = float(I)
        if I < 0:
            raise ValueError("normalized income must be >= 0")
        if I == 0:
            return self.gamma
        return math.exp(self.alpha + self.beta0 * I) * I ** self.beta1

    def marginal(self, I: float) -> float:
        """dT/dI for I > 0. For amount outcomes this is the change in transfers per
        extra unit of income (both in mean-income units), i.e. minus the implicit
        marginal tax rate from benefit withdrawal."""
        if I <= 0:
            raise ValueError("marginal is defined for I > 0")
        return self(I) * (self.beta0 + self.beta1 / I)

    @property
    def is_amount(self) -> bool:
        return self.outcome in ("amount", "cond_amount")

    @property
    def peak(self) -> float | None:
        """Income at which T peaks on I > 0 (= -beta1/beta0), if interior."""
        if self.beta0 < 0 < self.beta1:
            return -self.beta1 / self.beta0
        return None

    # --- dollar helpers -------------------------------------------------
    def dollars(self, income: float, mean_income: float = MEAN_INCOME_2016) -> float:
        """Transfers in dollars at a dollar income (amount outcomes only)."""
        self._require_amount()
        return mean_income * self(income / mean_income)

    def penalty(self, dI: float) -> float:
        """Transfers lost moving from I = 0 to I = dI (normalized units): gamma - T(dI)."""
        return self.gamma - self(dI)

    def penalty_dollars(self, d_income: float, mean_income: float = MEAN_INCOME_2016) -> float:
        """Transfers lost (in $) when pre-transfer income rises from $0 to d_income."""
        self._require_amount()
        return mean_income * self.penalty(d_income / mean_income)

    def implicit_tax_rate(self, d_income: float, mean_income: float = MEAN_INCOME_2016) -> float:
        """Average benefit-reduction rate on the first d_income dollars."""
        return self.penalty_dollars(d_income, mean_income) / d_income

    def in_fit_window(self, I: float) -> bool:
        up = (self.fit_window or {}).get("upper")
        return up is None or I <= up

    def _require_amount(self):
        if not self.is_amount:
            raise ValueError(f"{self.id} is a receipt probability, not an amount")

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


_SPECS = {s["id"]: TransferFunction(**s) for s in _DATA["specs"]}


def specs() -> list[str]:
    """All specification ids: input.household.children.program.outcome"""
    return list(_SPECS)


def get(spec_id: str) -> TransferFunction:
    try:
        return _SPECS[spec_id]
    except KeyError:
        raise KeyError(f"unknown spec {spec_id!r}; see mttransfers.specs()") from None


def find(**filters) -> list[TransferFunction]:
    """Filter by input, household, children, program, outcome. e.g. find(program="total", outcome="amount")"""
    return [s for s in _SPECS.values() if all(getattr(s, k) == v for k, v in filters.items())]


def composite(I: float, W: float, theta: float = THETA) -> float:
    """Income-wealth composite I**theta * W**(1-theta); both inputs normalized by mean income."""
    if I < 0 or W < 0:
        raise ValueError("composite is defined for I >= 0 and W >= 0")
    if I == 0 or W == 0:
        return 0.0
    return I ** theta * W ** (1 - theta)
