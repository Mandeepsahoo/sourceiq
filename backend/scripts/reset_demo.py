from __future__ import annotations

import argparse
import json

from .generate_demo_data import (
    build_line_items,
    calculate_historical_rates,
    seed_reference_data,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Reset the configured SQLite database to the buyer-side pre-response "
            "demo state. This does not delete source documents or ground truth."
        )
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required confirmation; all database tables will be recreated.",
    )
    args = parser.parse_args()
    if not args.confirm:
        parser.error("Database reset is destructive. Re-run with --confirm.")

    items = build_line_items()
    rates = calculate_historical_rates(items)
    result = seed_reference_data(items, rates, reset=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
