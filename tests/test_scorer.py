"""Unit tests for the anti-trap filter, engine classifier, and regional scorer."""

from __future__ import annotations

import unittest

from tracker.models import RawListing
from tracker.scorer import (
    classify_region,
    has_timing_chain,
    has_wet_timing_belt,
    is_mechanical_trap,
    rank_listings,
    score_listing,
)


def make_listing(**overrides) -> RawListing:
    defaults = {
        "source": "Grupo Comeri",
        "dealer": "Comeri Nissan Santos",
        "dealer_type": "concessionaria",
        "city": "Santos",
        "address": "Av. Washington Luís, 105 - Santos",
        "brand": "Hyundai",
        "model": "HB20 1.6 Comfort Plus Automático",
        "year": "2018/2019",
        "year_num": 2019,
        "price": 67890,
        "km": 15007,
        "gear": "Automático 6M",
        "color": "Cinza",
        "url": "https://example.com/hb20",
        "img": "https://example.com/hb20.jpg",
        "raw_text": "",
    }
    defaults.update(overrides)
    return RawListing(**defaults)


class ScorerTests(unittest.TestCase):
    def test_rejects_powershift_dualogic_imotion_and_old_al4(self) -> None:
        traps = [
            make_listing(brand="Ford", model="Focus 2.0 Titanium PowerShift", year_num=2016),
            make_listing(brand="Fiat", model="Punto 1.6 Essence Dualogic", year_num=2016),
            make_listing(brand="Volkswagen", model="Fox 1.6 I-Motion", year_num=2015),
            make_listing(brand="Citroën", model="C3 1.6 Exclusive Automático", year_num=2015, gear="Automático"),
            make_listing(brand="Audi", model="Q3 2.0 TFSI", year_num=2014),
            make_listing(city="Taubaté", dealer="Grupo Sinal Taubaté", address="Taubaté"),
        ]
        for listing in traps:
            rejected, reason = is_mechanical_trap(listing)
            self.assertTrue(rejected, f"Expected trap rejection for {listing.brand} {listing.model} ({listing.city})")
            self.assertTrue(bool(reason))

    def test_allows_psa_2018_plus_with_aisin_eat6(self) -> None:
        c3_eat6 = make_listing(
            brand="Citroën",
            model="C3 1.6 VTi Exclusive EAT6",
            year="2017/2018",
            year_num=2018,
            price=56890,
            km=70000,
        )
        rejected, reason = is_mechanical_trap(c3_eat6)
        self.assertFalse(rejected, f"EAT6 2018 should pass, got: {reason}")

    def test_detects_timing_chain_vs_wet_timing_belt(self) -> None:
        hb20 = make_listing(brand="Hyundai", model="HB20 1.6 Vision", year_num=2021)
        onix_new = make_listing(brand="Chevrolet", model="Onix Plus 1.0 Turbo LT", year_num=2022)
        onix_old = make_listing(brand="Chevrolet", model="Onix 1.4 Activ", year_num=2018)
        ka_15 = make_listing(brand="Ford", model="Ka 1.5 SE Plus", year_num=2020)

        self.assertTrue(has_timing_chain(hb20))
        self.assertFalse(has_wet_timing_belt(hb20))

        self.assertFalse(has_timing_chain(onix_new))
        self.assertTrue(has_wet_timing_belt(onix_new))

        self.assertFalse(has_wet_timing_belt(onix_old))
        self.assertTrue(has_wet_timing_belt(ka_15))

    def test_classifies_regions_around_santos(self) -> None:
        self.assertEqual(classify_region(make_listing(city="Santos"))[0], "santos")
        self.assertEqual(
            classify_region(make_listing(city="Guarujá", address="Av. Santos Dumont, 951 - Guarujá"))[0],
            "baixada",
        )
        self.assertEqual(
            classify_region(make_listing(city="Praia Grande", dealer="Edificar PG", address="Av. Pres. Kennedy"))[0],
            "baixada",
        )
        self.assertEqual(classify_region(make_listing(city="Diadema", dealer="Grupo Sinal", address="Diadema"))[0], "abc_sp")
        self.assertEqual(classify_region(make_listing(city="São Paulo", dealer="Grupo Sinal", address="Indianópolis"))[0], "abc_sp")

    def test_ranks_top_reliable_low_km_first(self) -> None:
        hb20 = make_listing(url="https://example.com/1")
        older_high_km = make_listing(
            brand="Volkswagen",
            model="Polo 1.6 MSI Manual",
            year="2019/2020",
            year_num=2020,
            price=63890,
            km=105400,
            gear="Manual 5M",
            url="https://example.com/2",
        )
        powershift = make_listing(
            brand="Ford",
            model="Focus 2.0 PowerShift",
            year_num=2016,
            price=59890,
            url="https://example.com/3",
        )
        ranked, rejected = rank_listings([older_high_km, powershift, hb20], max_price=68000)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(ranked[0].model, hb20.model)
        self.assertTrue(ranked[0].isPick)
        self.assertGreater(score_listing(hb20), score_listing(older_high_km))


if __name__ == "__main__":
    unittest.main()
