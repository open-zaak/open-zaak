# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from unittest import skipUnless

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import SimpleTestCase, TestCase, override_settings, tag

from upgrade_check.constraints import UpgradeCheck, VersionRange, check_upgrade_possible


@tag("gh-2680")
@override_settings(
    RELEASE="1.33.0",
    UPGRADE_CHECK_PATHS={
        "1.33.0": UpgradeCheck(VersionRange(minimum="1.28.0")),
    },
)
class UpgradePathsTests(SimpleTestCase):
    """
    The migrations up to and including 1.28.0 are squashed [open-zaak/open-zaak#2680],
    For fresh installations: upgrading to 1.33.0 or newer is only possible from 1.28.0.
    """

    def _possible(self, from_version: str, to_version: str = "1.33.0") -> bool:
        return check_upgrade_possible(
            settings.UPGRADE_CHECK_PATHS,
            from_version=from_version,
            to_version=to_version,
        )

    def test_upgrade_path_is_configured(self):
        self.assertIn("1.33.0", settings.UPGRADE_CHECK_PATHS)

    def test_blocked_from_versions_before_1_28_0(self):
        for version in ("1.0.0", "1.12.0", "1.26.1", "1.27.0", "1.27.4"):
            with self.subTest(from_version=version):
                self.assertFalse(self._possible(version))

    def test_allowed_from_1_28_0_and_newer(self):
        for version in ("1.28.0", "1.28.1", "1.29.3", "1.31.0", "1.32.0", "1.33.0"):
            with self.subTest(from_version=version):
                self.assertTrue(self._possible(version))

    def test_blocked_for_later_releases_from_before_1_28_0(self):
        for target in ("1.33.1", "1.34.0", "2.0.0"):
            with self.subTest(to_version=target):
                self.assertFalse(self._possible("1.27.4", to_version=target))

    def test_older_targets_are_not_restricted(self):
        # Upgrading to versions before the squash release is still possible
        self.assertTrue(self._possible("1.20.0", to_version="1.28.0"))
        self.assertTrue(self._possible("1.20.0", to_version="1.32.0"))


@tag("gh-2680")
@override_settings(
    RELEASE="1.33.0",
    UPGRADE_CHECK_PATHS={
        "1.33.0": UpgradeCheck(VersionRange(minimum="1.28.0")),
    },
)
@skipUnless(
    apps.is_installed("upgrade_check"),
    "Upgrade checks are disabled in CI when connection pooling is enabled.",
)
class SquashedMigrationsUpgradeCheckTests(TestCase):
    def setUp(self):
        super().setUp()
        # Import lazily: `upgrade_check` is removed from INSTALLED_APPS when
        # connection pooling is enabled in CI, and importing the model at module
        # level would then break test collection for this whole module.
        self.Version = apps.get_model("upgrade_check", "Version")
        self.Version.objects.all().delete()

    def test_fresh_installation_is_allowed(self):
        call_command("check")

    def test_upgrade_from_version_before_squash_is_blocked(self):
        self.Version.objects.create(version="1.27.4", git_sha="test")

        with self.assertRaises(SystemCheckError) as error:
            call_command("check")

        self.assertIn(
            "Upgrading from 1.27.4 to 1.33.0 is not possible", str(error.exception)
        )

    def test_upgrade_from_1_0_0_is_blocked(self):
        self.Version.objects.create(version="1.0.0", git_sha="test")

        with self.assertRaises(SystemCheckError):
            call_command("check")

    def test_upgrade_from_1_28_0_is_allowed(self):
        self.Version.objects.create(version="1.28.0", git_sha="test")

        call_command("check")

    def test_upgrade_from_1_32_0_is_allowed(self):
        self.Version.objects.create(version="1.32.0", git_sha="test")

        call_command("check")

    def test_most_recent_version_is_used(self):
        self.Version.objects.create(version="1.27.4", git_sha="old")
        self.Version.objects.create(version="1.30.0", git_sha="new")

        call_command("check")
