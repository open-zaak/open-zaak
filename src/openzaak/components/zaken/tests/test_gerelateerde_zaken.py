# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
from django.test import override_settings, tag

import requests_mock
from rest_framework import status
from rest_framework.test import APITestCase
from vng_api_common.constants import VertrouwelijkheidsAanduiding
from vng_api_common.tests import get_validation_errors, reverse, reverse_lazy
from zgw_consumers.constants import APITypes
from zgw_consumers.test.factories import ServiceFactory

from openzaak.components.catalogi.tests.factories import ZaakTypeFactory
from openzaak.tests.utils import JWTAuthMixin, mock_zrc_oas_get

from ..constants import AardZaakRelatie, RichtingZaakRelatie
from ..models import RelevanteZaakRelatie, Zaak
from .factories import RelevanteZaakRelatieFactory, ZaakFactory
from .utils import ZAAK_READ_KWARGS, ZAAK_WRITE_KWARGS, get_zaak_response

ZAAK_EXTERNAL = (
    "https://externe.zaken.nl/api/v1/zaken/a620b183-d898-4576-ae94-3f21d43cc576"
)


def zaak_body(zaaktype_url: str, **extra) -> dict:
    return {
        "zaaktype": zaaktype_url,
        "bronorganisatie": "517439943",
        "verantwoordelijkeOrganisatie": "517439943",
        "registratiedatum": "2018-12-24",
        "startdatum": "2018-12-24",
        "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.openbaar,
        **extra,
    }


def relatie(url: str, richting=RichtingZaakRelatie.uitgaand, **extra) -> dict:
    return {
        "url": url,
        "richting": richting,
        "aardRelatie": AardZaakRelatie.vervolg,
        "overigeRelatie": "",
        "toelichting": "",
        **extra,
    }


@tag("external-urls")
@override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
class ExternalGerelateerdeZakenTestsTestCase(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True
    list_url = reverse_lazy(Zaak)

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        ServiceFactory.create(
            api_root="https://externe.zaken.nl/api/v1/",
            api_type=APITypes.zrc,
        )
        ServiceFactory.create(
            api_root="http://testserver.com/catalogi/api/v1/",
            api_type=APITypes.ztc,
        )

    def test_create_external_gerelateerde_zaak(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaaktype_url = f"http://testserver.com{reverse(zaaktype)}"

        with requests_mock.Mocker() as m:
            mock_zrc_oas_get(m)
            m.get(ZAAK_EXTERNAL, json=get_zaak_response(ZAAK_EXTERNAL, zaaktype_url))

            response = self.client.post(
                self.list_url,
                zaak_body(
                    zaaktype_url,
                    gerelateerdeZaken=[
                        {"url": ZAAK_EXTERNAL, "aardRelatie": AardZaakRelatie.vervolg}
                    ],
                ),
                **ZAAK_WRITE_KWARGS,
                HTTP_HOST="testserver.com",
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        data = response.json()
        self.assertEqual(data["gerelateerdeZaken"], [relatie(ZAAK_EXTERNAL)])
        # both attributes show the same (outgoing) relation
        self.assertEqual(
            data["relevanteAndereZaken"],
            [
                {
                    "url": ZAAK_EXTERNAL,
                    "aardRelatie": AardZaakRelatie.vervolg,
                    "overigeRelatie": "",
                    "toelichting": "",
                }
            ],
        )

        relation = RelevanteZaakRelatie.objects.get()
        self.assertEqual(relation._relevant_zaak_url, ZAAK_EXTERNAL)
        self.assertEqual(relation.aard_relatie, AardZaakRelatie.vervolg)

    def test_create_external_gerelateerde_zaak_does_not_create_duplicate_relations(
        self,
    ):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaaktype_url = f"http://testserver.com{reverse(zaaktype)}"

        with requests_mock.Mocker() as m:
            mock_zrc_oas_get(m)
            m.get(ZAAK_EXTERNAL, json=get_zaak_response(ZAAK_EXTERNAL, zaaktype_url))

            response = self.client.post(
                self.list_url,
                zaak_body(
                    zaaktype_url,
                    gerelateerdeZaken=[relatie(ZAAK_EXTERNAL), relatie(ZAAK_EXTERNAL)],
                ),
                **ZAAK_WRITE_KWARGS,
                HTTP_HOST="testserver.com",
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(RelevanteZaakRelatie.objects.count(), 1)

    def test_write_back_multiple_external_gerelateerde_zaken(self):
        zaaktype_url = f"http://testserver.com{reverse(ZaakTypeFactory.create())}"
        zaak = ZaakFactory.create()
        other_external = "https://externe.zaken.nl/api/v1/zaken/other"
        data = {"gerelateerdeZaken": [relatie(ZAAK_EXTERNAL), relatie(other_external)]}

        with requests_mock.Mocker() as m:
            mock_zrc_oas_get(m)
            for url in (ZAAK_EXTERNAL, other_external):
                m.get(url, json=get_zaak_response(url, zaaktype_url))

            def patch():
                response = self.client.patch(
                    f"http://testserver.com{reverse(zaak)}",
                    data,
                    **ZAAK_WRITE_KWARGS,
                    HTTP_HOST="testserver.com",
                )
                self.assertEqual(
                    response.status_code, status.HTTP_200_OK, response.data
                )
                self.assertEqual(
                    response.json()["gerelateerdeZaken"], data["gerelateerdeZaken"]
                )
                return set(zaak.relevante_andere_zaken.values_list("pk", flat=True))

            created = patch()
            self.assertEqual(len(created), 2)
            # unchanged relations are left as they are
            self.assertEqual(patch(), created)

    def test_create_external_gerelateerde_zaak_fail_bad_url(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaaktype_url = f"http://testserver.com{reverse(zaaktype)}"

        response = self.client.post(
            self.list_url,
            zaak_body(zaaktype_url, gerelateerdeZaken=[relatie("abcd")]),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        error = get_validation_errors(response, "gerelateerdeZaken.0.url")
        self.assertEqual(error["code"], "bad-url")

    def test_create_external_gerelateerde_zaak_fail_no_json_url(self):
        ServiceFactory.create(api_root="http://example.com/", api_type=APITypes.zrc)
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaaktype_url = f"http://testserver.com{reverse(zaaktype)}"

        with requests_mock.Mocker() as m:
            m.get("http://example.com/", status_code=200, text="<html></html>")

            response = self.client.post(
                self.list_url,
                zaak_body(
                    zaaktype_url, gerelateerdeZaken=[relatie(" http://example.com/")]
                ),
                **ZAAK_WRITE_KWARGS,
                HTTP_HOST="testserver.com",
            )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        error = get_validation_errors(response, "gerelateerdeZaken.0.url")
        self.assertEqual(error["code"], "invalid-resource")

    def test_create_external_gerelateerde_zaak_fail_invalid_schema(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaaktype_url = f"http://testserver.com{reverse(zaaktype)}"
        zaak_data = {
            "url": ZAAK_EXTERNAL,
            "uuid": "d781cd1b-f100-4051-9543-153b93299da4",
            "identificatie": "ZAAK-2019-0000000001",
            "bronorganisatie": "517439943",
            "omschrijving": "some zaak",
            "zaaktype": zaaktype_url,
        }

        with requests_mock.Mocker() as m:
            mock_zrc_oas_get(m)
            m.get(ZAAK_EXTERNAL, json=zaak_data)

            response = self.client.post(
                self.list_url,
                zaak_body(zaaktype_url, gerelateerdeZaken=[relatie(ZAAK_EXTERNAL)]),
                **ZAAK_WRITE_KWARGS,
                HTTP_HOST="testserver.com",
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken.0.url")
        self.assertEqual(error["code"], "invalid-resource")

    def test_create_external_gerelateerde_zaak_fail_unknown_service(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaaktype_url = f"http://testserver.com{reverse(zaaktype)}"

        response = self.client.post(
            self.list_url,
            zaak_body(
                zaaktype_url,
                gerelateerdeZaken=[
                    relatie("https://other-externe.zaken.nl/api/v1/zaken/1")
                ],
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        error = get_validation_errors(response, "gerelateerdeZaken.0.url")
        self.assertEqual(error["code"], "unknown-service")

    def test_update_make_gerelateerde_zaken_empty(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        zaak_url = f"http://testserver.com{reverse(zaak)}"
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=ZAAK_EXTERNAL)

        response = self.client.patch(
            zaak_url,
            {"gerelateerdeZaken": []},
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.json()["gerelateerdeZaken"], [])
        self.assertFalse(RelevanteZaakRelatie.objects.exists())


@override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
class LocalGerelateerdeZakenTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True
    list_url = reverse_lazy(Zaak)

    @staticmethod
    def _url(zaak: Zaak) -> str:
        return f"http://testserver.com{reverse(zaak)}"

    def test_create_local_gerelateerde_zaak(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=zaaktype)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype),
                gerelateerdeZaken=[
                    {
                        "url": self._url(zaak),
                        "aardRelatie": AardZaakRelatie.overig,
                        "overigeRelatie": "gerelateerd",
                        "toelichting": "toelichting",
                    }
                ],
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"],
            [
                relatie(
                    self._url(zaak),
                    aardRelatie=AardZaakRelatie.overig,
                    overigeRelatie="gerelateerd",
                    toelichting="toelichting",
                )
            ],
        )

        # a relation is stored once, the other zaak sees it as incoming
        relation = RelevanteZaakRelatie.objects.get()
        new_zaak = Zaak.objects.get(uuid=response.json()["uuid"])
        self.assertEqual(relation.zaak, new_zaak)
        self.assertEqual(relation._relevant_zaak, zaak)

        response = self.client.get(
            self._url(zaak), **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        )

        self.assertEqual(
            response.json()["gerelateerdeZaken"],
            [
                relatie(
                    self._url(new_zaak),
                    richting=RichtingZaakRelatie.inkomend,
                    aardRelatie=AardZaakRelatie.overig,
                    overigeRelatie="gerelateerd",
                    toelichting="toelichting",
                )
            ],
        )
        # incoming relations are not shown as relevanteAndereZaken
        self.assertEqual(response.json()["relevanteAndereZaken"], [])

    def test_create_gerelateerde_zaak_aard_relatie_required(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=zaaktype)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype), gerelateerdeZaken=[{"url": self._url(zaak)}]
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken.0.aardRelatie")
        self.assertEqual(error["code"], "required")

    def test_create_gerelateerde_zaak_overige_relatie_required(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=zaaktype)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype),
                gerelateerdeZaken=[
                    {"url": self._url(zaak), "aardRelatie": AardZaakRelatie.overig}
                ],
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken.0.overigeRelatie")
        self.assertEqual(error["code"], "overigerelatie-required")

    def test_create_gerelateerde_zaak_inkomend_not_allowed(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=zaaktype)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype),
                gerelateerdeZaken=[
                    relatie(self._url(zaak), richting=RichtingZaakRelatie.inkomend)
                ],
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken.0.richting")
        self.assertEqual(error["code"], "richting-inkomend")
        self.assertFalse(RelevanteZaakRelatie.objects.exists())

    def test_create_with_relevante_andere_zaken_and_gerelateerde_zaken_not_allowed(
        self,
    ):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=zaaktype)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype),
                relevanteAndereZaken=[
                    {"url": self._url(zaak), "aardRelatie": AardZaakRelatie.vervolg}
                ],
                gerelateerdeZaken=[relatie(self._url(zaak))],
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken")
        self.assertEqual(error["code"], "relevante-andere-zaken-and-gerelateerde-zaken")
        self.assertFalse(RelevanteZaakRelatie.objects.exists())

    def test_create_local_gerelateerde_zaak_invalid_url(self):
        zaaktype = ZaakTypeFactory.create(concept=False)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype),
                gerelateerdeZaken=[relatie("invalid")],
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )
        error = get_validation_errors(response, "gerelateerdeZaken.0.url")
        self.assertEqual(error["code"], "bad-url")

    def test_create_local_gerelateerde_zaak_without_gerelateerde_zaaktypen(self):
        zaaktype = ZaakTypeFactory.create(concept=False)
        zaak = ZaakFactory.create(zaaktype=ZaakTypeFactory.create(concept=False))

        # gerelateerde_zaak_typen are not set.
        self.assertEqual(zaaktype.zaaktypenrelaties.count(), 0)

        response = self.client.post(
            self.list_url,
            zaak_body(
                self._url(zaaktype), gerelateerdeZaken=[relatie(self._url(zaak))]
            ),
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"], [relatie(self._url(zaak))]
        )

    def test_read_gerelateerde_zaken_both_directions(self):
        zaak = ZaakFactory.create()
        uitgaand_zaak = ZaakFactory.create()
        inkomend_zaak = ZaakFactory.create()

        RelevanteZaakRelatieFactory.create(
            zaak=zaak, url=uitgaand_zaak, aard_relatie=AardZaakRelatie.vervolg
        )
        RelevanteZaakRelatieFactory.create(
            zaak=inkomend_zaak, url=zaak, aard_relatie=AardZaakRelatie.bijdrage
        )

        response = self.client.get(
            self._url(zaak), **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"],
            [
                relatie(self._url(uitgaand_zaak)),
                relatie(
                    self._url(inkomend_zaak),
                    richting=RichtingZaakRelatie.inkomend,
                    aardRelatie=AardZaakRelatie.bijdrage,
                ),
            ],
        )
        self.assertEqual(
            response.json()["relevanteAndereZaken"],
            [
                {
                    "url": self._url(uitgaand_zaak),
                    "aardRelatie": AardZaakRelatie.vervolg,
                    "overigeRelatie": "",
                    "toelichting": "",
                }
            ],
        )

    def test_read_gerelateerde_zaken_list(self):
        zaak, other_zaak = ZaakFactory.create_batch(2)
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=other_zaak)

        response = self.client.get(
            self.list_url, **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        gerelateerde_zaken = {
            result["url"]: result["gerelateerdeZaken"]
            for result in response.json()["results"]
        }
        self.assertEqual(
            gerelateerde_zaken,
            {
                self._url(zaak): [relatie(self._url(other_zaak))],
                self._url(other_zaak): [
                    relatie(self._url(zaak), richting=RichtingZaakRelatie.inkomend)
                ],
            },
        )

    def test_patch_gerelateerde_zaak_requires_aard_relatie(self):
        zaak, related_zaak = ZaakFactory.create_batch(2)
        response = self.client.patch(
            self._url(zaak),
            {"gerelateerdeZaken": [{"url": self._url(related_zaak)}]},
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken.0.aardRelatie")
        self.assertEqual(error["code"], "required")

    def test_update_local_gerelateerde_zaak(self):
        zaak, related_zaak = ZaakFactory.create_batch(2)

        response = self.client.patch(
            self._url(zaak),
            {
                "gerelateerdeZaken": [
                    {"url": self._url(related_zaak), "aardRelatie": "vervolg"}
                ]
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"], [relatie(self._url(related_zaak))]
        )

    def test_update_change_gerelateerde_zaken(self):
        zaak, gerelateerde_zaak, other_zaak = ZaakFactory.create_batch(3)
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=gerelateerde_zaak)

        response = self.client.patch(
            self._url(zaak),
            {"gerelateerdeZaken": [relatie(self._url(other_zaak))]},
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"], [relatie(self._url(other_zaak))]
        )
        relation = RelevanteZaakRelatie.objects.get()
        self.assertEqual(relation.zaak, zaak)
        self.assertEqual(relation._relevant_zaak, other_zaak)

    def test_update_change_aard_relatie(self):
        zaak, gerelateerde_zaak = ZaakFactory.create_batch(2)
        RelevanteZaakRelatieFactory.create(
            zaak=zaak, url=gerelateerde_zaak, aard_relatie=AardZaakRelatie.vervolg
        )

        response = self.client.patch(
            self._url(zaak),
            {
                "gerelateerdeZaken": [
                    relatie(
                        self._url(gerelateerde_zaak),
                        aardRelatie=AardZaakRelatie.onderwerp,
                    )
                ]
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        relation = RelevanteZaakRelatie.objects.get()
        self.assertEqual(relation.aard_relatie, AardZaakRelatie.onderwerp)

    def test_update_gerelateerde_zaken_add_extra(self):
        zaak, gerelateerde_zaak, other_zaak = ZaakFactory.create_batch(3)
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=gerelateerde_zaak)

        response = self.client.patch(
            self._url(zaak),
            {
                "gerelateerdeZaken": [
                    relatie(self._url(gerelateerde_zaak)),
                    relatie(self._url(other_zaak)),
                ]
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"],
            [relatie(self._url(gerelateerde_zaak)), relatie(self._url(other_zaak))],
        )

        self.assertEqual(zaak.relevante_andere_zaken.count(), 2)

    def test_update_gerelateerde_zaken_keeps_incoming_relations(self):
        zaak, uitgaand_zaak, inkomend_zaak = ZaakFactory.create_batch(3)
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=uitgaand_zaak)
        incoming = RelevanteZaakRelatieFactory.create(zaak=inkomend_zaak, url=zaak)

        response = self.client.patch(
            self._url(zaak),
            {"gerelateerdeZaken": []},
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"],
            [relatie(self._url(inkomend_zaak), richting=RichtingZaakRelatie.inkomend)],
        )
        self.assertEqual(list(RelevanteZaakRelatie.objects.all()), [incoming])

    def test_update_gerelateerde_zaken_changed_inkomend_not_allowed(self):
        zaak, inkomend_zaak, other_zaak = ZaakFactory.create_batch(3)
        RelevanteZaakRelatieFactory.create(
            zaak=inkomend_zaak, url=zaak, aard_relatie=AardZaakRelatie.vervolg
        )

        cases = (
            ("new relation", relatie(self._url(other_zaak))),
            (
                "changed relation",
                relatie(self._url(inkomend_zaak), aardRelatie=AardZaakRelatie.bijdrage),
            ),
        )
        for description, gerelateerde_zaak in cases:
            with self.subTest(description):
                response = self.client.patch(
                    self._url(zaak),
                    {
                        "gerelateerdeZaken": [
                            {
                                **gerelateerde_zaak,
                                "richting": RichtingZaakRelatie.inkomend,
                            }
                        ]
                    },
                    **ZAAK_WRITE_KWARGS,
                    HTTP_HOST="testserver.com",
                )

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                error = get_validation_errors(response, "gerelateerdeZaken.0.richting")
                self.assertEqual(error["code"], "richting-inkomend")

        self.assertEqual(RelevanteZaakRelatie.objects.count(), 1)

    def test_update_gerelateerde_zaken_unchanged_inkomend_is_ignored(self):
        zaak, inkomend_zaak, other_zaak = ZaakFactory.create_batch(3)
        incoming = RelevanteZaakRelatieFactory.create(zaak=inkomend_zaak, url=zaak)

        response = self.client.patch(
            self._url(zaak),
            {
                "gerelateerdeZaken": [
                    relatie(
                        self._url(inkomend_zaak), richting=RichtingZaakRelatie.inkomend
                    ),
                    relatie(self._url(other_zaak)),
                ]
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"],
            [
                relatie(self._url(other_zaak)),
                relatie(
                    self._url(inkomend_zaak), richting=RichtingZaakRelatie.inkomend
                ),
            ],
        )
        incoming_relation, new_relation = RelevanteZaakRelatie.objects.order_by("pk")
        self.assertEqual(incoming_relation, incoming)
        self.assertEqual(new_relation.zaak, zaak)
        self.assertEqual(new_relation._relevant_zaak, other_zaak)

    def test_update_relevante_andere_zaken_and_gerelateerde_zaken_both_changed(self):
        zaak, other_zaak, another_zaak = ZaakFactory.create_batch(3)
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=other_zaak)

        response = self.client.patch(
            self._url(zaak),
            {
                "relevanteAndereZaken": [],
                "gerelateerdeZaken": [relatie(self._url(another_zaak))],
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "gerelateerdeZaken")
        self.assertEqual(error["code"], "relevante-andere-zaken-and-gerelateerde-zaken")

    def test_update_relevante_andere_zaken_and_gerelateerde_zaken_one_changed(self):
        zaak, other_zaak, another_zaak = ZaakFactory.create_batch(3)
        RelevanteZaakRelatieFactory.create(zaak=zaak, url=other_zaak)
        unchanged = [
            {
                "url": self._url(other_zaak),
                "aardRelatie": AardZaakRelatie.vervolg,
                "overigeRelatie": "",
                "toelichting": "",
            }
        ]
        changed = [relatie(self._url(other_zaak)), relatie(self._url(another_zaak))]

        response = self.client.patch(
            self._url(zaak),
            {"relevanteAndereZaken": unchanged, "gerelateerdeZaken": changed},
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.json()["gerelateerdeZaken"], changed)
        self.assertEqual(zaak.relevante_andere_zaken.count(), 2)

    def test_put_read_zaak_unchanged(self):
        """
        A zaak that was read can be written back, its relations are left as they are.
        """
        zaak, uitgaand_zaak, inkomend_zaak = ZaakFactory.create_batch(3)
        uitgaand = RelevanteZaakRelatieFactory.create(zaak=zaak, url=uitgaand_zaak)
        inkomend = RelevanteZaakRelatieFactory.create(zaak=inkomend_zaak, url=zaak)
        zaak_data = self.client.get(
            self._url(zaak), **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        ).json()
        self.assertEqual(len(zaak_data["relevanteAndereZaken"]), 1)
        self.assertEqual(len(zaak_data["gerelateerdeZaken"]), 2)

        response = self.client.patch(
            self._url(zaak),
            {
                "relevanteAndereZaken": zaak_data["relevanteAndereZaken"],
                "gerelateerdeZaken": zaak_data["gerelateerdeZaken"],
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.json()["gerelateerdeZaken"], zaak_data["gerelateerdeZaken"]
        )
        self.assertEqual(
            list(RelevanteZaakRelatie.objects.order_by("pk")), [uitgaand, inkomend]
        )

    def test_patch_preserves_identical_migrated_relations(self):
        zaak, target, other = ZaakFactory.create_batch(3)
        # A migrated relation can match an existing relevanteAndereZaak exactly.
        original = RelevanteZaakRelatieFactory.create_batch(
            2,
            zaak=zaak,
            url=target,
            aard_relatie=AardZaakRelatie.overig,
            overige_relatie="gerelateerd",
        )
        url = self._url(zaak)
        data = self.client.get(
            url, **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        ).json()
        payload = {
            "gerelateerdeZaken": data["gerelateerdeZaken"],
            "relevanteAndereZaken": data["relevanteAndereZaken"],
        }

        response = self.client.patch(
            url, payload, **ZAAK_WRITE_KWARGS, HTTP_HOST="testserver.com"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertCountEqual(zaak.relevante_andere_zaken.all(), original)

        # Preserve both rows when another relation is added, but only add it once.
        payload["gerelateerdeZaken"].extend([relatie(self._url(other))] * 2)
        response = self.client.patch(
            url, payload, **ZAAK_WRITE_KWARGS, HTTP_HOST="testserver.com"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        added = zaak.relevante_andere_zaken.get(_relevant_zaak=other)
        self.assertCountEqual(zaak.relevante_andere_zaken.all(), [*original, added])

    def _assert_vervolg_relation(self, url_a: str, url_b: str) -> None:
        response_a = self.client.get(
            url_a, **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        )
        self.assertEqual(response_a.status_code, status.HTTP_200_OK, response_a.data)
        data_a = response_a.json()
        self.assertEqual(
            data_a["gerelateerdeZaken"],
            [relatie(url_b, richting=RichtingZaakRelatie.uitgaand)],
        )
        self.assertEqual(
            data_a["relevanteAndereZaken"],
            [
                {
                    "url": url_b,
                    "aardRelatie": AardZaakRelatie.vervolg,
                    "overigeRelatie": "",
                    "toelichting": "",
                }
            ],
        )

        response_b = self.client.get(
            url_b, **ZAAK_READ_KWARGS, HTTP_HOST="testserver.com"
        )
        self.assertEqual(response_b.status_code, status.HTTP_200_OK, response_b.data)
        data_b = response_b.json()
        self.assertEqual(
            data_b["gerelateerdeZaken"],
            [relatie(url_a, richting=RichtingZaakRelatie.inkomend)],
        )
        self.assertEqual(data_b["relevanteAndereZaken"], [])

    def test_patch_uitgaande_gerelateerde_zaak_is_visible_from_both_zaken(self):
        zaak_a, zaak_b = ZaakFactory.create_batch(2)
        url_a, url_b = self._url(zaak_a), self._url(zaak_b)

        response = self.client.patch(
            url_a,
            {
                "gerelateerdeZaken": [
                    {
                        "url": url_b,
                        "richting": RichtingZaakRelatie.uitgaand,
                        "aardRelatie": AardZaakRelatie.vervolg,
                    }
                ]
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self._assert_vervolg_relation(url_a, url_b)

    def test_update_relevante_andere_zaken_is_shown_in_gerelateerde_zaken(self):
        zaak_a, zaak_b = ZaakFactory.create_batch(2)
        url_a, url_b = self._url(zaak_a), self._url(zaak_b)

        response = self.client.patch(
            url_a,
            {
                "relevanteAndereZaken": [
                    {"url": url_b, "aardRelatie": AardZaakRelatie.vervolg}
                ]
            },
            **ZAAK_WRITE_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.json()["gerelateerdeZaken"], [relatie(url_b)])
        self._assert_vervolg_relation(url_a, url_b)

    def test_delete_zaak_removes_incoming_relations(self):
        zaak, other_zaak = ZaakFactory.create_batch(2)
        RelevanteZaakRelatieFactory.create(zaak=other_zaak, url=zaak)

        response = self.client.delete(
            self._url(zaak), **ZAAK_WRITE_KWARGS, HTTP_HOST="testserver.com"
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(RelevanteZaakRelatie.objects.exists())
