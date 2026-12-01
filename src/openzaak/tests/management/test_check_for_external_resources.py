# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
import uuid
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

from structlog.testing import capture_logs
from zgw_consumers.constants import APITypes

from openzaak.tests.utils import TestMigrations
from openzaak.tests.utils.upgrade import BEFORE_2_0_MIGRATIONS, Before20DataMixin


def run_command() -> tuple[str, str]:
    stdout, stderr = StringIO(), StringIO()
    call_command("check_for_external_resources", stdout=stdout, stderr=stderr)
    return stdout.getvalue(), stderr.getvalue()


class CheckForExternalResourcesTests(Before20DataMixin, TestMigrations):
    """
    Run the command against the database schema from before the 2.0 migrations,
    where external references can still exist.
    """

    migrate_from = BEFORE_2_0_MIGRATIONS
    migrate_to = BEFORE_2_0_MIGRATIONS
    execute_in_setup = False

    def setUpBeforeMigration(self, apps):
        self.setUpBefore20Data(apps)
        Service = apps.get_model("zgw_consumers", "Service")
        self.zrc = Service.objects.create(
            label="external Zaken",
            slug="external-zaken",
            api_type=APITypes.zrc,
            api_root="https://extern.zaken.nl/api/v1/",
        )
        self.brc = Service.objects.create(
            label="external Besluiten",
            slug="external-besluiten",
            api_type=APITypes.brc,
            api_root="https://extern.besluiten.nl/api/v1/",
        )

    def _create_besluit(self, **kwargs):
        Besluit = self.old_apps.get_model("besluiten", "Besluit")
        return Besluit.objects.create(
            identificatie=str(uuid.uuid4())[:50],
            _etag="etag",
            verantwoordelijke_organisatie="517439943",
            datum="2020-01-01",
            ingangsdatum="2020-01-01",
            _besluittype_base_url=self.ztc,
            _besluittype_relative_url=f"besluittypen/{uuid.uuid4()}",
            **kwargs,
        )

    def _create_eio(self):
        Canonical = self.old_apps.get_model(
            "documenten", "EnkelvoudigInformatieObjectCanonical"
        )
        EnkelvoudigInformatieObject = self.old_apps.get_model(
            "documenten", "EnkelvoudigInformatieObject"
        )
        return EnkelvoudigInformatieObject.objects.create(
            canonical=Canonical.objects.create(),
            bronorganisatie="517439943",
            creatiedatum="2020-01-01",
            titel="test",
            auteur="test",
            taal="nld",
            inhoud="test.bin",
            begin_registratie=timezone.now(),
            _informatieobjecttype_base_url=self.ztc,
            _informatieobjecttype_relative_url=(
                f"informatieobjecttypen/{uuid.uuid4()}"
            ),
        )

    def test_no_external_references(self):
        stdout, stderr = run_command()

        self.assertIn("OK, no external resources found", stdout)
        self.assertEqual(stderr, "")

    def test_external_zaaktype(self):
        self.create_zaak()

        with self.assertRaises(CommandError) as cm:
            run_command()

        self.assertIn("1 zaak(s) refer to an external zaaktype", str(cm.exception))

    def test_reports_count_per_problem_type(self):
        self.create_zaak()
        self.create_zaak()
        stderr = StringIO()

        with self.assertRaises(CommandError):
            call_command("check_for_external_resources", stderr=stderr)

        self.assertEqual(
            stderr.getvalue().strip(), "2 zaak(s) refer to an external zaaktype"
        )

    def test_each_external_reference_is_detected(self):
        apps = self.old_apps
        cases = {
            "status(s) refer to an external statustype": lambda zaak: (
                apps.get_model("zaken", "Status").objects.create(
                    zaak=zaak,
                    _etag="etag",
                    datum_status_gezet="2020-01-01T00:00:00Z",
                    _statustype_base_url=self.ztc,
                    _statustype_relative_url=f"statustypen/{uuid.uuid4()}",
                )
            ),
            "resultaat(s) refer to an external resultaattype": lambda zaak: (
                apps.get_model("zaken", "Resultaat").objects.create(
                    zaak=zaak,
                    _etag="etag",
                    _resultaattype_base_url=self.ztc,
                    _resultaattype_relative_url=f"resultaattypen/{uuid.uuid4()}",
                )
            ),
            "rol(s) refer to an external roltype": lambda zaak: (
                apps.get_model("zaken", "Rol").objects.create(
                    zaak=zaak,
                    _etag="etag",
                    betrokkene_type="natuurlijk_persoon",
                    roltoelichting="test",
                    omschrijving="test",
                    omschrijving_generiek="initiator",
                    registratiedatum=timezone.now(),
                    _roltype_base_url=self.ztc,
                    _roltype_relative_url=f"roltypen/{uuid.uuid4()}",
                )
            ),
            "zaakeigenschap(s) refer to an external eigenschap": lambda zaak: (
                apps.get_model("zaken", "ZaakEigenschap").objects.create(
                    zaak=zaak,
                    _etag="etag",
                    _naam="test",
                    waarde="test",
                    _eigenschap_base_url=self.ztc,
                    _eigenschap_relative_url=f"eigenschappen/{uuid.uuid4()}",
                )
            ),
            "zaakobject(s) refer to an external zaakobjecttype": lambda zaak: (
                apps.get_model("zaken", "ZaakObject").objects.create(
                    zaak=zaak,
                    object="https://example.com/objects/1",
                    object_type="overige",
                    object_type_overige="test",
                    _zaakobjecttype_base_url=self.ztc,
                    _zaakobjecttype_relative_url=f"zaakobjecttypen/{uuid.uuid4()}",
                )
            ),
            "zaakbesluit(s) refer to an external besluit": lambda zaak: (
                apps.get_model("zaken", "ZaakBesluit").objects.create(
                    zaak=zaak,
                    _besluit_base_url=self.brc,
                    _besluit_relative_url=f"besluiten/{uuid.uuid4()}",
                )
            ),
            "besluit(s) refer to an external besluittype": lambda zaak: (
                self._create_besluit()
            ),
            "besluit(s) refer to an external zaak": lambda zaak: (
                self._create_besluit(
                    _zaak_base_url=self.zrc,
                    _zaak_relative_url=f"zaken/{zaak.uuid}",
                )
            ),
            "enkelvoudiginformatieobject(s) refer to an external "
            "informatieobjecttype": lambda zaak: self._create_eio(),
        }

        for expected, create in cases.items():
            with self.subTest(expected):
                create(self.create_zaak())

                with self.assertRaises(CommandError) as cm:
                    run_command()

                self.assertIn(expected, str(cm.exception))

    def test_multiple_problems_are_all_reported(self):
        self.create_zaak()
        self._create_besluit()

        with self.assertRaises(CommandError) as cm:
            run_command()

        message = str(cm.exception)
        self.assertIn("1 zaak(s) refer to an external zaaktype", message)
        self.assertIn("1 besluit(s) refer to an external besluittype", message)

    def test_logs_structured_warning(self):
        self.create_zaak()

        with capture_logs() as logs, self.assertRaises(CommandError):
            run_command()

        warnings = [log for log in logs if log["event"] == "external_references_found"]
        self.assertEqual(
            warnings,
            [
                {
                    "event": "external_references_found",
                    "log_level": "warning",
                    "resource": "zaak",
                    "reference": "zaaktype",
                    "count": 1,
                }
            ],
        )


class CheckForExternalResourcesAfter20Tests(TestCase):
    def test_external_reference_columns_removed(self):
        """
        After the 2.0 migrations the external reference columns no longer exist,
        so there is nothing to check.
        """
        stdout, _ = run_command()

        self.assertIn("OK, no external resources found", stdout)
