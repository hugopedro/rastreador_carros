"""Unit tests for the anti-trap filter, engine classifier, and regional scorer."""

from __future__ import annotations

import unittest

from tracker.collectors import parse_year
from tracker.models import RawListing
from tracker.scorer import (
    classify_region,
    has_timing_chain,
    has_wet_timing_belt,
    infer_body_type,
    is_below_fipe_caution,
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

    def test_dynamic_min_year_for_budget_tier_vs_standard_tier(self) -> None:
        corsa_2011_budget = make_listing(
            brand="Chevrolet", model="Corsa 1.4 Maxx", year="2011/2011", year_num=2011, price=33900, has_ac=True
        )
        fit_2009_budget = make_listing(
            brand="Honda", model="Fit 1.4 LX", year="2009/2009", year_num=2009, price=34900, has_ac=True
        )
        corsa_2011_over_38k = make_listing(
            brand="Chevrolet", model="Corsa 1.4 Maxx", year="2011/2011", year_num=2011, price=39900, has_ac=True
        )

        self.assertFalse(is_mechanical_trap(corsa_2011_budget)[0])
        self.assertTrue(is_mechanical_trap(fit_2009_budget)[0])
        self.assertTrue(is_mechanical_trap(corsa_2011_over_38k)[0])

    def test_rejects_no_ac_motorcycles_auctions_and_financing_bait(self) -> None:
        traps = [
            make_listing(brand="Volkswagen", model="Up 1.0 Take", year_num=2015, price=29890, has_ac=False),
            make_listing(brand="Zontes", model="E 350", dealer="Comeri Suzuki Motos Santos", year_num=2025, price=31890),
            make_listing(brand="Yamaha", model="NMAX 160 ABS", year_num=2024, price=21890),
            make_listing(brand="Nissan", model="March 1.0 S", dealer="Lions Seminovos - SBC", year_num=2019, price=37599),
            make_listing(
                brand="Chevrolet",
                model="Cobalt 1.4 LS",
                year_num=2013,
                price=37700,
                description="Veículo com passagem por leilão. Impecável.",
            ),
            make_listing(
                brand="Ford",
                model="Fiesta 1.6 Rocam",
                year_num=2013,
                price=28900,
                description="Vendido no repasse e sem garantia.",
            ),
            make_listing(
                brand="Renault",
                model="Sandero 1.0",
                year_num=2018,
                price=33499,
                description="O valor anunciado refere-se à entrada mais financiamento.",
            ),
            make_listing(brand="Citroën", model="C3 1.6 Exclusive BVA", year_num=2011, price=34900),
        ]
        for listing in traps:
            rejected, reason = is_mechanical_trap(listing)
            self.assertTrue(rejected, f"Expected rejection for {listing.brand} {listing.model} ({listing.dealer})")
            self.assertTrue(bool(reason))

    def test_word_boundary_does_not_reject_bruno_dealer_as_uno(self) -> None:
        sandero = make_listing(
            brand="Renault",
            model="Sandero 1.6 Expression",
            dealer="Bruno Multimarcas",
            gear="Manual 5M",
            year_num=2015,
            price=34900,
            has_ac=True,
            raw_text="Renault Sandero 1.6 Bruno Multimarcas",
        )
        self.assertFalse(is_mechanical_trap(sandero)[0])

    def test_parse_year_handles_1990s_and_rejects_old_cars(self) -> None:
        year_str, year_num = parse_year("Vectra 1997/1998 Gasolina")
        self.assertEqual(year_str, "1997/1998")
        self.assertEqual(year_num, 1998)

    def test_budget_timing_chain_and_wet_belt_precision(self) -> None:
        fiesta_rocam = make_listing(brand="Ford", model="Fiesta 1.6 Rocam Flex", year_num=2014)
        new_fiesta_sigma = make_listing(brand="Ford", model="Fiesta 1.6 16V SE Sedan", year_num=2012)
        march_16v_old = make_listing(brand="Nissan", model="March 1.0 16V S Flex", year_num=2013)
        march_12v_new = make_listing(brand="Nissan", model="March 1.0 12V Flex SV", year_num=2016)
        march_16 = make_listing(brand="Nissan", model="March 1.6 S 16V", year_num=2015)
        tiida = make_listing(brand="Nissan", model="Tiida 1.8 Flex S", year_num=2012)
        livina_18 = make_listing(brand="Nissan", model="Livina 1.8 16V S", year_num=2013)
        livina_16 = make_listing(brand="Nissan", model="Livina 1.6 16V S", year_num=2012)
        ka_2018_sigma = make_listing(brand="Ford", model="Ka 1.5 SE Plus", year_num=2018)
        peugeot_208_12 = make_listing(brand="Peugeot", model="208 1.2 Active Pack", year_num=2017)

        self.assertTrue(has_timing_chain(fiesta_rocam))
        self.assertFalse(has_timing_chain(new_fiesta_sigma))
        self.assertFalse(has_timing_chain(march_16v_old))
        self.assertTrue(has_timing_chain(march_12v_new))
        self.assertTrue(has_timing_chain(march_16))
        self.assertTrue(has_timing_chain(tiida))
        self.assertTrue(has_timing_chain(livina_18))
        self.assertFalse(has_timing_chain(livina_16))
        self.assertFalse(has_wet_timing_belt(ka_2018_sigma))
        self.assertTrue(has_wet_timing_belt(peugeot_208_12))

    def test_below_fipe_caution_flags_suspicious_discounts(self) -> None:
        normal = make_listing(brand="Ford", model="Fiesta 1.6 Rocam", year_num=2014, price=33990, fipe_price=36039)
        too_cheap = make_listing(brand="Nissan", model="March 1.0 16V S", year_num=2014, price=28990, fipe_price=36894)
        self.assertFalse(is_below_fipe_caution(normal)[0])
        self.assertTrue(is_below_fipe_caution(too_cheap)[0])

    def test_street_santana_in_praia_grande_is_not_excluded_and_disguised_imotion_rejected(self) -> None:
        fiesta_pg = make_listing(
            brand="Ford",
            model="Fiesta 1.6 Rocam Flex",
            city="Praia Grande",
            address="Rua Santana do Ipanema - Ocian - Praia Grande",
            dealer="Ailton Automoveis",
            gear="Manual 5M",
            year_num=2014,
            price=33990,
            has_ac=True,
        )
        polo_imotion = make_listing(
            brand="Volkswagen",
            model="Polo 1.6 Sedan Comfortline",
            gear="Automático",
            year_num=2011,
            price=37900,
            has_ac=True,
        )
        punto_dualogic = make_listing(
            brand="Fiat",
            model="Punto 1.6 Essence",
            gear="Automático",
            year_num=2014,
            price=36900,
            has_ac=True,
        )
        self.assertFalse(is_mechanical_trap(fiesta_pg)[0])
        self.assertTrue(is_mechanical_trap(polo_imotion)[0])
        self.assertTrue(is_mechanical_trap(punto_dualogic)[0])


if __name__ == "__main__":
    unittest.main()
