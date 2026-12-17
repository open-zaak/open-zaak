# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from django.db import migrations

AARD_RELATIE = "overig"
OVERIGE_RELATIE = "gerelateerd"
BATCH_SIZE = 1000


def migrate_zaakrelaties(apps, schema_editor):
    """
    Move the ``ZaakRelatie`` rows (``gerelateerdeZaken``) to ``RelevanteZaakRelatie``.

    A relation between two local zaken was stored twice (once for each direction),
    those two rows are merged into one relation, in the direction of the row that was
    created first. ``RelevanteZaakRelatie`` requires an ``aardRelatie``, which
    ``ZaakRelatie`` did not have: ``overig``/``gerelateerd`` is used for these.
    """
    ZaakRelatie = apps.get_model("zaken", "ZaakRelatie")
    RelevanteZaakRelatie = apps.get_model("zaken", "RelevanteZaakRelatie")

    seen_local_pairs: set[frozenset[int]] = set()
    batch = []
    for relatie in ZaakRelatie.objects.order_by("pk").iterator():
        if relatie._gerelateerde_zaak_id:
            pair = frozenset({relatie.zaak_id, relatie._gerelateerde_zaak_id})
            if pair in seen_local_pairs:
                continue
            seen_local_pairs.add(pair)

        batch.append(
            RelevanteZaakRelatie(
                zaak_id=relatie.zaak_id,
                _relevant_zaak_id=relatie._gerelateerde_zaak_id,
                _relevant_zaak_base_url_id=relatie._gerelateerde_zaak_base_url_id,
                _relevant_zaak_relative_url=relatie._gerelateerde_zaak_relative_url,
                aard_relatie=AARD_RELATIE,
                overige_relatie=OVERIGE_RELATIE,
            )
        )
        if len(batch) >= BATCH_SIZE:
            RelevanteZaakRelatie.objects.bulk_create(batch)
            batch = []

    if batch:
        RelevanteZaakRelatie.objects.bulk_create(batch)


def restore_zaakrelaties(apps, schema_editor):
    ZaakRelatie = apps.get_model("zaken", "ZaakRelatie")
    RelevanteZaakRelatie = apps.get_model("zaken", "RelevanteZaakRelatie")

    migrated = RelevanteZaakRelatie.objects.filter(
        aard_relatie=AARD_RELATIE, overige_relatie=OVERIGE_RELATIE
    )
    batch = []
    for relatie in migrated.order_by("pk").iterator():
        batch.append(
            ZaakRelatie(
                zaak_id=relatie.zaak_id,
                _gerelateerde_zaak_id=relatie._relevant_zaak_id,
                _gerelateerde_zaak_base_url_id=relatie._relevant_zaak_base_url_id,
                _gerelateerde_zaak_relative_url=relatie._relevant_zaak_relative_url,
            )
        )
        # relations between local zaken are stored in both directions
        if relatie._relevant_zaak_id:
            batch.append(
                ZaakRelatie(
                    zaak_id=relatie._relevant_zaak_id,
                    _gerelateerde_zaak_id=relatie.zaak_id,
                )
            )

    ZaakRelatie.objects.bulk_create(batch, batch_size=BATCH_SIZE, ignore_conflicts=True)
    migrated.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("zaken", "0052_zaak_tsaverwijzing"),
    ]

    operations = [
        migrations.RunPython(migrate_zaakrelaties, restore_zaakrelaties),
    ]
