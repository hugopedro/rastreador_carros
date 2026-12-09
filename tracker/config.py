"""Configuration, regional boundaries, and mechanical audit rules."""

from __future__ import annotations

DEFAULT_MIN_PRICE = 22000
DEFAULT_MAX_PRICE = 68000
DEFAULT_MIN_YEAR = 2013
BUDGET_TIER_MAX_PRICE = 38000
BUDGET_TIER_MIN_YEAR = 2010
DEFAULT_MAX_KM = 150000

# Listings priced dramatically below FIPE trigger an audit warning (possible financing bait or auction).
BELOW_FIPE_WARNING_RATIO = 0.84
BELOW_FIPE_WARNING_MIN_DIFF = 4500

# Suspiciously low mileage thresholds (possible digit typo or odometer rollback)
SUSPICIOUS_KM_MIN_AGE_YEARS = 5
SUSPICIOUS_KM_PER_YEAR_THRESHOLD = 3000
SUSPICIOUS_KM_FLOOR = 5000
SUSPICIOUS_KM_FLOOR_MIN_AGE = 3

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
}

# Anti-bot / CAPTCHA markers: if detected, collector skips immediately without bypass.
BLOCK_MARKERS = (
    "just a moment",
    "cf-challenge",
    "challenge-platform",
    "verify you are human",
    "account-verification",
)

# Cities outside the Santos + Baixada Santista + ABC/SP Sul corridor are excluded.
EXCLUDED_CITIES = (
    "taubaté",
    "taubate",
    "campinas",
    "limeira",
    "indaiatuba",
    "americana",
    "sorocaba",
    "jundiaí",
    "jundiai",
    "barueri",
    "alphaville",
    "cotia",
    "caieiras",
    "santana",
)

# Vehicles excluded from recommendations due to chronic transmission/cost risk or non-car type.
HARD_REJECT_KEYWORDS = (
    "powershift",
    "dualogic",
    "i-motion",
    "i motion",
    "imotion",
    "easytronic",
    "automatizado",
    "semi-automático",
    "semi-automatico",
    " bva",
    "al4",
    # Motorcycles & scooters (prevent leaks when min_price < R$ 38k)
    "suzuki motos",
    "fever fr250",
    "ducati",
    "triumph",
    "harley",
    "dafra",
    "zontes",
    "yamaha",
    "royal enfield",
    "cb 650",
    "cg 160",
    "cg 150",
    "cg 125",
    "xr 300",
    "tornado",
    "nmax",
    "xmax",
    "fazer fz",
    "maxsym",
    "joyride",
    "nh 190",
    "scrambler",
    "multistrada",
    "monster 937",
    "tiger 900",
    "iron 883",
    "road glide",
    "honda pcx",
    "honda biz",
    "honda bros",
    # Commercial / utility / vintage / high-risk budget traps
    "saveiro",
    "strada",
    "fiorino",
    "courier",
    "montana",
    "partner",
    "kangoo",
    "berlingo",
    "doblo",
    "doblò",
    "kombi",
    "fusca",
    "brasilia",
    "brasília",
    "chevette",
    "santana",
    "omega",
    "vectra",
    "marea",
    "tempra",
    "fiat tipo",
    "brava",
    "stilo",
    "linea",
    "supercharger",
    # Old premium / expensive maintenance / problematic models
    "audi",
    "bmw",
    "mercedes",
    "volvo",
    "land rover",
    "chrysler",
    "santa fe",
    "captiva",
    "freemont",
    "journey",
    "pajero",
    "renegade",
    "peugeot 206",
    "peugeot 207",
    "peugeot 307",
    "xsara",
    "c4 pallas",
    "c4 hatch",
    "chery",
    "jac ",
    "lifan",
    "effa",
    "geely",
    "ssangyong",
    # Barebones subcompacts excluded by project quality bar
    "kwid",
    "mobi",
    "uno",
)

# Dealers known for advertising financing-only bait prices ("entrada + financiamento") or strict no-warranty repasse.
REJECTED_DEALERS = (
    "lions seminovos",
    "quintal dos repasses",
)

# Dealers whose below-FIPE listings require extra cash-price confirmation.
CAUTION_FINANCING_DEALERS = (
    "novaes veiculos",
    "novaes veículos",
    "niteroi automoveis",
    "niterói automóveis",
)

# Description/title markers indicating auction, salvage, or no-warranty repasse sales.
AUCTION_REPASSE_KEYWORDS = (
    "leilão",
    "leilao",
    "sinistro",
    "recuperado de",
    "chassi remarcado",
    "vendido no estado",
    "no estado e sem garantia",
    "sem garantia",
    "veículo de repasse",
    "veiculo de repasse",
    "vendido no repasse",
    "repasse sem garantia",
    "condições diferenciadas de repasse",
)

# Description markers indicating the displayed price is NOT the real cash price.
FINANCING_BAIT_KEYWORDS = (
    "valor anunciado refere-se à entrada",
    "valor anunciado refere-se a entrada",
    "refere-se à entrada mais financiamento",
    "refere-se a entrada mais financiamento",
    "valor financiado + entrada",
    "valor financiado mais entrada",
    "somado a uma pequena entrada",
    "somado à entrada",
    "acrescido de entrada",
    "sugestão de entrada",
    "sugestao de entrada",
)

# Cities queried on NaPista covering Santos, Baixada Santista, and ABC Paulista.
NAPISTA_CITIES = (
    ("Santos", "santos-sp"),
    ("São Vicente", "sao-vicente-sp"),
    ("Guarujá", "guaruja-sp"),
    ("Praia Grande", "praia-grande-sp"),
    ("Itanhaém", "itanhaem-sp"),
    ("Peruíbe", "peruibe-sp"),
    ("Diadema", "diadema-sp"),
    ("São Bernardo do Campo", "sao-bernardo-do-campo-sp"),
    ("Santo André", "santo-andre-sp"),
    ("São Caetano do Sul", "sao-caetano-do-sul-sp"),
)

# Bulletproof models queried directly on NaPista so page-1 limits in large ABC cities don't hide them.
NAPISTA_TARGET_MODELS = (
    "nissan-march",
    "nissan-versa",
    "honda-fit",
    "toyota-etios",
    "hyundai-hb20",
    "fiat-punto",
    "chevrolet-onix",
    "chevrolet-cobalt",
)

# Known timing-chain engines (lower preventive risk than dry/wet timing belts).
TIMING_CHAIN_PATTERNS = (
    ("hyundai", "hb20"),
    ("nissan", "versa"),
    ("nissan", "sentra"),
    ("nissan", "kicks"),
    ("nissan", "tiida"),
    ("nissan", "livina 1.8"),
    ("honda", "city"),
    ("honda", "fit"),
    ("honda", "civic"),
    ("toyota", "corolla"),
    ("toyota", "etios"),
    ("toyota", "yaris"),
    ("fiat", "argo"),
    ("fiat", "cronos"),
    ("fiat", "e.torq"),
    ("fiat", "essence 1.6"),
    ("citroën", "firefly"),
    ("citroen", "firefly"),
    ("renault", "sce"),
    ("renault", "duster 1.6"),
    ("renault", "sandero 1.6"),
    ("renault", "captur 1.6"),
    ("chevrolet", "tracker 1.4"),
)

REGION_DISTANCE_MAP = {
    "santos": ("santos", "Em Santos"),
    "são vicente": ("baixada", "São Vicente (10 min)"),
    "sao vicente": ("baixada", "São Vicente (10 min)"),
    "guarujá": ("baixada", "Guarujá (15 min balsa)"),
    "guaruja": ("baixada", "Guarujá (15 min balsa)"),
    "cubatão": ("baixada", "Cubatão (20 min)"),
    "cubatao": ("baixada", "Cubatão (20 min)"),
    "praia grande": ("baixada", "Praia Grande (20 min)"),
    "mongaguá": ("baixada", "Mongaguá (40 min)"),
    "itanhaém": ("baixada", "Itanhaém (50 min)"),
    "itanhaem": ("baixada", "Itanhaém (50 min)"),
    "peruíbe": ("baixada", "Peruíbe (~1h - Rede Comeri)"),
    "peruibe": ("baixada", "Peruíbe (~1h - Rede Comeri)"),
    "diadema": ("abc_sp", "Diadema ABC (40 min Imigrantes)"),
    "são bernardo": ("abc_sp", "São Bernardo ABC (40 min Imigrantes)"),
    "sao bernardo": ("abc_sp", "São Bernardo ABC (40 min Imigrantes)"),
    "santo andré": ("abc_sp", "Santo André ABC (45 min Anchieta)"),
    "santo andre": ("abc_sp", "Santo André ABC (45 min Anchieta)"),
    "são caetano": ("abc_sp", "São Caetano ABC (48 min Anchieta)"),
    "sao caetano": ("abc_sp", "São Caetano ABC (48 min Anchieta)"),
    "saúde": ("abc_sp", "SP Sul (48 min Anchieta)"),
    "indianópolis": ("abc_sp", "SP Sul (55 min Imigrantes)"),
    "indianopolis": ("abc_sp", "SP Sul (55 min Imigrantes)"),
    "regente feijó": ("abc_sp", "SP (55 min Anchieta)"),
    "butantã": ("abc_sp", "SP (65 min)"),
    "são paulo": ("abc_sp", "SP Sul (55 min Imigrantes)"),
}
