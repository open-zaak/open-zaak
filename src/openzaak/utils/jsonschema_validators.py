# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Open Zaak maintainers

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.translation import gettext_lazy as _

import jsonschema
import structlog
from django_loose_fk.virtual_models import ProxyMixin
from jsonschema import (
    Draft202012Validator,
    ValidationError as JSONValidationError,
    draft202012_format_checker,
)
from jsonschema.exceptions import RefResolutionError

from openzaak.utils.typing import JSONObject, JSONValue

if TYPE_CHECKING:
    from openzaak.components.catalogi.models.zaaktype import ZaakType

logger = structlog.stdlib.get_logger(__name__)


@draft202012_format_checker.checks("email", raises=ValidationError)
def is_email(value):
    # JSON Schema string formats do not apply to other JSON types
    if isinstance(value, str):
        validate_email(value)
    return True


def validate_jsonschema(instance: JSONValue, schema: JSONObject) -> None:
    """
    Validate ``instance`` against the provided JSON ``schema``.

    :param instance: The JSON value to validate.
    :param schema: The JSON Schema to validate against.
    :raises ValidationError: If ``instance`` does not conform to ``schema``.
    """
    try:
        validator = Draft202012Validator(
            schema,
            format_checker=draft202012_format_checker,
        )
        validator.validate(instance)
    except (JSONValidationError, RefResolutionError) as exc:
        # Keep submitted values out of the logs and validation response.
        path = ".".join(map(str, getattr(exc, "absolute_path", ())))
        logger.info("invalid_jsonschema", path=path)
        raise ValidationError(
            _("Het zaakdetail voldoet niet aan het zaakdetailschema."), code="invalid"
        ) from exc


SCHEMA_REQUIREMENTS = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": ["additionalProperties"],
    "properties": {"additionalProperties": {"const": False}},
}


def validate_zaakdetail_schema(schema: JSONValue) -> None:
    try:
        Draft202012Validator(SCHEMA_REQUIREMENTS).validate(schema)
    except JSONValidationError as exc:
        if exc.validator == "type":
            raise ValidationError(
                _("Het zaakdetailschema moet een JSON-object zijn."), code="invalid"
            ) from exc
        raise ValidationError(
            _("Stel additionalProperties in op false in het zaakdetailschema."),
            code="invalid",
        ) from exc

    assert isinstance(schema, dict)
    # Ensure the schema uses Draft202012, as check_schema() does not check the version
    dialect = Draft202012Validator.META_SCHEMA["$id"]
    if schema.get("$schema", dialect) not in (dialect, dialect + "#"):
        raise ValidationError(
            _("Alleen JSON Schema Draft202012 wordt ondersteund."), code="invalid"
        )

    try:
        Draft202012Validator.check_schema(schema)
    except jsonschema.SchemaError as exc:
        raise ValidationError(
            _("Het zaakdetailschema is geen geldig JSON Schema."), code="invalid"
        ) from exc


def validate_zaakdetail(value: JSONValue, schema: JSONObject | None) -> None:
    if not isinstance(value, dict):
        raise ValidationError(
            _("Het zaakdetail moet een JSON-object zijn."), code="invalid"
        )
    if schema is None:
        raise ValidationError(
            _("Voor dit zaaktype is geen zaakdetailschema ingesteld."),
            code="missing-schema",
        )

    validate_jsonschema(value, schema)


def validate_zaakdetail_for_zaaktype(detail: JSONObject, zaaktype: ZaakType) -> None:
    """
    Use the local zaaktypes zaakdetail schema and keep the original error codes
    External zaaktypen have no schema available
    """
    schema = None if isinstance(zaaktype, ProxyMixin) else zaaktype.zaakdetailschema
    try:
        validate_zaakdetail(detail, schema)
    except ValidationError as exc:
        raise ValidationError({"zaakdetail": exc}) from exc
