"""Shared column helpers for models."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Enum as SAEnum
from sqlalchemy import Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column

from app.db.base import enum_values


def enum_column(enum_cls: type, name: str | None = None, **kwargs: Any):
    return mapped_column(
        SAEnum(
            enum_cls,
            name=name or enum_cls.__name__.lower(),
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=enum_values,
            length=64,
        ),
        **kwargs,
    )


def jsonb_column(**kwargs: Any):
    kwargs.setdefault("default", dict)
    kwargs.setdefault("server_default", text("'{}'::jsonb"))
    return mapped_column(JSONB, **kwargs)


def jsonb_list_column(**kwargs: Any):
    kwargs.setdefault("default", list)
    kwargs.setdefault("server_default", text("'[]'::jsonb"))
    return mapped_column(JSONB, **kwargs)


def gist_index(name: str, column: str) -> Index:
    return Index(name, column, postgresql_using="gist")


def hnsw_index(name: str, column: str) -> Index:
    return Index(
        name,
        column,
        postgresql_using="hnsw",
        postgresql_ops={column: "vector_cosine_ops"},
    )
