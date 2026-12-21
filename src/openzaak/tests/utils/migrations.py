# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2022 Dimpact
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, override_settings

unset = object()


class TestMigrations(TestCase):
    """
    Test the effect of applying a migration
    Copied from https://github.com/open-formulieren/open-forms/blob/master/src/openforms/utils/tests/test_migrations.py

    To migrate several apps at once, set ``migrate_from`` and ``migrate_to`` to a
    list of ``(app, migration)`` tuples and leave ``app`` unset.
    """

    app = None
    migrate_from = unset
    migrate_to = unset
    setting_overrides = None
    execute_in_setup = True

    def setUp(self):
        multi_app = isinstance(self.migrate_from, list)
        _checks = (
            self.migrate_from is not unset,
            self.migrate_to is not unset,
            multi_app or self.app,
        )
        assert all(_checks), (
            "TestCase '%s' must define migrate_from, migrate_to and app properties"
            % type(self).__name__
        )
        if not multi_app:
            self.migrate_from = [(self.app, self.migrate_from)]
            self.migrate_to = [(self.app, self.migrate_to)]
        executor = MigrationExecutor(connection)

        # Reverse to the original migration
        old_migrate_state = executor.migrate(self.migrate_from)
        self.old_apps = old_migrate_state.apps
        if multi_app:
            # when several apps are migrated backwards, the returned state does not
            # reflect the target migrations, so build it from the migration graph
            executor.loader.build_graph()
            self.old_apps = executor.loader.project_state(self.migrate_from).apps

        self.setUpBeforeMigration(self.old_apps)

        if self.execute_in_setup:
            self.execute()

    def execute(self):
        # Run the migration to test
        overrides = self.setting_overrides or {}
        with override_settings(**overrides):
            executor = MigrationExecutor(connection)
            executor.loader.build_graph()  # reload.
            executor.migrate(self.migrate_to)

        self.apps = executor.loader.project_state(self.migrate_to).apps

    def setUpBeforeMigration(self, apps):
        pass
