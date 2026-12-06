#!/usr/bin/env python3
"""CLI entrypoint for the Santos + Region used-car tracker.

Usage:
    python run_tracker.py
    python run_tracker.py --max-price 68000 --top 28 --sync-html
    python run_tracker.py --with-browser --sync-html
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from tracker.collectors import collect_all
from tracker.config import DEFAULT_MAX_PRICE, DEFAULT_MIN_PRICE
from tracker.publisher import export_json, sync_embedded_html_data
from tracker.scorer import rank_listings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rastreador de carros usados em Santos, Baixada Santista, ABC e SP Sul."
    )
    parser.add_argument("--min-price", type=int, default=DEFAULT_MIN_PRICE, help="Preço mínimo (R$)")
    parser.add_argument("--max-price", type=int, default=DEFAULT_MAX_PRICE, help="Teto de preço (R$)")
    parser.add_argument(
        "--top",
        type=int,
        default=0,
        help="Limite de carros no ranking final (0 = incluir todos os válidos sem corte)",
    )
    parser.add_argument(
        "--with-browser",
        action="store_true",
        help="Inclui concessionárias/multimarcas SPA via Playwright headless",
    )
    parser.add_argument(
        "--sync-html",
        action="store_true",
        help="Atualiza também o snapshot embutido em index.html",
    )
    parser.add_argument("--verbose", action="store_true", help="Logs detalhados")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    base_dir = Path(__file__).resolve().parent
    logging.info(
        "Iniciando varredura (R$ %s a R$ %s | browser=%s)...",
        f"{args.min_price:,}",
        f"{args.max_price:,}",
        args.with_browser,
    )

    raw_listings = collect_all(
        min_price=args.min_price,
        max_price=args.max_price,
        with_browser=args.with_browser,
    )
    ranked, rejected = rank_listings(raw_listings, max_price=args.max_price, top_n=args.top)

    raw_path, cars_path = export_json(
        base_dir=base_dir,
        raw_listings=raw_listings,
        scored_cars=ranked,
        rejected=rejected,
        max_price=args.max_price,
    )

    if args.sync_html:
        synced = sync_embedded_html_data(
            base_dir / "index.html",
            [c.to_frontend_dict() for c in ranked],
        )
        logging.info("index.html sincronizado: %s", synced)

    print(f"\nColeta concluída: {len(raw_listings)} anúncios brutos | {len(rejected)} barrados | {len(ranked)} ranqueados")
    print(f"Arquivos gerados: {raw_path.name}, {cars_path.name}\n")
    for car in ranked[:10]:
        flag = " [KM SUSPEITA]" if car.suspiciousKm else ""
        print(
            f"  #{car.rank:02d} | {car.score} | R$ {car.price:6,} | {car.year:9} | "
            f"{car.km:7,} km | {car.gear:14} | {car.brand} {car.model[:32]} ({car.distance}){flag}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
