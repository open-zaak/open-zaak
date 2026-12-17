# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2024 Dimpact
from django.test import override_settings, tag
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext as _

import requests_mock
from django_webtest import WebTest
from maykin_2fa.test import disable_admin_mfa
from notifications_api_common.models import NotificationsConfig
from requests.exceptions import ConnectionError
from zgw_consumers.constants import APITypes, AuthTypes
from zgw_consumers.test.factories import ServiceFactory

from openzaak.accounts.tests.factories import (
    StaffUserFactory,
    SuperUserFactory,
    UserFactory,
)


@disable_admin_mfa()
class ViewConfigTestCase(WebTest):
    url = reverse_lazy("view-config")
    api_root = "http://notifications.local/api/v1/"

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.staff_user = StaffUserFactory.create()
        cls.config = NotificationsConfig.get_solo()

    def setUp(self):
        super().setUp()
        # Access to view config page need to have staff=True or superadmin
        self.app.set_user(self.staff_user)

    def test_view_config_page_no_notifs_service(self):
        self.config.notifications_api_service = None
        self.config.save()

        response = self.app.get(self.url)

        self.assertEqual(response.status_code, 200)

        rows = response.html.findAll("tr")

        # Rows for: header, Site domain and HTTPS and notifications (missing)
        self.assertEqual(len(rows), 4)

    def test_view_config_page_with_incorrect_notifs_service(self):
        self.config.notifications_api_service = ServiceFactory.create(
            api_root=self.api_root, api_type=APITypes.nrc, auth_type=AuthTypes.zgw
        )
        self.config.save()

        with requests_mock.Mocker() as m:
            m.get(f"{self.api_root}kanaal", status_code=404)
            response = self.app.get(self.url)

        self.assertEqual(response.status_code, 200)

        rows = response.html.findAll("tr")

        # Rows for: header, Site domain, HTTPS, notifications API, auth for notifs API
        # and notifs API connection
        self.assertEqual(len(rows), 6)
        self.assertIn(self.api_root, rows[3].text)
        self.assertIn(_("Configured"), rows[4].text)
        self.assertIn(
            _("Cannot retrieve kanalen: HTTP {status_code}").format(status_code=404),
            rows[5].text,
        )

    @tag("gh-2581")
    def test_view_config_page_with_notifs_service_without_secret(self):
        self.config.notifications_api_service = ServiceFactory.create(
            api_root=self.api_root,
            api_type=APITypes.nrc,
            auth_type=AuthTypes.zgw,
            secret="",
        )
        self.config.save()

        response = self.app.get(self.url)

        self.assertEqual(response.status_code, 200)

        rows = response.html.findAll("tr")

        # Rows for: header, Site domain, HTTPS, notifications API, auth for notifs API
        self.assertEqual(len(rows), 5)
        self.assertIn(self.api_root, rows[3].text)
        self.assertIn(_("Misconfigured"), rows[4].text)

    def test_view_config_page_with_unreachable_notifs_service(self):
        self.config.notifications_api_service = ServiceFactory.create(
            api_root=self.api_root, api_type=APITypes.nrc, auth_type=AuthTypes.zgw
        )
        self.config.save()

        with requests_mock.Mocker() as m:
            m.get(f"{self.api_root}kanaal", exc=ConnectionError)
            response = self.app.get(self.url)

        self.assertEqual(response.status_code, 200)

        rows = response.html.findAll("tr")

        # Rows for: header, Site domain, HTTPS, notifications API, auth for notifs API
        # and notifs API connection
        self.assertEqual(len(rows), 6)
        self.assertIn(self.api_root, rows[3].text)
        self.assertIn(_("Configured"), rows[4].text)
        self.assertIn(_("Could not connect with NRC"), rows[5].text)

    def test_view_config_page_with_correct_notifs_service(self):
        self.config.notifications_api_service = ServiceFactory.create(
            api_root=self.api_root, api_type=APITypes.nrc, auth_type=AuthTypes.zgw
        )
        self.config.save()

        with requests_mock.Mocker() as m:
            m.get(f"{self.api_root}kanaal", json={})
            response = self.app.get(self.url)

        self.assertEqual(response.status_code, 200)

        rows = response.html.findAll("tr")

        # Rows for: header, Site domain, HTTPS, notifications API, auth for notifs API
        # and notifs API connection
        self.assertEqual(len(rows), 6)
        self.assertIn(self.api_root, rows[3].text)
        self.assertIn(_("Configured"), rows[4].text)
        self.assertIn(_("Can retrieve kanalen"), rows[5].text)

    def test_get_openzaak_domain(self):
        """
        SITE_DOMAIN > OPENZAAK_DOMAIN > django.contrib.sites
        """
        from django.contrib.sites.models import Site

        site = Site.objects.get_current()
        site.domain = "testserver.nl"
        site.save()

        with self.subTest("domain_from_DJANGO_SITES"):
            with override_settings(OPENZAAK_DOMAIN="", SITE_DOMAIN=""):
                response = self.app.get(self.url)
                self.assertEqual(response.status_code, 200)
                rows = response.html.findAll("tr")
                self.assertTrue("testserver.nl" in rows[1].text)

        with self.subTest("domain_from_OPENZAAK_DOMAIN"):
            with override_settings(OPENZAAK_DOMAIN="openzaak.nl", SITE_DOMAIN=""):
                response = self.app.get(self.url)
                self.assertEqual(response.status_code, 200)
                rows = response.html.findAll("tr")
                self.assertTrue("openzaak.nl" in rows[1].text)

        with self.subTest("domain_from_SITE_DOMAIN"):
            with override_settings(
                OPENZAAK_DOMAIN="openzaak.nl", SITE_DOMAIN="site.nl"
            ):
                response = self.app.get(self.url)
                self.assertEqual(response.status_code, 200)
                rows = response.html.findAll("tr")
                self.assertTrue("site.nl" in rows[1].text)


@tag("gh-2684")
@disable_admin_mfa()
class ViewConfigPageAccessTestCase(WebTest):
    url = reverse_lazy("view-config")

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        cls.staff_user = StaffUserFactory.create()
        cls.superadmin_user = SuperUserFactory.create()
        cls.normal_user = UserFactory()

    def test_accessing_view_config_page_requires_staff_login(self):
        with self.subTest(
            "Test view config page cannot be access if has no logged in user."
        ):
            response = self.client.get(self.url)
            self.assertRedirects(
                response,
                f"{reverse('admin:login')}?next={self.url}",
                fetch_redirect_response=False,
            )
        with self.subTest("View config page cannot be access if user staff=False."):
            self.client.force_login(self.normal_user)
            response = self.client.get(self.url)
            self.assertRedirects(
                response,
                f"{reverse('admin:login')}?next={self.url}",
                fetch_redirect_response=False,
            )

        with self.subTest("Test view config page can be access if user staff=True."):
            self.client.force_login(self.staff_user)
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, "view_config.html")

        with self.subTest(
            "Test view config page can be access if user superuser=True."
        ):
            self.client.force_login(self.superadmin_user)
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, "view_config.html")

    def test_homepage_view_config_button_required_staff_login(self):
        with self.subTest(
            "Test homepage view config button redirects to admin login if staff=False"
        ):
            self.app.set_user(self.normal_user)
            response = self.app.get(reverse("home"))
            self.assertEqual(response.status_code, 200)
            response = response.click(href=reverse("view-config"))
            self.assertRedirects(
                response,  # pyright: ignore[reportArgumentType]
                f"{reverse('admin:login')}?next={self.url}",
                fetch_redirect_response=False,
            )

        with self.subTest(
            "Test homepage view config button redirects to config view page if staff=True"
        ):
            self.app.set_user(self.staff_user)
            response = self.app.get(reverse("home"))
            response = response.click(href=reverse("view-config"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.request.path, reverse("view-config"))

        with self.subTest(
            "Test homepage view config button redirects to config view page if superuser=True"
        ):
            self.app.set_user(self.superadmin_user)
            response = self.app.get(reverse("home"))
            response = response.click(href=reverse("view-config"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.request.path, reverse("view-config"))
