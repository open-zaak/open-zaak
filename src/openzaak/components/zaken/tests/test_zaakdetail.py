# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Open Zaak maintainers

from uuid import uuid4

from django.db import IntegrityError, transaction
from django.test import tag

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase
from vng_api_common.authorizations.models import Autorisatie
from vng_api_common.constants import VertrouwelijkheidsAanduiding
from vng_api_common.tests import get_validation_errors, reverse

from openzaak.components.catalogi.tests.factories import ZaakTypeFactory
from openzaak.tests.utils import JWTAuthMixin

from ..api.scopes import (
    SCOPE_ZAAKDETAIL_LEZEN,
    SCOPE_ZAKEN_ALLES_LEZEN,
    SCOPE_ZAKEN_ALLES_VERWIJDEREN,
    SCOPE_ZAKEN_BIJWERKEN,
    SCOPE_ZAKEN_CREATE,
    SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN,
)
from ..api.serializers.zaken import ZaakDetailSerializer
from ..models import Zaak, ZaakDetail
from .factories import ZaakFactory
from .utils import ZAAK_WRITE_KWARGS


def get_create_url(zaak: Zaak) -> str:
    return reverse("zaakdetail-list", kwargs={"zaak_uuid": zaak.uuid})


def get_detail_url(detail: ZaakDetail) -> str:
    return reverse(
        "zaakdetail-detail",
        kwargs={"zaak_uuid": detail.zaak.uuid, "uuid": detail.uuid},
    )


SAMPLE_TEST_SCHEMA = {
    "properties": {"decision_code": {"type": "string"}},
    "additionalProperties": False,
}
ZAAKTYPE_SCHEMA = {
    "type": "object",
    "properties": {
        "naam": {"type": "string"},
        "code": {"type": "string"},
        "adres": {
            "type": "object",
            "properties": {
                "straat": {"type": "string"},
                "huis_nummer": {"type": "integer"},
            },
            "required": ["straat"],
            "additionalProperties": False,
        },
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["naam"],
    "additionalProperties": False,
}


def set_scope(autorisatie: Autorisatie, zaaktype: str, *scopes):
    autorisatie.zaaktype = JWTAuthMixin.check_for_instance(zaaktype)
    autorisatie.scopes = list(scopes)
    autorisatie.save(update_fields=["zaaktype", "scopes"])


@tag("gh-2355")
class ZaakDetailTests(JWTAuthMixin, APITestCase):
    def setUp(self):
        super().setUp()
        self.client.defaults.update(ZAAK_WRITE_KWARGS)

    def _assert_detail_error(self, response, code: str) -> None:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "zaakdetail")
        self.assertIsNotNone(error, response.data)
        self.assertEqual(error["code"], code)

    def test_only_one_zaakdetail_per_zaak(self):
        zaak = ZaakFactory.create()
        ZaakDetail.objects.create(zaak=zaak, detail={})

        with self.assertRaises(IntegrityError), transaction.atomic():
            ZaakDetail.objects.create(zaak=zaak, detail={"another": True})

    def test_duplicate_created_between_validation_and_save(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        serializer = ZaakDetailSerializer(
            data={"zaakdetail": {"decision_code": "approved"}}, context={"zaak": zaak}
        )
        serializer.is_valid(raise_exception=True)
        ZaakDetail.objects.create(zaak=zaak, detail={"decision_code": "rejected"})

        with self.assertRaises(ValidationError) as error:
            serializer.save()

        self.assertEqual(error.exception.get_codes(), {"zaakdetail": "unique"})

    def test_post_creates_detail_once(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_CREATE)
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        url = get_create_url(zaak)
        payload = {"zaakdetail": {"decision_code": "approved"}}

        response = self.client.post(url, payload)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        detail = ZaakDetail.objects.get(zaak=zaak)
        self.assertEqual(response.json(), {"uuid": str(detail.uuid), **payload})

        response = self.client.post(url, {"zaakdetail": {"decision_code": "rejected"}})

        self._assert_detail_error(response, "unique")
        self.assertEqual(
            ZaakDetail.objects.get(zaak=zaak).detail, payload["zaakdetail"]
        )

    def test_post_rejects_invalid_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_CREATE)
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        url = get_create_url(zaak)

        for payload, code in (
            ({}, "required"),
            ({"zaakdetail": None}, "null"),
            ({"zaakdetail": []}, "not_an_object"),
            ({"zaakdetail": {"decision_code": 42}}, "invalid"),
            ({"zaakdetail": {"unexpected": True}}, "invalid"),
        ):
            with self.subTest(payload=payload):
                response = self.client.post(url, payload)
                self._assert_detail_error(response, code)
                self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_post_unknown_zaak_returns_not_found(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_CREATE)
        url = reverse("zaakdetail-list", kwargs={"zaak_uuid": uuid4()})

        response = self.client.post(url, {"zaakdetail": {}})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_post_empty_object_requires_schema(self):
        zaaktype = ZaakTypeFactory.create(concept=False, zaakdetailschema=None)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_CREATE)
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        url = get_create_url(zaak)

        response = self.client.post(url, {"zaakdetail": {}})

        self._assert_detail_error(response, "missing-schema")
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_list_returns_only_detail_for_requested_zaak(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        other = ZaakFactory.create(zaaktype=zaaktype)
        ZaakDetail.objects.create(zaak=other, detail={})
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAAKDETAIL_LEZEN)
        url = get_create_url(zaak)

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), [])

        detail = ZaakDetail.objects.create(zaak=zaak, detail={})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(), [{"uuid": str(detail.uuid), "zaakdetail": {}}]
        )

    def test_detail_url_must_match_zaak(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        ZaakDetail.objects.create(zaak=zaak, detail={})
        set_scope(
            self.autorisatie,
            zaaktype,
            SCOPE_ZAAKDETAIL_LEZEN,
            SCOPE_ZAKEN_BIJWERKEN,
            SCOPE_ZAKEN_ALLES_VERWIJDEREN,
        )
        other_detail = ZaakDetail.objects.create(
            zaak=ZaakFactory.create(zaaktype=zaaktype), detail={}
        )
        url = reverse(
            "zaakdetail-detail",
            kwargs={"zaak_uuid": zaak.uuid, "uuid": other_detail.uuid},
        )
        payload = {"zaakdetail": {"decision_code": "approved"}}

        for method, args in (
            (self.client.get, ()),
            (self.client.put, (payload,)),
            (self.client.patch, (payload,)),
            (self.client.delete, ()),
        ):
            with self.subTest(method=method.__name__):
                response = method(url, *args)

                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
                other_detail.refresh_from_db()
                self.assertEqual(other_detail.detail, {})

    def test_zaak_uuid_is_not_a_detail_uuid(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        ZaakDetail.objects.create(zaak=zaak, detail={})
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAAKDETAIL_LEZEN)
        url = reverse(
            "zaakdetail-detail",
            kwargs={"zaak_uuid": zaak.uuid, "uuid": zaak.uuid},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_recreating_detail_assigns_new_uuid(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(
            self.autorisatie,
            zaaktype,
            SCOPE_ZAKEN_CREATE,
            SCOPE_ZAKEN_ALLES_VERWIJDEREN,
            SCOPE_ZAAKDETAIL_LEZEN,
        )
        other = ZaakDetail.objects.create(
            zaak=ZaakFactory.create(zaaktype=zaaktype), detail={}
        )
        payload = {"zaakdetail": {"decision_code": "approved"}}

        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        response = self.client.post(get_create_url(zaak), payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(response.json()["uuid"], str(detail.uuid))
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            ZaakDetail.objects.get(zaak=zaak).detail, payload["zaakdetail"]
        )
        other.refresh_from_db()
        self.assertEqual(other.detail, {})

    def test_put_and_patch_cannot_create_a_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        set_scope(
            self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAAKDETAIL_LEZEN
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        url = reverse(
            "zaakdetail-detail", kwargs={"zaak_uuid": zaak.uuid, "uuid": uuid4()}
        )

        for method in (self.client.put, self.client.patch):
            with self.subTest(method=method.__name__):
                response = method(url, {"zaakdetail": {}})

                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
                self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_patch_rejects_non_object_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(
            self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAAKDETAIL_LEZEN
        )
        for value, code in ((None, "null"), ([], "not_an_object")):
            with self.subTest(value=value):
                response = self.client.patch(url, {"zaakdetail": value})
                self._assert_detail_error(response, code)

    def test_empty_patch_preserves_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(
            self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAAKDETAIL_LEZEN
        )
        original = detail.detail
        for payload in ({}, {"zaakdetail": {}}):
            with self.subTest(payload=payload):
                response = self.client.patch(url, payload)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.json()["zaakdetail"], original)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, original)

    def test_patch_applies_json_merge_patch(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=ZAAKTYPE_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        set_scope(
            self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAAKDETAIL_LEZEN
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak,
            detail={
                "naam": "Ada",
                "code": "A1",
                "adres": {"straat": "Kade", "huis_nummer": 1},
                "tags": ["a", "b"],
            },
        )
        patch = {"code": None, "adres": {"huis_nummer": 2}, "tags": ["c"]}
        expected = {
            "naam": "Ada",
            "adres": {"straat": "Kade", "huis_nummer": 2},
            "tags": ["c"],
        }

        response = self.client.patch(get_detail_url(detail), {"zaakdetail": patch})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["zaakdetail"], expected)
        detail.refresh_from_db()
        self.assertEqual(detail.detail, expected)

    def test_patch_removes_nested_field(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=ZAAKTYPE_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        set_scope(
            self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAAKDETAIL_LEZEN
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak,
            detail={"naam": "Ada", "adres": {"straat": "Kade", "huis_nummer": 1}},
        )

        response = self.client.patch(
            get_detail_url(detail), {"zaakdetail": {"adres": {"huis_nummer": None}}}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        detail.refresh_from_db()
        self.assertEqual(detail.detail["adres"], {"straat": "Kade"})

    def test_patch_validates_merged_result_against_schema(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=ZAAKTYPE_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        set_scope(
            self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAAKDETAIL_LEZEN
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"naam": "Ada", "adres": {"straat": "Kade"}}
        )
        original = detail.detail

        for patch in (
            {"naam": None},
            {"adres": {"straat": None}},
            {"adres": {"huis_nummer": "one"}},
            {"adres": {"unknown": 1}},
            {"unknown": 1},
        ):
            with self.subTest(patch=patch):
                response = self.client.patch(
                    get_detail_url(detail), {"zaakdetail": patch}
                )

                self._assert_detail_error(response, "invalid")
                detail.refresh_from_db()
                self.assertEqual(detail.detail, original)

    def test_put_replaces_the_complete_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=ZAAKTYPE_SCHEMA
        )
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN)
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"naam": "Ada", "code": "A1"}
        )

        response = self.client.put(
            get_detail_url(detail), {"zaakdetail": {"naam": "Grace"}}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        detail.refresh_from_db()
        self.assertEqual(detail.detail, {"naam": "Grace"})

    def test_update_without_zaakdetail_does_not_create_one(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN)
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        response = self.client.patch(reverse(zaak), {"omschrijving": "Updated"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        zaak.refresh_from_db()
        self.assertEqual(zaak.omschrijving, "Updated")
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())


@tag("gh-2355")
class ZaakDetailPermissionTests(JWTAuthMixin, APITestCase):
    max_vertrouwelijkheidaanduiding = VertrouwelijkheidsAanduiding.openbaar

    def setUp(self):
        super().setUp()
        self.client.defaults.update(ZAAK_WRITE_KWARGS)

    def test_closed_zaak_cannot_receive_a_new_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
            closed=True,
        )
        for scope in (SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN):
            set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_CREATE, scope)
            with self.subTest(scope=scope):
                response = self.client.post(get_create_url(zaak), {"zaakdetail": {}})
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_post_requires_create_scope(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        url = get_create_url(zaak)
        payload = {"zaakdetail": {"decision_code": "approved"}}

        for scope in (SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN):
            set_scope(self.autorisatie, zaaktype, scope)
            with self.subTest(scope=scope):
                response = self.client.post(url, payload)

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_create_scope_does_not_allow_updates(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_CREATE)
        original = detail.detail

        for method in (self.client.put, self.client.patch):
            with self.subTest(method=method.__name__):
                response = method(url, {"zaakdetail": {"decision_code": "approved"}})

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, original)

    def test_patch_requires_read_scope(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN)

        response = self.client.patch(url, {"zaakdetail": {}})

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_forced_updates_are_allowed_on_open_zaak(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(
            self.autorisatie,
            zaaktype,
            SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN,
            SCOPE_ZAAKDETAIL_LEZEN,
        )
        for method, decision in (
            (self.client.put, "approved"),
            (self.client.patch, "rejected"),
        ):
            with self.subTest(method=method.__name__):
                expected = {"decision_code": decision}
                response = method(url, {"zaakdetail": expected})

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, expected)

    def test_zaak_read_scope_does_not_expose_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_ALLES_LEZEN)
        response = self.client.get(reverse(zaak))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("zaakdetail", response.json())
        self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)

    def test_detail_read_scope_does_not_grant_zaak_access(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAAKDETAIL_LEZEN)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(),
            {
                "uuid": str(detail.uuid),
                "zaakdetail": detail.detail,
            },
        )
        response = self.client.get(reverse(zaak))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_read_scope_cannot_modify_or_delete_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAAKDETAIL_LEZEN)
        original = detail.detail
        for method, endpoint in (
            (self.client.post, get_create_url(zaak)),
            (self.client.put, url),
            (self.client.patch, url),
            (self.client.delete, url),
        ):
            with self.subTest(method=method.__name__):
                response = method(endpoint, {"zaakdetail": {}})

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, original)

    def test_closed_zaak_detail_is_read_only_even_with_forced_update(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
            closed=True,
        )
        original = {"decision_code": "approved"}
        detail = ZaakDetail.objects.create(zaak=zaak, detail=original)
        url = get_detail_url(detail)
        set_scope(
            self.autorisatie,
            zaaktype,
            SCOPE_ZAAKDETAIL_LEZEN,
            SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN,
            SCOPE_ZAKEN_ALLES_VERWIJDEREN,
        )

        for method in (self.client.put, self.client.patch, self.client.delete):
            with self.subTest(method=method.__name__):
                response = method(url, {"zaakdetail": {"decision_code": "rejected"}})
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, original)

        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["zaakdetail"], original)

    def test_forced_zaak_update_cannot_replace_or_clear_closed_detail(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
            closed=True,
        )
        original = {"decision_code": "approved"}
        detail = ZaakDetail.objects.create(zaak=zaak, detail=original)
        set_scope(
            self.autorisatie,
            zaaktype,
            SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN,
            SCOPE_ZAKEN_ALLES_VERWIJDEREN,
        )
        url = reverse(zaak)

        for value in (None, {}, {"decision_code": "rejected"}):
            with self.subTest(value=value):
                response = self.client.patch(url, {"zaakdetail": value})
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, original)

        response = self.client.patch(url, {"omschrijving": "Updated"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        detail.refresh_from_db()
        self.assertEqual(detail.detail, original)

    def test_delete_requires_delete_scope_and_preserves_zaak(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        zaak = ZaakFactory.create(
            zaaktype=zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        detail = ZaakDetail.objects.create(
            zaak=zaak, detail={"decision_code": "pending"}
        )
        url = get_detail_url(detail)
        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_BIJWERKEN)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(ZaakDetail.objects.filter(pk=detail.pk).exists())

        set_scope(self.autorisatie, zaaktype, SCOPE_ZAKEN_ALLES_VERWIJDEREN)
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())
        self.assertTrue(Zaak.objects.filter(pk=zaak.pk).exists())

    def test_detail_access_respects_zaaktype_and_confidentiality(self):
        zaaktype = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=SAMPLE_TEST_SCHEMA
        )
        set_scope(
            self.autorisatie,
            zaaktype,
            SCOPE_ZAAKDETAIL_LEZEN,
            SCOPE_ZAKEN_BIJWERKEN,
            SCOPE_ZAKEN_ALLES_VERWIJDEREN,
        )
        other_type = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=zaaktype.zaakdetailschema
        )
        for target_type, confidentiality in (
            (other_type, VertrouwelijkheidsAanduiding.openbaar),
            (zaaktype, VertrouwelijkheidsAanduiding.vertrouwelijk),
        ):
            with self.subTest(zaaktype=target_type.pk, confidentiality=confidentiality):
                zaak = ZaakFactory.create(
                    zaaktype=target_type, vertrouwelijkheidaanduiding=confidentiality
                )
                detail = ZaakDetail.objects.create(zaak=zaak, detail={})
                url = get_detail_url(detail)

                self.assertEqual(
                    self.client.get(url).status_code, status.HTTP_403_FORBIDDEN
                )
                response = self.client.patch(
                    url,
                    {"zaakdetail": {"decision_code": "approved"}},
                )
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                response = self.client.delete(url)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                detail.refresh_from_db()
                self.assertEqual(detail.detail, {})
