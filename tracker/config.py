"""Configuration, regional boundaries, and mechanical audit rules."""

from __future__ import annotations

DEFAULT_MIN_PRICE = 38000
DEFAULT_MAX_PRICE = 68000
DEFAULT_MIN_YEAR = 2013
DEFAULT_MAX_KM = 150000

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
    "imotion",
    "easytronic",
    "automatizado",
    "semi-automático",
    "semi-automatico",
    "fever fr250",
    "ducati",
    "triumph",
    "harley",
    "cb 650",
    "multistrada",
    "monster 937",
    "tiger 900",
    "iron 883",
    "road glide",
    "saveiro",
    "strada",
    "fiorino",
    "doblo",
    "doblò",
    "kombi",
    "fusca",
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
    "kwid",
    "mobi",
    "uno",
)

# Known timing-chain engines (lower preventive risk than dry/wet timing belts).
TIMING_CHAIN_PATTERNS = (
    ("hyundai", "hb20"),
    ("nissan", "versa"),
    ("nissan", "march"),
    ("nissan", "sentra"),
    ("nissan", "kicks"),
    ("honda", "city"),
    ("honda", "fit"),
    ("honda", "civic"),
    ("toyota", "corolla"),
    ("toyota", "etios"),
    ("toyota", "yaris"),
    ("fiat", "argo"),
    ("fiat", "cronos"),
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
    "saúde": ("abc_sp", "SP Sul (48 min Anchieta)"),
    "indianópolis": ("abc_sp", "SP Sul (55 min Imigrantes)"),
    "indianopolis": ("abc_sp", "SP Sul (55 min Imigrantes)"),
    "regente feijó": ("abc_sp", "SP (55 min Anchieta)"),
    "butantã": ("abc_sp", "SP (65 min)"),
    "são paulo": ("abc_sp", "SP Sul (55 min Imigrantes)"),
}
