# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Open Zaak maintainers
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, tag

from openzaak.utils.jsonschema_validators import (
    validate_jsonschema,
    validate_zaakdetail,
    validate_zaakdetail_schema,
)


@tag("gh-2355")
class JSONSchemaTests(SimpleTestCase):
    def test_email_format_for_nullable_strings(self):
        schema = {"type": ["string", "null"], "format": "email"}
        validate_jsonschema(None, schema)
        validate_jsonschema("someone@example.org", schema)
        with self.assertRaises(ValidationError) as error:
            validate_jsonschema("someone@invalid..org", schema)
        self.assertEqual(error.exception.code, "invalid")
        self.assertNotIn("someone@invalid..org", str(error.exception))

    def test_date_time_requires_timezone(self):
        schema = {"type": "string", "format": "date-time"}
        validate_jsonschema("2026-03-19T12:00:00Z", schema)
        with self.assertRaises(ValidationError):
            validate_jsonschema("2026-03-19T12:00:00", schema)

    def test_regex_format(self):
        schema = {"type": "string", "format": "regex"}
        validate_jsonschema("[a-z]+", schema)
        with self.assertRaises(ValidationError):
            validate_jsonschema("[", schema)


@tag("gh-2355")
class ZaakDetailSchemaTests(SimpleTestCase):
    def assert_invalid_schema(self, schema):
        with self.assertRaises(ValidationError) as error:
            validate_zaakdetail_schema(schema)
        self.assertEqual(error.exception.code, "invalid")

    def test_schema_must_be_an_object(self):
        for schema in (True, [], "text", 42):
            with self.subTest(schema=schema):
                self.assert_invalid_schema(schema)

    def test_additional_properties_must_be_explicitly_false(self):
        validate_zaakdetail_schema({"additionalProperties": False})
        self.assert_invalid_schema({})

        for value in (True, 0, {}):
            with self.subTest(value=value):
                self.assert_invalid_schema({"additionalProperties": value})

    def test_explicit_draft_2020_12(self):
        validate_zaakdetail_schema(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "additionalProperties": False,
            }
        )

    def test_unknown_type_is_invalid(self):
        self.assert_invalid_schema({"additionalProperties": False, "type": "unknown"})

    def test_older_draft_is_unsupported(self):
        self.assert_invalid_schema(
            {
                "$schema": "https://json-schema.org/draft-07/schema#",
                "additionalProperties": False,
            }
        )


@tag("gh-2355")
class ZaakDetailTests(SimpleTestCase):
    def test_empty_object_still_requires_a_schema(self):
        with self.assertRaises(ValidationError) as error:
            validate_zaakdetail({}, None)
        self.assertEqual(error.exception.code, "missing-schema")

    def test_schema_requires_mandatory_fields(self):
        schema = {
            "properties": {"mandatory_field": {"type": "string"}},
            "required": ["mandatory_field"],
            "additionalProperties": False,
        }
        validate_zaakdetail({"mandatory_field": "approved"}, schema)

        with self.assertRaises(ValidationError) as error:
            validate_zaakdetail({}, schema)
        self.assertEqual(error.exception.code, "invalid")

    def test_invalid_date_is_not_in_error_message(self):
        schema = {
            "additionalProperties": False,
            "properties": {"date": {"type": "string", "format": "date"}},
        }
        validate_zaakdetail_schema(schema)
        validate_zaakdetail({"date": "2024-02-29"}, schema)

        with self.assertRaises(ValidationError) as error:
            validate_zaakdetail({"date": "2025-02-29"}, schema)
        self.assertEqual(error.exception.code, "invalid")
        self.assertNotIn("2025-02-29", str(error.exception))
