# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from django.contrib.auth.models import Group
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import SimpleTestCase, TestCase, tag

from zgw_consumers.constants import APITypes

from openzaak.config.models import InternalService
from openzaak.selectielijst.models import ReferentieLijstConfig
from openzaak.utils.constants import COMPONENT_MAPPING

SQUASH_PREFIX = "squashed"

# Number of migrations each app had in v1.28.0
# Because of circular dependency some of the migrations will be kept as it is
REPLACED_COUNTS = {
    "accounts": 6,
    "autorisaties": 13,  # total 14 (Keep: 1 [0001])
    "besluiten": 17,  # total 19 (Keep: 2 [0001, 0015])
    "catalogi": 25,  # total 27 (keep: 2 [0001, 0002])
    "documenten": 33,  # total 36 (keep: 3 [0001, 00024, 0025])
    "zaken": 51,
    "config": 19,
    "selectielijst": 9,
}

# Squashed migrations are split to avoid circular dependencies between
# Zaken, Documenten and Besluiten components
SQUASHED_PER_APP = {app: 1 for app in REPLACED_COUNTS} | {
    "besluiten": 2,
    "documenten": 2,
    "zaken": 3,
}

# First migration of each app created after v1.28.0
FIRST_MIGRATION_AFTER_1_28_0 = {
    "catalogi": "0026_set_P0D_servicenorms_to_none",
    "documenten": "0037_enkelvoudiginformatieobjectcanonical_latest_version",
    "zaken": "0050_alter_zaakobject_object_type",
}


def _squashed(loader: MigrationLoader, app_label: str) -> list:
    return sorted(
        (
            migration
            for (app, name), migration in loader.disk_migrations.items()
            if app == app_label and SQUASH_PREFIX in name
        ),
        key=lambda migration: migration.name,
    )


@tag("gh-2680")
class SquashedMigrationsTests(SimpleTestCase):
    """
    The migrations up to and including v1.28.0 are squashed [open-zaak/open-zaak#2680].
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # No connection: the graph as it is for a fresh installation
        cls.loader = MigrationLoader(None, ignore_no_migrations=True)

    def test_number_of_squashed_migrations_per_app(self):
        for app_label, expected in SQUASHED_PER_APP.items():
            with self.subTest(app_label=app_label):
                migrations = _squashed(self.loader, app_label)

                self.assertEqual(len(migrations), expected)
                self.assertTrue(all(migration.initial for migration in migrations))

    def test_squashed_migrations_replace_all_migrations_up_to_1_28_0(self):
        for app_label, expected in REPLACED_COUNTS.items():
            with self.subTest(app_label=app_label):
                replaced = [
                    node
                    for migration in _squashed(self.loader, app_label)
                    for node in migration.replaces
                ]

                self.assertEqual(len(replaced), expected)
                # Every migration is replaced exactly once
                self.assertEqual(len(set(replaced)), expected)
                self.assertTrue(all(app == app_label for app, _ in replaced))

    def test_replaced_migrations_are_kept(self):
        """
        The original migrations are kept, so existing installations can
        still migrate, a fresh installation only uses the squashed migrations.
        """
        for app_label in REPLACED_COUNTS:
            with self.subTest(app_label=app_label):
                for migration in _squashed(self.loader, app_label):
                    self.assertIn((app_label, migration.name), self.loader.graph.nodes)
                    for node in migration.replaces:
                        self.assertIn(node, self.loader.disk_migrations)
                        self.assertNotIn(node, self.loader.graph.nodes)

    def test_new_migrations_depend_on_squashed_migrations(self):
        for app_label, name in FIRST_MIGRATION_AFTER_1_28_0.items():
            with self.subTest(app_label=app_label):
                parents = {
                    parent.key
                    for parent in self.loader.graph.node_map[(app_label, name)].parents
                }
                last_squashed = _squashed(self.loader, app_label)[-1]

                self.assertIn((app_label, last_squashed.name), parents)


@tag("gh-2680")
class SquashedDataMigrationsTests(TestCase):
    """
    The data that the old data migrations created on a fresh install must still be
    created by the squashed migrations.
    """

    def test_internal_services_are_created(self):
        self.assertEqual(
            set(InternalService.objects.values_list("api_type", flat=True)),
            set(COMPONENT_MAPPING.values()),
        )

    def test_selectielijst_config_is_created(self):
        config = ReferentieLijstConfig.get_solo()

        self.assertEqual(config.allowed_years, [2017, 2020])
        self.assertEqual(config.default_year, 2020)
        self.assertIsNotNone(config.service)
        self.assertEqual(
            config.service.api_root, "https://selectielijst.openzaak.nl/api/v1/"
        )
        self.assertEqual(config.service.api_type, APITypes.orc)

    def test_default_groups_are_loaded(self):
        self.assertTrue(Group.objects.exists())
        self.assertTrue(
            Group.objects.filter(permissions__isnull=False).exists(),
        )


@tag("gh-2680")
class SquashedMigrationsColumnOrderTests(TestCase):
    """
    Regression test: the squashed migrations must create tables with the same
    column order as the original migrations did. Tooling such as
    `bin/dump_data.sh --csv` checked in the bin-check workflow relies on it.
    """

    def _columns(self, table: str) -> list[str]:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s "
                "ORDER BY ordinal_position",
                [table],
            )
            return [row[0] for row in cursor.fetchall()]

    def test_catalogi_roltype_column_order(self):
        self.assertEqual(
            self._columns("catalogi_roltype"),
            [
                "id",
                "uuid",
                "omschrijving",
                "omschrijving_generiek",
                "zaaktype_id",
                "_etag",
                "datum_begin_geldigheid",
                "datum_einde_geldigheid",
            ],
        )
