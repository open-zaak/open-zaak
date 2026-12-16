# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Open Zaak maintainers

from uuid import uuid4

from django.test import tag

from rest_framework import status
from rest_framework.test import APITestCase
from vng_api_common.constants import ComponentTypes, VertrouwelijkheidsAanduiding
from vng_api_common.tests import get_validation_errors, reverse

from openzaak.components.catalogi.models import ZaakType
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
from ..models import Zaak, ZaakDetail
from .factories import ZaakFactory
from .utils import ZAAK_WRITE_KWARGS


@tag("gh-2355")
class ZaakDetailPermissionTests(JWTAuthMixin, APITestCase):
    component = ComponentTypes.zrc
    scopes = [SCOPE_ZAKEN_BIJWERKEN]
    max_vertrouwelijkheidaanduiding = VertrouwelijkheidsAanduiding.openbaar

    @classmethod
    def setUpTestData(cls):
        cls.zaaktype = ZaakTypeFactory.create(
            concept=False,
            zaakdetailschema={
                "properties": {"decision_code": {"type": "string"}},
                "additionalProperties": False,
            },
        )
        # JWTAuthMixin uses cls.zaaktype to scope the authorization.
        super().setUpTestData()
        cls.zaak = ZaakFactory.create(
            zaaktype=cls.zaaktype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        cls.detail = ZaakDetail.objects.create(
            zaak=cls.zaak, detail={"decision_code": "pending"}
        )
        cls.url = reverse("zaakdetail-detail", kwargs={"uuid": cls.zaak.uuid})

    def setUp(self):
        super().setUp()
        self.client.defaults.update(ZAAK_WRITE_KWARGS)

    def _set_scopes(self, *scopes):
        self.autorisatie.scopes = list(scopes)
        self.autorisatie.save(update_fields=["scopes"])

    def _zaak_without_detail(self, *, closed=False):
        zaak = ZaakFactory.create(
            zaaktype=self.zaaktype,
            closed=closed,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        return zaak, reverse("zaakdetail-detail", kwargs={"uuid": zaak.uuid})

    def _assert_detail_error(self, response, code: str) -> None:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "zaakdetail")
        if error is None:
            self.fail(f"Expected a zaakdetail validation error, got {response.data}")
        self.assertEqual(error["code"], code)

    def test_post_creates_detail_once(self):
        zaak, url = self._zaak_without_detail()
        payload = {"zaakdetail": {"decision_code": "approved"}}

        response = self.client.post(url, payload)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response["Location"], f"http://testserver{url}")
        self.assertEqual(response.json(), payload)

        response = self.client.post(url, {"zaakdetail": {"decision_code": "rejected"}})

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            ZaakDetail.objects.get(zaak=zaak).detail, payload["zaakdetail"]
        )

    def test_post_rejects_invalid_detail(self):
        zaak, url = self._zaak_without_detail()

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

    def test_closed_zaak_cannot_receive_a_new_detail(self):
        zaak, url = self._zaak_without_detail(closed=True)
        for scope in (SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN):
            self._set_scopes(scope)
            for method in (self.client.post, self.client.put):
                with self.subTest(scope=scope, method=method.__name__):
                    response = method(url, {"zaakdetail": {}})
                    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                    self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_post_unknown_zaak_returns_not_found(self):
        url = reverse("zaakdetail-detail", kwargs={"uuid": uuid4()})

        response = self.client.post(url, {"zaakdetail": {}})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_post_empty_object_requires_schema(self):
        zaak, url = self._zaak_without_detail()
        ZaakType.objects.filter(pk=zaak.zaaktype.pk).update(zaakdetailschema=None)

        response = self.client.post(url, {"zaakdetail": {}})

        self._assert_detail_error(response, "missing-schema")
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_zaak_create_scope_does_not_allow_post_to_existing_zaak(self):
        zaak, url = self._zaak_without_detail()
        self._set_scopes(SCOPE_ZAKEN_CREATE)

        response = self.client.post(url, {"zaakdetail": {"decision_code": "approved"}})

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_post_after_delete_preserves_other_zaak_details(self):
        self._set_scopes(
            SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAKEN_ALLES_VERWIJDEREN, SCOPE_ZAAKDETAIL_LEZEN
        )
        zaak, url = self._zaak_without_detail()
        original = self.detail.detail
        first = {"zaakdetail": {"decision_code": "approved"}}
        replacement = {"zaakdetail": {"decision_code": "rejected"}}

        self.assertEqual(
            self.client.post(url, first).status_code, status.HTTP_201_CREATED
        )
        self.assertEqual(
            self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT
        )
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post(url, replacement).status_code, status.HTTP_201_CREATED
        )

        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), replacement)
        self.assertEqual(
            ZaakDetail.objects.get(zaak=zaak).detail, replacement["zaakdetail"]
        )
        self.detail.refresh_from_db()
        self.assertEqual(self.detail.detail, original)

    def test_patch_cannot_create_a_detail(self):
        zaak, url = self._zaak_without_detail()

        response = self.client.patch(url, {"zaakdetail": {}})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_post_cannot_overwrite_a_detail_created_by_put(self):
        zaak, url = self._zaak_without_detail()
        payload = {"zaakdetail": {"decision_code": "pending"}}

        response = self.client.put(url, payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        response = self.client.post(url, {"zaakdetail": {}})
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(zaak.detail.detail, payload["zaakdetail"])

    def test_invalid_patch_preserves_the_saved_detail(self):
        original = self.detail.detail
        for payload, code in (
            ({}, "required"),
            ({"zaakdetail": {"decision_code": 123}}, "invalid"),
            ({"zaakdetail": {"decision_code": "approved", "extra": True}}, "invalid"),
        ):
            with self.subTest(payload=payload):
                response = self.client.patch(self.url, payload)
                self._assert_detail_error(response, code)
                self.detail.refresh_from_db()
                self.assertEqual(self.detail.detail, original)

    def test_open_zaak_accepts_normal_and_forced_updates(self):
        for scope in (SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN):
            self._set_scopes(scope)
            with self.subTest(scope=scope):
                approved = {"decision_code": "approved"}
                response = self.client.put(self.url, {"zaakdetail": approved})
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.detail.refresh_from_db()
                self.assertEqual(self.detail.detail, approved)

                response = self.client.patch(self.url, {"zaakdetail": {}})
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.detail.refresh_from_db()
                self.assertEqual(self.detail.detail, {})

    def test_zaak_read_scope_does_not_expose_detail(self):
        self._set_scopes(SCOPE_ZAKEN_ALLES_LEZEN)
        response = self.client.get(reverse(self.zaak))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("zaakdetail", response.json())
        self.assertEqual(
            self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN
        )

    def test_detail_read_scope_does_not_grant_zaak_access(self):
        self._set_scopes(SCOPE_ZAAKDETAIL_LEZEN)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"zaakdetail": self.detail.detail})
        response = self.client.get(reverse(self.zaak))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_read_scope_cannot_modify_or_delete_detail(self):
        self._set_scopes(SCOPE_ZAAKDETAIL_LEZEN)
        original = self.detail.detail
        for method in (
            self.client.post,
            self.client.put,
            self.client.patch,
            self.client.delete,
        ):
            with self.subTest(method=method.__name__):
                response = method(self.url, {"zaakdetail": {}})

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.detail.refresh_from_db()
                self.assertEqual(self.detail.detail, original)

    def test_closed_zaak_detail_is_read_only_even_with_forced_update(self):
        zaak, url = self._zaak_without_detail(closed=True)
        original = {"decision_code": "approved"}
        detail = ZaakDetail.objects.create(zaak=zaak, detail=original)
        self._set_scopes(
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
        self.assertEqual(response.json(), {"zaakdetail": original})

    def test_forced_zaak_update_cannot_replace_or_clear_closed_detail(self):
        zaak, _ = self._zaak_without_detail(closed=True)
        original = {"decision_code": "approved"}
        detail = ZaakDetail.objects.create(zaak=zaak, detail=original)
        self._set_scopes(
            SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN, SCOPE_ZAKEN_ALLES_VERWIJDEREN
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
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(ZaakDetail.objects.filter(pk=self.detail.pk).exists())

        self._set_scopes(SCOPE_ZAKEN_ALLES_VERWIJDEREN)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ZaakDetail.objects.filter(zaak=self.zaak).exists())
        self.assertTrue(Zaak.objects.filter(pk=self.zaak.pk).exists())

    def test_detail_access_respects_zaaktype_and_confidentiality(self):
        self._set_scopes(
            SCOPE_ZAAKDETAIL_LEZEN, SCOPE_ZAKEN_BIJWERKEN, SCOPE_ZAKEN_ALLES_VERWIJDEREN
        )
        other_type = ZaakTypeFactory.create(
            concept=False, zaakdetailschema=self.zaak.zaaktype.zaakdetailschema
        )
        for zaaktype, confidentiality in (
            (other_type, VertrouwelijkheidsAanduiding.openbaar),
            (self.zaak.zaaktype, VertrouwelijkheidsAanduiding.vertrouwelijk),
        ):
            with self.subTest(zaaktype=zaaktype.pk, confidentiality=confidentiality):
                zaak = ZaakFactory.create(
                    zaaktype=zaaktype, vertrouwelijkheidaanduiding=confidentiality
                )
                detail = ZaakDetail.objects.create(zaak=zaak, detail={})
                url = reverse("zaakdetail-detail", kwargs={"uuid": zaak.uuid})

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

    def test_update_without_zaakdetail_does_not_create_one(self):
        zaak, _ = self._zaak_without_detail()
        response = self.client.patch(reverse(zaak), {"omschrijving": "Updated"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        zaak.refresh_from_db()
        self.assertEqual(zaak.omschrijving, "Updated")
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())
