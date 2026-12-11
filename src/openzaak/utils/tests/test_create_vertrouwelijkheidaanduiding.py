# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
"""
Creating a zaak or document above the token's max_vertrouwelijkheidaanduiding.

A create request may leave ``vertrouwelijkheidaanduiding`` out; the object then
gets its type's default. The permission check must check that default against
the token's maximum instead of skipping the field (security-issues#13).
"""

from base64 import b64encode
from enum import Enum, auto
from typing import ClassVar

from django.db.models import Model
from django.test import override_settings, tag

from hypothesis import example, given, settings, strategies as st
from hypothesis.extra.django import TestCase as HypothesisTestCase
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APIClient
from vng_api_common.authorizations.models import Autorisatie
from vng_api_common.authorizations.utils import generate_jwt
from vng_api_common.constants import ComponentTypes, VertrouwelijkheidsAanduiding
from vng_api_common.tests import reverse

from openzaak.components.catalogi.models.informatieobjecttype import (
    InformatieObjectType,
)
from openzaak.components.catalogi.models.statustype import StatusType
from openzaak.components.catalogi.models.zaaktype import ZaakType
from openzaak.components.catalogi.tests.factories import (
    CatalogusFactory,
    InformatieObjectTypeFactory,
    StatusTypeFactory,
    ZaakTypeFactory,
    ZaakTypeInformatieObjectTypeFactory,
)
from openzaak.components.documenten.api.scopes import SCOPE_DOCUMENTEN_AANMAKEN
from openzaak.components.documenten.models import EnkelvoudigInformatieObject
from openzaak.components.zaken.api.scopes import (
    SCOPE_ZAKEN_BIJWERKEN,
    SCOPE_ZAKEN_CREATE,
)
from openzaak.components.zaken.models import Zaak
from openzaak.components.zaken.tests.factories import ZaakFactory
from openzaak.components.zaken.tests.utils import ZAAK_WRITE_KWARGS
from openzaak.tests.utils import JWTAuthMixin

VA = VertrouwelijkheidsAanduiding

# use a subset
VALUES = (VA.openbaar, VA.zaakvertrouwelijk, VA.geheim)
"A subset of VA, low, middle and high"

# the bug:
LEFT_OUT_ABOVE_MAX = {
    "max_va": VA.zaakvertrouwelijk,
    "default": VA.geheim,
    "given_va": None,
}
"None given, but a default that is above the max VA"


class CreatePath(Enum):
    zaak = auto()
    zaak_registreren = auto()
    document = auto()
    document_registreren = auto()


def _absolute(obj: Model) -> str:
    return f"http://testserver{reverse(obj)}"


@tag("gh-security-issues-13")
@override_settings(ALLOWED_HOSTS=["testserver"])
class CreateVertrouwelijkheidaanduidingTests(JWTAuthMixin, HypothesisTestCase):
    client_class = APIClient
    heeft_alle_autorisaties = False

    zaaktypen: ClassVar[dict[VA, ZaakType]]
    statustypen: ClassVar[dict[VA, StatusType]]
    informatieobjecttypen: ClassVar[dict[VA, InformatieObjectType]]
    zaak: ClassVar[Zaak]

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # every example grants its own autorisaties
        Autorisatie.objects.filter(applicatie=cls.applicatie).delete()

        catalogus = CatalogusFactory.create()
        cls.zaaktypen = {
            va: ZaakTypeFactory.create(
                concept=False, catalogus=catalogus, vertrouwelijkheidaanduiding=va
            )
            for va in VALUES
        }
        # the first status of a zaak, not its end status
        cls.statustypen = {
            va: StatusTypeFactory.create_batch(2, zaaktype=zaaktype)[0]
            for va, zaaktype in cls.zaaktypen.items()
        }
        cls.informatieobjecttypen = {
            va: InformatieObjectTypeFactory.create(
                concept=False, catalogus=catalogus, vertrouwelijkheidaanduiding=va
            )
            for va in VALUES
        }

        # where document_registreren adds its document: openbaar, so it's
        # readable within any max
        zaaktype = ZaakTypeFactory.create(
            concept=False, catalogus=catalogus, vertrouwelijkheidaanduiding=VA.openbaar
        )
        for informatieobjecttype in cls.informatieobjecttypen.values():
            ZaakTypeInformatieObjectTypeFactory.create(
                zaaktype=zaaktype, informatieobjecttype=informatieobjecttype
            )
        cls.zaak = ZaakFactory.create(
            zaaktype=zaaktype, vertrouwelijkheidaanduiding=VA.openbaar
        )

    def setUp(self):
        # hypothesis only creates a client per example, JWTAuthMixin needs one now
        if not hasattr(self, "client"):
            self.client = self.client_class()
        super().setUp()

    def setup_example(self):
        super().setup_example()
        token = generate_jwt(
            self.client_id, self.secret, self.user_id, self.user_representation
        )
        self.client.credentials(HTTP_AUTHORIZATION=token)

    def _grant(self, max_va: VA) -> None:
        """Autorisaties for every type, up to ``max_va``."""
        for zaaktype in [*self.zaaktypen.values(), self.zaak.zaaktype]:
            Autorisatie.objects.create(
                applicatie=self.applicatie,
                component=ComponentTypes.zrc,
                scopes=[SCOPE_ZAKEN_CREATE, SCOPE_ZAKEN_BIJWERKEN],
                zaaktype=_absolute(zaaktype),
                max_vertrouwelijkheidaanduiding=max_va,
            )
        for informatieobjecttype in self.informatieobjecttypen.values():
            Autorisatie.objects.create(
                applicatie=self.applicatie,
                component=ComponentTypes.drc,
                scopes=[SCOPE_DOCUMENTEN_AANMAKEN],
                informatieobjecttype=_absolute(informatieobjecttype),
                max_vertrouwelijkheidaanduiding=max_va,
            )

    def _zaak(self, default: VA, given_va: VA | None) -> dict[str, str]:
        zaak = {
            "zaaktype": _absolute(self.zaaktypen[default]),
            "bronorganisatie": "517439943",
            "verantwoordelijkeOrganisatie": "517439943",
            "registratiedatum": "2026-01-01",
            "startdatum": "2026-01-01",
        }
        if given_va is not None:
            zaak["vertrouwelijkheidaanduiding"] = given_va
        return zaak

    def _document(self, default: VA, given_va: VA | None) -> dict[str, str]:
        document = {
            "bronorganisatie": "159351741",
            "creatiedatum": "2026-01-01",
            "titel": "titel",
            "auteur": "auteur",
            "taal": "nld",
            "bestandsnaam": "dummy.txt",
            "inhoud": b64encode(b"some file content").decode(),
            "informatieobjecttype": _absolute(self.informatieobjecttypen[default]),
        }
        if given_va is not None:
            document["vertrouwelijkheidaanduiding"] = given_va
        return document

    def _create(self, path: CreatePath, default: VA, given_va: VA | None) -> Response:
        """
        Create an object of the type with ``default``; ``given_va=None`` leaves
        the field out.
        """
        match path:
            case CreatePath.zaak:
                return self.client.post(
                    reverse("zaak-list"),
                    self._zaak(default, given_va),
                    **ZAAK_WRITE_KWARGS,
                )
            case CreatePath.zaak_registreren:
                return self.client.post(
                    reverse("registreerzaak-list"),
                    {
                        "zaak": self._zaak(default, given_va),
                        "rollen": [],
                        "status": {
                            "statustype": _absolute(self.statustypen[default]),
                            "datumStatusGezet": "2026-01-01T00:00:00",
                        },
                    },
                    **ZAAK_WRITE_KWARGS,
                )
            case CreatePath.document:
                return self.client.post(
                    reverse("enkelvoudiginformatieobject-list"),
                    self._document(default, given_va),
                )
            case CreatePath.document_registreren:
                return self.client.post(
                    reverse("registreerdocument-list"),
                    {
                        "enkelvoudiginformatieobject": self._document(
                            default, given_va
                        ),
                        "zaakinformatieobject": {"zaak": _absolute(self.zaak)},
                    },
                )

    def _stored(self, path: CreatePath) -> list[str]:
        """The vertrouwelijkheidaanduidingen of the objects the example created."""
        match path:
            case CreatePath.zaak | CreatePath.zaak_registreren:
                created = Zaak.objects.exclude(pk=self.zaak.pk)
            case CreatePath.document | CreatePath.document_registreren:
                created = EnkelvoudigInformatieObject.objects.all()
        return list(created.values_list("vertrouwelijkheidaanduiding", flat=True))

    @settings(deadline=None)
    @given(
        path=st.sampled_from(CreatePath),
        max_va=st.just(VA.zaakvertrouwelijk),
        default=st.sampled_from(VALUES),
        given_va=st.none() | st.sampled_from(VALUES),
    )
    @example(path=CreatePath.zaak, **LEFT_OUT_ABOVE_MAX)
    @example(path=CreatePath.zaak_registreren, **LEFT_OUT_ABOVE_MAX)
    @example(path=CreatePath.document, **LEFT_OUT_ABOVE_MAX)
    @example(path=CreatePath.document_registreren, **LEFT_OUT_ABOVE_MAX)
    def test_created_iff_within_max(
        self,
        path: CreatePath,
        max_va: VA,
        default: VA,
        given_va: VA | None,
    ):
        """
        A create succeeds iff the vertrouwelijkheidaanduiding the object gets
        (the given one, else its type's default) is within the token's max,
        and then that one is stored. Otherwise nothing is stored.
        """
        self._grant(max_va)
        on_create = default if given_va is None else given_va
        within_max = VA.values.index(on_create) <= VA.values.index(max_va)
        expected = (
            (status.HTTP_201_CREATED, [on_create])
            if within_max
            else (status.HTTP_403_FORBIDDEN, [])
        )

        response = self._create(path, default, given_va)

        self.assertEqual(
            (response.status_code, self._stored(path)), expected, response.data
        )
