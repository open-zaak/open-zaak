# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
import uuid

from django.utils import timezone

from vng_api_common.constants import VertrouwelijkheidsAanduiding
from zgw_consumers.constants import APITypes

# The last migrations before the 2.0 migrations that remove external references
BEFORE_2_0_MIGRATIONS = [
    ("zaken", "0050_alter_zaakobject_object_type"),
    (
        "besluiten",
        "0019_remove_besluit_besluiten_besluit__besluittype_base_url_and__besluittype_relative_url_filled_and_more",
    ),
    ("documenten", "0038_alter_bestandsdeel_inhoud"),
]


class Before20DataMixin:
    """
    Create data with the historical models from before the 2.0 migrations.

    Use with ``TestMigrations`` and call ``setUpBefore20Data(apps)`` from
    ``setUpBeforeMigration``.
    """

    def setUpBefore20Data(self, apps):
        self.old_apps = apps
        Service = apps.get_model("zgw_consumers", "Service")
        self.ztc = Service.objects.create(
            label="external Catalogi",
            slug="external-catalogi",
            api_type=APITypes.ztc,
            api_root="https://extern.catalogi.nl/api/v1/",
        )

    def create_zaak(self, **kwargs):
        ZaakIdentificatie = self.old_apps.get_model("zaken", "ZaakIdentificatie")
        Zaak = self.old_apps.get_model("zaken", "Zaak")
        identificatie = ZaakIdentificatie.objects.create(
            identificatie=str(uuid.uuid4())[:40], bronorganisatie="517439943"
        )
        defaults = {
            "_zaaktype_base_url": self.ztc,
            "_zaaktype_relative_url": f"zaaktypen/{uuid.uuid4()}",
        }
        return Zaak.objects.create(
            identificatie_ptr=identificatie,
            _identificatie=identificatie.identificatie,
            _bronorganisatie=identificatie.bronorganisatie,
            verantwoordelijke_organisatie="517439943",
            startdatum="2020-01-01",
            vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
            created_on=timezone.now(),
            _etag="etag",
            **{**defaults, **kwargs},
        )
