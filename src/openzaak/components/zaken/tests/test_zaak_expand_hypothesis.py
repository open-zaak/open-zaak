# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
"""
Regression tests: ``expand`` must not reveal zaken (or their rollen) that the
token cannot read directly.

Open Zaak authorizes ``zaken.lezen`` per zaaktype, capped by
``max_vertrouwelijkheidaanduiding``. The detail endpoint
(``AuthRequired.has_object_permission``) and the list filter
(``ListFilterByAuthorizationsMixin``) enforce both dimensions. ``expand`` must
apply the same check to every object it embeds under ``_expand``
(``hoofdzaak``, ``deelzaken``, ``*.rollen``): if any requested object is outside
the token's authorizations, the whole request is denied with a 403.
"""

import uuid
from unittest.mock import patch
from urllib.parse import urlparse

from django.db import connection
from django.test import override_settings, tag
from django.test.utils import CaptureQueriesContext

import requests_mock
from hypothesis import assume, example, given, settings, strategies as st
from hypothesis.extra.django import TestCase as HypothesisTestCase
from rest_framework import status
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory, APITestCase
from vng_api_common.authorizations.models import Applicatie, Autorisatie
from vng_api_common.authorizations.utils import generate_jwt
from vng_api_common.constants import (
    ComponentTypes,
    RolTypes,
    VertrouwelijkheidsAanduiding,
)
from vng_api_common.models import JWTSecret
from vng_api_common.oas import fetcher
from vng_api_common.tests import reverse
from zgw_consumers.constants import APITypes, AuthTypes
from zgw_consumers.test.factories import ServiceFactory

from openzaak.components.autorisaties.middleware import JWTAuth
from openzaak.components.autorisaties.models import CatalogusAutorisatie
from openzaak.components.besluiten.api.scopes import SCOPE_BESLUITEN_ALLES_LEZEN
from openzaak.components.besluiten.tests.factories import BesluitFactory
from openzaak.components.catalogi.api.scopes import SCOPE_CATALOGI_READ
from openzaak.components.catalogi.tests.factories import (
    InformatieObjectTypeFactory,
    ZaakTypeFactory,
)
from openzaak.components.catalogi.tests.factories.besluittype import (
    BesluitTypeFactory,
)
from openzaak.components.catalogi.tests.factories.catalogus import CatalogusFactory
from openzaak.components.documenten.api.scopes import SCOPE_DOCUMENTEN_ALLES_LEZEN
from openzaak.components.documenten.tests.factories import (
    EnkelvoudigInformatieObjectFactory,
)
from openzaak.tests.utils import get_eio_response, mock_drc_oas_get
from openzaak.tests.utils.auth import JWTAuthMixin
from openzaak.utils.checks import check_expand_inclusion_viewsets
from openzaak.utils.permissions import has_expand_object_permission

from ..api.scopes import SCOPE_ZAKEN_ALLES_LEZEN
from ..api.viewsets import RolViewSet, ZaakEigenschapViewSet
from ..models import NatuurlijkPersoon, ZaakBesluit
from .factories import (
    RolFactory,
    StatusFactory,
    ZaakEigenschapFactory,
    ZaakFactory,
    ZaakInformatieObjectFactory,
)
from .utils import ZAAK_READ_KWARGS, ZAAK_WRITE_KWARGS

VA = VertrouwelijkheidsAanduiding

VA_ORDER = list(VA.values)

ZAKEN_API_PATH = "/zaken/api/v1/"
MARKER = "VERTROUWELIJK-MARKER-2611"
BSN = "111222333"

va_strategy = st.sampled_from(VA_ORDER)
auth_strategy = st.none() | va_strategy


def _absolute(obj) -> str:
    return f"http://testserver{reverse(obj)}"


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _iter_expanded(data):
    if isinstance(data, list):
        for item in data:
            yield from _iter_expanded(item)
        return
    if not isinstance(data, dict):
        return
    for value in (data.get("_expand") or {}).values():
        for item in _as_list(value):
            if isinstance(item, dict):
                yield item
                yield from _iter_expanded(item)


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver", "openzaak.nl"])
class ZakenExpandObjectAuthorizationTests(JWTAuthMixin, HypothesisTestCase):
    client_class = APIClient
    heeft_alle_autorisaties = False
    maxDiff = None

    @classmethod
    def setUpTestData(cls):
        catalogus = CatalogusFactory.create()
        cls.zaaktype_a = ZaakTypeFactory.create(concept=False, catalogus=catalogus)
        cls.zaaktype_b = ZaakTypeFactory.create(concept=False, catalogus=catalogus)
        cls.zaaktype_a.deelzaaktypen.add(cls.zaaktype_b)
        super().setUpTestData()
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()

    def setUp(self):
        if not hasattr(self, "client"):
            self.client = self.client_class()
        super().setUp()

    def setup_example(self):
        super().setup_example()
        self._set_credentials()

    def _set_credentials(self):
        token = generate_jwt(
            self.client_id, self.secret, self.user_id, self.user_representation
        )
        self.client.credentials(HTTP_AUTHORIZATION=token)

    def _authorize(self, zaaktype, max_va):
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            zaaktype=_absolute(zaaktype),
            max_vertrouwelijkheidaanduiding=max_va,
        )

    def _create_hierarchy(self, va_hoofd, va_deel, secret="deelzaak"):
        """
        hoofdzaak (zaaktype A) <- deelzaak (zaaktype B), each with one rol.
        The ``secret`` side carries MARKER in its toelichting and a natuurlijk
        persoon with BSN on its rol.
        """
        hoofdzaak = ZaakFactory.create(
            zaaktype=self.zaaktype_a, vertrouwelijkheidaanduiding=va_hoofd
        )
        deelzaak = ZaakFactory.create(
            zaaktype=self.zaaktype_b,
            vertrouwelijkheidaanduiding=va_deel,
            hoofdzaak=hoofdzaak,
        )
        secret_zaak = deelzaak if secret == "deelzaak" else hoofdzaak
        secret_zaak.toelichting = f"{MARKER}: medisch dossier betrokkene"
        secret_zaak.save()

        for zaak in (hoofdzaak, deelzaak):
            rol = RolFactory.create(
                zaak=zaak,
                roltype__zaaktype=zaak.zaaktype,
                betrokkene_type=RolTypes.natuurlijk_persoon,
            )
            if zaak == secret_zaak:
                NatuurlijkPersoon.objects.create(
                    rol=rol,
                    inp_bsn=BSN,
                    geslachtsnaam="Testpersoon",
                    voornamen="Piet",
                )
        return hoofdzaak, deelzaak

    @staticmethod
    def _readable(zaak, auths) -> bool:
        max_va = auths.get(zaak.zaaktype.pk)
        return max_va is not None and VA_ORDER.index(
            zaak.vertrouwelijkheidaanduiding
        ) <= VA_ORDER.index(max_va)

    def _request(self, endpoint, expand, primary, hoofdzaak, deelzaak):
        if endpoint == "detail":
            return self.client.get(
                reverse(primary), {"expand": ",".join(expand)}, **ZAAK_READ_KWARGS
            )
        if endpoint == "list":
            return self.client.get(
                reverse("zaak-list"), {"expand": ",".join(expand)}, **ZAAK_READ_KWARGS
            )
        uuids = [str(hoofdzaak.uuid), str(deelzaak.uuid)]
        if endpoint == "zoek_fields":
            # same paths as ``expand``, but as a nested ``fields`` selection
            direction = expand[0]
            selection = ["url", "toelichting"]
            if f"{direction}.rollen" in expand:
                selection.append({"rollen": ["url"]})
            return self.client.post(
                reverse("zaak--zoek"),
                {"uuid__in": uuids, "fields": ["url", {direction: selection}]},
                **ZAAK_WRITE_KWARGS,
            )
        return self.client.post(
            reverse("zaak--zoek"),
            {"uuid__in": uuids, "expand": expand},
            **ZAAK_WRITE_KWARGS,
        )

    @staticmethod
    def _results(response, endpoint) -> list:
        data = response.json()
        return [data] if endpoint == "detail" else data["results"]

    def _assert_denied(self, response):
        self.assertEqual(
            response.status_code, status.HTTP_403_FORBIDDEN, response.content
        )
        self.assertEqual(response.json()["code"], "permission_denied")
        body = response.content.decode()
        self.assertNotIn(MARKER, body, "toelichting of unauthorized zaak leaked")
        self.assertNotIn(BSN, body, "BSN of unauthorized zaak's rol leaked")

    @settings(max_examples=75, deadline=None)
    @given(
        auth_a=auth_strategy,
        auth_b=auth_strategy,
        va_hoofd=va_strategy,
        va_deel=va_strategy,
        endpoint=st.sampled_from(["detail", "list", "zoek", "zoek_fields"]),
        direction=st.sampled_from(["deelzaken", "hoofdzaak"]),
        with_rollen=st.booleans(),
    )
    # the same leak through a nested ``fields`` selection
    @example(
        auth_a=VA.openbaar,
        auth_b=None,
        va_hoofd=VA.openbaar,
        va_deel=VA.geheim,
        endpoint="zoek_fields",
        direction="deelzaken",
        with_rollen=True,
    )
    # token for A/openbaar, deelzaak B/geheim
    @example(
        auth_a=VA.openbaar,
        auth_b=None,
        va_hoofd=VA.openbaar,
        va_deel=VA.geheim,
        endpoint="detail",
        direction="deelzaken",
        with_rollen=True,
    )
    # inverse token for B only, expand the hoofdzaak
    @example(
        auth_a=None,
        auth_b=VA.openbaar,
        va_hoofd=VA.geheim,
        va_deel=VA.openbaar,
        endpoint="detail",
        direction="hoofdzaak",
        with_rollen=True,
    )
    def test_expand_never_reveals_more_than_direct_access(
        self, auth_a, auth_b, va_hoofd, va_deel, endpoint, direction, with_rollen
    ):
        assume(auth_a is not None or auth_b is not None)

        hoofdzaak, deelzaak = self._create_hierarchy(va_hoofd, va_deel)
        auths = {self.zaaktype_a.pk: auth_a, self.zaaktype_b.pk: auth_b}
        for zaaktype, max_va in ((self.zaaktype_a, auth_a), (self.zaaktype_b, auth_b)):
            if max_va is not None:
                self._authorize(zaaktype, max_va)

        primary = hoofdzaak if direction == "deelzaken" else deelzaak
        if endpoint == "detail":
            assume(self._readable(primary, auths))
            primaries = [primary]
        else:
            primaries = [z for z in (hoofdzaak, deelzaak) if self._readable(z, auths)]

        def related_of(zaak):
            if direction == "deelzaken":
                return deelzaak if zaak == hoofdzaak else None
            return hoofdzaak if zaak == deelzaak else None

        expect_denied = any(
            (rel := related_of(zaak)) is not None and not self._readable(rel, auths)
            for zaak in primaries
        )

        expand = [direction] + ([f"{direction}.rollen"] if with_rollen else [])
        response = self._request(endpoint, expand, primary, hoofdzaak, deelzaak)

        if expect_denied:
            self._assert_denied(response)
            return

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        results = self._results(response, endpoint)

        for result in results:
            zaak = hoofdzaak if result["url"] == _absolute(hoofdzaak) else deelzaak
            rel = related_of(zaak)
            expanded_urls = {
                obj["url"] for obj in _as_list(result.get("_expand", {}).get(direction))
            }
            if rel is not None:
                self.assertIn(_absolute(rel), expanded_urls)

        for item in _iter_expanded(results):
            if not urlparse(item["url"]).path.startswith(ZAKEN_API_PATH):
                continue
            direct = self.client.get(item["url"], **ZAAK_READ_KWARGS)
            self.assertEqual(
                direct.status_code,
                status.HTTP_200_OK,
                f"{item['url']} is embedded in _expand, "
                f"but a direct GET returns {direct.status_code}",
            )

    def test_poc_unauthorized_zaaktype_deelzaak_denied(self):
        hoofdzaak, deelzaak = self._create_hierarchy(VA.openbaar, VA.geheim)
        self._authorize(self.zaaktype_a, VA.openbaar)

        response = self.client.get(reverse(deelzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(reverse(deelzaak.rol_set.get()))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        for endpoint in ("detail", "list", "zoek"):
            for expand in (["deelzaken"], ["deelzaken", "deelzaken.rollen"]):
                with self.subTest(endpoint=endpoint, expand=expand):
                    response = self._request(
                        endpoint, expand, hoofdzaak, hoofdzaak, deelzaak
                    )
                    self._assert_denied(response)

    def test_deelzaken_list_denied_if_any_deelzaak_unauthorized(self):
        """
        ``deelzaken`` is a list: one unauthorized deelzaak denies the whole
        request, it does not just get silently dropped from the list while
        the other, authorized deelzaak is still returned.
        """
        hoofdzaak = ZaakFactory.create(
            zaaktype=self.zaaktype_a, vertrouwelijkheidaanduiding=VA.openbaar
        )
        deelzaak_ok = ZaakFactory.create(
            zaaktype=self.zaaktype_b,
            vertrouwelijkheidaanduiding=VA.openbaar,
            hoofdzaak=hoofdzaak,
        )
        deelzaak_denied = ZaakFactory.create(
            zaaktype=self.zaaktype_b,
            vertrouwelijkheidaanduiding=VA.geheim,
            hoofdzaak=hoofdzaak,
        )
        self._authorize(self.zaaktype_a, VA.openbaar)
        # max VA openbaar: deelzaak_ok is in reach, deelzaak_denied (geheim) is not
        self._authorize(self.zaaktype_b, VA.openbaar)

        response = self.client.get(reverse(deelzaak_ok), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.get(reverse(deelzaak_denied), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(
            reverse(hoofdzaak), {"expand": "deelzaken"}, **ZAAK_READ_KWARGS
        )

        self._assert_denied(response)
        self.assertNotIn(str(deelzaak_ok.uuid), response.content.decode())

    def test_poc_narrative_matches_security_report(self):
        """
        End-to-end replay of the security report's test:

        1. list /zaken            -> only HOOFDZAAK-A-OPENBAAR
        2. detail DEELZAAK-B       -> 403 (object check works)
        3. expand=deelzaken        -> must now be denied, not leak DEELZAAK-B
        4. _zoek + expand          -> same
        5. list + expand           -> same
        6. expand=deelzaken.rollen -> must not leak the BSN either
        7. /rollen?zaak=DEELZAAK-B -> 0 (direct path to those rollen is closed)
        8. an admin token sees both zaken (sanity control)
        """
        hoofdzaak, deelzaak = self._create_hierarchy(VA.openbaar, VA.geheim)
        self._authorize(self.zaaktype_a, VA.openbaar)

        # 1. LIST /zaken: authorization filter shows only zaaktype A
        response = self.client.get(reverse("zaak-list"), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["url"], _absolute(hoofdzaak))

        # 2. GET deelzaak_B direct: object-level check denies it
        response = self.client.get(reverse(deelzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["code"], "permission_denied")

        # 3. GET hoofdzaak_A?expand=deelzaken: no more leak, whole request denied
        response = self.client.get(
            reverse(hoofdzaak), {"expand": "deelzaken"}, **ZAAK_READ_KWARGS
        )
        self._assert_denied(response)

        # 4. POST /zaken/_zoek with expand=[deelzaken]: same
        response = self.client.post(
            reverse("zaak--zoek"),
            {"uuid__in": [str(hoofdzaak.uuid)], "expand": ["deelzaken"]},
            **ZAAK_WRITE_KWARGS,
        )
        self._assert_denied(response)

        # 5. LIST /zaken?expand=deelzaken: same
        response = self.client.get(
            reverse("zaak-list"), {"expand": "deelzaken"}, **ZAAK_READ_KWARGS
        )
        self._assert_denied(response)

        # 6. expand=deelzaken,deelzaken.rollen: no PII escalation either
        response = self.client.get(
            reverse(hoofdzaak),
            {"expand": "deelzaken,deelzaken.rollen"},
            **ZAAK_READ_KWARGS,
        )
        self._assert_denied(response)

        # 7. Control: the direct path to DEELZAAK-B's rollen is already closed
        response = self.client.get(
            reverse("rol-list"),
            {"zaak": f"http://openzaak.nl{reverse(deelzaak)}"},
            **ZAAK_READ_KWARGS,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        self.assertEqual(response.json()["count"], 0)

        # 8. Control: a heeft_alle_autorisaties token sees both zaken
        admin_client_id, admin_secret = "poc-admin", "poc-admin-secret"
        JWTSecret.objects.get_or_create(
            identifier=admin_client_id, defaults={"secret": admin_secret}
        )
        Applicatie.objects.create(
            client_ids=[admin_client_id],
            label="poc-admin",
            heeft_alle_autorisaties=True,
        )
        admin_token = generate_jwt(
            admin_client_id, admin_secret, "poc_admin_user", "PoC Admin"
        )
        admin_client = APIClient()
        admin_client.credentials(HTTP_AUTHORIZATION=admin_token)
        response = admin_client.get(reverse("zaak-list"), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["count"], 2)

    def test_roltype_expand_only_checks_catalogi_component_scope(self):
        hoofdzaak, deelzaak = self._create_hierarchy(VA.openbaar, VA.openbaar)
        self._authorize(self.zaaktype_a, VA.openbaar)
        self._authorize(self.zaaktype_b, VA.openbaar)
        roltype = deelzaak.rol_set.get().roltype
        expand = "deelzaken,deelzaken.rollen,deelzaken.rollen.roltype"

        # Control: ztc is not a valid CatalogusAutorisatie.component choice
        valid_components = dict(
            CatalogusAutorisatie._meta.get_field("component").choices
        )
        self.assertNotIn(ComponentTypes.ztc, valid_components)

        # Without catalogi.lezen both direct access and expand are denied.
        response = self.client.get(reverse(roltype))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.get(
            reverse(hoofdzaak), {"expand": expand}, **ZAAK_READ_KWARGS
        )
        self._assert_denied(response)

        # Granting catalogi.lezen
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.ztc,
            scopes=[SCOPE_CATALOGI_READ],
        )
        response = self.client.get(reverse(roltype))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.get(
            reverse(hoofdzaak), {"expand": expand}, **ZAAK_READ_KWARGS
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        rol_data = response.json()["_expand"]["deelzaken"][0]["_expand"]["rollen"][0]
        self.assertIn("roltype", rol_data["_expand"])
        self.assertEqual(rol_data["_expand"]["roltype"]["url"], _absolute(roltype))

    def test_status_expand_denied_when_its_own_zaak_is_unauthorized(self):
        zaak_a = ZaakFactory.create(
            zaaktype=self.zaaktype_a, vertrouwelijkheidaanduiding=VA.openbaar
        )
        zaak_b = ZaakFactory.create(
            zaaktype=self.zaaktype_b, vertrouwelijkheidaanduiding=VA.geheim
        )
        status_b = StatusFactory.create(
            zaak=zaak_b, statustoelichting=f"{MARKER}: status van zaak B"
        )
        zio = ZaakInformatieObjectFactory.create(zaak=zaak_a)
        zio.status = status_b
        zio.save()

        self._authorize(self.zaaktype_a, VA.openbaar)

        response = self.client.get(reverse(zaak_b), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.get(reverse(status_b))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(
            reverse(zio), {"expand": "status"}, **ZAAK_READ_KWARGS
        )
        self._assert_denied(response)

        # once authorized for zaaktype B (up to geheim) too, the
        # exact same expand succeeds and returns the status in full
        self._authorize(self.zaaktype_b, VA.geheim)
        response = self.client.get(
            reverse(zio), {"expand": "status"}, **ZAAK_READ_KWARGS
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        self.assertEqual(
            response.json()["_expand"]["status"]["url"], _absolute(status_b)
        )

    def test_besluit_expand_denied_when_besluittype_unauthorized(self):
        zaak = ZaakFactory.create(
            zaaktype=self.zaaktype_a, vertrouwelijkheidaanduiding=VA.openbaar
        )
        besluit = BesluitFactory.create(zaak=zaak)
        ZaakBesluit.objects.get(zaak=zaak, besluit=besluit)

        self._authorize(self.zaaktype_a, VA.openbaar)
        list_url = reverse("zaakbesluit-list", kwargs={"zaak_uuid": zaak.uuid})

        # check the zaak is readable, the besluit directly is not
        response = self.client.get(reverse(zaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.get(reverse(besluit))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # No besluiten.lezen
        response = self.client.get(list_url, {"expand": "besluit"}, **ZAAK_READ_KWARGS)
        self._assert_denied(response)

        # besluiten.lezen granted
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.brc,
            scopes=[SCOPE_BESLUITEN_ALLES_LEZEN],
            besluittype=_absolute(BesluitTypeFactory.create()),
        )
        response = self.client.get(list_url, {"expand": "besluit"}, **ZAAK_READ_KWARGS)
        self._assert_denied(response)

        # check
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.brc,
            scopes=[SCOPE_BESLUITEN_ALLES_LEZEN],
            besluittype=_absolute(besluit.besluittype),
        )
        response = self.client.get(list_url, {"expand": "besluit"}, **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        self.assertEqual(
            response.json()[0]["_expand"]["besluit"]["url"], _absolute(besluit)
        )

    def test_same_zaak_without_expand_still_readable(self):
        """Only the expand is denied, not the zaak itself."""
        hoofdzaak, _deelzaak = self._create_hierarchy(VA.openbaar, VA.geheim)
        self._authorize(self.zaaktype_a, VA.openbaar)

        response = self.client.get(reverse(hoofdzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # an authorized relation of the same zaak can still be expanded
        response = self.client.get(
            reverse(hoofdzaak), {"expand": "rollen"}, **ZAAK_READ_KWARGS
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.json()["_expand"]["rollen"]), 1)

    def test_deelzaak_above_max_va_denied(self):
        """Zaaktype authorized, only the confidentiality level is too high."""
        hoofdzaak, deelzaak = self._create_hierarchy(VA.openbaar, VA.geheim)
        self._authorize(self.zaaktype_a, VA.openbaar)
        self._authorize(self.zaaktype_b, VA.openbaar)

        response = self.client.get(reverse(deelzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(
            reverse(hoofdzaak),
            {"expand": "deelzaken,deelzaken.rollen"},
            **ZAAK_READ_KWARGS,
        )
        self._assert_denied(response)

    def test_unauthorized_hoofdzaak_denied(self):
        hoofdzaak, deelzaak = self._create_hierarchy(
            VA.geheim, VA.openbaar, secret="hoofdzaak"
        )
        self._authorize(self.zaaktype_b, VA.openbaar)

        response = self.client.get(reverse(hoofdzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(
            reverse(deelzaak),
            {"expand": "hoofdzaak,hoofdzaak.rollen"},
            **ZAAK_READ_KWARGS,
        )
        self._assert_denied(response)

    def test_unauthorized_primary_denied_with_expand(self):
        """
        An unauthorized primary zaak stays a 403 when ``expand`` is requested:
        the object permission check runs before the expand check.
        """
        _hoofdzaak, deelzaak = self._create_hierarchy(
            VA.openbaar, VA.openbaar, secret="deelzaak"
        )
        self._authorize(self.zaaktype_a, VA.openbaar)

        response = self.client.get(reverse(deelzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(
            reverse(deelzaak),
            {"expand": "hoofdzaak,rollen"},
            **ZAAK_READ_KWARGS,
        )
        self._assert_denied(response)

    def test_authorized_deelzaak_is_expanded(self):
        hoofdzaak, deelzaak = self._create_hierarchy(VA.openbaar, VA.geheim)
        self._authorize(self.zaaktype_a, VA.openbaar)
        self._authorize(self.zaaktype_b, VA.zeer_geheim)

        response = self.client.get(
            reverse(hoofdzaak),
            {"expand": "deelzaken,deelzaken.rollen"},
            **ZAAK_READ_KWARGS,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        deelzaken = _as_list(response.json()["_expand"].get("deelzaken"))
        self.assertEqual([d["url"] for d in deelzaken], [_absolute(deelzaak)])
        self.assertEqual(len(deelzaken[0]["_expand"]["rollen"]), 1)


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver"])
class EmptyAuthorizationFilterTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = False

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()

        # catalogus X: the only one the token is authorized for, it has a
        # zaaktype but no informatieobjecttypen
        cls.catalogus_x = CatalogusFactory.create()
        cls.zaaktype = ZaakTypeFactory.create(concept=False, catalogus=cls.catalogus_x)
        # catalogus Y: not authorized, holds the documents' type
        cls.catalogus_y = CatalogusFactory.create()
        cls.iotype_y = InformatieObjectTypeFactory.create(
            concept=False, catalogus=cls.catalogus_y
        )

        cls.zaak = ZaakFactory.create(
            zaaktype=cls.zaaktype, vertrouwelijkheidaanduiding=VA.openbaar
        )
        cls.document = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype=cls.iotype_y,
            vertrouwelijkheidaanduiding=VA.openbaar,
        )
        ZaakInformatieObjectFactory.create(
            zaak=cls.zaak, informatieobject=cls.document.canonical
        )

    def _authorize_zaken(self):
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            zaaktype=f"http://testserver{reverse(self.zaaktype)}",
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

    def _authorize_documenten_for_catalogus_x(self):
        CatalogusAutorisatie.objects.create(
            applicatie=self.applicatie,
            catalogus=self.catalogus_x,
            component=ComponentTypes.drc,
            scopes=[SCOPE_DOCUMENTEN_ALLES_LEZEN],
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

    def test_documenten_list_with_catalogus_without_informatieobjecttypen(self):
        self._authorize_documenten_for_catalogus_x()

        # precondition: the document itself is not readable
        response = self.client.get(reverse(self.document))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(reverse("enkelvoudiginformatieobject-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["count"], 0)

    def test_zaken_list_with_catalogus_without_zaaktypen(self):
        empty_catalogus = CatalogusFactory.create()
        CatalogusAutorisatie.objects.create(
            applicatie=self.applicatie,
            catalogus=empty_catalogus,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

        response = self.client.get(reverse(self.zaak), **ZAAK_READ_KWARGS)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(reverse("zaak-list"), **ZAAK_READ_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["count"], 0)

    def test_expand_informatieobject_of_unauthorized_catalogus_denied(self):
        self._authorize_zaken()
        self._authorize_documenten_for_catalogus_x()

        response = self.client.get(
            reverse("zaak-list"),
            {
                "expand": "zaakinformatieobjecten,zaakinformatieobjecten.informatieobject"
            },
            **ZAAK_READ_KWARGS,
        )

        self.assertEqual(
            response.status_code, status.HTTP_403_FORBIDDEN, response.content
        )
        self.assertNotIn(self.document.identificatie, response.content.decode())

    def test_expand_informatieobject_of_authorized_catalogus_allowed(self):
        """Control: a document of an authorized catalogus is still expanded."""
        self._authorize_zaken()
        CatalogusAutorisatie.objects.create(
            applicatie=self.applicatie,
            catalogus=self.catalogus_y,
            component=ComponentTypes.drc,
            scopes=[SCOPE_DOCUMENTEN_ALLES_LEZEN],
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

        response = self.client.get(
            reverse("zaak-list"),
            {
                "expand": "zaakinformatieobjecten,zaakinformatieobjecten.informatieobject"
            },
            **ZAAK_READ_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        zio = response.json()["results"][0]["_expand"]["zaakinformatieobjecten"][0]
        self.assertEqual(
            zio["_expand"]["informatieobject"]["identificatie"],
            self.document.identificatie,
        )


EXTERNAL_DRC = "https://external.documenten.nl/api/v1/"


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver"])
class ExternalDocumentExpandTests(JWTAuthMixin, APITestCase):
    """
    Open Zaak fetches an external document with its own credentials: expand
    must not hand it to a token that may not read it.
    """

    heeft_alle_autorisaties = False

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()
        ServiceFactory.create(
            api_type=APITypes.drc,
            api_root=EXTERNAL_DRC,
            auth_type=AuthTypes.no_auth,
        )
        catalogus = CatalogusFactory.create()
        zaaktype = ZaakTypeFactory.create(concept=False, catalogus=catalogus)
        cls.iotype_readable = InformatieObjectTypeFactory.create(
            concept=False, catalogus=catalogus
        )
        cls.iotype_unreadable = InformatieObjectTypeFactory.create(
            concept=False, catalogus=catalogus
        )
        cls.zaak = ZaakFactory.create(
            zaaktype=zaaktype, vertrouwelijkheidaanduiding=VA.openbaar
        )
        Autorisatie.objects.create(
            applicatie=cls.applicatie,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            zaaktype=_absolute(zaaktype),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )
        Autorisatie.objects.create(
            applicatie=cls.applicatie,
            component=ComponentTypes.drc,
            scopes=[SCOPE_DOCUMENTEN_ALLES_LEZEN],
            informatieobjecttype=_absolute(cls.iotype_readable),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

    def setUp(self):
        super().setUp()
        fetcher.cache.clear()
        self.addCleanup(fetcher.cache.clear)

    def _expand_external_document(self, informatieobjecttype: str | None):
        document = f"{EXTERNAL_DRC}enkelvoudiginformatieobjecten/{uuid.uuid4()}"
        data = get_eio_response(
            document,
            informatieobjecttype=informatieobjecttype,
            vertrouwelijkheidaanduiding=VA.openbaar,
            titel=MARKER,
        )
        if informatieobjecttype is None:
            # loose-fk refuses null, but a response can leave the field out
            del data["informatieobjecttype"]
        with requests_mock.Mocker() as m:
            mock_drc_oas_get(m)
            m.get(document, json=data)
            ZaakInformatieObjectFactory.create(
                zaak=self.zaak, informatieobject=document
            )
            return self.client.get(
                reverse(self.zaak),
                {
                    "expand": "zaakinformatieobjecten,zaakinformatieobjecten.informatieobject"
                },
                **ZAAK_READ_KWARGS,
            )

    def test_external_document_of_unreadable_type_denied(self):
        response = self._expand_external_document(_absolute(self.iotype_unreadable))

        self.assertEqual(
            response.status_code, status.HTTP_403_FORBIDDEN, response.content
        )
        self.assertNotIn(MARKER, response.content.decode())

    def test_external_document_without_informatieobjecttype_denied(self):
        # ``has_auth`` doesn't filter on a field that is None, so a type that
        # can't be read would match the Autorisatie for any type
        response = self._expand_external_document(None)

        self.assertEqual(
            response.status_code, status.HTTP_403_FORBIDDEN, response.content
        )
        self.assertNotIn(MARKER, response.content.decode())

    def test_external_document_of_readable_type_expanded(self):
        response = self._expand_external_document(_absolute(self.iotype_readable))

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        zio = response.json()["_expand"]["zaakinformatieobjecten"][0]
        self.assertEqual(zio["_expand"]["informatieobject"]["titel"], MARKER)


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver"])
class AlleenIsGereedVoorPublicatieExpandTests(JWTAuthMixin, HypothesisTestCase):
    """
    An applicatie with ``alleen_is_gereed_voor_publicatie`` reads only
    documents whose ``is_gereed_voor_publicatie`` is True: expand must not
    embed the others. These endpoints reach a document without the list
    filter on the flag.
    """

    client_class = APIClient
    heeft_alle_autorisaties = False
    expand = {
        "zio_detail": "informatieobject",
        "status_detail": "zaakinformatieobjecten,zaakinformatieobjecten.informatieobject",
        "status_list": "zaakinformatieobjecten,zaakinformatieobjecten.informatieobject",
    }

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()
        ServiceFactory.create(
            api_type=APITypes.drc,
            api_root=EXTERNAL_DRC,
            auth_type=AuthTypes.no_auth,
        )
        catalogus = CatalogusFactory.create()
        cls.zaaktype = ZaakTypeFactory.create(concept=False, catalogus=catalogus)
        cls.iotype = InformatieObjectTypeFactory.create(
            concept=False, catalogus=catalogus
        )
        Autorisatie.objects.create(
            applicatie=cls.applicatie,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            zaaktype=_absolute(cls.zaaktype),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )
        Autorisatie.objects.create(
            applicatie=cls.applicatie,
            component=ComponentTypes.drc,
            scopes=[SCOPE_DOCUMENTEN_ALLES_LEZEN],
            informatieobjecttype=_absolute(cls.iotype),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

    def setUp(self):
        if not hasattr(self, "client"):
            self.client = self.client_class()
        super().setUp()
        fetcher.cache.clear()
        self.addCleanup(fetcher.cache.clear)

    def setup_example(self):
        super().setup_example()
        token = generate_jwt(
            self.client_id, self.secret, self.user_id, self.user_representation
        )
        self.client.credentials(HTTP_AUTHORIZATION=token)

    def _create_zio(self, m: requests_mock.Mocker, external: bool, gereed):
        """A ZIO of a new zaak, linked to a status of that zaak."""
        zaak = ZaakFactory.create(
            zaaktype=self.zaaktype, vertrouwelijkheidaanduiding=VA.openbaar
        )
        status_ = StatusFactory.create(zaak=zaak, statustype__zaaktype=self.zaaktype)
        if external:
            document = f"{EXTERNAL_DRC}enkelvoudiginformatieobjecten/{uuid.uuid4()}"
            m.get(
                document,
                json=get_eio_response(
                    document,
                    informatieobjecttype=_absolute(self.iotype),
                    vertrouwelijkheidaanduiding=VA.openbaar,
                    titel=MARKER,
                    isGereedVoorPublicatie=gereed,
                ),
            )
            return ZaakInformatieObjectFactory.create(
                zaak=zaak, status=status_, informatieobject=document
            )
        document = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype=self.iotype,
            vertrouwelijkheidaanduiding=VA.openbaar,
            titel=MARKER,
            is_gereed_voor_publicatie=gereed,
        )
        return ZaakInformatieObjectFactory.create(
            zaak=zaak, status=status_, informatieobject=document.canonical
        )

    @settings(max_examples=100, deadline=None)
    @given(
        alleen_is_gereed=st.booleans(),
        is_gereed=st.sampled_from([True, False, None]),
        external=st.booleans(),
        endpoint=st.sampled_from(["zio_detail", "status_detail", "status_list"]),
    )
    def test_expand_embeds_only_documents_gereed_voor_publicatie(
        self, alleen_is_gereed, is_gereed, external, endpoint
    ):
        Applicatie.objects.filter(pk=self.applicatie.pk).update(
            alleen_is_gereed_voor_publicatie=alleen_is_gereed
        )

        with requests_mock.Mocker() as m:
            mock_drc_oas_get(m)
            zio = self._create_zio(m, external, is_gereed)
            url = {
                "zio_detail": reverse(zio),
                "status_detail": reverse(zio.status),
                "status_list": reverse("status-list"),
            }[endpoint]
            response = self.client.get(url, {"expand": self.expand[endpoint]})

        if alleen_is_gereed and is_gereed is not True:
            self.assertEqual(
                response.status_code, status.HTTP_403_FORBIDDEN, response.content
            )
            self.assertEqual(response.json()["code"], "permission_denied")
            self.assertNotIn(MARKER, response.content.decode())
            return

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        data = response.json()
        results = data["results"] if endpoint == "status_list" else [data]
        self.assertIn(MARKER, [item.get("titel") for item in _iter_expanded(results)])


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver"])
class ExpandAuthorizationQueryCountTests(JWTAuthMixin, APITestCase):
    """
    The queries of ``zaak-list?expand=...`` are ``a + b * zaken``; checking
    every embedded object must keep ``b`` at 0, so two sizes decide it.
    """

    heeft_alle_autorisaties = False
    expand = (
        "status,rollen,zaakinformatieobjecten,zaakinformatieobjecten.informatieobject"
    )

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()
        cls.catalogus = CatalogusFactory.create()
        cls.zaaktype = ZaakTypeFactory.create(concept=False, catalogus=cls.catalogus)
        cls.iotype = InformatieObjectTypeFactory.create(
            concept=False, catalogus=cls.catalogus
        )

    def _create_zaken(self, n):
        for _ in range(n):
            zaak = ZaakFactory.create(
                zaaktype=self.zaaktype, vertrouwelijkheidaanduiding=VA.openbaar
            )
            for _ in range(2):
                StatusFactory.create(zaak=zaak, statustype__zaaktype=self.zaaktype)
                RolFactory.create(zaak=zaak, roltype__zaaktype=self.zaaktype)
                document = EnkelvoudigInformatieObjectFactory.create(
                    informatieobjecttype=self.iotype,
                    vertrouwelijkheidaanduiding=VA.openbaar,
                )
                ZaakInformatieObjectFactory.create(
                    zaak=zaak, informatieobject=document.canonical
                )

    def _queries(self, zaken):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                reverse("zaak-list"), {"expand": self.expand}, **ZAAK_READ_KWARGS
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        self.assertEqual(response.json()["count"], zaken)
        return len(queries)

    def _assert_flat(self):
        self._create_zaken(2)
        with_two = self._queries(2)
        self._create_zaken(2)
        self.assertEqual(self._queries(4), with_two)

    def test_autorisatie_per_type(self):
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            zaaktype=_absolute(self.zaaktype),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.drc,
            scopes=[SCOPE_DOCUMENTEN_ALLES_LEZEN],
            informatieobjecttype=_absolute(self.iotype),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

        self._assert_flat()

    def test_catalogus_autorisatie(self):
        for component, scope in (
            (ComponentTypes.zrc, SCOPE_ZAKEN_ALLES_LEZEN),
            (ComponentTypes.drc, SCOPE_DOCUMENTEN_ALLES_LEZEN),
        ):
            CatalogusAutorisatie.objects.create(
                applicatie=self.applicatie,
                catalogus=self.catalogus,
                component=component,
                scopes=[scope],
                max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
            )

        self._assert_flat()


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver"])
class ExpandObjectPermissionMainObjectTests(JWTAuthMixin, APITestCase):
    """
    ``ZaakEigenschapViewSet`` takes its zaak from the URL, so no API path
    expands an eigenschap of another zaak yet; the check must still find the
    zaak instead of passing.
    """

    heeft_alle_autorisaties = False

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()
        zaaktype = ZaakTypeFactory.create(concept=False)
        cls.readable_zaak = ZaakFactory.create(
            zaaktype=zaaktype, vertrouwelijkheidaanduiding=VA.openbaar
        )
        cls.unreadable_zaak = ZaakFactory.create(
            vertrouwelijkheidaanduiding=VA.openbaar
        )
        Autorisatie.objects.create(
            applicatie=cls.applicatie,
            component=ComponentTypes.zrc,
            scopes=[SCOPE_ZAKEN_ALLES_LEZEN],
            zaaktype=_absolute(zaaktype),
            max_vertrouwelijkheidaanduiding=VA.zeer_geheim,
        )

    def _request(self) -> Request:
        request = Request(APIRequestFactory().get("/"))
        token = generate_jwt(self.client_id, self.secret, "user", "User")
        request.jwt_auth = JWTAuth(token.split(" ", 1)[1])
        return request

    def test_eigenschap_of_unreadable_zaak_denied(self):
        eigenschap = ZaakEigenschapFactory.create(zaak=self.unreadable_zaak)

        self.assertFalse(
            has_expand_object_permission(
                self._request(), ZaakEigenschapViewSet, eigenschap
            )
        )

    def test_eigenschap_of_readable_zaak_allowed(self):
        eigenschap = ZaakEigenschapFactory.create(zaak=self.readable_zaak)

        self.assertTrue(
            has_expand_object_permission(
                self._request(), ZaakEigenschapViewSet, eigenschap
            )
        )


def _without(path: str) -> dict:
    return {
        name: entry
        for name, entry in RolViewSet.inclusion_viewsets.items()
        if name != path
    }


@tag("expand-authorization")
class InclusionViewsetsTests(JWTAuthMixin, APITestCase):
    """
    ``expand`` authorizes an embedded object with the viewset of its path in
    ``inclusion_viewsets``: a path without one is denied, and the system check
    reports it.
    """

    heeft_alle_autorisaties = True

    def test_check_reports_path_without_entry(self):
        with patch.object(
            RolViewSet, "inclusion_viewsets", _without("statussen.statustype")
        ):
            errors = check_expand_inclusion_viewsets(None)

        self.assertEqual(
            [(error.id, error.obj) for error in errors],
            [("openzaak.expand.E001", RolViewSet)],
        )
        self.assertIn("statussen.statustype", errors[0].msg)

    def test_check_reports_unimportable_viewset(self):
        entries = {
            **RolViewSet.inclusion_viewsets,
            "roltype": ("_roltype", "openzaak.components.no.such.ViewSet"),
        }
        with patch.object(RolViewSet, "inclusion_viewsets", entries):
            errors = check_expand_inclusion_viewsets(None)

        self.assertEqual(
            [(error.id, error.obj) for error in errors],
            [("openzaak.expand.E002", RolViewSet)],
        )

    def test_expand_path_without_entry_denied(self):
        rol = RolFactory.create()
        StatusFactory.create(
            zaak=rol.zaak, statustype__zaaktype=rol.zaak.zaaktype, gezetdoor=rol
        )

        with patch.object(
            RolViewSet, "inclusion_viewsets", _without("statussen.statustype")
        ):
            response = self.client.get(
                reverse("rol-list"),
                {"expand": "statussen,statussen.statustype"},
                **ZAAK_READ_KWARGS,
            )

        self.assertEqual(
            response.status_code, status.HTTP_403_FORBIDDEN, response.content
        )

    def test_check_reports_viewset_without_permission_main_object(self):
        with patch.object(ZaakEigenschapViewSet, "permission_main_object", None):
            errors = check_expand_inclusion_viewsets(None)

        self.assertEqual(
            [(error.id, error.obj) for error in errors],
            [("openzaak.expand.E003", ZaakEigenschapViewSet)],
        )
        self.assertIn("ZaakViewSet:eigenschappen", errors[0].msg)
