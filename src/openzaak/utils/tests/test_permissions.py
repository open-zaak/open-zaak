# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2020 Dimpact
from copy import copy
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase, override_settings, tag

from hypothesis import given, strategies as st
from hypothesis.extra.django import TestCase as HypothesisTestCase
from rest_framework.renderers import BrowsableAPIRenderer
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from rest_framework.versioning import URLPathVersioning
from vng_api_common.constants import VertrouwelijkheidsAanduiding
from vng_api_common.tests import reverse

from openzaak.components.besluiten.api.permissions import BesluitAuthRequired
from openzaak.components.besluiten.api.viewsets import BesluitViewSet
from openzaak.components.besluiten.tests.factories import BesluitFactory
from openzaak.components.catalogi.tests.factories.besluittype import BesluitTypeFactory
from openzaak.components.documenten.api.permissions import InformationObjectAuthRequired
from openzaak.components.documenten.api.viewsets import (
    EnkelvoudigInformatieObjectViewSet,
)
from openzaak.components.documenten.tests.factories import (
    EnkelvoudigInformatieObjectFactory,
)
from openzaak.components.zaken.api.permissions import ZaakAuthRequired
from openzaak.components.zaken.api.viewsets import ZaakViewSet
from openzaak.components.zaken.tests.factories import ZaakFactory
from openzaak.utils.permissions import AuthRequired, MultipleObjectsAuthRequired


class AuthRequiredTests(TestCase):
    def setUp(self):
        self.auth = AuthRequired()

    def test_main_resource_missing(self):
        with self.assertRaises(ImproperlyConfigured):
            self.auth.get_main_resource(None)

    @override_settings(DEBUG=True)
    @patch("openzaak.utils.permissions.AuthRequired.has_handler", return_value=None)
    def test_bypass(self, mock_has_handler):
        factory = APIRequestFactory()
        django_request = factory.get("/some-url/")

        drf_request = Request(django_request)
        drf_request.accepted_renderer = BrowsableAPIRenderer()
        view = ZaakViewSet()
        result = self.auth.has_permission(drf_request, view)

        self.assertTrue(result)


class VersionedPermissionRequest(Request):
    def __init__(self, version):
        super().__init__(APIRequestFactory().get("/"))
        self.version = version
        self.versioning_scheme = URLPathVersioning()


@tag("gh-2611")
class AuthRequiredPermissionFieldsTests(TestCase):
    def test_zaak_permission_fields_do_not_serialize_full_zaak(self):
        zaak = ZaakFactory.create(
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.vertrouwelijk,
        )
        expected_zaaktype = reverse(zaak.zaaktype)
        request = VersionedPermissionRequest(version="1")
        auth = ZaakAuthRequired()

        with (
            patch.object(
                ZaakViewSet.serializer_class, "to_representation"
            ) as to_representation,
            self.assertNumQueries(0),
        ):
            fields = auth.format_data(
                zaak, request, ZaakViewSet, auth.permission_fields
            )

        to_representation.assert_not_called()
        self.assertEqual(
            fields,
            {
                "zaaktype": f"http://testserver{expected_zaaktype}",
                "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.vertrouwelijk,
            },
        )

    def test_informatieobject_permission_fields_do_not_serialize_full_informatieobject(
        self,
    ):
        informatieobject = EnkelvoudigInformatieObjectFactory.create(
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.vertrouwelijk,
        )
        expected_informatieobjecttype = reverse(informatieobject.informatieobjecttype)
        request = VersionedPermissionRequest(version="1")
        auth = InformationObjectAuthRequired()

        with (
            patch.object(
                EnkelvoudigInformatieObjectViewSet.serializer_class, "to_representation"
            ) as to_representation,
            self.assertNumQueries(0),
        ):
            fields = auth.format_data(
                informatieobject,
                request,
                EnkelvoudigInformatieObjectViewSet,
                auth.permission_fields,
            )

        to_representation.assert_not_called()
        self.assertEqual(
            fields,
            {
                "informatieobjecttype": f"http://testserver{expected_informatieobjecttype}",
                "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.vertrouwelijk,
            },
        )

    def test_besluittype_permission_fields_do_not_serialize_full_besluittype(
        self,
    ):
        besluittype = BesluitTypeFactory.create()
        besluit = BesluitFactory.create(
            besluittype=besluittype,
        )
        expected_besluittype = reverse(besluit.besluittype)
        request = VersionedPermissionRequest(version="1")
        auth = BesluitAuthRequired()

        with (
            patch.object(
                BesluitViewSet.serializer_class, "to_representation"
            ) as to_representation,
            self.assertNumQueries(0),
        ):
            fields = auth.format_data(
                besluit,
                request,
                BesluitViewSet,
                auth.permission_fields,
            )

        to_representation.assert_not_called()
        self.assertEqual(
            fields,
            {
                "besluittype": f"http://testserver{expected_besluittype}",
            },
        )


@tag("gh-2611")
class AuthRequiredPermissionFieldsHypothesisTests(HypothesisTestCase):
    """
    Test to compare format_data() with the viewset's serializer to ensure
    that permission_fields are serialized correctly
    """

    @classmethod
    def setUpTestData(cls):
        external_url = "http://testserver"
        cls.local_zaak = ZaakFactory.create()
        cls.external_zaak = ZaakFactory.create(zaaktype=f"{external_url}/zaaktypen/1")
        cls.local_document = EnkelvoudigInformatieObjectFactory.create(inhoud=None)
        cls.external_document = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype=f"{external_url}/informatieobjecttypen/1",
            inhoud=None,
        )
        cls.local_besluit = BesluitFactory.create()
        cls.external_besluit = BesluitFactory.create(
            besluittype=f"{external_url}/besluittypen/1"
        )

    @given(
        confidentiality=st.sampled_from(VertrouwelijkheidsAanduiding.values),
        external_type=st.booleans(),
    )
    def test_zaak_permission_fields_match_full_representation(
        self, confidentiality, external_type
    ):
        zaak = copy(self.external_zaak if external_type else self.local_zaak)
        zaak.vertrouwelijkheidaanduiding = confidentiality

        self.assert_permission_fields_match_full_representation(
            ZaakAuthRequired(), zaak
        )

    @given(
        confidentiality=st.sampled_from(VertrouwelijkheidsAanduiding.values),
        external_type=st.booleans(),
    )
    def test_document_permission_fields_match_full_representation(
        self, confidentiality, external_type
    ):
        document = copy(
            self.external_document if external_type else self.local_document
        )
        document.vertrouwelijkheidaanduiding = confidentiality

        self.assert_permission_fields_match_full_representation(
            InformationObjectAuthRequired(), document
        )

    @given(external_type=st.booleans())
    def test_besluit_permission_fields_match_full_representation(self, external_type):
        besluit = self.external_besluit if external_type else self.local_besluit

        self.assert_permission_fields_match_full_representation(
            BesluitAuthRequired(), besluit
        )

    def assert_permission_fields_match_full_representation(self, auth, obj):
        # Compare field extraction with the viewset's serializer directly,
        # without dispatching a request through the viewset.
        request = VersionedPermissionRequest(version="1")
        resource = auth.get_main_resource(auth.main_resource)
        serializer = resource.serializer_class(obj, context={"request": request})

        expected_fields = {
            name: serializer.data[name] for name in auth.permission_fields
        }

        actual_fields = auth.format_data(obj, request, resource, auth.permission_fields)

        self.assertEqual(actual_fields, expected_fields)


class MultipleObjectsAuthRequiredTests(TestCase):
    def setUp(self):
        self.auth = MultipleObjectsAuthRequired()
        self.object = ZaakFactory.create()

    @override_settings(DEBUG=True)
    @patch("openzaak.utils.permissions.AuthRequired.has_handler", return_value=None)
    def test_bypass(self, mock_has_handler):
        factory = APIRequestFactory()
        django_request = factory.get("/some-url/")

        drf_request = Request(django_request)
        drf_request.accepted_renderer = BrowsableAPIRenderer()
        view = ZaakViewSet()

        result = self.auth.has_permission(drf_request, view)
        self.assertTrue(result)

        obj_result = self.auth.has_object_permission(drf_request, view, self.object)
        self.assertTrue(obj_result)

    @patch("openzaak.utils.permissions.AuthRequired.has_handler", return_value=None)
    def test_viewset_classes_missing(self, mock_has_handler):
        factory = APIRequestFactory()
        django_request = factory.get("/some-url/")

        drf_request = Request(django_request)
        view = ZaakViewSet()
        view.action = "list"
        view.viewset_classes = None

        result = self.auth.has_permission(drf_request, view)
        self.assertFalse(result)

        obj_result = self.auth.has_object_permission(drf_request, view, self.object)
        self.assertFalse(obj_result)

    @patch("openzaak.utils.permissions.AuthRequired.has_handler", return_value=None)
    def test_view_ismixin_and_action_none(self, mock_has_handler):
        factory = APIRequestFactory()
        django_request = factory.get("/some-url/")

        drf_request = Request(django_request)
        view = ZaakViewSet()
        view.action = None

        result = self.auth.has_permission(drf_request, view)

        self.assertTrue(result)
