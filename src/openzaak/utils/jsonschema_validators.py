# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Open Zaak maintainers

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.translation import gettext_lazy as _

import jsonschema
from jsonschema import (
    Draft202012Validator,
    ValidationError as JSONValidationError,
    draft202012_format_checker,
)

from openzaak.utils.typing import JSONObject, JSONValue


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
    except JSONValidationError as json_error:
        raise ValidationError(json_error.message, code="invalid-jsonschema")


SCHEMA_REQUIREMENTS = {
    "type": "object",
    "required": ["additionalProperties"],
    "properties": {"additionalProperties": {"const": False}},
}


def validate_zaakdetail_schema(schema: JSONObject):
    try:
        Draft202012Validator(SCHEMA_REQUIREMENTS).validate(schema)
    except jsonschema.ValidationError as exc:
        raise ValidationError(
            _("Stel additionalProperties in op false in het zaakdetailschema."),
            code="invalid",
        ) from exc


def validate_zaakdetail(value, schema: JSONObject):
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
