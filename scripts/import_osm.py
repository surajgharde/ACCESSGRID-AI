#!/usr/bin/env python
"""Import a bounded OpenStreetMap pedestrian network.

Example:
    cd backend
    python ../scripts/import_osm.py --bbox 73.78,18.46,73.90,18.56 --network walk
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.db.session import dispose_engine, get_session_factory  # noqa: E402
from app.geo.osm_import import import_osm_network  # noqa: E402


async def main() -> None:
    parser = argparse.ArgumentParser(description="Import OSM pedestrian data into PostGIS")
    parser.add_argument("--bbox", default=get_settings().osm_pilot_bbox, help="min_lon,min_lat,max_lon,max_lat")
    parser.add_argument("--network", default=get_settings().osm_network_type)
    parser.add_argument("--city-code", default=get_settings().default_city_code)
    args = parser.parse_args()
    parts = [float(value) for value in args.bbox.split(",")]
    if len(parts) != 4:
        raise SystemExit("bbox must contain four comma-separated numbers")
    bbox = (parts[0], parts[1], parts[2], parts[3])
    logging.basicConfig(level="INFO")
    factory = get_session_factory()
    async with factory() as db:
        result = await import_osm_network(
            db,
            bbox=bbox,
            network_type=args.network,
            city_code=args.city_code,
        )
    print(result)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
