"""Public inventory collectors for Santos, Baixada Santista, and ABC/SP dealerships.

Each collector uses standard public HTTP requests (or optional headless Playwright
for JS-rendered dealership catalogs) and skips immediately if a site returns
HTTP 403 or an anti-bot/CAPTCHA challenge.
"""

from __future__ import annotations

import json
import logging
import re
import ssl
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from bs4 import BeautifulSoup

from .config import (
    BLOCK_MARKERS,
    BUDGET_TIER_MAX_PRICE,
    BUDGET_TIER_MIN_YEAR,
    DEFAULT_MAX_KM,
    HARD_REJECT_KEYWORDS,
    HTTP_HEADERS,
    NAPISTA_CITIES,
    NAPISTA_TARGET_MODELS,
    REJECTED_DEALERS,
)
from .models import RawListing

logger = logging.getLogger(__name__)
SSL_CTX = ssl.create_default_context()


def fetch_html(url: str, timeout: int = 20) -> str | None:
    """Fetch public HTML; return None if blocked by anti-bot/403 or unreachable."""
    req = urllib.request.Request(url, headers=HTTP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        logger.warning("Skipping %s (%s)", url, exc)
        return None

    low = body.lower()
    if any(marker in low for marker in BLOCK_MARKERS):
        logger.info("Anti-bot gate detected on %s; skipping respectfully.", url)
        return None
    return body


def parse_price(text: str) -> int | None:
    matches = re.findall(r"R\$\s*([\d\.]+)(?:,\d{2})?", text)
    if not matches:
        return None
    try:
        return int(matches[-1].replace(".", ""))
    except ValueError:
        return None


def parse_km(text: str) -> int:
    m = re.search(r"([\d\.]+)\s*km", text, re.I)
    if not m:
        return 0
    try:
        return int(m.group(1).replace(".", ""))
    except ValueError:
        return 0


def parse_year(text: str) -> tuple[str, int]:
    m_pair = re.search(r"(19[6-9]\d|20[0-2]\d)\s*/\s*(19[6-9]\d|20[0-2]\d)", text)
    if m_pair:
        return f"{m_pair.group(1)}/{m_pair.group(2)}", int(m_pair.group(2))
    m_single = re.search(r"\b(19[6-9]\d|20[0-2]\d)\b", text)
    if m_single:
        yr = int(m_single.group(1))
        return f"{yr}/{yr}", yr
    return "Consultar", 0


def infer_gear(text: str) -> str:
    low = text.lower()
    if "automatizado" in low or "dualogic" in low or "i-motion" in low or "powershift" in low or "easy'r" in low:
        return "Automatizado"
    if "cvt" in low or "xtronic" in low or "x-tronic" in low:
        return "CVT Automático"
    if "eat6" in low or "at6" in low or "6 marchas" in low:
        return "Automático 6M"
    if "automático" in low or "automatico" in low or re.search(r"\baut\.?\b", low):
        return "Automático"
    return "Manual 5M"


def collect_grupo_comeri(min_price: int, max_price: int, max_pages: int = 14) -> list[RawListing]:
    """Collect live listings from Grupo Comeri (official VW/Nissan/Omoda dealerships)."""
    items: list[RawListing] = []
    seen_urls: set[str] = set()

    for page in range(1, max_pages + 1):
        url = (
            f"https://www.grupocomeri.com.br/estoque/seminovos"
            f"?priceMin={min_price}&priceMax={max_price}&page={page}"
        )
        html = fetch_html(url)
        if not html:
            break

        soup = BeautifulSoup(html, "html.parser")
        page_count = 0

        for anchor in soup.find_all("a", href=re.compile(r"/estoque/seminovos/[^?]+")):
            href = anchor["href"]
            full_url = href if href.startswith("http") else f"https://www.grupocomeri.com.br{href}"
            if full_url in seen_urls:
                continue

            card = anchor
            for _ in range(5):
                if card.parent and ("R$" not in card.get_text() or len(card.get_text(strip=True)) < 50):
                    card = card.parent

            parts = [p.strip() for p in card.get_text("|", strip=True).split("|") if p.strip()]
            joined = " | ".join(parts)
            price = parse_price(joined)
            if not price or not (min_price <= price <= max_price):
                continue

            seen_urls.add(full_url)
            page_count += 1

            # Typical Comeri card tokens: Compartilhar | BRAND | MODEL | KM | YEAR | FUEL | STORE | PRICE
            clean = [p for p in parts if p not in ("Compartilhar", "Mais detalhes do veículo", "Mais detalhes")]
            brand = clean[0].title() if len(clean) >= 2 else "Consultar"
            model = clean[1] if len(clean) >= 2 else joined[:60]
            year_str, year_num = parse_year(joined)
            km = parse_km(joined)

            store_match = re.search(r"(Comeri [^|]+)", joined)
            store = store_match.group(1).strip() if store_match else "Grupo Comeri"
            city = store.split()[-1] if store else "Santos"
            for candidate in ("Santos", "Guarujá", "Praia Grande", "Peruíbe", "Itanhaém", "São Vicente"):
                if candidate.lower() in store.lower():
                    city = candidate
                    break

            img_el = card.find("img")
            img_src = (img_el.get("data-src") or img_el.get("src") or "") if img_el else ""

            items.append(
                RawListing(
                    source="Grupo Comeri",
                    dealer=store,
                    dealer_type="concessionaria",
                    city=city,
                    address=f"{store} - {city}, SP",
                    brand=brand,
                    model=model,
                    year=year_str,
                    year_num=year_num,
                    price=price,
                    km=km,
                    gear=infer_gear(f"{model} {joined}"),
                    color="Consultar",
                    url=full_url,
                    img=img_src,
                    raw_text=joined[:260],
                )
            )

        if page_count == 0:
            break

    logger.info("Grupo Comeri: %d listings collected", len(items))
    return items


def collect_vila_dos_carros(min_price: int, max_price: int) -> list[RawListing]:
    """Collect live listings from Vila dos Carros auto malls (Santos + Praia Grande)."""
    items: list[RawListing] = []
    seen_urls: set[str] = set()
    locations = [("1", "Santos", "Av. Washington Luís, 238 - Vila Mathias, Santos"), ("2", "Praia Grande", "Av. Pres. Kennedy, 3113 - Aviação, Praia Grande")]

    for loc_id, city, default_addr in locations:
        for page in range(1, 9):
            url = (
                f"https://viladoscarros.com.br/listing-result"
                f"?location[]={loc_id}&orders=price_asc&order=price_asc&page={page}"
            )
            html = fetch_html(url)
            if not html:
                break

            soup = BeautifulSoup(html, "html.parser")
            max_seen = 0
            found_any = 0

            for anchor in soup.find_all("a", href=re.compile(r"/veiculo/\d+/")):
                href = anchor["href"]
                full_url = href if href.startswith("http") else f"https://viladoscarros.com.br{href}"
                if full_url in seen_urls:
                    continue

                card = anchor
                for _ in range(5):
                    if card.parent and ("R$" not in card.get_text() or len(card.get_text(strip=True)) < 40):
                        card = card.parent

                parts = [p.strip() for p in card.get_text("|", strip=True).split("|") if p.strip()]
                joined = " | ".join(parts)
                price = parse_price(joined)
                if not price:
                    continue

                seen_urls.add(full_url)
                found_any += 1
                max_seen = max(max_seen, price)
                if not (min_price <= price <= max_price):
                    continue

                # Extract brand/model/store cleanly from card text
                clean = [p for p in parts if p not in ("Destaque", "Usado", "⇄", "A partir de")]
                brand = clean[0].title() if clean else "Consultar"
                title = clean[1] if len(clean) > 1 else brand
                model = re.sub(rf"^{re.escape(brand)}\s+", "", title, flags=re.I).strip() or title
                dealer = clean[2] if len(clean) > 2 else f"Vila dos Carros {city}"
                year_str, year_num = parse_year(joined)
                km = parse_km(joined)

                img_el = card.find("img")
                img_src = (img_el.get("data-src") or img_el.get("src") or "") if img_el else ""

                items.append(
                    RawListing(
                        source=f"Vila dos Carros ({city})",
                        dealer=dealer,
                        dealer_type="multimarcas",
                        city=city,
                        address=default_addr,
                        brand=brand,
                        model=model,
                        year=year_str,
                        year_num=year_num,
                        price=price,
                        km=km,
                        gear=infer_gear(joined),
                        color="Consultar",
                        url=full_url,
                        img=img_src,
                        raw_text=joined[:260],
                    )
                )

            if found_any == 0 or max_seen > max_price + 4000:
                break

    logger.info("Vila dos Carros: %d listings collected", len(items))
    return items


def collect_boqueirao_veiculos(min_price: int, max_price: int) -> list[RawListing]:
    """Collect live listings from Boqueirão Veículos (Av. Conselheiro Nébias, 552, Santos)."""
    html = fetch_html("https://www.boqueiraoveiculos.com.br/")
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    items: list[RawListing] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=re.compile(r"/estoque/")):
        href = anchor["href"]
        full_url = href if href.startswith("http") else f"https://www.boqueiraoveiculos.com.br{href}"
        if full_url in seen_urls:
            continue

        card = anchor
        for _ in range(4):
            if card.parent and "R$" not in card.get_text():
                card = card.parent

        parts = [p.strip() for p in card.get_text("|", strip=True).split("|") if p.strip()]
        joined = " | ".join(parts)
        price = parse_price(joined)
        if not price or not (min_price <= price <= max_price):
            continue

        seen_urls.add(full_url)
        clean = [p for p in parts if p not in ("Fale com um consultor", "Ver mais")]
        brand = clean[0].title() if clean else "Consultar"
        year_str, year_num = parse_year(joined)
        model = clean[2] if len(clean) > 2 else joined[:50]
        km = 0
        for token in clean:
            if re.fullmatch(r"\d{4,6}", token) and not (1990 <= int(token) <= 2027):
                km = int(token)
                break

        img_el = card.find("img")
        img_src = (img_el.get("src") or "") if img_el else ""

        items.append(
            RawListing(
                source="Boqueirão Veículos",
                dealer="Boqueirão Veículos",
                dealer_type="multimarcas",
                city="Santos",
                address="Av. Conselheiro Nébias, 552 - Boqueirão, Santos",
                brand=brand,
                model=model,
                year=year_str,
                year_num=year_num,
                price=price,
                km=km,
                gear=infer_gear(f"{model} {joined}"),
                color="Consultar",
                url=full_url,
                img=img_src,
                raw_text=joined[:260],
            )
        )

    logger.info("Boqueirão Veículos: %d listings collected", len(items))
    return items


def collect_prestes_multimarcas(min_price: int, max_price: int) -> list[RawListing]:
    """Collect live listings from Prestes Multimarcas (Marapé, Santos)."""
    html = fetch_html("https://www.prestesmultimarcas.com.br/search")
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    items: list[RawListing] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=re.compile(r"/carros/usado/")):
        href = anchor["href"]
        full_url = href if href.startswith("http") else f"https://www.prestesmultimarcas.com.br{href}"
        if full_url in seen_urls:
            continue

        card = anchor
        for _ in range(4):
            if card.parent and "R$" not in card.get_text():
                card = card.parent

        parts = [p.strip() for p in card.get_text("|", strip=True).split("|") if p.strip()]
        joined = " | ".join(parts)
        price = parse_price(joined)
        if not price or not (min_price <= price <= max_price):
            continue

        seen_urls.add(full_url)
        brand = parts[0].title() if parts else "Consultar"
        model = parts[1] if len(parts) > 1 else joined[:50]
        year_str, year_num = parse_year(joined)
        km = parse_km(joined)
        img_el = card.find("img")
        img_src = (img_el.get("data-src") or img_el.get("src") or "") if img_el else ""

        items.append(
            RawListing(
                source="Prestes Multimarcas",
                dealer="Prestes Multimarcas",
                dealer_type="multimarcas",
                city="Santos",
                address="Av. Senador Pinheiro Machado, 450 - Marapé, Santos",
                brand=brand,
                model=model,
                year=year_str,
                year_num=year_num,
                price=price,
                km=km,
                gear=infer_gear(joined),
                color="Consultar",
                url=full_url,
                img=img_src,
                raw_text=joined[:260],
            )
        )

    logger.info("Prestes Multimarcas: %d listings collected", len(items))
    return items


def _extract_next_data(html: str) -> dict | None:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def _detect_ac_from_equipments(equipments: list, description: str) -> bool | None:
    eq_names = [
        str(e.get("name", e) if isinstance(e, dict) else e).strip().lower()
        for e in equipments
    ]
    eq_joined = " ".join(eq_names)
    desc_low = description.lower()

    if any(k in eq_joined for k in ("ar condicionado", "ar-condicionado", "ar digital")):
        return True
    if re.search(r"ar[- ]?condicionado|ar gelando|\bcompleto\b", desc_low):
        return True
    if re.search(r"\bsem ar\b|\bb[áa]sico\b", desc_low):
        return False
    if len(eq_names) >= 2:
        return False
    return None


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in ("name", "label", "value", "code", "description"):
            if value.get(key):
                return str(value[key]).strip()
        return ""
    return str(value).strip()


def _napista_gear_label(transmission_type: object, fallback_text: str) -> str:
    t = _as_text(transmission_type).upper()
    low = fallback_text.lower()
    if any(k in low for k in ("automatizado", "dualogic", "i-motion", "i motion", "powershift", "easy'r", "easytronic")):
        return "Automatizado"
    if "cvt" in low or "xtronic" in low or "CVT" in t:
        return "CVT Automático"
    if any(k in t for k in ("AUTOMATIC", "AUTOMATICO", "AUTOMÁTICO")):
        return "Automático"
    if "MANUAL" in t:
        return "Manual 5M"
    return infer_gear(fallback_text)


def _passes_napista_prefilter(offer: dict, min_price: int, max_price: int) -> bool:
    price = offer.get("price") or 0
    if not (min_price <= price <= min(max_price, BUDGET_TIER_MAX_PRICE)):
        return False
    model_year = offer.get("modelYear") or 0
    if model_year and model_year < BUDGET_TIER_MIN_YEAR:
        return False
    km = offer.get("mileage") or 0
    if km > DEFAULT_MAX_KM or km == 1:
        return False
    seller = (offer.get("seller") or "").lower()
    if any(bad in seller for bad in REJECTED_DEALERS):
        return False
    title_low = f"{offer.get('makeName', '')} {offer.get('versionName', '')}".lower()
    if any(bad in title_low for bad in HARD_REJECT_KEYWORDS if len(bad.strip()) > 4):
        return False
    if re.search(r"\b(uno|mobi|kwid|bva|al4)\b", title_low):
        return False
    return True


def _fetch_napista_detail(offer_stub: dict) -> RawListing | None:
    oid = offer_stub.get("id")
    if not oid:
        return None
    url = f"https://napista.com.br/anuncios/{oid}"
    html = fetch_html(url, timeout=14)
    if not html:
        return None
    data = _extract_next_data(html)
    if not data:
        return None

    try:
        root = data.get("props", {}).get("pageProps", {}).get("offer") or {}
        o = root.get("offer") or {}
        md = root.get("modelDetails") or {}
        pd = root.get("pricingDetails") or {}
        sl = root.get("seller") or {}

        price = int(o.get("price") or offer_stub.get("price") or 0)
        if price <= 0:
            return None

        mfg = int(o.get("manufacturedYear") or offer_stub.get("manufacturedYear") or 0)
        mod = int(o.get("modelYear") or offer_stub.get("modelYear") or mfg or 0)
        year_str = f"{mfg}/{mod}" if mfg and mod else (f"{mod}/{mod}" if mod else "Consultar")
        year_num = mod
        km = int(o.get("mileage") or offer_stub.get("mileage") or 0)

        brand = (_as_text(md.get("make")) or _as_text(o.get("makeName")) or _as_text(offer_stub.get("makeName")) or "Consultar").title()
        model_base = _as_text(md.get("model")) or _as_text(o.get("modelName")) or _as_text(offer_stub.get("modelName"))
        version = _as_text(md.get("version")) or _as_text(o.get("compVersionName")) or _as_text(offer_stub.get("versionName"))
        if model_base and model_base.lower() not in version.lower():
            model = f"{model_base} {version}".strip()
        else:
            model = re.sub(rf"^{re.escape(brand)}\s+", "", version, flags=re.I).strip() or version

        loc = sl.get("location") or o.get("location") or offer_stub.get("location") or {}
        city = (_as_text(loc.get("city")) or _as_text(offer_stub.get("_query_city")) or "Santos").title()
        neighborhood = _as_text(loc.get("neighborhood")).title()
        street = _as_text(loc.get("street")).title()
        addr_parts = [p for p in (street, neighborhood, city) if p]
        address = " - ".join(addr_parts) if addr_parts else f"{city}, SP"

        dealer = _as_text(sl.get("name")) or _as_text(o.get("seller")) or _as_text(offer_stub.get("seller")) or "Multimarcas"
        description = _as_text(o.get("description")).replace("\n", " ").strip()
        equipments = o.get("equipments") or []
        has_ac = _detect_ac_from_equipments(equipments, description)

        transmission_raw = o.get("transmissionType") or md.get("transmissionType") or ""
        gear = _napista_gear_label(transmission_raw, f"{model} {description[:220]}")

        photos = o.get("photos") or offer_stub.get("photos") or []
        img = ""
        if photos and isinstance(photos[0], dict):
            img = photos[0].get("url") or photos[0].get("externalUrl") or ""

        fipe_price = int(pd.get("fipePrice") or o.get("fipePrice") or 0)
        doors_raw = _as_text(o.get("doors")) or _as_text(md.get("numberOfDoors"))
        doors_match = re.search(r"\d+", doors_raw)
        doors = int(doors_match.group(0)) if doors_match else 0

        return RawListing(
            source="NaPista",
            dealer=dealer,
            dealer_type="multimarcas",
            city=city,
            address=address,
            brand=brand,
            model=model,
            year=year_str,
            year_num=year_num,
            price=price,
            km=km,
            gear=gear,
            color=(_as_text(o.get("color")) or "Consultar").title(),
            url=url,
            img=img,
            raw_text=f"{brand} {model} {year_str} {gear} {dealer} {city}",
            description=description[:700],
            has_ac=has_ac,
            fipe_price=fipe_price,
            doors=doors,
        )
    except Exception as exc:
        logger.warning("Skipping NaPista detail %s (%s)", oid, exc)
        return None


def collect_napista(min_price: int, max_price: int) -> list[RawListing]:
    """Collect budget-tier (<= R$ 38k) live listings from NaPista across Baixada Santista & ABC."""
    if min_price > BUDGET_TIER_MAX_PRICE:
        return []

    search_jobs: list[tuple[str, str]] = []
    for city_label, city_slug in NAPISTA_CITIES:
        search_jobs.append((city_label, f"https://napista.com.br/busca/carro-ate-38-mil-em-{city_slug}/"))
        if city_slug in ("praia-grande-sp", "diadema-sp", "sao-bernardo-do-campo-sp", "santo-andre-sp", "sao-caetano-do-sul-sp"):
            search_jobs.append((city_label, f"https://napista.com.br/busca/carro-ate-35-mil-em-{city_slug}/"))

    target_cities = (
        ("Praia Grande", "praia-grande-sp"),
        ("Diadema", "diadema-sp"),
        ("São Bernardo do Campo", "sao-bernardo-do-campo-sp"),
        ("Santo André", "santo-andre-sp"),
    )
    for model_slug in NAPISTA_TARGET_MODELS:
        for city_label, city_slug in target_cities:
            search_jobs.append((city_label, f"https://napista.com.br/busca/carro-{model_slug}-ate-38-mil-em-{city_slug}/"))

    def _fetch_search(job: tuple[str, str]) -> list[dict]:
        city_label, url = job
        html = fetch_html(url, timeout=12)
        if not html:
            return []
        data = _extract_next_data(html)
        if not data:
            return []
        offers = data.get("props", {}).get("pageProps", {}).get("searchResult", {}).get("offers") or []
        for offer in offers:
            offer["_query_city"] = city_label
        return offers

    stubs: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for batch in pool.map(_fetch_search, search_jobs):
            for offer in batch:
                oid = offer.get("id")
                if oid and oid not in stubs and _passes_napista_prefilter(offer, min_price, max_price):
                    stubs[oid] = offer

    logger.info("NaPista: %d budget candidates pre-filtered; enriching details...", len(stubs))

    items: list[RawListing] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for listing in pool.map(_fetch_napista_detail, stubs.values()):
            if listing and min_price <= listing.price <= max_price:
                items.append(listing)

    logger.info("NaPista: %d listings collected", len(items))
    return items


def _enrich_budget_http_ac(listings: list[RawListing]) -> None:
    """Confirm air-conditioning presence on <= R$ 38k non-NaPista HTTP listings."""
    targets = [
        item for item in listings
        if item.has_ac is None
        and item.price <= BUDGET_TIER_MAX_PRICE
        and item.source != "NaPista"
        and item.url.startswith("http")
        and "suzuki motos" not in item.dealer.lower()
    ]
    if not targets:
        return

    def _check_ac(item: RawListing) -> None:
        html = fetch_html(item.url, timeout=12)
        if not html:
            return
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        txt = " ".join(soup.get_text(" ", strip=True).split())
        if re.search(r"ar[- ]?condicionado", txt, re.I):
            item.has_ac = True
        else:
            item.has_ac = False

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(_check_ac, targets))


def collect_spa_dealers_playwright(min_price: int, max_price: int) -> list[RawListing]:
    """Optional headless Playwright collector for JS-rendered regional dealerships.

    Covers Reauto (Santos), 313 Multimarcas (Santos), Ponto Com (Santos),
    Auto Esporte (São Vicente), Absoluta Chevrolet (Santos/Guarujá/PG),
    and Grupo Sinal (ABC/SP Sul). Requires `pip install playwright && playwright install chromium`.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.warning("Playwright not installed; skipping JS-rendered SPA dealerships.")
        return []

    items: list[RawListing] = []
    autoconf_sites = [
        ("Reauto Veículos Santos", "multimarcas", "Santos", "Av. Affonso Penna, 58 - Boqueirão, Santos",
         f"https://www.reautoveiculos.com.br/estoque/?ordenacao=menor_preco&tipo=carros&preco_de={min_price}&preco_ate={max_price}"),
        ("313 Multimarcas Santos", "multimarcas", "Santos", "Rua Braz Cubas, 313 - Vila Mathias, Santos",
         f"https://www.313multimarcas.com.br/estoque/?ordenacao=menor_preco&tipo=carros&preco_de={min_price}&preco_ate={max_price}"),
        ("Ponto Com Automóveis Santos", "multimarcas", "Santos", "Av. Senador Feijó, 823 - Encruzilhada, Santos",
         f"https://www.pontocomautomoveis.com.br/estoque/?filtroRevenda=ponto-com-automoveis&ordenacao=menor_preco&tipo=carros&preco_de={min_price}&preco_ate={max_price}"),
        ("Auto Esporte Multimarcas São Vicente", "multimarcas", "São Vicente", "São Vicente - 10 min de Santos",
         f"https://www.autoesportemultimarcas.com.br/estoque/?ordenacao=menor_preco&tipo=carros&preco_de={min_price}&preco_ate={max_price}"),
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        for dealer, dealer_type, city, addr, url in autoconf_sites:
            try:
                page.goto(url, wait_until="networkidle", timeout=25000)
                rows = page.evaluate(
                    """() => {
                      const out = [];
                      const seen = new Set();
                      for (const a of document.querySelectorAll('a[href*="/carros/"]')) {
                        if (seen.has(a.href)) continue;
                        let card = a;
                        for (let i = 0; i < 5; i++) {
                          if (card.parentElement && !card.innerText.includes('R$')) card = card.parentElement;
                        }
                        const txt = (card.innerText || '').replace(/\\s+/g, ' ').trim();
                        if (!txt.includes('R$')) continue;
                        seen.add(a.href);
                        const img = card.querySelector('img')?.src || '';
                        out.push({ href: a.href, txt, img });
                      }
                      return out;
                    }"""
                )
                for row in rows:
                    price = parse_price(row["txt"])
                    if not price or not (min_price <= price <= max_price):
                        continue
                    year_str, year_num = parse_year(row["txt"])
                    km = parse_km(row["txt"])
                    clean_title = re.sub(r"^(Veículo Periciado|Baixa Km|Oportunidade|Garantia de 1 ano|Abaixo da Fipe|Único Dono)\s+", "", row["txt"], flags=re.I)
                    parts = clean_title.split()
                    brand = parts[0].title() if parts else "Consultar"
                    model = re.split(r"\b20\d{2}/", clean_title)[0].replace(brand, "", 1).strip() or clean_title[:55]
                    items.append(
                        RawListing(
                            source=dealer,
                            dealer=dealer,
                            dealer_type=dealer_type,
                            city=city,
                            address=addr,
                            brand=brand,
                            model=model,
                            year=year_str,
                            year_num=year_num,
                            price=price,
                            km=km,
                            gear=infer_gear(row["txt"]),
                            color="Consultar",
                            url=row["href"],
                            img=row["img"],
                            raw_text=row["txt"][:260],
                        )
                    )
            except Exception as exc:
                logger.warning("Playwright collector error on %s: %s", dealer, exc)

        # Absoluta Chevrolet (Santos, Guarujá, Praia Grande)
        try:
            abs_url = (
                "https://www.absolutachevroletsantos.com.br/seminovos"
                "#?dealershipview=true&filterconfigkey=VsrBRAdminConfigT3_BAC"
                "&conditions=Used&currentMileage=200.000&mileages=0&mileages=200000"
            )
            page.goto(abs_url, wait_until="networkidle", timeout=30000)
            for label_txt in ("ABSOLUTA (SANTOS)", "ABSOLUTA (GUARUJA)", "ABSOLUTA (PRAIA GRANDE)"):
                page.evaluate(
                    """(target) => {
                      const lbl = [...document.querySelectorAll('label')].find(el => (el.innerText || '').includes(target));
                      if (lbl) lbl.click();
                    }""",
                    label_txt,
                )
            page.wait_for_timeout(2500)
            abs_rows = page.evaluate(
                """() => {
                  const out = [];
                  for (const a of [...document.querySelectorAll('a')].filter(x => (x.innerText || '').trim() === 'Veja Mais')) {
                    let card = a;
                    for (let i = 0; i < 6; i++) {
                      if (card.parentElement && !card.innerText.includes('Loja:')) card = card.parentElement;
                    }
                    out.push({
                      txt: (card.innerText || '').replace(/\\s+/g, ' ').trim(),
                      href: a.getAttribute('href') || '',
                      img: card.querySelector('img')?.src || ''
                    });
                  }
                  return out;
                }"""
            )
            for row in abs_rows:
                price = parse_price(row["txt"])
                if not price or not (min_price <= price <= max_price):
                    continue
                year_str, year_num = parse_year(row["txt"])
                km_m = re.search(r"KM:\s*([\d\.]+)", row["txt"], re.I)
                km = int(km_m.group(1).replace(".", "")) if km_m else 0
                city = "Santos"
                addr = "Av. Senador Feijó, 343 - Vila Mathias, Santos"
                if "GUARUJA" in row["txt"]:
                    city, addr = "Guarujá", "Av. Santos Dumont, 951 - Vila Santo Antônio, Guarujá"
                elif "PRAIA GRANDE" in row["txt"]:
                    city, addr = "Praia Grande", "Praia Grande, SP"
                title = re.sub(r"^SEMINOVO\s+", "", row["txt"]).split("Exterior:")[0].strip()
                brand = "Chevrolet"
                for cand in ("Ford", "Fiat", "Hyundai", "Volkswagen", "Citroën", "Renault", "Nissan", "Honda", "Toyota"):
                    if cand.lower() in title.lower():
                        brand = cand
                        break
                href = row["href"]
                full_url = href if href.startswith("http") else f"https://www.absolutachevroletsantos.com.br{href}"
                items.append(
                    RawListing(
                        source="Absoluta Chevrolet",
                        dealer=f"Absoluta Chevrolet {city}",
                        dealer_type="concessionaria",
                        city=city,
                        address=addr,
                        brand=brand,
                        model=title,
                        year=year_str,
                        year_num=year_num,
                        price=price,
                        km=km,
                        gear=infer_gear(row["txt"]),
                        color="Consultar",
                        url=full_url,
                        img=row["img"],
                        raw_text=row["txt"][:260],
                    )
                )
        except Exception as exc:
            logger.warning("Playwright collector error on Absoluta Chevrolet: %s", exc)

        # Grupo Sinal (ABC Paulista & SP Sul - Automáticos/CVT)
        try:
            sinal_url = "https://www.gruposinal.com.br/veiculos?filter[new]=false&order[price]=asc&filter[transmission]=automatico%2Ccvt"
            page.goto(sinal_url, wait_until="networkidle", timeout=30000)
            for _ in range(3):
                page.evaluate(
                    """() => {
                      const btn = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('Carregar mais'));
                      if (btn) btn.click();
                    }"""
                )
                page.wait_for_timeout(1500)
            sinal_rows = page.evaluate(
                """() => {
                  const out = [];
                  const seen = new Set();
                  for (const a of document.querySelectorAll('a[href*="/veiculos/detalhes/"]')) {
                    if (seen.has(a.href)) continue;
                    const txt = (a.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!txt.includes('R$')) continue;
                    seen.add(a.href);
                    out.push({ href: a.href, txt, img: a.querySelector('img')?.src || '' });
                  }
                  return out;
                }"""
            )
            for row in sinal_rows:
                price = parse_price(row["txt"])
                if not price or not (min_price <= price <= max_price):
                    continue
                year_str, year_num = parse_year(row["txt"])
                km = parse_km(row["txt"])
                slug_brand = row["href"].split("/detalhes/")[-1].split("-")[0].title()
                title = re.split(r"\b20\d{2}/", row["txt"])[0].strip()
                items.append(
                    RawListing(
                        source="Grupo Sinal (ABC/SP)",
                        dealer="Grupo Sinal",
                        dealer_type="concessionaria",
                        city="São Paulo",
                        address="ABC Paulista / Corredor Imigrantes, SP",
                        brand=slug_brand,
                        model=title,
                        year=year_str,
                        year_num=year_num,
                        price=price,
                        km=km,
                        gear=infer_gear(f"{title} Automático"),
                        color="Consultar",
                        url=row["href"],
                        img=row["img"],
                        raw_text=row["txt"][:260],
                    )
                )
        except Exception as exc:
            logger.warning("Playwright collector error on Grupo Sinal: %s", exc)

        browser.close()

    logger.info("Playwright SPA dealers: %d listings collected", len(items))
    return items


HTTP_COLLECTORS: tuple[Callable[[int, int], list[RawListing]], ...] = (
    collect_grupo_comeri,
    collect_vila_dos_carros,
    collect_boqueirao_veiculos,
    collect_prestes_multimarcas,
    collect_napista,
)


def _listing_priority(item: RawListing) -> tuple[int, int, int, int]:
    """Higher tuple wins when deduplicating the same physical car across portals."""
    return (
        1 if item.dealer_type == "concessionaria" else 0,
        1 if item.source != "NaPista" else 0,
        1 if item.has_ac is True else 0,
        -item.price,
    )


def collect_all(min_price: int, max_price: int, with_browser: bool = False) -> list[RawListing]:
    """Run all enabled collectors and deduplicate by URL and physical vehicle fingerprint."""
    all_items: list[RawListing] = []
    for collector in HTTP_COLLECTORS:
        all_items.extend(collector(min_price, max_price))
    if with_browser:
        all_items.extend(collect_spa_dealers_playwright(min_price, max_price))

    _enrich_budget_http_ac(all_items)

    dedup_url: dict[str, RawListing] = {}
    for item in all_items:
        dedup_url.setdefault(item.url, item)

    # Secondary deduplication for identical physical vehicles cross-posted by multiple stores/portals.
    dedup_vehicle: dict[tuple, RawListing] = {}
    no_km_items: list[RawListing] = []
    for item in dedup_url.values():
        if item.km <= 0 or item.year_num <= 0:
            no_km_items.append(item)
            continue
        first_token = re.sub(r"[^a-z0-9]", "", (item.model.split()[0] if item.model else "").lower())
        price_bucket = round(item.price / 250)
        key = (item.brand.lower(), first_token, item.year_num, item.km, price_bucket)
        existing = dedup_vehicle.get(key)
        if not existing or _listing_priority(item) > _listing_priority(existing):
            dedup_vehicle[key] = item

    return list(dedup_vehicle.values()) + no_km_items
