# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Exists, OuterRef

AARD_RELATIE = "overig"
OVERIGE_RELATIE = "gerelateerd"
BATCH_SIZE = 1000


def migrate_zaakrelaties(apps, schema_editor):
    ZaakRelatie = apps.get_model("zaken", "ZaakRelatie")
    RelevanteZaakRelatie = apps.get_model("zaken", "RelevanteZaakRelatie")

    # relations between local zaken are stored in both directions, only keep the first
    earlier_reverse = ZaakRelatie.objects.filter(
        zaak=OuterRef("_gerelateerde_zaak"),
        _gerelateerde_zaak=OuterRef("zaak"),
        pk__lt=OuterRef("pk"),
    )
    RelevanteZaakRelatie.objects.bulk_create(
        [
            RelevanteZaakRelatie(
                zaak_id=relatie.zaak_id,
                _relevant_zaak_id=relatie._gerelateerde_zaak_id,
                _relevant_zaak_base_url_id=relatie._gerelateerde_zaak_base_url_id,
                _relevant_zaak_relative_url=relatie._gerelateerde_zaak_relative_url,
                aard_relatie=AARD_RELATIE,
                overige_relatie=OVERIGE_RELATIE,
            )
            for relatie in ZaakRelatie.objects.filter(~Exists(earlier_reverse))
        ],
        batch_size=BATCH_SIZE,
    )


def restore_zaakrelaties(apps, schema_editor):
    ZaakRelatie = apps.get_model("zaken", "ZaakRelatie")
    RelevanteZaakRelatie = apps.get_model("zaken", "RelevanteZaakRelatie")

    # migrated relations never have a toelichting, so keep the relations that do
    migrated = RelevanteZaakRelatie.objects.filter(
        aard_relatie=AARD_RELATIE, overige_relatie=OVERIGE_RELATIE, toelichting=""
    )
    relaties = []
    for relatie in migrated:
        relaties.append(
            ZaakRelatie(
                zaak_id=relatie.zaak_id,
                _gerelateerde_zaak_id=relatie._relevant_zaak_id,
                _gerelateerde_zaak_base_url_id=relatie._relevant_zaak_base_url_id,
                _gerelateerde_zaak_relative_url=relatie._relevant_zaak_relative_url,
            )
        )
        # relations between local zaken are stored in both directions
        if relatie._relevant_zaak_id:
            relaties.append(
                ZaakRelatie(
                    zaak_id=relatie._relevant_zaak_id,
                    _gerelateerde_zaak_id=relatie.zaak_id,
                )
            )
    ZaakRelatie.objects.bulk_create(
        relaties, batch_size=BATCH_SIZE, ignore_conflicts=True
    )
    migrated.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("zaken", "0052_zaak_tsaverwijzing"),
    ]

    operations = [
        migrations.RunPython(migrate_zaakrelaties, restore_zaakrelaties),
        migrations.AlterField(
            model_name="relevantezaakrelatie",
            name="_relevant_zaak",
            field=models.ForeignKey(
                blank=True,
                help_text="URL-referentie naar de ZAAK.",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="inkomende_relevante_zaken",
                to="zaken.zaak",
                verbose_name="relevante zaak",
            ),
        ),
        migrations.DeleteModel(
            name="ZaakRelatie",
        ),
    ]
