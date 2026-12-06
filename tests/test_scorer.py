"""Unit tests for the anti-trap filter, engine classifier, and regional scorer."""

from __future__ import annotations

import unittest

from tracker.models import RawListing
from tracker.scorer import (
    classify_region,
    has_timing_chain,
    has_wet_timing_belt,
    infer_body_type,
    is_mechanical_trap,
    is_suspicious_mileage,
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
        "km": 62000,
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
            make_listing(brand="Ford", model="EcoSport 2.0 SE 16V", year_num=2014, gear="Automático"),
            make_listing(brand="Renault", model="Sandero 1.6 Stepway 16V", year_num=2013, gear="Automático"),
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
        ka_10 = make_listing(brand="Ford", model="Ka 1.0 Ti-VCT SE", year_num=2021)
        c3_firefly = make_listing(brand="Citroën", model="C3 1.0 Firefly Live Pack", year_num=2024)
        sandero_sce = make_listing(brand="Renault", model="Sandero 1.0 12V SCe Life", year_num=2020)

        self.assertTrue(has_timing_chain(hb20))
        self.assertFalse(has_wet_timing_belt(hb20))
        self.assertTrue(has_timing_chain(c3_firefly))
        self.assertTrue(has_timing_chain(sandero_sce))

        self.assertFalse(has_timing_chain(onix_new))
        self.assertTrue(has_wet_timing_belt(onix_new))

        self.assertFalse(has_wet_timing_belt(onix_old))
        self.assertTrue(has_wet_timing_belt(ka_15))
        self.assertTrue(has_wet_timing_belt(ka_10))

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
        ranked, rejected = rank_listings([older_high_km, powershift, hb20], max_price=68000, reference_year=2026)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(ranked[0].model, hb20.model)
        self.assertTrue(ranked[0].isPick)
        self.assertFalse(ranked[0].suspiciousKm)
        self.assertGreater(score_listing(hb20, reference_year=2026), score_listing(older_high_km, reference_year=2026))

    def test_flags_suspicious_low_mileage_and_prevents_rank_one_pick(self) -> None:
        suspicious_hb20 = make_listing(
            model="HB20 1.6 Comfort Plus Automático",
            year="2018/2019",
            year_num=2019,
            price=67890,
            km=15007,
            url="https://example.com/hb20-suspicious",
        )
        coherent_sentra = make_listing(
            brand="Nissan",
            model="Sentra 2.0 S Flex CVT Automático",
            year="2018/2019",
            year_num=2019,
            price=67990,
            km=85250,
            gear="CVT Automático",
            city="São Paulo",
            address="Indianópolis, São Paulo",
            url="https://example.com/sentra-coherent",
        )
        flagged, reason = is_suspicious_mileage(suspicious_hb20, reference_year=2026)
        self.assertTrue(flagged)
        self.assertIn("15.007", reason)

        ranked, _ = rank_listings([suspicious_hb20, coherent_sentra], max_price=68000, reference_year=2026)
        self.assertEqual(ranked[0].brand, "Nissan")
        self.assertTrue(ranked[0].isPick)
        self.assertFalse(ranked[0].suspiciousKm)

        self.assertEqual(ranked[1].brand, "Hyundai")
        self.assertFalse(ranked[1].isPick)
        self.assertTrue(ranked[1].suspiciousKm)
        self.assertEqual(ranked[1].badge, "Verificar KM (suspeita)")
        self.assertNotIn("Baixa quilometragem", ranked[1].pro)
        self.assertIn("ALERTA DE KM SUSPEITA", ranked[1].warn)

    def test_allows_coherent_low_mileage_and_flags_extreme_floor_typos(self) -> None:
        normal_ka_2020 = make_listing(brand="Ford", model="Ka 1.5 SE Plus", year_num=2020, km=30162)
        recent_argo = make_listing(brand="Fiat", model="Argo 1.0 Drive", year_num=2025, km=3500)
        unreported_km = make_listing(brand="Honda", model="City 1.5", year_num=2018, km=0)
        typo_3yo = make_listing(brand="Hyundai", model="HB20 1.0 Sense", year_num=2023, km=1200)

        self.assertFalse(is_suspicious_mileage(normal_ka_2020, reference_year=2026)[0])
        self.assertFalse(is_suspicious_mileage(recent_argo, reference_year=2026)[0])
        self.assertFalse(is_suspicious_mileage(unreported_km, reference_year=2026)[0])
        self.assertTrue(is_suspicious_mileage(typo_3yo, reference_year=2026)[0])

    def test_infers_gol_city_as_hatch_and_honda_city_as_sedan(self) -> None:
        gol_city = make_listing(brand="Volkswagen", model="Gol 1.0 MI City 8V")
        honda_city = make_listing(brand="Honda", model="City 1.5 DX Flex Manual")
        self.assertEqual(infer_body_type(gol_city), "Hatch")
        self.assertEqual(infer_body_type(honda_city), "Sedã")


if __name__ == "__main__":
    unittest.main()
