# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from django.test import override_settings, tag

from maykin_2fa.test import disable_admin_mfa
from playwright.sync_api import expect
from zgw_consumers.models import Service

from openzaak.accounts.tests.factories import SuperUserFactory
from openzaak.tests.utils.playwright import PlaywrightSyncLiveServerTestCase


@tag("playwright")
@override_settings(AXES_ENABLED=False)
@disable_admin_mfa()
class ExternalServicesFormTests(PlaywrightSyncLiveServerTestCase):
    @tag("gh-2647")
    def test_add_service_without_initial_data(self):
        Service.objects.all().delete()
        user = SuperUserFactory.create()
        context = self.browser.new_context(
            storage_state=self.get_user_login_state(user)
        )
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(self.live_reverse("config:config-external"))

        rows = page.locator("tr.external-form")
        expect(rows).to_have_count(0)
        page.get_by_role("link", name="Add Service").click()
        expect(rows).to_have_count(1)
        expect(page.locator('input[name="form-TOTAL_FORMS"]')).to_have_value("1")

        slug = rows.locator('input[name="form-0-slug"]')
        expect(slug).to_have_value("")
        rows.locator('input[name="form-0-label"]').fill("Example Service")
        expect(slug).to_have_value("example-service")
