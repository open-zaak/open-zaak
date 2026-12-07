# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
import uuid

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, tag

from vng_api_common.constants import VertrouwelijkheidsAanduiding

from ...admin.forms import ZaakTypeForm
from ...constants import InternExtern
from ...models.validators import validate_no_whitespace
from ...models.zaaktype import ZaakType
from ..factories import CatalogusFactory, ZaakTypeFactory


class ZaaktypeValidationTests(TestCase):
    """
    Test the validation on Zaaktype
    """

    def test_same_id_different_dates(self):
        zaaktype = ZaakTypeFactory.create(
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
        )
        catalogus = zaaktype.catalogus

        form = ZaakTypeForm(
            data={
                "uuid": uuid.uuid4(),
                "catalogus": catalogus.id,
                "identificatie": 1,
                "zaaktype_omschrijving": "test",
                "datum_begin_geldigheid": "2019-01-01",
                "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.openbaar,
                "doel": "some",
                "aanleiding": "test",
                "indicatie_intern_of_extern": InternExtern.extern,
                "handeling_initiator": "aanvragen",
                "onderwerp": "Klacht",
                "handeling_behandelaar": "behandelen",
                "doorlooptijd_behandeling_days": "10",
                "verantwoordelijke": "data",
                "versiedatum": "2019-01-01",
                "producten_of_diensten": ["http://example.com/producten_of_diensten/1"],
                "referentieproces_naam": "test",
                "trefwoorden": [],
                "verantwoordingsrelatie": [],
            }
        )

        valid = form.is_valid()

        self.assertTrue(valid)

    def test_same_id_overlapping_dates(self):
        zaaktype = ZaakTypeFactory.create(
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=False,
        )
        catalogus = zaaktype.catalogus

        form = ZaakTypeForm(
            data={
                "uuid": uuid.uuid4(),
                "catalogus": catalogus.id,
                "identificatie": 1,
                "zaaktype_omschrijving": "test",
                "datum_begin_geldigheid": "2018-10-01",
                "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.openbaar,
                "doel": "some",
                "aanleiding": "test",
                "indicatie_intern_of_extern": InternExtern.extern,
                "handeling_initiator": "aanvragen",
                "onderwerp": "Klacht",
                "handeling_behandelaar": "behandelen",
                "doorlooptijd_behandeling": "10 00:00",
                "verantwoordelijke": "data",
                "versiedatum": "2018-10-01",
                "producten_of_diensten": ["http://example.com/producten_of_diensten/1"],
                "referentieproces_naam": "test",
                "trefwoorden": [],
                "verantwoordingsrelatie": [],
            }
        )

        valid = form.is_valid()

        self.assertFalse(valid)

        error = form.errors.as_data()["__all__"][0]
        self.assertEqual(
            error.message,
            "Zaaktype versies (dezelfde omschrijving) mogen geen overlappende geldigheid hebben.",
        )

    def test_same_id_no_end_date(self):
        zaaktype = ZaakTypeFactory.create(
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            concept=False,
        )
        catalogus = zaaktype.catalogus

        form = ZaakTypeForm(
            data={
                "uuid": uuid.uuid4(),
                "catalogus": catalogus.id,
                "identificatie": 1,
                "zaaktype_omschrijving": "test",
                "datum_begin_geldigheid": "2019-01-01",
                "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.openbaar,
                "doel": "some",
                "aanleiding": "test",
                "indicatie_intern_of_extern": InternExtern.extern,
                "handeling_initiator": "aanvragen",
                "onderwerp": "Klacht",
                "handeling_behandelaar": "behandelen",
                "doorlooptijd_behandeling": "10 00:00",
                "verantwoordelijke": "data",
                "versiedatum": "2019-01-01",
                "producten_of_diensten": ["http://example.com/producten_of_diensten/1"],
                "referentieproces_naam": "test",
                "trefwoorden": [],
                "verantwoordingsrelatie": [],
            }
        )

        valid = form.is_valid()

        self.assertFalse(valid)

        error = form.errors.as_data()["__all__"][0]
        self.assertEqual(
            error.message,
            "Zaaktype versies (dezelfde omschrijving) mogen geen overlappende geldigheid hebben.",
        )

    def test_assertion_raised_when_dates_overlap(self):
        catalogus = CatalogusFactory.create()

        ZaakTypeFactory.create(
            catalogus=catalogus,
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=False,
        )

        instance = ZaakTypeFactory.create(
            catalogus=catalogus,
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=False,
        )

        with self.assertRaises(ValidationError):
            instance.clean()

    def test_assertion_not_raised_when_concept_dates_overlap(self):
        catalogus = CatalogusFactory.create()

        ZaakTypeFactory.create(
            catalogus=catalogus,
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=True,
        )

        instance = ZaakTypeFactory.create(
            catalogus=catalogus,
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=False,
        )
        instance.clean()
        self.assertEqual(ZaakType.objects.all().count(), 2)

    def test_assertion_not_raised_when_concept_dates_overlap_reverse(self):
        catalogus = CatalogusFactory.create()

        ZaakTypeFactory.create(
            catalogus=catalogus,
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=False,
        )

        instance = ZaakTypeFactory.create(
            catalogus=catalogus,
            zaaktype_omschrijving="test",
            identificatie=1,
            datum_begin_geldigheid="2018-01-01",
            datum_einde_geldigheid="2018-12-31",
            concept=True,
        )
        instance.clean()
        self.assertEqual(ZaakType.objects.all().count(), 2)


@tag("gh-2509")
class ValidateNoWhitespaceTests(SimpleTestCase):
    def test_valid_values(self):
        for value in ("", "gzac-alg", "gzac_sd1", "GZAC.sd2"):
            with self.subTest(value=value):
                validate_no_whitespace(value)

    def test_invalid_values(self):
        # a trailing newline must be rejected as well: with ``$`` instead of ``\Z``
        # the regex would match right before the final newline
        for value in (
            "gzac sd1",
            "gzac\tsd1",
            " gzac-sd1",
            "gzac-sd1 ",
            "gzac-sd1\n",
            "\n",
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError) as cm:
                    validate_no_whitespace(value)

                self.assertEqual(cm.exception.code, "invalid")
