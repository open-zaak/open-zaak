# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
import datetime

from django.db import connection
from django.test import tag
from django.test.utils import CaptureQueriesContext

from privates.test import temp_private_root
from rest_framework import status
from rest_framework.test import APITestCase
from vng_api_common.authorizations.models import Autorisatie
from vng_api_common.constants import ComponentTypes, VertrouwelijkheidsAanduiding
from vng_api_common.tests import get_validation_errors, reverse, reverse_lazy

from openzaak.components.catalogi.api.scopes import SCOPE_CATALOGI_READ
from openzaak.components.catalogi.tests.factories import InformatieObjectTypeFactory
from openzaak.tests.utils import JWTAuthMixin

from ..api.scopes import SCOPE_DOCUMENTEN_ALLES_LEZEN
from ..models import Gebruiksrechten
from .factories import EnkelvoudigInformatieObjectFactory, GebruiksrechtenFactory


@temp_private_root()
class GebruiksrechtenTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True

    def test_create(self):
        url = reverse("gebruiksrechten-list")
        eio = EnkelvoudigInformatieObjectFactory.create(
            creatiedatum=datetime.date(2018, 12, 24)
        )
        eio_url = reverse(
            "enkelvoudiginformatieobject-detail",
            kwargs={"uuid": eio.uuid},
        )

        eio_detail = self.client.get(eio_url)

        self.assertIsNone(eio_detail.json()["indicatieGebruiksrecht"])

        response = self.client.post(
            url,
            {
                "informatieobject": eio_url,
                "startdatum": "2018-12-24T00:00:00Z",
                "omschrijvingVoorwaarden": "Een hele set onredelijke voorwaarden",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # ensure that the indication is updated now
        eio_detail = self.client.get(eio_url)
        self.assertTrue(eio_detail.json()["indicatieGebruiksrecht"])

    def test_block_clearing_indication(self):
        """
        If gebruiksrechten exist, you cannot change the indicatieGebruiksrechten
        anymore.
        """
        gebruiksrechten = GebruiksrechtenFactory.create()

        url = reverse(
            "enkelvoudiginformatieobject-detail",
            kwargs={"uuid": gebruiksrechten.get_informatieobject().uuid},
        )

        for invalid_value in (None, False):
            data = {"indicatieGebruiksrecht": invalid_value}
            response = self.client.patch(url, data)

            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            error = get_validation_errors(response, "indicatieGebruiksrecht")
            self.assertEqual(error["code"], "existing-gebruiksrechten")

    def test_block_setting_indication_true(self):
        """
        Assert that it's not possible to set the indication to true if there are
        no gebruiksrechten.
        """
        eio = EnkelvoudigInformatieObjectFactory.create()
        url = reverse("enkelvoudiginformatieobject-detail", kwargs={"uuid": eio.uuid})

        response = self.client.patch(url, {"indicatieGebruiksrecht": True})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "indicatieGebruiksrecht")
        self.assertEqual(error["code"], "missing-gebruiksrechten")

    def test_delete_gebruiksrechten(self):
        gebruiksrechten = GebruiksrechtenFactory.create()

        url = reverse(gebruiksrechten)
        eio_url = reverse(gebruiksrechten.get_informatieobject())

        eio_data = self.client.get(eio_url).json()
        self.assertTrue(eio_data["indicatieGebruiksrecht"])

        # delete the gebruiksrechten
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        eio_data = self.client.get(eio_url).json()
        self.assertIsNone(eio_data["indicatieGebruiksrecht"])

    def test_validate_unknown_query_params(self):
        GebruiksrechtenFactory.create_batch(2)

        url = reverse(Gebruiksrechten)

        response = self.client.get(url, {"someparam": "somevalue"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        error = get_validation_errors(response, "nonFieldErrors")
        self.assertEqual(error["code"], "unknown-parameters")

    def test_complete_edit(self):
        gebruiksrechten = GebruiksrechtenFactory.create(
            omschrijving_voorwaarden="Test omschrijving voorwaarden"
        )

        url = reverse(gebruiksrechten)

        gebruiksrechten_data = self.client.get(url).json()
        self.assertEqual(
            "Test omschrijving voorwaarden",
            gebruiksrechten_data["omschrijvingVoorwaarden"],
        )

        response = self.client.put(
            url,
            {
                "informatieobject": reverse(gebruiksrechten.get_informatieobject()),
                "startdatum": "2018-12-24T00:00:00Z",
                "omschrijvingVoorwaarden": "Aangepaste omschrijving voorwaarden",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            "Aangepaste omschrijving voorwaarden",
            response.data["omschrijving_voorwaarden"],
        )

        updated_gebruiksrechten_data = self.client.get(url).json()
        self.assertEqual(
            "Aangepaste omschrijving voorwaarden",
            updated_gebruiksrechten_data["omschrijvingVoorwaarden"],
        )

    def test_partial_edit(self):
        gebruiksrechten = GebruiksrechtenFactory.create(
            omschrijving_voorwaarden="Test omschrijving voorwaarden"
        )

        url = reverse(gebruiksrechten)

        gebruiksrechten_data = self.client.get(url).json()
        self.assertEqual(
            "Test omschrijving voorwaarden",
            gebruiksrechten_data["omschrijvingVoorwaarden"],
        )

        response = self.client.put(
            url,
            {
                "informatieobject": reverse(gebruiksrechten.get_informatieobject()),
                "startdatum": "2018-12-24T00:00:00Z",
                "omschrijvingVoorwaarden": "Aangepaste omschrijving voorwaarden",
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            "Aangepaste omschrijving voorwaarden",
            response.data["omschrijving_voorwaarden"],
        )

        updated_gebruiksrechten_data = self.client.get(url).json()
        self.assertEqual(
            "Aangepaste omschrijving voorwaarden",
            updated_gebruiksrechten_data["omschrijvingVoorwaarden"],
        )


@tag("gh-2611")
class GebruiksrechtenPermissionTests(JWTAuthMixin, APITestCase):
    component = ComponentTypes.drc
    scopes = [SCOPE_DOCUMENTEN_ALLES_LEZEN]
    informatieobjecttype = "https://catalogus.example/informatieobjecttypen/1"
    max_vertrouwelijkheidaanduiding = VertrouwelijkheidsAanduiding.openbaar

    def test_retrieve_uses_latest_document_version_for_permissions(self):
        document = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype=self.informatieobjecttype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
            inhoud=None,
        )
        gebruiksrechten = GebruiksrechtenFactory.create(
            informatieobject=document.canonical
        )
        url = reverse(gebruiksrechten)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

        EnkelvoudigInformatieObjectFactory.create(
            canonical=document.canonical,
            uuid=document.uuid,
            versie=2,
            informatieobjecttype=self.informatieobjecttype,
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.vertrouwelijk,
            inhoud=None,
        )

        self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)


class GebruiksrechtenFilterTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True
    url = reverse_lazy("gebruiksrechten-list")

    def test_list_expand(self):
        gebruiksrechten = GebruiksrechtenFactory.create()

        gebruiksrechten_data = self.client.get(reverse(gebruiksrechten)).json()
        io_data = self.client.get(
            reverse(gebruiksrechten.get_informatieobject())
        ).json()
        iotype_data = self.client.get(
            reverse(gebruiksrechten.get_informatieobject().informatieobjecttype)
        ).json()
        # Remove _expand because a normal GET adds it, while the query parameter
        # only adds it when a further expansion is requested.
        iotype_data.pop("_expand", None)

        response = self.client.get(
            self.url,
            {"expand": "informatieobject,informatieobject.informatieobjecttype"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()
        expected_results = [
            {
                **gebruiksrechten_data,
                "_expand": {
                    "informatieobject": {
                        **io_data,
                        "_expand": {"informatieobjecttype": iotype_data},
                    }
                },
            }
        ]
        self.assertEqual(data, expected_results)

    def test_retreive_expand(self):
        gebruiksrechten = GebruiksrechtenFactory.create()
        url = reverse(gebruiksrechten)

        gebruiksrechten_data = self.client.get(url).json()
        io_data = self.client.get(
            reverse(gebruiksrechten.get_informatieobject())
        ).json()
        iotype_data = self.client.get(
            reverse(gebruiksrechten.get_informatieobject().informatieobjecttype)
        ).json()
        # Remove _expand because a normal GET adds it, while the query parameter
        # only adds it when a further expansion is requested.
        iotype_data.pop("_expand", None)

        response = self.client.get(
            url,
            {"expand": "informatieobject,informatieobject.informatieobjecttype"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()
        expected_results = {
            **gebruiksrechten_data,
            "_expand": {
                "informatieobject": {
                    **io_data,
                    "_expand": {"informatieobjecttype": iotype_data},
                }
            },
        }
        self.assertEqual(data, expected_results)

    def test_list_expand_reuses_shared_informatieobjecttype(self):
        informatieobjecttype = InformatieObjectTypeFactory.create()
        GebruiksrechtenFactory.create_batch(
            3,
            informatieobject__latest_version__informatieobjecttype=informatieobjecttype,
        )

        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(
                self.url,
                {"expand": "informatieobject,informatieobject.informatieobjecttype"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()
        self.assertEqual(len(data), 3)

        iotype_url = reverse(informatieobjecttype)
        for result in data:
            iotype_data = result["_expand"]["informatieobject"]["_expand"][
                "informatieobjecttype"
            ]
            self.assertIn(iotype_url, iotype_data["url"])
            self.assertEqual(iotype_data["besluittypen"], [])

        catalogus_queries = [
            q for q in ctx.captured_queries if '"catalogi_catalogus"' in q["sql"]
        ]
        self.assertEqual(
            len(catalogus_queries),
            1,
            "the shared informatieobjecttype's catalogus should be fetched once, "
            "not once per gebruiksrecht",
        )

    def test_list_expand_query_count(self):
        GebruiksrechtenFactory.create_batch(5)

        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(
                self.url,
                {"expand": "informatieobject,informatieobject.informatieobjecttype"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.json()), 5)

        def count(table):
            return len(
                [q for q in ctx.captured_queries if f'FROM "{table}"' in q["sql"]]
            )

        self.assertEqual(count("catalogi_catalogus"), 0)
        self.assertEqual(count("catalogi_besluittype"), 1)
        self.assertEqual(count("catalogi_zaaktype"), 1)
        self.assertEqual(count("documenten_bestandsdeel"), 1)
        self.assertEqual(count("documenten_enkelvoudiginformatieobject"), 1)

    def test_permissions_expand(self):
        informatieobjecttype = InformatieObjectTypeFactory.create()
        informatieobjecttype_url = f"http://testserver{reverse(informatieobjecttype)}"
        gebruiksrechten_url = reverse("gebruiksrechten-list")
        gebruiksrecht = GebruiksrechtenFactory.create(
            informatieobject__latest_version__informatieobjecttype=informatieobjecttype,
            informatieobject__latest_version__vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        gebruiksrecht_url = f"http://testserver{reverse(gebruiksrecht)}"
        informatieobject_url = (
            f"http://testserver{reverse(gebruiksrecht.get_informatieobject())}"
        )

        # disable all autorisaties
        self.applicatie.heeft_alle_autorisaties = False
        self.applicatie.save()

        # add only SCOPE_DOCUMENTEN_ALLES_LEZEN
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.drc,
            scopes=[SCOPE_DOCUMENTEN_ALLES_LEZEN],
            informatieobjecttype=informatieobjecttype_url,
            max_vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )

        response = self.client.get(gebruiksrechten_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [record["url"] for record in response.json()], [gebruiksrecht_url]
        )

        response = self.client.get(gebruiksrechten_url, {"expand": "informatieobject"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        [record] = response.json()
        self.assertEqual(record["url"], gebruiksrecht_url)
        self.assertEqual(
            record["_expand"]["informatieobject"]["url"], informatieobject_url
        )

        # Read informatieobjecttype is NOT allowed with SCOPE_DOCUMENTEN_ALLES_LEZEN
        response = self.client.get(reverse("informatieobjecttype-list"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Read gebruiksrechten with expand informatieobjecttype is NOT allowed with SCOPE_DOCUMENTEN_ALLES_LEZEN
        response = self.client.get(
            gebruiksrechten_url,
            {"expand": "informatieobject,informatieobject.informatieobjecttype"},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Add a Catalogi authorization with SCOPE_CATALOGI_READ
        Autorisatie.objects.create(
            applicatie=self.applicatie,
            component=ComponentTypes.ztc,
            scopes=[SCOPE_CATALOGI_READ],
        )
        # Read gebruiksrechten with expand informatieobjecttype is allowed with SCOPE_DOCUMENTEN_ALLES_LEZEN and SCOPE_CATALOGI_READ
        response = self.client.get(
            gebruiksrechten_url,
            {"expand": "informatieobject,informatieobject.informatieobjecttype"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        [record] = response.json()
        self.assertEqual(record["url"], gebruiksrecht_url)
        informatieobject = record["_expand"]["informatieobject"]
        self.assertEqual(informatieobject["url"], informatieobject_url)
        self.assertEqual(
            informatieobject["_expand"]["informatieobjecttype"]["url"],
            informatieobjecttype_url,
        )
