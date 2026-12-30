# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2022 Dimpact
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase, override_settings

unset = object()


class OriginalMigrationLoader(MigrationLoader):
    """
    Exclude Open Zaak's squashed migrations so tests can access
    the original migration graph, while preserving squashed files.
    """

    def load_disk(self):
        super().load_disk()
        self.disk_migrations = {
            key: migration
            for key, migration in self.disk_migrations.items()
            if not (migration.replaces and migration.__module__.startswith("openzaak."))
        }


class TestMigrations(TestCase):
    """
    Test the effect of applying a migration
    Copied from https://github.com/open-formulieren/open-forms/blob/master/src/openforms/utils/tests/test_migrations.py
    """

    app = None
    migrate_from = unset
    migrate_to = unset
    setting_overrides = None

    def setUp(self):
        _checks = (
            self.migrate_from is not unset,
            self.migrate_to is not unset,
            self.app,
        )
        assert all(_checks), (
            "TestCase '%s' must define migrate_from, migrate_to and app properties"
            % type(self).__name__
        )
        self.migrate_from = [(self.app, self.migrate_from)]
        self.migrate_to = [(self.app, self.migrate_to)]
        executor = MigrationExecutor(connection)

        # Use the squashed migration when the test starts at its last replaced migration.
        # If the test requires an intermediate migration, load the original migration graph.
        for key, migration in executor.loader.replacements.items():
            if key not in executor.loader.graph.nodes:
                continue
            if (
                self.migrate_from[0] == migration.replaces[-1]
                and self.migrate_to[0] in executor.loader.graph.nodes
            ):
                self.migrate_from = [key]
                break
        if any(
            target not in executor.loader.graph.nodes
            for target in self.migrate_from + self.migrate_to
        ):
            executor.loader = OriginalMigrationLoader(connection)

        # Reverse to the original migration
        old_migrate_state = executor.migrate(self.migrate_from)
        self.old_apps = old_migrate_state.apps

        self.setUpBeforeMigration(self.old_apps)

        # Run the migration to test
        overrides = self.setting_overrides or {}
        with override_settings(**overrides):
            executor.loader.build_graph()
            executor.migrate(self.migrate_to)

        self.apps = executor.loader.project_state(self.migrate_to).apps

    def setUpBeforeMigration(self, apps):
        pass
