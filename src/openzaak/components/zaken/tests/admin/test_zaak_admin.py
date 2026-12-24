# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2020 Dimpact
import json
from urllib.parse import urlencode

from django.contrib.gis.geos import Point
from django.test import override_settings, tag
from django.urls import reverse

import requests_mock
from django_webtest import WebTest
from maykin_2fa.test import disable_admin_mfa
from vng_api_common.constants import (
    RolOmschrijving,
    RolTypes,
    VertrouwelijkheidsAanduiding,
)
from zgw_consumers.constants import APITypes
from zgw_consumers.test.factories import ServiceFactory

from openzaak.accounts.tests.factories import SuperUserFactory
from openzaak.components.catalogi.tests.factories.resultaattype import (
    ResultaatTypeFactory,
)
from openzaak.components.catalogi.tests.factories.statustype import StatusTypeFactory
from openzaak.components.catalogi.tests.factories.zaaktype import ZaakTypeFactory
from openzaak.components.zaken.models.betrokkenen import (
    NatuurlijkPersoon,
    NietNatuurlijkPersoon,
)
from openzaak.tests.utils.admin import AdminTestMixin

from ...models import Zaak, ZaakBesluit, ZaakDetail
from ..factories import (
    ResultaatFactory,
    RolFactory,
    StatusFactory,
    ZaakFactory,
    ZaakInformatieObjectFactory,
)


@disable_admin_mfa()
@override_settings(ALLOWED_HOSTS=["testserver"])
class ZaakAdminTests(AdminTestMixin, WebTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        cls.user = SuperUserFactory.create()
        cls.service = ServiceFactory.create(
            api_type=APITypes.drc,
            api_root="https://external.nl/api/v1/",
        )

    def test_zaaktype_detail_external_io_not_available(self):
        zaak = ZaakFactory.create()
        zio = ZaakInformatieObjectFactory.create(zaak=zaak)
        zio._informatieobject = None
        zio._informatieobject_base_url = self.service
        zio._informatieobject_relative_url = "io/404"
        zio.save()

        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

        with requests_mock.Mocker() as m:
            m.get("https://external.nl/api/v1/io/404", status_code=404, json={})
            response = self.app.get(url)

        self.assertEqual(response.status_code, 200)

        self.assertIn("https://external.nl/api/v1/io/404", response.text)

    @override_settings(ALLOWED_HOSTS=["testserver"])
    def test_zaaktype_detail_external_besluit_not_available(self):
        zaak = ZaakFactory.create()
        ZaakBesluit.objects.create(
            zaak=zaak,
            _besluit_base_url=self.service,
            _besluit_relative_url="besluiten/404",
        )

        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

        with requests_mock.Mocker() as m:
            m.get("https://external.nl/api/v1/besluiten/404", status_code=404, json={})
            response = self.app.get(url)

        self.assertEqual(response.status_code, 200)

        self.assertIn("https://external.nl/api/v1/besluiten/404", response.text)

    def test_non_alphanumeric_identificatie_validation(self):
        """
        Edit a zaak with an identificatie allowed by the API.

        This should not trigger validation errors.
        """
        zaak = ZaakFactory.create(identificatie="ZK bläh")
        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))
        response = self.app.get(url)
        form = response.forms["zaak_form"]
        self.assertEqual(form["identificatie"].value, "ZK bläh")

        submit_response = response.forms["zaak_form"].submit()

        self.assertEqual(submit_response.status_code, 302)

    def test_related_object_links(self):
        """
        test that links to related objects in admin list page are valid
        """
        ZaakFactory.create(identificatie="some")
        zaak_list_url = reverse("admin:zaken_zaak_changelist")

        response = self.app.get(zaak_list_url)

        self.assertEqual(response.status_code, 200)
        rel_object_links = (
            response.html.find(id="result_list")
            .find(class_="field-_get_object_actions")
            .find_all("a")
        )
        self.assertEqual(len(rel_object_links), 12)
        for link in rel_object_links:
            url = link["href"]
            with self.subTest(url):
                response = self.app.get(url)
                self.assertEqual(response.status_code, 200)

    def test_changelist_values_local(self):
        """
        Tests that the ZAAK's result, status and zaaktype are shown on the changelist
        view. These should only be shown when the values are stored locally in the db.
        """
        zaaktype = ZaakTypeFactory(identificatie="Zaaktype XYZ")
        resultaattype = ResultaatTypeFactory(omschrijving="Resultaat XYZ")
        statustype = StatusTypeFactory(
            zaaktype=zaaktype, statustype_omschrijving="Omschrijving XYZ"
        )

        zaak = ZaakFactory.create(identificatie="some", zaaktype=zaaktype)

        ResultaatFactory(zaak=zaak, resultaattype=resultaattype)
        StatusFactory(statustype=statustype)

        zaak_list_url = reverse("admin:zaken_zaak_changelist")

        with requests_mock.Mocker() as request_mocker:
            response = self.app.get(zaak_list_url)

        self.assertFalse(request_mocker.called)

        self.assertEqual(response.status_code, 200)

        self.assertContains(response, resultaattype.omschrijving)
        self.assertContains(response, zaaktype.identificatie)
        self.assertContains(response, statustype.statustype_omschrijving)

    def test_changelist_values_remote(self):
        """
        Tests that the ZAAK's result, status and zaaktype are shown on the changelist
        view. These should only be shown when the values are stored locally in the db.
        """
        zaaktype_uuid = "eae1791c-2f23-48c7-bae5-1a83574b67fe"
        zaaktype = f"{self.service.api_root}zaken/{zaaktype_uuid}"
        resultaattype = (
            f"{self.service.api_root}/resultaten/67161be9-f386-4b20-a3e4-47ff6fdfd57e"
        )
        statustype = (
            f"{self.service.api_root}/statustypen/e5754fe2-83ac-431f-8e72-fe6dc063b92b"
        )

        ZaakFactory.create(identificatie="some", zaaktype=zaaktype)

        ResultaatFactory(resultaattype=resultaattype)
        StatusFactory(statustype=statustype)

        zaak_list_url = reverse("admin:zaken_zaak_changelist")

        with requests_mock.Mocker() as request_mocker:
            response = self.app.get(zaak_list_url)

        self.assertFalse(request_mocker.called)

        self.assertEqual(response.status_code, 200)

    def test_create_with_external_zaaktype(self):
        """
        Add a zaak with an external zaaktype
        """
        zaak_add_url = reverse("admin:zaken_zaak_add")

        response = self.app.get(zaak_add_url)

        form = response.forms["zaak_form"]
        form["_zaaktype_base_url"] = self.service.pk
        form["_zaaktype_relative_url"] = "zaken/c10edbb4-d038-4333-a9ba-bbccfc8fa8bd"
        form["vertrouwelijkheidaanduiding"] = VertrouwelijkheidsAanduiding.openbaar
        form["bronorganisatie"] = "517439943"
        form["identificatie"] = "ZAAK1"
        form["verantwoordelijke_organisatie"] = "517439943"
        form["startdatum"] = "2023-01-01"
        form["registratiedatum"] = "2023-01-01"

        submit_response = form.submit()

        self.assertEqual(submit_response.status_code, 302)

    def test_zaaktype_omschrijving_search(self):
        """
        Search for zaken with the given zaaktype__zaaktype_omschrijving
        """
        external_zaaktype = (
            "https://external.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        )
        # zaak with external zaaktype
        ZaakFactory(zaaktype=external_zaaktype, identificatie="zaak-external")

        zaaktype = ZaakTypeFactory(zaaktype_omschrijving="foobar")
        # zaak with internal zaaktype
        ZaakFactory.create(zaaktype=zaaktype, identificatie="zaak-XYZ")

        with requests_mock.Mocker() as requests_mocker:
            response = self.app.get(reverse("admin:zaken_zaak_changelist"))

            form = response.forms["changelist-search"]
            form["q"] = "foobar"

            submit_response = form.submit()

        self.assertEqual(requests_mocker.request_history, [])
        self.assertEqual(submit_response.status_code, 200)
        self.assertContains(submit_response, "zaak-XYZ")
        self.assertNotContains(submit_response, "zaak-external")

    def test_zaaktype_identificatie_search(self):
        """
        Search for zaken with the given zaaktype__identificatie
        """
        external_zaaktype = (
            "https://external.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        )
        # zaak with external zaaktype
        ZaakFactory(zaaktype=external_zaaktype, identificatie="zaak-external")

        zaaktype = ZaakTypeFactory(identificatie="internal-zaaktype")
        # zaak with internal zaaktype
        ZaakFactory.create(zaaktype=zaaktype, identificatie="zaak-XYZ")

        with requests_mock.Mocker() as requests_mocker:
            response = self.app.get(reverse("admin:zaken_zaak_changelist"))

            form = response.forms["changelist-search"]
            form["q"] = "internal-zaaktype"

            submit_response = form.submit()

        self.assertEqual(requests_mocker.request_history, [])
        self.assertEqual(submit_response.status_code, 200)
        self.assertContains(submit_response, "zaak-XYZ")
        self.assertNotContains(submit_response, "zaak-external")

    def test_filter_on_betrokkene_bsn(self):
        rol = RolFactory.create(
            betrokkene_type=RolTypes.natuurlijk_persoon,
            omschrijving_generiek=RolOmschrijving.initiator,
        )

        NatuurlijkPersoon.objects.create(
            rol=rol, inp_bsn="129117729"
        )  # http://www.wilmans.com/sofinummer/

        zaak_list_url = reverse("admin:zaken_zaak_changelist")

        query_params = urlencode({"q": 129117729})

        response = self.app.get(f"{zaak_list_url}?{query_params}")
        result_list = response.html.find(id="result_list")
        identificatie_element = result_list.find(class_="field-identificatie")

        self.assertEqual(identificatie_element.text, rol.zaak.identificatie)

    def test_filter_on_betrokkene_rsin(self):
        rol = RolFactory.create(
            betrokkene_type=RolTypes.niet_natuurlijk_persoon,
            omschrijving_generiek=RolOmschrijving.initiator,
        )

        NietNatuurlijkPersoon.objects.create(rol=rol, inn_nnp_id="129117729")

        zaak_list_url = reverse("admin:zaken_zaak_changelist")

        query_params = urlencode({"q": 129117729})

        response = self.app.get(f"{zaak_list_url}?{query_params}")
        result_list = response.html.find(id="result_list")
        identificatie_element = result_list.find(class_="field-identificatie")

        self.assertEqual(identificatie_element.text, rol.zaak.identificatie)

    def test_zaakgeometrie(self):
        long = 4.842977046966553
        lat = 52.38554000854492

        zaak = ZaakFactory.create(zaakgeometrie=Point(long, lat))
        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

        response = self.app.get(url)

        zaakgeometrie = response.html.find(id="id_zaakgeometrie")

        data = json.loads(zaakgeometrie.text)
        coords = data["coordinates"]
        point = Point(coords[0], coords[1], srid=3857)
        point.transform(4326)

        self.assertAlmostEqual(point.x, long)
        self.assertAlmostEqual(point.y, lat)

    def test_zaak_geometrie_change_from_admin(self):
        long = 4.842977046966553
        lat = 52.38554000854492

        zaak = ZaakFactory.create(zaakgeometrie=Point(long, lat))
        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

        response = self.app.get(url)
        form = response.forms["zaak_form"]

        self.assertEqual(
            json.loads(form["zaakgeometrie"].value),
            {
                "type": "Point",
                "coordinates": [539117.738791828393005, 6870138.495812701061368],
            },
        )

        submit_response = response.forms["zaak_form"].submit()
        self.assertEqual(submit_response.status_code, 302)

        zaak.refresh_from_db()

        self.assertAlmostEqual(zaak.zaakgeometrie.x, long)
        self.assertAlmostEqual(zaak.zaakgeometrie.y, lat)

    def test_zaak_opschorting_indicatie_sets_eerdere_opschorting(self):
        zaak = ZaakFactory.create(
            opschorting_indicatie=False, opschorting_eerdere_opschorting=False
        )
        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

        response = self.app.get(url)

        form = response.forms["zaak_form"]
        form["opschorting_indicatie"] = True

        submit_response = form.submit()
        self.assertEqual(submit_response.status_code, 302)

        zaak.refresh_from_db()
        self.assertTrue(zaak.opschorting_indicatie)
        self.assertTrue(zaak.opschorting_eerdere_opschorting)

    @tag("gh-2537")
    def test_zaak_saves_valid_urn_to_tsaverwijzing_from_admin(self):
        # Create valid URN based on RFC 8141 succeeds
        valid_urns: list[str] = [
            "urn:example:12345",
            "urn:example:hello!@world",
            "urn:example:hello%20world",
            "urn:example:hello?+resolver?=query#fragment",
            "urn:example:abc123!@:$&'()*+,;=/path%20value?+resolver/path?=query/value#fragment",
        ]
        for urn in valid_urns:
            with self.subTest(urn=urn):
                # Create a zaak with empty tsaverwijzing
                zaak = ZaakFactory.create(tsaverwijzing=None)
                url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

                response = self.app.get(url)

                form = response.forms["zaak_form"]
                form["tsaverwijzing"] = urn
                submit_response = form.submit()
                self.assertEqual(submit_response.status_code, 302)

                # Check that the URN is saved to the database
                zaak.refresh_from_db()
                self.assertEqual(zaak.tsaverwijzing, urn)

    @tag("gh-2537")
    @override_settings(LANGUAGE_CODE="nl")
    def test_zaak_does_not_save_invalid_urn_to_tsaverwijzing_from_admin(self):
        invalid_urns: list[str] = [
            # Invalid scheme or missing prefix
            "http:isbn:hello",
            "isbn:9780143127796",
            # Invalid NID
            "urn:a:12345",  # NID too short
            "urn::12345",  # Empty NID
            "urn:-isbn:hello",  # NID starts with '-'
            "urn:isbn-:hello",  # NID ends with '-'
            "urn:123456789012345678901234567890123:abc",  # NID too long
            "urn:in valid:123",  # Space in NID
            "urn:!invalid:123",  # Invalid character in NID
            # Missing or empty NSS
            "urn:isbn",
            "urn:isbn:",
            # Invalid characters in NSS
            "urn:isbn:hello world",  # Space
            "urn:isbn:hello<world>",  # Angle brackets
            "urn:isbn:hello[world]",  # Square brackets
            "urn:isbn:hello|world",  # Pipe
            "urn:isbn:hello\\world",  # Backslash
            "urn:isbn:hello^world",  # Caret
            # Invalid percent encoding
            "urn:isbn:hello%",
            "urn:isbn:hello%GG",
            # Invalid RFC 8141 components
            "urn:isbn:hello?+",  # Empty r-component
            "urn:isbn:hello?=",  # Empty q-component
            "urn:isbn:hello?x=1",  # Invalid '?' syntax
        ]
        for urn in invalid_urns:
            with self.subTest(urn=urn):
                # Create a zaak with empty tsaverwijzing
                zaak = ZaakFactory.create(tsaverwijzing=None)
                url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))

                response = self.app.get(url)

                form = response.forms["zaak_form"]
                form["tsaverwijzing"] = urn

                submit_response = form.submit()
                response_form = submit_response.context["adminform"].form
                error = response_form.errors.get_json_data()["tsaverwijzing"][0]
                self.assertEqual(error["code"], "invalid_urn")
                self.assertEqual(
                    error["message"],
                    (
                        "Voer een geldige URN in. Juiste indeling: ‘urn:<namespace>:<resource>’ "
                        "(bijv., urn:isbn:9780143127796)."
                    ),
                )

                zaak.refresh_from_db()
                self.assertIsNone(zaak.tsaverwijzing)

    def _fill_add_form(self, form, identificatie=""):
        zaaktype = ZaakTypeFactory.create(concept=False)
        form["_zaaktype"] = zaaktype.pk
        form["vertrouwelijkheidaanduiding"] = VertrouwelijkheidsAanduiding.openbaar
        form["bronorganisatie"] = "517439943"
        form["identificatie"] = identificatie
        form["verantwoordelijke_organisatie"] = "517439943"
        form["startdatum"] = "2023-01-01"
        form["registratiedatum"] = "2023-01-01"

    def test_create_without_identificatie_generates_one(self):
        form = self.app.get(reverse("admin:zaken_zaak_add")).forms["zaak_form"]
        self._fill_add_form(form)

        response = form.submit()

        self.assertEqual(response.status_code, 302)
        zaak = Zaak.objects.get()
        self.assertEqual(zaak.identificatie, "ZAAK-2023-0000000001")

    @override_settings(ZAAK_IDENTIFICATIE_GENERATOR="use-uwv-identification")
    def test_create_without_identificatie_generates_uwv(self):
        form = self.app.get(reverse("admin:zaken_zaak_add")).forms["zaak_form"]
        self._fill_add_form(form)

        response = form.submit()

        self.assertEqual(response.status_code, 302)
        self.assertRegex(Zaak.objects.get().identificatie, r"^[A-Z]{1,2}\d{8}-01$")

    def test_create_with_duplicate_identificatie_still_fails(self):
        ZaakFactory.create(identificatie="ZAAK1", bronorganisatie="517439943")
        form = self.app.get(reverse("admin:zaken_zaak_add")).forms["zaak_form"]
        self._fill_add_form(form, identificatie="ZAAK1")

        response = form.submit()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Zaak.objects.count(), 1)

    def test_change_with_empty_identificatie_fails(self):
        zaak = ZaakFactory.create()
        url = reverse("admin:zaken_zaak_change", args=(zaak.pk,))
        form = self.app.get(url).forms["zaak_form"]
        form["identificatie"] = ""

        response = form.submit()

        self.assertEqual(response.status_code, 200)
        zaak.refresh_from_db()
        self.assertNotEqual(zaak.identificatie, "")


@tag("gh-2355")
@disable_admin_mfa()
class ZaakDetailAdminTests(AdminTestMixin, WebTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.zaaktype = ZaakTypeFactory.create(
            concept=True,
            zaakdetailschema={
                "type": "object",
                "properties": {"naam": {"type": "string"}},
                "additionalProperties": False,
            },
        )
        cls.zaak = ZaakFactory.create(zaaktype=cls.zaaktype)
        cls.zaak_url = reverse("admin:zaken_zaak_change", args=[cls.zaak.pk])

    def test_detail_inline_links_to_add_and_change_forms(self):
        response = self.app.get(self.zaak_url)

        url = reverse("admin:zaken_zaakdetail_add")
        self.assertContains(response, f"{url}?zaak={self.zaak.pk}")
        data = {"naam": "Ada"}
        detail = ZaakDetail.objects.create(zaak=self.zaak, detail=data)

        response = self.app.get(self.zaak_url)
        self.assertContains(
            response, reverse("admin:zaken_zaakdetail_change", args=[detail.pk])
        )
        saved_form = response.forms["zaak_form"]
        self.assertNotIn("detail-0-detail", saved_form.fields)

        widget = response.html.select_one(
            '.jsonsuit.readonly[data-jsonsuit="detail"] code'
        )
        self.assertEqual(json.loads(widget["data-raw"]), data)
        self.assertEqual(saved_form["detail-INITIAL_FORMS"].value, "1")
        self.assertEqual(saved_form["detail-TOTAL_FORMS"].value, "1")
        self.assertNotIn("detail-1-detail", saved_form.fields)

    def test_add_rejects_duplicate_detail(self):
        ZaakDetail.objects.create(zaak=self.zaak, detail={"naam": "Ada"})
        form = self.app.get(reverse("admin:zaken_zaakdetail_add")).forms[
            "zaakdetail_form"
        ]
        form["zaak"] = self.zaak.pk
        form["detail"] = json.dumps({"naam": "Grace"})

        response = form.submit()

        self.assertIn("zaak", response.context["adminform"].form.errors)

    def test_add_rejects_additional_properties(self):
        form = self.app.get(reverse("admin:zaken_zaakdetail_add")).forms[
            "zaakdetail_form"
        ]
        form["zaak"] = self.zaak.pk
        form["detail"] = json.dumps({"extra": True})

        response = form.submit()

        self.assertEqual(
            response.context["adminform"].form.errors["detail"],
            ["Het zaakdetail voldoet niet aan het zaakdetailschema."],
        )
        self.assertFalse(ZaakDetail.objects.filter(zaak=self.zaak).exists())

    def test_cannot_change_zaaktype_with_existing_zaakdetail(self):
        ZaakDetail.objects.create(zaak=self.zaak, detail={})
        form = self.app.get(self.zaak_url).forms["zaak_form"]
        form["_zaaktype"] = ZaakTypeFactory.create().pk

        response = form.submit()

        self.assertEqual(response.status_code, 200)

        errors = response.context["adminform"].form.non_field_errors()
        self.assertEqual(
            errors,
            ["Het zaaktype van een zaak met een zaakdetail kan niet worden gewijzigd."],
        )
        self.zaak.refresh_from_db()
        self.assertEqual(self.zaak.zaaktype, self.zaaktype)

    def test_add_zaakdetail(self):
        url = reverse("admin:zaken_zaakdetail_add")
        form = self.app.get(url).forms["zaakdetail_form"]
        form["zaak"] = self.zaak.pk
        form["detail"] = json.dumps({"naam": "Ada"})

        response = form.submit()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(ZaakDetail.objects.get(zaak=self.zaak).detail, {"naam": "Ada"})

    def test_edit_zaakdetail_with_jsonsuit(self):
        detail = ZaakDetail.objects.create(zaak=self.zaak, detail={"naam": "Ada"})
        url = reverse("admin:zaken_zaakdetail_change", args=[detail.pk])

        response = self.app.get(url)

        self.assertContains(response, str(detail.uuid))
        self.assertNotIn("uuid", response.forms["zaakdetail_form"].fields)

        editor = response.html.select_one('.jsonsuit.editable[data-jsonsuit="detail"]')
        self.assertEqual(editor.select_one("textarea")["id"], "id_detail")
        self.assertContains(response, "jsonsuit/js/jsonsuit.js")

        form = response.forms["zaakdetail_form"]
        self.assertEqual(json.loads(form["detail"].value), detail.detail)
        form["detail"] = json.dumps({"naam": "Renée"})

        response = form.submit()

        self.assertEqual(response.status_code, 302)
        detail.refresh_from_db()
        self.assertEqual(detail.detail, {"naam": "Renée"})

    def test_malformed_json_restores_saved_detail_in_editor(self):
        detail = ZaakDetail.objects.create(zaak=self.zaak, detail={"naam": "Ada"})
        url = reverse("admin:zaken_zaakdetail_change", args=[detail.pk])
        form = self.app.get(url).forms["zaakdetail_form"]
        form["detail"] = "{"

        response = form.submit()

        self.assertIn("detail", response.context["adminform"].form.errors)

        editor = response.forms["zaakdetail_form"]["detail"]
        self.assertEqual(json.loads(editor.value), detail.detail)

    def test_update_rejects_detail_incompatible_with_zaaktype(self):
        detail = ZaakDetail.objects.create(zaak=self.zaak, detail={"naam": "Ada"})
        url = reverse("admin:zaken_zaakdetail_change", args=[detail.pk])
        form = self.app.get(url).forms["zaakdetail_form"]
        form["detail"] = json.dumps({"naam": 123})

        response = form.submit()

        detail.refresh_from_db()
        self.assertEqual(detail.detail, {"naam": "Ada"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("detail", response.context["adminform"].form.errors)

    def test_cannot_add_zaakdetail_to_closed_zaak(self):
        zaak = ZaakFactory.create(zaaktype=self.zaaktype, closed=True)
        response = self.app.get(reverse("admin:zaken_zaak_change", args=[zaak.pk]))
        self.assertNotIn("detail-0-detail", response.forms["zaak_form"].fields)

        form = self.app.get(reverse("admin:zaken_zaakdetail_add")).forms[
            "zaakdetail_form"
        ]
        form["zaak"] = zaak.pk
        form["detail"] = json.dumps({"naam": "Ada"})
        response = form.submit()

        self.assertEqual(response.status_code, 200)

        errors = response.context["adminform"].form.non_field_errors().as_data()
        self.assertEqual([error.code for error in errors], ["zaak-closed"])
        self.assertFalse(ZaakDetail.objects.filter(zaak=zaak).exists())

    def test_cannot_edit_or_delete_zaakdetail_of_closed_zaak(self):
        zaak = ZaakFactory.create(zaaktype=self.zaaktype, closed=True)

        detail = ZaakDetail.objects.create(zaak=zaak, detail={"naam": "Ada"})
        change_url = reverse("admin:zaken_zaakdetail_change", args=[detail.pk])
        delete_url = reverse("admin:zaken_zaakdetail_delete", args=[detail.pk])

        response = self.app.get(change_url)
        self.assertContains(response, str(detail.uuid))
        self.assertContains(response, "jsonsuit/js/readonly-jsonsuit.js")
        self.assertContains(response, "jsonsuit/css/jsonsuit.css")

        widget = response.html.select_one('.jsonsuit.readonly[data-jsonsuit="detail"]')
        self.assertIsNotNone(widget)

        response = self.client.post(
            change_url, {"zaak": zaak.pk, "detail": '{"naam": "Grace"}'}
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.post(delete_url, {"post": "yes"})
        self.assertEqual(response.status_code, 403)
        detail.refresh_from_db()
        self.assertEqual(detail.detail, {"naam": "Ada"})
