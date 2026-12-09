"""Mechanical audit, anti-trap filtering, regional classification, and scoring."""

from __future__ import annotations

import re
from datetime import date

from .config import (
    AUCTION_REPASSE_KEYWORDS,
    BELOW_FIPE_WARNING_MIN_DIFF,
    BELOW_FIPE_WARNING_RATIO,
    BUDGET_TIER_MAX_PRICE,
    BUDGET_TIER_MIN_YEAR,
    CAUTION_FINANCING_DEALERS,
    DEFAULT_MAX_KM,
    DEFAULT_MAX_PRICE,
    DEFAULT_MIN_YEAR,
    EXCLUDED_CITIES,
    FINANCING_BAIT_KEYWORDS,
    HARD_REJECT_KEYWORDS,
    REGION_DISTANCE_MAP,
    REJECTED_DEALERS,
    SUSPICIOUS_KM_FLOOR,
    SUSPICIOUS_KM_FLOOR_MIN_AGE,
    SUSPICIOUS_KM_MIN_AGE_YEARS,
    SUSPICIOUS_KM_PER_YEAR_THRESHOLD,
    TIMING_CHAIN_PATTERNS,
)
from .models import RawListing, ScoredCar


def _matches_keyword(keyword: str, text: str) -> bool:
    clean_kw = keyword.strip()
    if len(clean_kw) <= 4 and clean_kw.isalnum():
        return bool(re.search(rf"\b{re.escape(clean_kw)}\b", text))
    return keyword in text


def is_below_fipe_caution(listing: RawListing) -> tuple[bool, str]:
    """Flag listings suspiciously far below FIPE (possible financing bait or undisclosed history)."""
    if listing.fipe_price <= 0 or listing.price <= 0:
        return False, ""

    diff = listing.fipe_price - listing.price
    dealer_low = listing.dealer.lower()
    is_caution_dealer = any(d in dealer_low for d in CAUTION_FINANCING_DEALERS)
    fipe_fmt = f"R$ {listing.fipe_price:,}".replace(",", ".")
    diff_fmt = f"R$ {diff:,}".replace(",", ".")

    if is_caution_dealer and diff >= 2500:
        return (
            True,
            f"Preço {diff_fmt} abaixo da FIPE ({fipe_fmt}): confirme por escrito o valor real à vista (sem pegadinha de financiamento) e exija cautelar 100% sem leilão.",
        )

    if diff >= BELOW_FIPE_WARNING_MIN_DIFF and listing.price < listing.fipe_price * BELOW_FIPE_WARNING_RATIO:
        return (
            True,
            f"Preço {diff_fmt} abaixo da FIPE ({fipe_fmt}): confirme se é valor real à vista e faça laudo cautelar rigoroso (checar leilão/sinistro/app).",
        )

    return False, ""


def is_excluded_city(listing: RawListing) -> bool:
    city_low = listing.city.strip().lower()
    if any(city in city_low for city in EXCLUDED_CITIES):
        return True
    # Trust explicitly accepted Baixada/ABC cities so street names like "Rua Santana do Ipanema, Praia Grande" pass.
    if city_low and city_low != "são paulo" and any(k != "são paulo" and k in city_low for k in REGION_DISTANCE_MAP):
        return False
    hay = f"{listing.city} {listing.dealer} {listing.address}".lower()
    return any(city in hay for city in EXCLUDED_CITIES)


def classify_region(listing: RawListing) -> tuple[str, str]:
    city_low = listing.city.strip().lower()
    if city_low in REGION_DISTANCE_MAP:
        return REGION_DISTANCE_MAP[city_low]

    hay = f"{listing.city} {listing.address} {listing.dealer}".lower()
    # Check non-Santos cities first so street names like "Av. Santos Dumont, Guarujá" don't misclassify.
    for key, (region, label) in REGION_DISTANCE_MAP.items():
        if key != "santos" and key in hay:
            return region, label
    if "santos" in hay:
        return REGION_DISTANCE_MAP["santos"]
    return "baixada", f"{listing.city} (Região)"


def is_mechanical_trap(listing: RawListing) -> tuple[bool, str]:
    """Return (True, reason) if vehicle fails mechanical reliability or scope filters."""
    dealer_low = listing.dealer.lower()
    for bad_dealer in REJECTED_DEALERS:
        if bad_dealer in dealer_low:
            return True, f"loja bloqueada ({bad_dealer})"

    vehicle_text = f"{listing.brand} {listing.model} {listing.gear}".lower()
    text = f"{vehicle_text} {listing.raw_text}".lower()
    audit_text = f"{text} {listing.description}".lower()
    dealer_and_text = f"{text} {dealer_low}"

    for bad in HARD_REJECT_KEYWORDS:
        target = vehicle_text if bad.strip() in ("uno", "mobi", "kwid") else dealer_and_text
        if _matches_keyword(bad, target):
            return True, f"rejeitado por regra anti-cilada ({bad.strip()})"

    for bait in FINANCING_BAIT_KEYWORDS:
        if bait in audit_text:
            return True, "pegadinha de preço financiado + entrada"

    for risk in AUCTION_REPASSE_KEYWORDS:
        if risk in audit_text:
            return True, f"repasse/leilão/sinistro sem garantia ({risk})"

    # Reject pre-2018 PSA automatics (4-speed AL4); allow 2018+ Aisin 6-speed EAT6.
    is_psa = any(b in text for b in ("peugeot", "citroën", "citroen"))
    is_auto = "automát" in text or "automat" in text or "eat6" in text
    if is_psa and is_auto and listing.year_num and listing.year_num < 2018 and "eat6" not in text:
        return True, "PSA automático pré-2018 (risco câmbio AL4)"

    # Reject pre-2018 Ford EcoSport/Fiesta/Focus automatics (disguised PowerShift DPS6).
    is_ford_ps = "ford" in text and any(m in text for m in ("ecosport", "fiesta", "focus"))
    if is_ford_ps and is_auto and listing.year_num and listing.year_num <= 2017:
        return True, "Ford automático pré-2018 (risco câmbio PowerShift)"

    # Reject pre-2018 Renault Sandero/Logan/Duster/Clio automatics without CVT (DP0/AL4 or Easy'R).
    is_renault_al4 = "renault" in text and any(
        m in text for m in ("sandero", "logan", "duster", "symbol", "clio", "scenic", "megane")
    )
    if is_renault_al4 and is_auto and "cvt" not in text and listing.year_num and listing.year_num <= 2017:
        return True, "Renault automático pré-2018 (risco câmbio DP0/AL4 ou Easy'R)"

    # Reject pre-2018 VW compact automatics (disguised I-Motion single-clutch automated gearbox).
    is_vw_imotion = ("volkswagen" in text or "vw " in text) and any(
        m in text for m in ("gol ", "fox", "voyage", "polo", "spacefox", "crossfox", " up ")
    )
    if is_vw_imotion and is_auto and listing.year_num and listing.year_num <= 2017:
        return True, "VW automático pré-2018 (risco câmbio I-Motion)"

    # Reject pre-2018 Fiat compact automatics (disguised Dualogic/GSR single-clutch automated gearbox).
    is_fiat_dualogic = "fiat" in text and any(
        m in text for m in ("palio", "siena", "punto", "idea", "bravo", "stilo", "linea", "strada", "uno")
    )
    if is_fiat_dualogic and is_auto and listing.year_num and listing.year_num <= 2017:
        return True, "Fiat automático pré-2018 (risco câmbio Dualogic)"

    if listing.has_ac is False:
        return True, "sem ar-condicionado (versão básica)"

    min_year = BUDGET_TIER_MIN_YEAR if listing.price <= BUDGET_TIER_MAX_PRICE else DEFAULT_MIN_YEAR
    if listing.year_num and listing.year_num < min_year:
        return True, f"ano abaixo do mínimo ({listing.year_num} < {min_year})"

    if listing.km == 1:
        return True, "quilometragem inválida (1 km placeholder)"

    if listing.km > DEFAULT_MAX_KM:
        return True, f"quilometragem acima do teto ({listing.km} km)"

    if is_excluded_city(listing):
        return True, f"fora do raio Santos/Baixada/ABC ({listing.city})"

    return False, ""


def has_timing_chain(listing: RawListing) -> bool:
    hay = f"{listing.brand} {listing.model}".lower()
    # Chevrolet Onix 2020+ and Ford Ka 1.5 Dragon use wet timing belt (not chain).
    if "onix" in hay and listing.year_num >= 2020:
        return False
    if "ka" in hay and "1.5" in hay:
        return False
    # Ford Fiesta Zetec Rocam (8V, <= 2014) uses timing chain; New Fiesta 16V Sigma uses dry belt.
    if "ford" in hay and "fiesta" in hay:
        if "rocam" in hay or ("8v" in hay and (listing.year_num == 0 or listing.year_num <= 2014)):
            return True
        return False
    # Nissan March: 1.6 HR16DE and 1.0 12V 3C (2015+) use timing chain; 1.0 16V D4D (<=2014) uses dry belt.
    if "nissan" in hay and "march" in hay:
        if "1.6" in hay or "12v" in hay:
            return True
        if "1.0" in hay and "16v" in hay:
            return False
        return listing.year_num >= 2015 or listing.year_num == 0
    # Renault 1.6 SCe (2017+) uses timing chain; pre-2017 K7M/K4M uses dry belt.
    if "renault" in hay and any(m in hay for m in ("sandero 1.6", "duster 1.6", "captur 1.6")):
        if "sce" in hay:
            return True
        return listing.year_num >= 2017 or listing.year_num == 0
    # Fiat 1.6/1.8 16V E.torQ uses timing chain.
    if "fiat" in hay and ("e.torq" in hay or ("1.6" in hay and "16v" in hay)):
        return True
    return any(b in hay and m in hay for b, m in TIMING_CHAIN_PATTERNS)


def is_psa_tu_cooling_sensitive(listing: RawListing) -> bool:
    """PSA 1.4 8V (TU3JP) and 1.5 8V (TU4M) engines have known head-gasket/cooling sensitivity."""
    hay = f"{listing.brand} {listing.model}".lower()
    is_psa_model = any(m in hay for m in ("c3", "208", "aircross", "picasso"))
    return is_psa_model and bool(re.search(r"\b(1\.4|1\.5)\b", hay))


def has_wet_timing_belt(listing: RawListing) -> bool:
    hay = f"{listing.brand} {listing.model}".lower()
    if any(k in hay for k in ("onix", "tracker 1.0", "tracker 1.2")) and listing.year_num >= 2020:
        return True
    if "ka" in hay and "1.5" in hay and listing.year_num >= 2019:
        return True
    if "ka" in hay and "1.0" in hay and listing.year_num >= 2015:
        return True
    if any(k in hay for k in ("208", "c3")) and "1.2" in hay:
        return True
    return False


def is_suspicious_mileage(
    listing: RawListing,
    reference_year: int | None = None,
) -> tuple[bool, str]:
    """Flag unrealistically low mileage for vehicle age (likely digit typo or rollback)."""
    if listing.km <= 0 or listing.year_num <= 0:
        return False, ""

    current_year = reference_year or date.today().year
    age = current_year - listing.year_num
    if age < SUSPICIOUS_KM_FLOOR_MIN_AGE:
        return False, ""

    km_per_year = listing.km / age
    km_fmt = f"{listing.km:,}".replace(",", ".")
    kpy_fmt = f"{int(round(km_per_year)):,}".replace(",", ".")

    if listing.km < SUSPICIOUS_KM_FLOOR:
        return (
            True,
            f"KM extremamente baixa ({km_fmt} km em {age} anos, ~{kpy_fmt} km/ano): provável erro de digitação ou adulteração.",
        )

    if age >= SUSPICIOUS_KM_MIN_AGE_YEARS and km_per_year < SUSPICIOUS_KM_PER_YEAR_THRESHOLD:
        return (
            True,
            f"KM anômala ({km_fmt} km em {age} anos, ~{kpy_fmt} km/ano): possível erro de digitação (ex.: dígito faltando) ou adulteração.",
        )

    return False, ""


def infer_body_type(listing: RawListing) -> str:
    hay = f"{listing.brand} {listing.model}".lower()
    if any(k in hay for k in ("spin", "livina", "meriva", "idea")):
        return "Minivan"
    if any(k in hay for k in ("2008", "tracker", "duster", "captur", "cactus", "kicks", "creta", "t-cross", "nivus", "ecosport", "tucson", "aircross", "tiggo")):
        return "SUV"
    if "honda" in hay and "city" in hay:
        return "Sedã"
    if any(k in hay for k in ("sentra", "versa", "corolla", "civic", "cronos", "voyage", "hb20s", "onix plus", "prisma", "logan", "virtus", "jetta", "ka sedan", "cobalt", "cruze")):
        return "Sedã"
    return "Hatch"


def infer_engine_label(listing: RawListing) -> str:
    hay = f"{listing.brand} {listing.model}"
    m = re.search(r"\b(1\.0|1\.2|1\.3|1\.4|1\.5|1\.6|1\.8|2\.0)\b", hay)
    disp = m.group(1) if m else ""
    low = hay.lower()
    if "tgdi" in low or "tsi" in low or "turbo" in low:
        return f"{disp} Turbo Flex".strip()
    if "firefly" in low:
        return f"{disp} Firefly Flex".strip()
    if "sce" in low:
        return f"{disp} 16V SCe Flex".strip()
    return f"{disp} Flex".strip() if disp else "Flex"


def build_technical_notes(
    listing: RawListing,
    chain: bool,
    wet_belt: bool,
    region: str,
    suspicious_km: bool = False,
    suspicious_reason: str = "",
) -> tuple[str, str]:
    pro_parts: list[str] = []
    if listing.km and listing.km <= 50000 and not suspicious_km:
        pro_parts.append(f"Baixa quilometragem ({listing.km:,} km).".replace(",", "."))
    if chain:
        pro_parts.append("Motor com corrente de comando (menor custo preventivo).")
    if "automát" in listing.gear.lower() or "cvt" in listing.gear.lower():
        pro_parts.append(f"Conforto do câmbio {listing.gear} no trânsito urbano e na serra.")
    if listing.has_ac is True and listing.price <= BUDGET_TIER_MAX_PRICE:
        pro_parts.append("Ar-condicionado confirmado na ficha do anúncio.")
    if listing.dealer_type == "concessionaria":
        pro_parts.append("Anunciado em concessionária oficial com estrutura de garantia.")
    if region == "abc_sp":
        pro_parts.append("Veículo de SP/ABC com menor exposição histórica à maresia.")
    if not pro_parts:
        pro_parts.append("Bom equilíbrio entre ano, quilometragem e liquidez na região.")

    below_fipe, below_fipe_reason = is_below_fipe_caution(listing)
    model_low = f"{listing.brand} {listing.model}".lower()

    if suspicious_km:
        warn = (
            f"ALERTA DE KM SUSPEITA: {suspicious_reason} "
            "Peça foto do painel ligado, manual carimbado e placa antes de visitar; "
            "confira DOT dos pneus e leitura da central via scanner na cautelar."
        )
        if wet_belt:
            warn += " Atenção adicional: motor com correia dentada banhada a óleo."
    elif below_fipe:
        warn = f"ATENÇÃO AO PREÇO: {below_fipe_reason}"
    elif wet_belt:
        warn = (
            "Atenção crítica: motor com correia dentada banhada a óleo. "
            "Só feche com comprovação rigorosa do óleo homologado em dia e inspeção da correia."
        )
    elif is_psa_tu_cooling_sensitive(listing):
        warn = (
            "Motor PSA 1.4/1.5 8V (TU3/TU4M) exige atenção rigorosa ao sistema de arrefecimento e junta do cabeçote: "
            "verifique reservatório limpo com aditivo e histórico de manutenção."
        )
    elif "fiesta" in model_low and ("rocam" in model_low or ("8v" in model_low and listing.year_num <= 2014)):
        warn = (
            "Motor Zetec Rocam (corrente) é robusto, mas confira o sistema de arrefecimento e se a carcaça da válvula termostática já é de alumínio."
        )
    elif "cvt" in listing.gear.lower():
        warn = "Verifique se já houve troca preventiva do fluido CVT (60-80 mil km) e faça laudo cautelar completo."
    elif listing.km >= 95000:
        warn = "Quilometragem perto/acima de 100 mil km: valide revisões de correia, velas, amortecedores e histórico cautelar."
    elif region in ("santos", "baixada"):
        warn = "Veículo de região litorânea: subir no elevador para inspecionar assoalho, escapamento e longarinas contra maresia."
    else:
        warn = "Agende visita antes de subir a serra e exija laudo cautelar 100% aprovado."

    return " ".join(pro_parts), warn


def score_listing(
    listing: RawListing,
    max_price: int = DEFAULT_MAX_PRICE,
    reference_year: int | None = None,
) -> float:
    """Compute a 0.0 - 10.0 technical buyer score tailored for Santos + region."""
    score = 6.2
    suspicious_km, _ = is_suspicious_mileage(listing, reference_year=reference_year)
    below_fipe, _ = is_below_fipe_caution(listing)

    # Year freshness (up to +1.25)
    if listing.year_num >= 2024:
        score += 1.25
    elif listing.year_num >= 2021:
        score += 1.0
    elif listing.year_num >= 2019:
        score += 0.85
    elif listing.year_num >= 2017:
        score += 0.55
    elif listing.year_num >= 2015:
        score += 0.3
    elif listing.year_num >= 2013:
        score += 0.15

    # Mileage efficiency (up to +1.2; penalized if odometer looks anomalous for vehicle age)
    if suspicious_km:
        score -= 0.4
    elif 0 < listing.km <= 35000:
        score += 1.2
    elif 35000 < listing.km <= 60000:
        score += 0.9
    elif 60000 < listing.km <= 85000:
        score += 0.6
    elif 85000 < listing.km <= 110000:
        score += 0.25

    # Transmission & powertrain reliability
    is_auto = "automát" in listing.gear.lower() or "cvt" in listing.gear.lower()
    if is_auto:
        score += 0.55
    if has_timing_chain(listing):
        score += 0.55
    if has_wet_timing_belt(listing):
        score -= 0.35
    if is_psa_tu_cooling_sensitive(listing):
        score -= 0.5

    # Engine strength for Imigrantes/Anchieta highway climbs
    if re.search(r"\b(1\.5|1\.6|1\.8|2\.0|turbo|tgdi|tsi)\b", f"{listing.brand} {listing.model}".lower()):
        score += 0.4

    # Confirmed air-conditioning on budget tier & suspiciously low price caution
    if listing.has_ac is True and listing.price <= BUDGET_TIER_MAX_PRICE:
        score += 0.1
    if below_fipe:
        score -= 0.45

    # Official dealership & budget headroom
    if listing.dealer_type == "concessionaria":
        score += 0.35
    savings = max_price - listing.price
    if savings >= 8000:
        score += 0.35
    elif savings >= 4000:
        score += 0.2

    return round(min(9.8, max(5.0, score)), 1)


def rank_listings(
    raw_listings: list[RawListing],
    max_price: int = DEFAULT_MAX_PRICE,
    top_n: int = 0,
    reference_year: int | None = None,
) -> tuple[list[ScoredCar], list[dict]]:
    """Filter traps, score valid cars, and return (top_ranked, rejected_audit_log)."""
    candidates: list[ScoredCar] = []
    rejected: list[dict] = []

    for item in raw_listings:
        if item.price > max_price:
            rejected.append({"model": f"{item.brand} {item.model}", "price": item.price, "reason": "acima do teto"})
            continue

        is_trap, reason = is_mechanical_trap(item)
        if is_trap:
            rejected.append({"model": f"{item.brand} {item.model}", "price": item.price, "reason": reason, "url": item.url})
            continue

        region, distance = classify_region(item)
        chain = has_timing_chain(item)
        wet_belt = has_wet_timing_belt(item)
        suspicious_km, suspicious_reason = is_suspicious_mileage(item, reference_year=reference_year)
        body = infer_body_type(item)
        engine = infer_engine_label(item)
        numeric = score_listing(item, max_price=max_price, reference_year=reference_year)
        pro, warn = build_technical_notes(
            item,
            chain=chain,
            wet_belt=wet_belt,
            region=region,
            suspicious_km=suspicious_km,
            suspicious_reason=suspicious_reason,
        )
        gear_type = "auto" if ("automát" in item.gear.lower() or "cvt" in item.gear.lower()) else "manual"

        badge = "Automático confiável" if gear_type == "auto" else ("Seminovo econômico" if item.year_num >= 2023 else "Custo-benefício")
        if body == "SUV" and gear_type == "auto":
            badge = "SUV automático"
        elif body == "Sedã" and gear_type == "auto":
            badge = "Sedã automático"
        if suspicious_km:
            badge = "Verificar KM (suspeita)"

        candidates.append(
            ScoredCar(
                rank=0,
                isPick=False,
                region=region,
                distance=distance,
                brand=item.brand,
                model=item.model,
                year=item.year,
                yearNum=item.year_num,
                price=item.price,
                km=item.km,
                gear=item.gear,
                gearType=gear_type,
                body=body,
                color=item.color,
                engine=engine,
                hasChain=chain,
                dealerType=item.dealer_type,
                dealer=item.dealer,
                address=item.address,
                score=f"{numeric:.1f}/10",
                numericScore=numeric,
                badge=badge,
                pro=pro,
                warn=warn,
                url=item.url,
                img=item.img,
                suspiciousKm=suspicious_km,
                hasAc=item.has_ac,
                fipePrice=item.fipe_price,
            )
        )

    candidates.sort(key=lambda c: (-c.numericScore, c.suspiciousKm, c.km if c.km > 0 else 999999, c.price))
    top = candidates[:top_n] if top_n and top_n > 0 else candidates
    pick_assigned = False
    for idx, car in enumerate(top, start=1):
        car.rank = idx
        if not pick_assigned and not car.suspiciousKm:
            car.isPick = True
            car.badge = "Escolha #1 geral"
            pick_assigned = True

    return top, rejected
