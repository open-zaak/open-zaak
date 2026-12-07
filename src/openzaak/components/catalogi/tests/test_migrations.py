# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2020 Dimpact
from datetime import timedelta

from django.db.models.signals import post_save

from dateutil.relativedelta import relativedelta
from factory.django import mute_signals

from openzaak.tests.utils import TestMigrations

from .factories import CatalogusFactory, ZaakTypeFactory


class MigrateDurationFieldTest(TestMigrations):
    migrate_from = "0027_alter_resultaattype_brondatum_archiefprocedure_objecttype"
    migrate_to = "0028_alter_statustype_doorlooptijd"
    app = "catalogi"

    def setUpBeforeMigration(self, apps):
        StatusType = apps.get_model("catalogi", "StatusType")
        ZaakType = apps.get_model("catalogi", "ZaakType")

        # the factories use the current models, while the database is at an older
        # migration state, the ETag signal handlers would query columns that don't
        # exist yet, and inserting a current ZaakType would write columns added by
        # later migrations. Only use the factory for the values and save them through
        # the historical model.
        with mute_signals(post_save):
            catalogus_pk = CatalogusFactory.create().pk
        zaaktype_values = ZaakTypeFactory.build()
        zaaktype = ZaakType.objects.create(
            catalogus_id=catalogus_pk,
            **{
                field.attname: getattr(zaaktype_values, field.attname)
                for field in ZaakType._meta.concrete_fields
                if field.attname not in ("id", "catalogus_id")
            },
        )
        status_type = StatusType.objects.create(
            zaaktype=zaaktype,
            statustypevolgnummer=123,
            doorlooptijd="P5D",
        )

        self.status_type_pk = status_type.pk

    def test_doorlooptijd_values(self):
        # status_type before migration
        StatusType = self.old_apps.get_model("catalogi", "StatusType")
        status_type = StatusType.objects.get(pk=self.status_type_pk)
        self.assertEqual(status_type.doorlooptijd, timedelta(days=5))

        # status_type after migration
        StatusType = self.apps.get_model("catalogi", "StatusType")
        status_type = StatusType.objects.get(pk=self.status_type_pk)
        self.assertEqual(status_type.doorlooptijd, relativedelta(days=+5))

        # accept years and month
        status_type.doorlooptijd = "P1Y5M5D"
        status_type.save()
        self.assertEqual(
            status_type.doorlooptijd, relativedelta(years=+1, months=+5, days=+5)
        )

        # accept null
        status_type.doorlooptijd = None
        status_type.save()
        self.assertIsNone(status_type.doorlooptijd)
