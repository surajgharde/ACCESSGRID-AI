#!/usr/bin/env python
"""Load the deterministic synthetic demo pedestrian graph."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.db.session import dispose_engine, get_session_factory  # noqa: E402
from app.geo.demo_graph import load_demo_graph  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description="Load the synthetic demo pedestrian graph")
    parser.add_argument("--city-code", default=get_settings().default_city_code)
    args = parser.parse_args()
    logging.basicConfig(level="INFO")
    factory = get_session_factory()
    async with factory() as db:
        result = await load_demo_graph(db, city_code=args.city_code)
    print(result)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
