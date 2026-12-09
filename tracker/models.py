"""Typed data models for raw dealership listings and audited car rankings."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(slots=True)
class RawListing:
    """Single vehicle listing collected directly from a dealership or portal."""

    source: str
    dealer: str
    dealer_type: str  # "concessionaria" | "multimarcas"
    city: str
    address: str
    brand: str
    model: str
    year: str
    year_num: int
    price: int
    km: int
    gear: str
    color: str
    url: str
    img: str
    raw_text: str = ""
    description: str = ""
    has_ac: bool | None = None
    fipe_price: int = 0
    doors: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class ScoredCar:
    """Audited and ranked vehicle formatted for the interactive frontend."""

    rank: int
    isPick: bool
    region: str
    distance: str
    brand: str
    model: str
    year: str
    yearNum: int
    price: int
    km: int
    gear: str
    gearType: str  # "auto" | "manual"
    body: str      # "Hatch" | "Sedã" | "SUV"
    color: str
    engine: str
    hasChain: bool
    dealerType: str
    dealer: str
    address: str
    score: str
    numericScore: float
    badge: str
    pro: str
    warn: str
    url: str
    img: str
    suspiciousKm: bool = False
    hasAc: bool | None = None
    fipePrice: int = 0

    def to_frontend_dict(self) -> dict:
        payload = asdict(self)
        payload.pop("numericScore", None)
        return payload
