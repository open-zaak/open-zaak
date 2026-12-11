# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
from django.db import connection
from django.test import override_settings, tag
from django.test.utils import CaptureQueriesContext

import requests_mock
from freezegun import freeze_time
from rest_framework import status
from rest_framework.test import APITestCase
from vng_api_common.authorizations.models import Autorisatie
from vng_api_common.constants import ComponentTypes, RolTypes
from vng_api_common.tests import (
    TypeCheckMixin,
    get_validation_errors,
    reverse,
    reverse_lazy,
)
from zgw_consumers.constants import APITypes
from zgw_consumers.test.factories import ServiceFactory

from openzaak.components.catalogi.api.scopes import (
    SCOPE_CATALOGI_READ,
    SCOPE_CATALOGI_WRITE,
)
from openzaak.components.catalogi.tests.factories import (
    RolTypeFactory,
    StatusTypeFactory,
    ZaakTypeFactory,
)
from openzaak.components.zaken.api.scopes import SCOPE_ZAKEN_ALLES_LEZEN
from openzaak.tests.utils import JWTAuthMixin, mock_ztc_oas_get
from openzaak.utils.expansion import EXPAND_QUERY_PARAM

from ..api.scopes import SCOPE_ZAKEN_CREATE
from ..constants import IndicatieMachtiging
from ..models import (
    Adres,
    NatuurlijkPersoon,
    NietNatuurlijkPersoon,
    OrganisatorischeEenheid,
    Rol,
    SubVerblijfBuitenland,
    Vestiging,
)
from .factories import (
    RolFactory,
    StatusFactory,
    ZaakFactory,
)
from .utils import ZAAK_READ_KWARGS, get_roltype_response, get_zaaktype_response

BETROKKENE = (
    "http://www.zamora-silva.org/api/betrokkene/8768c581-2817-4fe5-933d-37af92d819dd"
)


class RolTestCase(JWTAuthMixin, TypeCheckMixin, APITestCase):
    heeft_alle_autorisaties = True
    maxDiff = None
    list_url = reverse(Rol)

    @freeze_time("2018-01-01")
    def test_read_rol_np(self):
        zaak = ZaakFactory.create()
        rol = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.natuurlijk_persoon,
            betrokkene=BETROKKENE,
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
            indicatie_machtiging=IndicatieMachtiging.gemachtigde,
            afwijkende_naam_betrokkene="Another name",
            contactpersoon_rol_emailadres="test@mail.nl",
            contactpersoon_rol_functie="test function",
            contactpersoon_rol_naam="test name",
            contactpersoon_rol_telefoonnummer="061234567890",
        )
        naturlijkperson = NatuurlijkPersoon.objects.create(
            rol=rol, anp_identificatie="12345", inp_a_nummer="1234567890"
        )
        Adres.objects.create(
            natuurlijkpersoon=naturlijkperson,
            identificatie="123",
            postcode="1111",
            wpl_woonplaats_naam="test city",
            gor_openbare_ruimte_naam="test",
            huisnummer=1,
        )
        SubVerblijfBuitenland.objects.create(
            natuurlijkpersoon=naturlijkperson,
            lnd_landcode="UK",
            lnd_landnaam="United Kingdom",
            sub_adres_buitenland_1="some uk adres",
        )
        status_ = StatusFactory.create(
            zaak=zaak, statustype__zaaktype=zaak.zaaktype, gezetdoor=rol
        )
        zaak_url = reverse(zaak)
        roltype_url = reverse(rol.roltype)
        url = reverse(rol)

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()

        self.assertEqual(
            data,
            {
                "url": f"http://testserver{url}",
                "uuid": str(rol.uuid),
                "zaak": f"http://testserver{zaak_url}",
                "afwijkendeNaamBetrokkene": "Another name",
                "betrokkene": BETROKKENE,
                "betrokkeneType": RolTypes.natuurlijk_persoon,
                "roltype": f"http://testserver{roltype_url}",
                "omschrijving": "Beslisser",
                "omschrijvingGeneriek": "Beslisser",
                "roltoelichting": "",
                "registratiedatum": "2018-01-01T00:00:00Z",
                "indicatieMachtiging": "gemachtigde",
                "betrokkeneIdentificatie": {
                    "inpBsn": "",
                    "anpIdentificatie": "12345",
                    "inpA_nummer": "1234567890",
                    "geslachtsnaam": "",
                    "voorvoegselGeslachtsnaam": "",
                    "voorletters": "",
                    "voornamen": "",
                    "geslachtsaanduiding": "",
                    "geboortedatum": "",
                    "verblijfsadres": {
                        "aoaIdentificatie": "123",
                        "wplWoonplaatsNaam": "test city",
                        "gorOpenbareRuimteNaam": "test",
                        "aoaPostcode": "1111",
                        "aoaHuisnummer": 1,
                        "aoaHuisletter": "",
                        "aoaHuisnummertoevoeging": "",
                        "inpLocatiebeschrijving": "",
                    },
                    "subVerblijfBuitenland": {
                        "lndLandcode": "UK",
                        "lndLandnaam": "United Kingdom",
                        "subAdresBuitenland_1": "some uk adres",
                        "subAdresBuitenland_2": "",
                        "subAdresBuitenland_3": "",
                    },
                },
                "contactpersoonRol": {
                    "emailadres": "test@mail.nl",
                    "functie": "test function",
                    "naam": "test name",
                    "telefoonnummer": "061234567890",
                },
                "statussen": [f"http://testserver{reverse(status_)}"],
                "authenticatieContext": None,
                "beginGeldigheid": None,
                "eindeGeldigheid": None,
                "_expand": {},
            },
        )

    @freeze_time("2018-01-01")
    def test_read_rol_nnp(self):
        zaak = ZaakFactory.create()
        rol = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.niet_natuurlijk_persoon,
            betrokkene=BETROKKENE,
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
            indicatie_machtiging=IndicatieMachtiging.gemachtigde,
        )
        nietnaturlijkperson = NietNatuurlijkPersoon.objects.create(
            rol=rol, ann_identificatie="123456"
        )
        Adres.objects.create(
            nietnatuurlijkpersoon=nietnaturlijkperson,
            identificatie="123",
            postcode="1111",
            wpl_woonplaats_naam="test city",
            gor_openbare_ruimte_naam="test",
            huisnummer=1,
        )
        SubVerblijfBuitenland.objects.create(
            nietnatuurlijkpersoon=nietnaturlijkperson,
            lnd_landcode="UK",
            lnd_landnaam="United Kingdom",
            sub_adres_buitenland_1="some uk adres",
        )
        zaak_url = reverse(zaak)
        roltype_url = reverse(rol.roltype)
        url = reverse(rol)

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()

        self.assertEqual(
            data,
            {
                "url": f"http://testserver{url}",
                "uuid": str(rol.uuid),
                "zaak": f"http://testserver{zaak_url}",
                "afwijkendeNaamBetrokkene": "",
                "betrokkene": BETROKKENE,
                "betrokkeneType": RolTypes.niet_natuurlijk_persoon,
                "roltype": f"http://testserver{roltype_url}",
                "omschrijving": "Beslisser",
                "omschrijvingGeneriek": "Beslisser",
                "roltoelichting": "",
                "registratiedatum": "2018-01-01T00:00:00Z",
                "indicatieMachtiging": "gemachtigde",
                "betrokkeneIdentificatie": {
                    "innNnpId": "",
                    "annIdentificatie": "123456",
                    "kvkNummer": "",
                    "vestigingsNummer": "",
                    "statutaireNaam": "",
                    "innRechtsvorm": "",
                    "bezoekadres": "",
                    "verblijfsadres": {
                        "aoaIdentificatie": "123",
                        "wplWoonplaatsNaam": "test city",
                        "gorOpenbareRuimteNaam": "test",
                        "aoaPostcode": "1111",
                        "aoaHuisnummer": 1,
                        "aoaHuisletter": "",
                        "aoaHuisnummertoevoeging": "",
                        "inpLocatiebeschrijving": "",
                    },
                    "subVerblijfBuitenland": {
                        "lndLandcode": "UK",
                        "lndLandnaam": "United Kingdom",
                        "subAdresBuitenland_1": "some uk adres",
                        "subAdresBuitenland_2": "",
                        "subAdresBuitenland_3": "",
                    },
                },
                "contactpersoonRol": {
                    "emailadres": "",
                    "functie": "",
                    "naam": "",
                    "telefoonnummer": "",
                },
                "authenticatieContext": None,
                "statussen": [],
                "beginGeldigheid": None,
                "eindeGeldigheid": None,
                "_expand": {},
            },
        )

    @freeze_time("2018-01-01")
    def test_read_rol_vestiging(self):
        zaak = ZaakFactory.create()
        rol = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.vestiging,
            betrokkene=BETROKKENE,
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
            indicatie_machtiging=IndicatieMachtiging.gemachtigde,
        )
        vestiging = Vestiging.objects.create(
            rol=rol, vestigings_nummer="123456", kvk_nummer="12345678"
        )
        Adres.objects.create(
            vestiging=vestiging,
            identificatie="123",
            postcode="1111",
            wpl_woonplaats_naam="test city",
            gor_openbare_ruimte_naam="test",
            huisnummer=1,
        )
        SubVerblijfBuitenland.objects.create(
            vestiging=vestiging,
            lnd_landcode="UK",
            lnd_landnaam="United Kingdom",
            sub_adres_buitenland_1="some uk adres",
        )
        zaak_url = reverse(zaak)
        roltype_url = reverse(rol.roltype)
        url = reverse(rol)

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()

        self.assertEqual(
            data,
            {
                "url": f"http://testserver{url}",
                "uuid": str(rol.uuid),
                "zaak": f"http://testserver{zaak_url}",
                "afwijkendeNaamBetrokkene": "",
                "betrokkene": BETROKKENE,
                "betrokkeneType": str(RolTypes.vestiging),
                "roltype": f"http://testserver{roltype_url}",
                "omschrijving": "Beslisser",
                "omschrijvingGeneriek": "Beslisser",
                "roltoelichting": "",
                "registratiedatum": "2018-01-01T00:00:00Z",
                "indicatieMachtiging": "gemachtigde",
                "betrokkeneIdentificatie": {
                    "vestigingsNummer": "123456",
                    "handelsnaam": [],
                    "kvkNummer": "12345678",
                    "verblijfsadres": {
                        "aoaIdentificatie": "123",
                        "wplWoonplaatsNaam": "test city",
                        "gorOpenbareRuimteNaam": "test",
                        "aoaPostcode": "1111",
                        "aoaHuisnummer": 1,
                        "aoaHuisletter": "",
                        "aoaHuisnummertoevoeging": "",
                        "inpLocatiebeschrijving": "",
                    },
                    "subVerblijfBuitenland": {
                        "lndLandcode": "UK",
                        "lndLandnaam": "United Kingdom",
                        "subAdresBuitenland_1": "some uk adres",
                        "subAdresBuitenland_2": "",
                        "subAdresBuitenland_3": "",
                    },
                },
                "contactpersoonRol": {
                    "emailadres": "",
                    "functie": "",
                    "naam": "",
                    "telefoonnummer": "",
                },
                "authenticatieContext": None,
                "statussen": [],
                "beginGeldigheid": None,
                "eindeGeldigheid": None,
                "_expand": {},
            },
        )

    def test_create_rol_with_identificatie(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene_type": RolTypes.natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
            "betrokkeneIdentificatie": {
                "anpIdentificatie": "12345",
                "verblijfsadres": {
                    "aoaIdentificatie": "123",
                    "wplWoonplaatsNaam": "test city",
                    "gorOpenbareRuimteNaam": "test",
                    "aoaPostcode": "1111",
                    "aoaHuisnummer": 1,
                },
                "subVerblijfBuitenland": {
                    "lndLandcode": "UK",
                    "lndLandnaam": "United Kingdom",
                    "subAdresBuitenland_1": "some uk adres",
                },
            },
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rol.objects.count(), 1)
        self.assertEqual(NatuurlijkPersoon.objects.count(), 1)
        self.assertEqual(NietNatuurlijkPersoon.objects.count(), 0)

        rol = Rol.objects.get()
        natuurlijk_persoon = NatuurlijkPersoon.objects.get()
        adres = Adres.objects.get()
        verblijf_buitenland = SubVerblijfBuitenland.objects.get()

        self.assertEqual(rol.natuurlijkpersoon, natuurlijk_persoon)
        self.assertEqual(natuurlijk_persoon.anp_identificatie, "12345")
        self.assertEqual(natuurlijk_persoon.verblijfsadres, adres)
        self.assertEqual(adres.identificatie, "123")
        self.assertEqual(
            natuurlijk_persoon.sub_verblijf_buitenland, verblijf_buitenland
        )
        self.assertEqual(verblijf_buitenland.lnd_landcode, "UK")

    @tag("gh-2239")
    def test_create_rol_niet_natuurlijk_persoon_with_identificatie_verblijfsadres(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene_type": RolTypes.niet_natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
            "betrokkeneIdentificatie": {
                "innNnpId": "111222333",
                "annIdentificatie": "1234",
                "verblijfsadres": {
                    "aoaIdentificatie": "123",
                    "wplWoonplaatsNaam": "test city",
                    "gorOpenbareRuimteNaam": "test",
                    "aoaPostcode": "1111",
                    "aoaHuisnummer": 1,
                },
                "subVerblijfBuitenland": {
                    "lndLandcode": "UK",
                    "lndLandnaam": "United Kingdom",
                    "subAdresBuitenland_1": "some uk adres",
                },
            },
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rol.objects.count(), 1)
        self.assertEqual(NietNatuurlijkPersoon.objects.count(), 1)

        rol = Rol.objects.get()
        niet_natuurlijk_persoon = NietNatuurlijkPersoon.objects.get()
        adres = Adres.objects.get()
        verblijf_buitenland = SubVerblijfBuitenland.objects.get()

        self.assertEqual(rol.nietnatuurlijkpersoon, niet_natuurlijk_persoon)
        self.assertEqual(niet_natuurlijk_persoon.inn_nnp_id, "111222333")
        self.assertEqual(niet_natuurlijk_persoon.ann_identificatie, "1234")
        self.assertEqual(niet_natuurlijk_persoon.verblijfsadres, adres)
        self.assertEqual(adres.identificatie, "123")
        self.assertEqual(
            niet_natuurlijk_persoon.sub_verblijf_buitenland, verblijf_buitenland
        )
        self.assertEqual(verblijf_buitenland.lnd_landcode, "UK")

    @tag("gh-2239")
    def test_create_rol_niet_natuurlijk_persoon_without_identificatie_verblijfsadres(
        self,
    ):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene_type": RolTypes.niet_natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
            "betrokkeneIdentificatie": {
                "innNnpId": "111222333",
                "annIdentificatie": "1234",
            },
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rol.objects.count(), 1)
        self.assertEqual(NietNatuurlijkPersoon.objects.count(), 1)

        rol = Rol.objects.get()
        niet_natuurlijk_persoon = NietNatuurlijkPersoon.objects.get()

        self.assertEqual(rol.nietnatuurlijkpersoon, niet_natuurlijk_persoon)
        self.assertEqual(niet_natuurlijk_persoon.inn_nnp_id, "111222333")
        self.assertEqual(niet_natuurlijk_persoon.ann_identificatie, "1234")
        self.assertFalse(Adres.objects.exists())
        self.assertFalse(SubVerblijfBuitenland.objects.exists())

    def test_create_rol_without_identificatie(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene": BETROKKENE,
            "betrokkene_type": RolTypes.natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rol.objects.count(), 1)
        self.assertEqual(NatuurlijkPersoon.objects.count(), 0)

        rol = Rol.objects.get()

        self.assertEqual(rol.betrokkene, BETROKKENE)

    def test_create_rol_fail_validation(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene_type": RolTypes.natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        validation_error = get_validation_errors(response, "nonFieldErrors")

        self.assertEqual(validation_error["code"], "invalid-betrokkene")

    @freeze_time("2018-01-01")
    def test_filter_rol_np_bsn(self):
        zaak = ZaakFactory.create()
        rol = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.natuurlijk_persoon,
            betrokkene="",
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
        )
        NatuurlijkPersoon.objects.create(
            rol=rol, inp_bsn="183068142", inp_a_nummer="1234567890"
        )

        rol_2 = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.natuurlijk_persoon,
            betrokkene="",
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
        )
        NatuurlijkPersoon.objects.create(
            rol=rol_2, inp_bsn="650237481", inp_a_nummer="2234567890"
        )

        rol_3 = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.vestiging,
            betrokkene="",
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
        )
        Vestiging.objects.create(rol=rol_3, vestigings_nummer="183068142")

        response = self.client.get(
            self.list_url,
            {"betrokkeneIdentificatie__natuurlijkPersoon__inpBsn": "183068142"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        data = response.json()["results"]

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["betrokkeneIdentificatie"]["inpBsn"], "183068142")

    def test_create_rol_omschrijving_length_100(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype, omschrijving="a" * 100)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene_type": RolTypes.natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
            "betrokkeneIdentificatie": {
                "anpIdentificatie": "12345",
                "verblijfsadres": {
                    "aoaIdentificatie": "123",
                    "wplWoonplaatsNaam": "test city",
                    "gorOpenbareRuimteNaam": "test",
                    "aoaPostcode": "1111",
                    "aoaHuisnummer": 1,
                },
                "subVerblijfBuitenland": {
                    "lndLandcode": "UK",
                    "lndLandnaam": "United Kingdom",
                    "subAdresBuitenland_1": "some uk adres",
                },
            },
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rol.objects.count(), 1)

        rol = Rol.objects.get()
        self.assertEqual(rol.omschrijving, "a" * 100)

    def test_filter_rol_betrokkene_identificatie_organisatorische_eenheid(self):
        zaak = ZaakFactory.create()
        rol1 = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.organisatorische_eenheid,
            betrokkene="",
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
        )
        OrganisatorischeEenheid.objects.create(
            rol=rol1, identificatie="oor", naam="Ruimte"
        )
        rol2 = RolFactory.create(
            zaak=zaak,
            betrokkene_type=RolTypes.organisatorische_eenheid,
            betrokkene="",
            omschrijving="Beslisser",
            omschrijving_generiek="Beslisser",
        )
        OrganisatorischeEenheid.objects.create(
            rol=rol2, identificatie="pbz", naam="Publiekszaken"
        )

        with self.subTest(case="new parameter"):
            response = self.client.get(
                self.list_url,
                {
                    "betrokkeneIdentificatie__organisatorischeEenheid__identificatie": "pbz"
                },
            )

            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
            data = response.json()["results"]
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["betrokkeneIdentificatie"]["identificatie"], "pbz")

        with self.subTest(case="old parameter"):
            response = self.client.get(
                self.list_url,
                {"betrokkeneIdentificatie__vestiging__identificatie": "pbz"},
            )

            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            err = get_validation_errors(response, "nonFieldErrors")
            self.assertEqual(err["code"], "unknown-parameters")

    def test_create_rol_with_contactpersoon(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene": BETROKKENE,
            "betrokkene_type": RolTypes.natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
            "contactpersoonRol": {
                "emailadres": "test@mail.nl",
                "functie": "test function",
                "naam": "test name",
                "telefoonnummer": "061234567890",
            },
        }

        response = self.client.post(self.list_url, data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rol.objects.count(), 1)

        rol = Rol.objects.get()

        self.assertEqual(rol.betrokkene, BETROKKENE)
        self.assertEqual(rol.contactpersoon_rol_emailadres, "test@mail.nl")
        self.assertEqual(rol.contactpersoon_rol_functie, "test function")
        self.assertEqual(rol.contactpersoon_rol_naam, "test name")
        self.assertEqual(rol.contactpersoon_rol_telefoonnummer, "061234567890")

    def test_create_rol_with_empty_aoaIdentificatie(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        roltype = RolTypeFactory.create(zaaktype=zaak.zaaktype)
        roltype_url = reverse(roltype)
        data = {
            "zaak": f"http://testserver{zaak_url}",
            "betrokkene_type": RolTypes.natuurlijk_persoon,
            "roltype": f"http://testserver{roltype_url}",
            "roltoelichting": "awerw",
            "betrokkeneIdentificatie": {
                "anpIdentificatie": "12345",
                "verblijfsadres": {
                    "wplWoonplaatsNaam": "test city",
                    "gorOpenbareRuimteNaam": "test",
                    "aoaPostcode": "1111",
                    "aoaHuisnummer": 1,
                },
                "subVerblijfBuitenland": {
                    "lndLandcode": "UK",
                    "lndLandnaam": "United Kingdom",
                    "subAdresBuitenland_1": "some uk adres",
                },
            },
        }

        # field is still required
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        validation_error = get_validation_errors(
            response, "betrokkeneIdentificatie.verblijfsadres.aoaIdentificatie"
        )
        self.assertEqual(validation_error["code"], "required")

        data["betrokkeneIdentificatie"]["verblijfsadres"]["aoaIdentificatie"] = ""
        # allowed to be empty
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        adres = Adres.objects.get()
        self.assertEqual(adres.identificatie, "")

    def test_pagination_pagesize_param(self):
        RolFactory.create_batch(10)

        response = self.client.get(self.list_url, {"pageSize": 5})

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()

        self.assertEqual(data["count"], 10)
        self.assertEqual(
            data["next"], f"http://testserver{self.list_url}?page=2&pageSize=5"
        )


@tag("external-urls")
@override_settings(ALLOWED_HOSTS=["testserver"])
class RolCreateExternalURLsTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True
    list_url = reverse(Rol)

    def test_create_external_roltype(self):
        catalogus = "https://externe.catalogus.nl/api/v1/catalogussen/1c8e36be-338c-4c07-ac5e-1adf55bec04a"
        zaaktype = "https://externe.catalogus.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        roltype = "https://externe.catalogus.nl/api/v1/roltypen/b923543f-97aa-4a55-8c20-889b5906cf75"
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        zaak_url = reverse(zaak)

        with requests_mock.Mocker() as m:
            mock_ztc_oas_get(m)
            m.get(zaaktype, json=get_zaaktype_response(catalogus, zaaktype))
            m.get(roltype, json=get_roltype_response(roltype, zaaktype))

            response = self.client.post(
                self.list_url,
                {
                    "zaak": f"http://testserver{zaak_url}",
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype,
                    "roltoelichting": "awerw",
                },
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_create_external_roltype_fail_bad_url(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)

        response = self.client.post(
            self.list_url,
            {
                "zaak": f"http://testserver{zaak_url}",
                "betrokkene": BETROKKENE,
                "betrokkene_type": RolTypes.natuurlijk_persoon,
                "roltype": "abcd",
                "roltoelichting": "awerw",
            },
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST, response.data
        )

        error = get_validation_errors(response, "roltype")
        self.assertEqual(error["code"], "bad-url")

    def test_create_external_roltype_fail_not_json_url(self):
        ServiceFactory.create(api_root="http://example.com/", api_type=APITypes.ztc)
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)

        with requests_mock.Mocker() as m:
            m.get("http://example.com/", status_code=200, text="<html></html>")

            response = self.client.post(
                self.list_url,
                {
                    "zaak": f"http://testserver{zaak_url}",
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": "http://example.com/",
                    "roltoelichting": "awerw",
                },
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        error = get_validation_errors(response, "roltype")
        self.assertEqual(error["code"], "invalid-resource")

    def test_create_external_roltype_fail_invalid_schema(self):
        catalogus = "https://externe.catalogus.nl/api/v1/catalogussen/1c8e36be-338c-4c07-ac5e-1adf55bec04a"
        zaaktype = "https://externe.catalogus.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        roltype = "https://externe.catalogus.nl/api/v1/roltypen/b923543f-97aa-4a55-8c20-889b5906cf75"
        zaak = ZaakFactory.create(zaaktype=zaaktype)
        zaak_url = reverse(zaak)

        with requests_mock.Mocker() as m:
            mock_ztc_oas_get(m)
            m.get(zaaktype, json=get_zaaktype_response(catalogus, zaaktype))
            m.get(roltype, json={"url": roltype, "zaaktype": zaaktype})

            response = self.client.post(
                self.list_url,
                {
                    "zaak": f"http://testserver{zaak_url}",
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype,
                    "roltoelichting": "awerw",
                },
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        error = get_validation_errors(response, "roltype")
        self.assertEqual(error["code"], "invalid-resource")

    def test_create_external_roltype_fail_zaaktype_mismatch(self):
        catalogus = "https://externe.catalogus.nl/api/v1/catalogussen/1c8e36be-338c-4c07-ac5e-1adf55bec04a"
        zaaktype1 = "https://externe.catalogus.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        zaaktype2 = "https://externe.catalogus.nl/api/v1/zaaktypen/b923543f-97aa-4a55-8c20-889b5906cf75"
        roltype = "https://externe.catalogus.nl/api/v1/roltypen/7a3e4a22-d789-4381-939b-401dbce29426"

        zaak = ZaakFactory(zaaktype=zaaktype1)
        zaak_url = reverse(zaak)

        with requests_mock.Mocker() as m:
            mock_ztc_oas_get(m)
            m.get(zaaktype1, json=get_zaaktype_response(catalogus, zaaktype1))
            m.get(zaaktype2, json=get_zaaktype_response(catalogus, zaaktype2))
            m.get(roltype, json=get_roltype_response(roltype, zaaktype2))

            response = self.client.post(
                self.list_url,
                {
                    "zaak": f"http://testserver{zaak_url}",
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype,
                    "roltoelichting": "awerw",
                },
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        error = get_validation_errors(response, "nonFieldErrors")
        self.assertEqual(error["code"], "zaaktype-mismatch")

    def test_create_external_roltype_fail_unknown_service(self):
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)

        response = self.client.post(
            self.list_url,
            {
                "zaak": f"http://testserver{zaak_url}",
                "betrokkene": BETROKKENE,
                "betrokkene_type": RolTypes.natuurlijk_persoon,
                "roltype": "https://other-externe.catalogus.nl/api/v1/roltypen/1",
                "roltoelichting": "awerw",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        error = get_validation_errors(response, "roltype")
        self.assertEqual(error["code"], "unknown-service")


@tag("expand")
class RollenExpandTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True
    scopes = [str(SCOPE_ZAKEN_ALLES_LEZEN)]
    maxDiff = None
    url = reverse_lazy("rol-list")

    @classmethod
    def setUpTestData(cls):
        cls.zaaktype = ZaakTypeFactory.create(concept=False)
        cls.roltype = RolTypeFactory.create(zaaktype=cls.zaaktype)
        cls.statustype = StatusTypeFactory.create(zaaktype=cls.zaaktype)
        cls.zaak = ZaakFactory.create(zaaktype=cls.zaaktype)
        cls.rol = RolFactory.create(zaak=cls.zaak, roltype=cls.roltype)
        cls.status = StatusFactory.create(
            zaak=cls.zaak, statustype=cls.statustype, gezetdoor=cls.rol
        )

        super().setUpTestData()

    def test_rol_include_all_resources_with_query_count(self):
        """
        Return zaak, zaaktype, roltype, statussen and statustype together, in a
        number of queries that doesn't grow with the rollen.
        """
        expand = "zaak,zaak.zaaktype,roltype,statussen,statussen.statustype"

        rol_data = self.client.get(reverse(self.rol)).json()
        zaak_data = self.client.get(reverse(self.zaak), **ZAAK_READ_KWARGS).json()
        zaaktype_data = self.client.get(reverse(self.zaaktype)).json()
        roltype_data = self.client.get(reverse(self.roltype)).json()
        status_data = self.client.get(reverse(self.status)).json()
        statustype_data = self.client.get(reverse(self.statustype)).json()

        # The detail responses also include the _expand attribute, but the list response
        # only has a _expand attribute at the root level (no _expand nested inside _expand)
        del zaak_data["_expand"]
        del zaaktype_data["_expand"]
        del statustype_data["_expand"]
        del roltype_data["_expand"]

        expected = {
            **rol_data,
            "_expand": {
                "zaak": {**zaak_data, "_expand": {"zaaktype": zaaktype_data}},
                "roltype": roltype_data,
                "statussen": [
                    {**status_data, "_expand": {"statustype": statustype_data}}
                ],
            },
        }

        with CaptureQueriesContext(connection) as one_rol:
            response = self.client.get(self.url, {"expand": expand}, **ZAAK_READ_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.json()["results"], [expected])

        # each with its own statustype: a shared one is serialized only once,
        # which hides most of the queries per row
        for _ in range(2):
            rol = RolFactory.create(zaak=self.zaak, roltype=self.roltype)
            StatusFactory.create(
                zaak=self.zaak,
                statustype=StatusTypeFactory.create(zaaktype=self.zaaktype),
                gezetdoor=rol,
            )

        with CaptureQueriesContext(connection) as three_rollen:
            response = self.client.get(self.url, {"expand": expand}, **ZAAK_READ_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.json()["results"]), 3)
        self.assertEqual(len(three_rollen), len(one_rol))

    def test_rol_include_each_resource(self):
        """Request each direct relation without including the others."""
        rol_data = self.client.get(reverse(self.rol)).json()
        zaak_data = self.client.get(reverse(self.zaak), **ZAAK_READ_KWARGS).json()
        roltype_data = self.client.get(reverse(self.roltype)).json()
        status_data = self.client.get(reverse(self.status)).json()

        # The detail responses also include the _expand attribute, but the list response
        # only has a _expand attribute at the root level (no _expand nested inside _expand unless)
        del zaak_data["_expand"]
        del status_data["_expand"]
        del roltype_data["_expand"]

        expected_expansions = {
            "zaak": {"zaak": zaak_data},
            "roltype": {"roltype": roltype_data},
            "statussen": {"statussen": [status_data]},
        }
        for expand, expected_expand in expected_expansions.items():
            with self.subTest(expand=expand):
                response = self.client.get(
                    self.url, {"expand": expand}, **ZAAK_READ_KWARGS
                )
                data = response.json()["results"]

                self.assertEqual(
                    response.status_code, status.HTTP_200_OK, response.data
                )
                expected = [{**rol_data, "_expand": expected_expand}]
                self.assertEqual(data, expected)

    def test_rol_list_no_expand(self):
        """Keep an empty _expand when the parameter is absent or empty."""
        rol_data = self.client.get(reverse(self.rol)).json()

        response = self.client.get(self.url, {"expand": ""}, **ZAAK_READ_KWARGS)
        data = response.json()["results"]

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(data, [{**rol_data, "_expand": {}}])

    def test_invalid_expansion(self):
        for expand in ("unknown", "zaak.unknown", "statussen.unknown", "zaak,unknown"):
            with self.subTest(expand=expand):
                response = self.client.get(
                    self.url, {"expand": expand}, **ZAAK_READ_KWARGS
                )

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                error = get_validation_errors(response, "expand")
                self.assertEqual(error["code"], "invalid_choice")

    def test_rol_list_nested_expansion_requires_parent(self):
        """A nested path only adds data when its parent is also requested."""
        StatusFactory.create(
            zaak=self.zaak, statustype=self.statustype, gezetdoor=self.rol
        )
        rol_data = self.client.get(reverse(self.rol)).json()

        for expand in ("zaak.zaaktype", "statussen.statustype"):
            with self.subTest(expand=expand):
                response = self.client.get(
                    self.url, {"expand": expand}, **ZAAK_READ_KWARGS
                )
                response_data = response.json()

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                # Return an empty _expand because parent is not present
                self.assertEqual(
                    response_data["results"], [{**rol_data, "_expand": {}}]
                )


@tag("expand-authorization")
@override_settings(ALLOWED_HOSTS=["testserver"])
class RollenIncludePermissionsTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = False

    @classmethod
    def setUpTestData(cls):
        cls.zaaktype = ZaakTypeFactory.create(concept=False)
        cls.zaak = ZaakFactory.create(zaaktype=cls.zaaktype)
        cls.rol = RolFactory.create(
            zaak=cls.zaak, roltype=RolTypeFactory.create(zaaktype=cls.zaaktype)
        )
        cls.status = StatusFactory.create(
            zaak=cls.zaak,
            statustype=StatusTypeFactory.create(zaaktype=cls.zaaktype),
            gezetdoor=cls.rol,
        )
        cls.list_url = reverse("rol-list")
        cls.detail_url = reverse(cls.rol)
        super().setUpTestData()

    def _test_expand_auth(self, params: dict[str, str]):
        """Check the expanded resources auth for both list and detail requests"""

        for url in (self.list_url, self.detail_url):
            with self.subTest(url=url):
                expanded_field = params.get(EXPAND_QUERY_PARAM, "").split(",")[0]

                # No scopes access is denied
                self.autorisatie.scopes = []
                self.autorisatie.save()
                response = self.client.get(url, params, **ZAAK_READ_KWARGS)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

                # SCOPE_ZAKEN_CREATE does not grant access
                self.autorisatie.scopes = [SCOPE_ZAKEN_CREATE]
                self.autorisatie.save()
                response = self.client.get(url, params, **ZAAK_READ_KWARGS)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

                # SCOPE_ZAKEN_ALLES_LEZEN permits access to its own resource
                self.autorisatie.scopes = [SCOPE_ZAKEN_ALLES_LEZEN]
                self.autorisatie.save()
                response = self.client.get(url, {"expand": "zaak"}, **ZAAK_READ_KWARGS)
                self.assertEqual(
                    response.status_code, status.HTTP_200_OK, response.data
                )

                # Catalogi expansion requires SCOPE_CATALOGI_READ
                response = self.client.get(url, params, **ZAAK_READ_KWARGS)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

                # Only SCOPE_CATALOGI_WRITE is insufficient
                catalogi_auth = Autorisatie.objects.create(
                    applicatie=self.applicatie,
                    component=ComponentTypes.ztc,
                    scopes=[SCOPE_CATALOGI_WRITE],
                )
                response = self.client.get(url, params, **ZAAK_READ_KWARGS)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

                # Adding SCOPE_CATALOGI_READ access permits the expansion
                catalogi_auth.scopes = [SCOPE_CATALOGI_READ]
                catalogi_auth.save()
                response = self.client.get(url, params, **ZAAK_READ_KWARGS)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                catalogi_auth.delete()  # remove auth for the next use

                data = response.json()
                if url == self.list_url:
                    data = data["results"][0]
                self.assertIn(expanded_field, data["_expand"])

    def test_expand_roltype_permissions(self):
        """Expanding roltype requires SCOPE_CATALOGI_READ"""
        params = {"expand": "roltype"}
        self._test_expand_auth(params)

    def test_expand_statussen_statustype_permissions(self):
        """Expanding statussen,statussen.statustype requires SCOPE_CATALOGI_READ"""
        params = {"expand": "statussen,statussen.statustype"}
        self._test_expand_auth(params)
