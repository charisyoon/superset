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
"""Compatibility patch for Flask-AppBuilder with marshmallow 4.

Marshmallow 4 removed implicit field creation from Meta.fields.
Flask-AppBuilder's Model2SchemaConverter passes FK column names in Meta.fields
but marshmallow-sqlalchemy's include_fk defaults to False, so those fields are
never generated, causing a KeyError at schema init time.

This patch adds include_fk=True to the auto-generated schemas.
Ref: https://github.com/dpgaspar/Flask-AppBuilder/pull/2443
"""

from __future__ import annotations

from typing import Any, List, Optional, Type

from flask import current_app
from flask_appbuilder.api.convert import Model2SchemaConverter
from marshmallow import Schema
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


def _patched_meta_schema_factory(
    self: Model2SchemaConverter,
    columns: List[str],
    model: Optional[Type[Any]],
    class_mixin: Type[Schema],
    parent_schema_name: Optional[str] = None,
) -> Type[SQLAlchemyAutoSchema]:
    _model = model
    _parent_schema_name = parent_schema_name
    if columns:

        class MetaSchema(SQLAlchemyAutoSchema, class_mixin):
            class Meta:
                model = _model
                fields = columns
                load_instance = True
                include_fk = True
                sqla_session = current_app.appbuilder.session
                parent_schema_name = _parent_schema_name

        return MetaSchema

    class MetaSchemaNoColumns(SQLAlchemyAutoSchema, class_mixin):
        class Meta:
            model = _model
            load_instance = True
            include_fk = True
            sqla_session = current_app.appbuilder.session
            parent_schema_name = _parent_schema_name

    return MetaSchemaNoColumns


def patch_flask_appbuilder_marshmallow4() -> None:
    """Apply marshmallow 4 compatibility patch to Flask-AppBuilder."""
    Model2SchemaConverter._meta_schema_factory = _patched_meta_schema_factory
