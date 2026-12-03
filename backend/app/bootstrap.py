"""First-run operational bootstrap for non-demo deployments.

Production never runs the synthetic demo seed.  These commands create the
minimum real configuration an operator must supply explicitly:

* one platform administrator account;
* one city boundary, a citywide ward/jurisdiction and generic department
  routing records.

No synthetic issues, users or demo flags are created here.  The operator is
responsible for the accuracy of the city boundary and department structure.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import sys

from pydantic import EmailStr, TypeAdapter
from shapely import wkt as shapely_wkt
from shapely.geometry import Point
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError
from app.core.security import hash_password, validate_password_policy
from app.db.session import dispose_engine, get_session_factory
from app.models.enums import RoleCode
from app.models.government import City, Department, DepartmentIssueRule, Jurisdiction, Ward
from app.models.identity import Role, User, UserRole
from app.services.auth import bootstrap_roles

EMAIL_ADAPTER = TypeAdapter(EmailStr)

DEPARTMENT_DEFINITIONS = [
    ("ROADS", "Roads"),
    ("PEDESTRIAN", "Pedestrian Infrastructure"),
    ("SANITATION", "Sanitation"),
    ("DRAINAGE", "Water and Drainage"),
    ("PUBLIC_INFRA", "Public Infrastructure"),
]

CATEGORY_DEPARTMENTS = [
    ("ROAD", "ROADS"),
    ("PEDESTRIAN", "PEDESTRIAN"),
    ("SANITATION", "SANITATION"),
    ("WATER_AND_DRAINAGE", "DRAINAGE"),
    ("PUBLIC_INFRASTRUCTURE", "PUBLIC_INFRA"),
]


def _normalise_boundary(boundary_wkt: str, center_lat: float, center_lon: float) -> str:
    raw = boundary_wkt.strip()
    if not raw:
        raise ValueError("A city boundary WKT polygon is required")
    body = raw.split(";", 1)[1] if raw.upper().startswith("SRID=") else raw
    try:
        polygon = shapely_wkt.loads(body)
    except Exception as exc:  # shapely raises several parse errors
        raise ValueError("City boundary is not valid WKT") from exc
    if polygon.geom_type != "Polygon":
        raise ValueError("City boundary must be a POLYGON in EPSG:4326")
    if polygon.is_empty or not polygon.is_valid:
        raise ValueError("City boundary polygon is empty or invalid")
    if not polygon.covers(Point(center_lon, center_lat)):
        raise ValueError("City centre must be inside the supplied boundary polygon")
    return f"SRID=4326;{polygon.wkt}"


async def ensure_platform_admin(
    *,
    email: str,
    password: str,
    full_name: str,
    reset_password: bool = False,
) -> dict:
    settings = get_settings()
    normalized_email = str(EMAIL_ADAPTER.validate_python(email.strip().lower()))
    validate_password_policy(password, settings.password_min_length)
    factory = get_session_factory()
    async with factory() as db:
        await bootstrap_roles(db)
        user = await db.scalar(select(User).where(User.email == normalized_email))
        created = user is None
        if user is None:
            user = User(
                email=normalized_email,
                password_hash=hash_password(password),
                full_name=full_name.strip(),
                is_active=True,
                is_demo=False,
            )
            db.add(user)
            await db.flush()
        else:
            if user.is_demo:
                raise ConflictError(
                    "Refusing to grant platform administration to a demo account",
                    code="DEMO_ACCOUNT_NOT_ELIGIBLE",
                )
            if reset_password:
                user.password_hash = hash_password(password)
            user.is_active = True
            if not user.full_name:
                user.full_name = full_name.strip()
        role = await db.scalar(select(Role).where(Role.code == RoleCode.PLATFORM_ADMIN.value))
        if role is None:
            raise RuntimeError("PLATFORM_ADMIN role was not bootstrapped")
        existing_link = await db.scalar(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
        )
        granted = False
        if existing_link is None:
            db.add(UserRole(user_id=user.id, role_id=role.id))
            granted = True
        await db.commit()
        await db.refresh(user)
        return {
            "user_id": str(user.id),
            "email": user.email,
            "created": created,
            "platform_admin_granted": granted,
            "password_reset": bool(reset_password and not created),
        }


async def configure_city(
    *,
    code: str,
    name: str,
    state: str,
    country: str,
    boundary_wkt: str,
    center_lat: float,
    center_lon: float,
    timezone: str = "Asia/Kolkata",
) -> dict:
    normalized_code = code.strip().upper()
    if not normalized_code or len(normalized_code) > 24:
        raise ValueError("City code must be 1-24 characters")
    if not name.strip():
        raise ValueError("City name is required")
    boundary = _normalise_boundary(boundary_wkt, center_lat, center_lon)
    factory = get_session_factory()
    async with factory() as db:
        await bootstrap_roles(db)
        city = await db.scalar(select(City).where(City.code == normalized_code))
        city_created = city is None
        if city is None:
            city = City(
                name=name.strip(),
                state=state.strip() or "Unknown",
                country=country.strip() or "India",
                code=normalized_code,
                boundary=boundary,
                center_lat=center_lat,
                center_lon=center_lon,
                timezone=timezone.strip() or "Asia/Kolkata",
                is_demo=False,
                attributes={
                    "configured_by": "app.bootstrap",
                    "notice": "Boundary and department routing supplied by the operator.",
                },
            )
            db.add(city)
            await db.flush()
        else:
            if city.is_demo:
                raise ConflictError(
                    "Refusing to mix production configuration into a demo city",
                    code="DEMO_CITY_NOT_ELIGIBLE",
                )

        ward = await db.scalar(
            select(Ward).where(Ward.city_id == city.id, Ward.code == "CITYWIDE")
        )
        ward_created = ward is None
        if ward is None:
            ward = Ward(
                city_id=city.id,
                name=f"{city.name} citywide",
                code="CITYWIDE",
                boundary=boundary,
                is_demo=False,
                attributes={"configured_by": "app.bootstrap"},
            )
            db.add(ward)
            await db.flush()

        jurisdiction = await db.scalar(
            select(Jurisdiction).where(
                Jurisdiction.city_id == city.id, Jurisdiction.code == "CITYWIDE-J"
            )
        )
        jurisdiction_created = jurisdiction is None
        if jurisdiction is None:
            jurisdiction = Jurisdiction(
                city_id=city.id,
                ward_id=ward.id,
                name=f"{city.name} citywide jurisdiction",
                code="CITYWIDE-J",
                boundary=boundary,
                is_demo=False,
                attributes={"configured_by": "app.bootstrap"},
            )
            db.add(jurisdiction)
            await db.flush()

        departments: dict[str, Department] = {}
        departments_created = 0
        for department_code, department_name in DEPARTMENT_DEFINITIONS:
            department = await db.scalar(
                select(Department).where(
                    Department.city_id == city.id, Department.code == department_code
                )
            )
            if department is None:
                department = Department(
                    city_id=city.id,
                    name=department_name,
                    code=department_code,
                    description="Configured during first-run bootstrap.",
                    contact_note=(
                        "Operator-configured routing contact. Verify against the "
                        "official municipal structure before real use."
                    ),
                    is_active=True,
                    is_demo=False,
                    attributes={"configured_by": "app.bootstrap"},
                )
                db.add(department)
                await db.flush()
                departments_created += 1
            departments[department_code] = department

        rules_created = 0
        for category, department_code in CATEGORY_DEPARTMENTS:
            existing_rule = await db.scalar(
                select(DepartmentIssueRule).where(
                    DepartmentIssueRule.city_id == city.id,
                    DepartmentIssueRule.jurisdiction_id.is_(None),
                    DepartmentIssueRule.category == category,
                    DepartmentIssueRule.department_id == departments[department_code].id,
                )
            )
            if existing_rule is None:
                db.add(
                    DepartmentIssueRule(
                        city_id=city.id,
                        jurisdiction_id=None,
                        department_id=departments[department_code].id,
                        category=category,
                        is_active=True,
                        priority=100,
                        source_note=(
                            "First-run bootstrap default. Verify department routing "
                            "against official municipal responsibilities."
                        ),
                    )
                )
                rules_created += 1
        await db.commit()
        return {
            "city_id": str(city.id),
            "city_code": city.code,
            "city_created": city_created,
            "ward_created": ward_created,
            "jurisdiction_created": jurisdiction_created,
            "departments_created": departments_created,
            "routing_rules_created": rules_created,
        }


def _resolve_password(args: argparse.Namespace) -> str:
    if args.password:
        return args.password
    env_password = os.environ.get(args.password_env, "")
    if env_password:
        return env_password
    if sys.stdin.isatty():
        return getpass.getpass("Platform admin password: ")
    raise ValueError(
        f"Provide --password or set {args.password_env}; no interactive terminal is available"
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.bootstrap",
        description="First-run configuration for a non-demo ACCESSGRID deployment.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    admin = sub.add_parser("create-admin", help="Create or promote a platform administrator")
    admin.add_argument("--email", required=True)
    admin.add_argument("--full-name", default="Platform Administrator")
    admin.add_argument("--password", default="")
    admin.add_argument("--password-env", default="BOOTSTRAP_ADMIN_PASSWORD")
    admin.add_argument("--reset-password", action="store_true")

    city = sub.add_parser("init-city", help="Configure one city boundary and routing defaults")
    city.add_argument("--code", required=True)
    city.add_argument("--name", required=True)
    city.add_argument("--state", default="Unknown")
    city.add_argument("--country", default="India")
    city.add_argument("--timezone", default="Asia/Kolkata")
    city.add_argument("--center-lat", type=float, required=True)
    city.add_argument("--center-lon", type=float, required=True)
    city.add_argument(
        "--boundary-wkt",
        required=True,
        help="EPSG:4326 POLYGON WKT, with or without the SRID=4326; prefix",
    )
    return parser


async def _run(args: argparse.Namespace) -> dict:
    if args.command == "create-admin":
        return await ensure_platform_admin(
            email=args.email,
            password=_resolve_password(args),
            full_name=args.full_name,
            reset_password=args.reset_password,
        )
    if args.command == "init-city":
        return await configure_city(
            code=args.code,
            name=args.name,
            state=args.state,
            country=args.country,
            boundary_wkt=args.boundary_wkt,
            center_lat=args.center_lat,
            center_lon=args.center_lon,
            timezone=args.timezone,
        )
    raise ValueError(f"Unknown command {args.command}")


async def _main(args: argparse.Namespace) -> dict:
    try:
        return await _run(args)
    finally:
        await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = asyncio.run(_main(args))
    except (AppError, ValueError, RuntimeError) as exc:
        print(f"bootstrap failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
