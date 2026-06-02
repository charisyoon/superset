# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
"""Compatibility layer for marshmallow 4.x with Flask-AppBuilder.

Flask-AppBuilder auto-generates marshmallow-sqlalchemy schemas using
``Meta.fields`` to list column names (including foreign keys). In marshmallow 3
this triggered implicit field creation. Marshmallow 4 removed implicit field
creation, so ``_init_fields`` raises ``KeyError`` for FK columns that
marshmallow-sqlalchemy filters out (``include_fk`` defaults to ``False``).

This module patches ``marshmallow.Schema._init_fields`` to auto-generate
missing FK fields via the model's column inspection, allowing
Flask-AppBuilder's schema factory to keep working unchanged.
"""

from __future__ import annotations

import logging
from typing import Any

from marshmallow import fields as ma_fields, Schema

logger = logging.getLogger(__name__)

_original_init_fields = Schema._init_fields


def _patched_init_fields(self: Schema) -> None:
    """Wrapper around ``Schema._init_fields`` that auto-adds missing FK fields."""
    try:
        _original_init_fields(self)
    except (KeyError, ValueError) as exc:
        missing_key = _extract_missing_key(exc)
        if missing_key is None:
            raise

        _add_missing_field(self, missing_key)
        # Retry – there may be more than one missing field
        _patched_init_fields(self)


def _extract_missing_key(exc: Exception) -> str | None:
    """Return the field name from a KeyError/ValueError raised by _init_fields."""
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    if isinstance(exc, ValueError):
        msg = str(exc)
        if "Invalid fields for" in msg:
            # Parse "Invalid fields for <Schema>: {'field_name'}."
            try:
                set_str = msg.split(": ", 1)[1].rstrip(".")
                field_names = eval(set_str)  # noqa: S307
                if isinstance(field_names, set) and field_names:
                    return next(iter(field_names))
            except Exception:  # noqa: BLE001, S110
                pass
    return None


def _add_missing_field(schema: Schema, field_name: str) -> None:
    """Dynamically add a missing field to the schema's ``declared_fields``."""
    meta = getattr(schema, "Meta", None)
    model = getattr(meta, "model", None) if meta else None

    field_obj: ma_fields.Field[Any]
    if model is not None:
        try:
            import sqlalchemy as sa

            mapper = sa.inspect(model)
            col = mapper.columns.get(field_name)
            if col is not None:
                field_obj = _sa_column_to_field(col, field_name)
            else:
                field_obj = ma_fields.Raw(load_default=None, dump_default=None)
        except Exception:  # noqa: BLE001
            field_obj = ma_fields.Raw(load_default=None, dump_default=None)
    else:
        field_obj = ma_fields.Raw(load_default=None, dump_default=None)

    schema.declared_fields[field_name] = field_obj
    logger.debug(
        "Auto-added missing field '%s' to schema %s",
        field_name,
        type(schema).__name__,
    )


def _sa_column_to_field(col: Any, field_name: str) -> ma_fields.Field[Any]:
    """Map a SQLAlchemy column to an appropriate marshmallow field."""
    import sqlalchemy as sa

    col_type = type(col.type)
    nullable = col.nullable

    kwargs: dict[str, Any] = {}
    if nullable:
        kwargs["load_default"] = None
        kwargs["dump_default"] = None
        kwargs["allow_none"] = True

    if issubclass(col_type, sa.Integer):
        return ma_fields.Integer(**kwargs)
    if issubclass(col_type, sa.String):
        return ma_fields.String(**kwargs)
    if issubclass(col_type, sa.Boolean):
        return ma_fields.Boolean(**kwargs)

    return ma_fields.Raw(**kwargs)


def patch_marshmallow_for_fab() -> None:
    """Apply the compatibility patch. Safe to call multiple times."""
    if Schema._init_fields is not _patched_init_fields:
        Schema._init_fields = _patched_init_fields
        logger.info("Applied marshmallow 4.x compatibility patch for Flask-AppBuilder")
