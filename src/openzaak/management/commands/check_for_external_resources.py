# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from dataclasses import dataclass

from django.core.management import BaseCommand, CommandError
from django.db import connection

import structlog

logger = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True)
class ExternalReferenceCheck:
    """
    A reference to an external resource that is no longer supported in Open Zaak 2.0.

    External references are stored as a FK to ``zgw_consumers.Service``
    (``<field>_base_url``) plus a relative URL. Rows where the service FK is set
    point to an external resource.
    """

    resource: str
    reference: str
    table: str
    field: str

    @property
    def service_column(self) -> str:
        return f"{self.field}_base_url_id"


CHECKS = (
    ExternalReferenceCheck("zaak", "zaaktype", "zaken_zaak", "_zaaktype"),
    ExternalReferenceCheck("status", "statustype", "zaken_status", "_statustype"),
    ExternalReferenceCheck(
        "resultaat", "resultaattype", "zaken_resultaat", "_resultaattype"
    ),
    ExternalReferenceCheck("rol", "roltype", "zaken_rol", "_roltype"),
    ExternalReferenceCheck(
        "zaakeigenschap", "eigenschap", "zaken_zaakeigenschap", "_eigenschap"
    ),
    ExternalReferenceCheck(
        "zaakobject", "zaakobjecttype", "zaken_zaakobject", "_zaakobjecttype"
    ),
    ExternalReferenceCheck("zaakbesluit", "besluit", "zaken_zaakbesluit", "_besluit"),
    ExternalReferenceCheck(
        "besluit", "besluittype", "besluiten_besluit", "_besluittype"
    ),
    ExternalReferenceCheck("besluit", "zaak", "besluiten_besluit", "_zaak"),
    ExternalReferenceCheck(
        "enkelvoudiginformatieobject",
        "informatieobjecttype",
        "documenten_enkelvoudiginformatieobject",
        "_informatieobjecttype",
    ),
)


class Command(BaseCommand):
    help = (
        "Check that no external resources (zaaktypen, besluittypen, "
        "informatieobjecttypen and the other catalogi types, besluiten and zaken) "
        "are referenced. These are no longer supported as of Open Zaak 2.0."
    )

    def _get_columns(self, table: str) -> set[str]:
        with connection.cursor() as cursor:
            if table not in connection.introspection.table_names(cursor):
                return set()
            return {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, table
                )
            }

    def _count_external_references(self, check: ExternalReferenceCheck) -> int:
        """
        Count the rows that refer to an external resource.
        """
        columns = self._get_columns(check.table)
        if check.service_column not in columns:
            return 0

        qn = connection.ops.quote_name
        query = (
            f"SELECT COUNT(*) FROM {qn(check.table)} "
            f"WHERE {qn(check.service_column)} IS NOT NULL"
        )
        with connection.cursor() as cursor:
            cursor.execute(query)
            (count,) = cursor.fetchone()
        return count

    def handle(self, *args, **options):
        problems = []
        for check in CHECKS:
            count = self._count_external_references(check)
            if not count:
                continue

            logger.warning(
                "external_references_found",
                resource=check.resource,
                reference=check.reference,
                count=count,
            )
            problem = (
                f"{count} {check.resource}(s) refer to an external {check.reference}"
            )
            problems.append(problem)
            self.stderr.write(problem)

        if problems:
            raise CommandError(
                "External resources are not supported in Open Zaak 2.0. "
                "Replace them with local resources before upgrading: "
                + "; ".join(problems)
            )

        self.stdout.write(self.style.SUCCESS("OK, no external resources found"))
