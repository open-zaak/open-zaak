# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from io import StringIO
from unittest import skipUnless

from django.apps import apps
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import TestCase, override_settings

from openzaak.tests.utils import TestMigrations
from openzaak.tests.utils.upgrade import BEFORE_2_0_MIGRATIONS, Before20DataMixin

# CI removes ``upgrade_check`` from INSTALLED_APPS when DB pooling is enabled
requires_upgrade_check = skipUnless(
    apps.is_installed("upgrade_check"), "upgrade_check is not installed"
)


def run_check():
    call_command("check", stdout=StringIO(), stderr=StringIO())


def record_version(version: str):
    """
    Record the version the database was last deployed with.

    The model is looked up lazily, because importing it fails when the app is not
    installed.
    """
    Version = apps.get_model("upgrade_check", "Version")
    Version.objects.create(version=version, git_sha="test")


@requires_upgrade_check
class UpgradeCheckBefore20Tests(Before20DataMixin, TestMigrations):
    """
    Upgrading to 2.0 from a database that is still on the 1.x schema.
    """

    migrate_from = BEFORE_2_0_MIGRATIONS
    migrate_to = BEFORE_2_0_MIGRATIONS
    execute_in_setup = False

    def setUpBeforeMigration(self, apps):
        self.setUpBefore20Data(apps)

    @override_settings(RELEASE="2.0.0")
    def test_upgrade_from_1_31_with_external_resources(self):
        record_version("1.31.0")
        self.create_zaak()  # refers to an external zaaktype

        with self.assertRaises(SystemCheckError):
            run_check()

    @override_settings(RELEASE="2.0.0")
    def test_upgrade_from_1_31_without_external_resources(self):
        record_version("1.31.0")

        run_check()

    @override_settings(RELEASE="2.0.0")
    def test_upgrade_from_below_minimum_version(self):
        """
        1.31.0 is the minimum version to upgrade to 2.0 from, regardless of the data.
        """
        record_version("1.30.0")

        with self.assertRaises(SystemCheckError):
            run_check()


@requires_upgrade_check
class UpgradeCheckAfter20Tests(TestCase):
    """
    The 2.0 migrations have been applied, so the external reference columns are gone.
    """

    @override_settings(RELEASE="2.0.0")
    def test_upgrade_from_1_31_to_2_0(self):
        record_version("1.31.0")

        run_check()

    @override_settings(RELEASE="2.0.1")
    def test_upgrade_within_2_0(self):
        """
        Already on 2.0.x, so the 2.0.0 upgrade check does not apply.
        """
        record_version("2.0.0")

        run_check()

    @override_settings(RELEASE="2.0.0")
    def test_upgrade_from_below_minimum_version(self):
        record_version("1.30.0")

        with self.assertRaises(SystemCheckError):
            run_check()

    @override_settings(RELEASE="2.0.0")
    def test_fresh_install(self):
        """
        Without a recorded version this is a new installation, so any version is fine.
        """
        run_check()
