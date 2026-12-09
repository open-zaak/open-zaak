# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from django.test import override_settings, tag
from django.utils.translation import gettext as _

from maykin_2fa.test import disable_admin_mfa
from notifications_api_common.constants import (
    SCOPE_NOTIFICATIES_CONSUMEREN_LABEL,
    SCOPE_NOTIFICATIES_PUBLICEREN_LABEL,
)
from playwright.sync_api import expect
from vng_api_common.authorizations.models import Autorisatie
from vng_api_common.constants import ComponentTypes, VertrouwelijkheidsAanduiding

from openzaak.accounts.tests.factories import SuperUserFactory
from openzaak.components.autorisaties.api.scopes import (
    SCOPE_AUTORISATIES_BIJWERKEN,
    SCOPE_AUTORISATIES_LEZEN,
)
from openzaak.components.autorisaties.models import CatalogusAutorisatie
from openzaak.components.autorisaties.tests.factories import (
    ApplicatieFactory,
    AutorisatieFactory,
    CatalogusAutorisatieFactory,
)
from openzaak.components.besluiten.api.scopes import (
    SCOPE_BESLUITEN_ALLES_LEZEN,
    SCOPE_BESLUITEN_BIJWERKEN,
)
from openzaak.components.catalogi.api.scopes import (
    SCOPE_CATALOGI_READ,
    SCOPE_CATALOGI_WRITE,
)
from openzaak.components.catalogi.tests.factories import (
    CatalogusFactory,
    InformatieObjectTypeFactory,
    ZaakTypeFactory,
)
from openzaak.components.documenten.api.scopes import (
    SCOPE_DOCUMENTEN_ALLES_LEZEN,
    SCOPE_DOCUMENTEN_BIJWERKEN,
    SCOPE_DOCUMENTEN_LOCK,
)
from openzaak.components.zaken.api.scopes import (
    SCOPE_ZAKEN_ALLES_LEZEN,
    SCOPE_ZAKEN_ALLES_VERWIJDEREN,
)
from openzaak.notifications.scopes import SCOPE_CLOUDEVENTS_BEZORGEN
from openzaak.tests.utils.playwright import PlaywrightSyncLiveServerTestCase


@tag("playwright")
@override_settings(AXES_ENABLED=False)
@disable_admin_mfa()
class AutorisatiesAdminFormTests(PlaywrightSyncLiveServerTestCase):
    def setUp(self):
        super().setUp()
        self.user = SuperUserFactory.create()
        self.login_state = self.get_user_login_state(self.user)

    def test_autorisaties_form_renders_correctly(self):
        context = self.browser.new_context(storage_state=self.login_state)

        page = context.new_page()

        applicatie = ApplicatieFactory.create()

        page.goto(
            self.live_reverse(
                "admin:authorizations_applicatie_autorisaties",
                kwargs={"object_id": applicatie.pk},
            )
        )

        expect(page.get_by_text("Nog Autorisaties toevoegen")).to_be_visible()

        page.get_by_label("Zaken API").check()

        # Form should be changed due to selected API
        expect(page.get_by_text("Selecteer handmatig")).to_be_visible()
        expect(page.get_by_text("Selecteer catalogus")).to_be_visible()
        expect(
            page.get_by_text("Tot en met welke vertrouwelijkheidaanduiding")
        ).to_be_visible()

    @tag("gh-2647")
    def test_manual_type_selection_starts_without_selected_types(self):
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()
        zaaktype = ZaakTypeFactory.create()

        page.goto(
            self.live_reverse(
                "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
            )
        )

        form = page.locator(".autorisatie-form").first
        form.get_by_label("Zaken API", exact=True).check()
        form.locator('input[value="manual_select"]').check()

        choice = form.locator(
            f'input[type="checkbox"][name$="-zaaktypen"][value="{zaaktype.pk}"]'
        )
        expect(choice).to_be_visible()
        expect(choice).not_to_be_checked()
        choice.check()
        expect(choice).to_be_checked()

    @tag("gh-2647")
    def test_add_multiple_different_component_with_different_scopes_in_autorisaties_form(
        self,
    ):
        """
        Create six rows for the different component with different scopes in one submission
        - Autorisaties API (SCOPE_AUTORISATIES_LEZEN)
        - Notificaties API (SCOPE_CLOUDEVENTS_BEZORGEN)
        - Zaken API (SCOPE_ZAKEN_ALLES_LEZEN, SCOPE_ZAKEN_ALLES_VERWIJDEREN)
        - Catalogi API (SCOPE_CATALOGI_READ, SCOPE_CATALOGI_WRITE)
        - Documenten API (SCOPE_DOCUMENTEN_ALLES_LEZEN, SCOPE_DOCUMENTEN_BIJWERKEN)
        - Besluiten API (SCOPE_BESLUITEN_ALLES_LEZEN, SCOPE_BESLUITEN_BIJWERKEN)
        """

        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()
        catalogus = CatalogusFactory.create()

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")
        total_forms = page.locator('input[name="form-TOTAL_FORMS"]')
        add_link = page.get_by_role("link", name="Nog Autorisaties toevoegen")

        rows = [
            ("Autorisaties API", [SCOPE_AUTORISATIES_LEZEN]),
            ("Notificaties API", [SCOPE_CLOUDEVENTS_BEZORGEN]),
            ("Zaken API", [SCOPE_ZAKEN_ALLES_LEZEN, SCOPE_ZAKEN_ALLES_VERWIJDEREN]),
            ("Catalogi API", [SCOPE_CATALOGI_READ, SCOPE_CATALOGI_WRITE]),
            (
                "Documenten API",
                [SCOPE_DOCUMENTEN_ALLES_LEZEN, SCOPE_DOCUMENTEN_BIJWERKEN],
            ),
            (
                "Besluiten API",
                [SCOPE_BESLUITEN_ALLES_LEZEN, SCOPE_BESLUITEN_BIJWERKEN],
            ),
        ]
        # Components that require extra parameters
        needs_catalogus = {"Zaken API", "Documenten API", "Besluiten API"}
        # Components that also require a vertrouwelijkheidaanduiding
        needs_vertrouwelijkheidaanduiding = {"Zaken API", "Documenten API"}

        for index, (component, scopes) in enumerate(rows):
            if index > 0:
                add_link.click()
            expect(forms).to_have_count(index + 1)
            expect(total_forms).to_have_value(str(index + 1))

            form = forms.nth(index)
            form.get_by_label(component, exact=True).check()

            for scope in scopes:
                form.locator(f'input[value="{scope}"]').check()

            if component in needs_catalogus:
                form.locator('input[value="select_catalogus"]').check()
                form.locator(
                    f'input[name$="-catalogi"][value="{catalogus.pk}"]'
                ).check()

            if component in needs_vertrouwelijkheidaanduiding:
                form.locator(
                    f'input[value="{VertrouwelijkheidsAanduiding.openbaar}"]'
                ).check()

        # Earlier rows keep their selection after adding new rows
        for index, (component, scopes) in enumerate(rows):
            form = forms.nth(index)
            expect(form.get_by_label(component, exact=True)).to_be_checked()
            for scope in scopes:
                expect(form.locator(f'input[value="{scope}"]')).to_be_checked()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()
        self.assertEqual(save_response.value.status, 302)
        expect(page).to_have_url(
            self.live_reverse(
                "admin:authorizations_applicatie_change", args=(applicatie.pk,)
            )
        )

        # Check the success message
        expect(page.locator(".messagelist li.success")).to_have_text(
            f"De autorisaties voor applicatie ‘{applicatie}’ zijn met succes gewijzigd."
        )

        # Components without extra parameters are stored as Autorisatie
        self.assertCountEqual(
            applicatie.autorisaties.values_list("component", "scopes"),
            [
                (ComponentTypes.ac, [str(SCOPE_AUTORISATIES_LEZEN)]),
                (ComponentTypes.nrc, [str(SCOPE_CLOUDEVENTS_BEZORGEN)]),
                (
                    ComponentTypes.ztc,
                    [str(SCOPE_CATALOGI_READ), str(SCOPE_CATALOGI_WRITE)],
                ),
            ],
        )

        # Components with a catalogus selection are stored as CatalogusAutorisatie
        self.assertCountEqual(
            CatalogusAutorisatie.objects.filter(applicatie=applicatie).values_list(
                "component", "scopes", "catalogus"
            ),
            [
                (
                    ComponentTypes.zrc,
                    [str(SCOPE_ZAKEN_ALLES_LEZEN), str(SCOPE_ZAKEN_ALLES_VERWIJDEREN)],
                    catalogus.pk,
                ),
                (
                    ComponentTypes.drc,
                    [
                        str(SCOPE_DOCUMENTEN_BIJWERKEN),
                        str(SCOPE_DOCUMENTEN_ALLES_LEZEN),
                    ],
                    catalogus.pk,
                ),
                (
                    ComponentTypes.brc,
                    [str(SCOPE_BESLUITEN_BIJWERKEN), str(SCOPE_BESLUITEN_ALLES_LEZEN)],
                    catalogus.pk,
                ),
            ],
        )
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_saves_two_catalogi_components_with_different_scopes(self):
        # When selecting catalogi component (ZTC) with different scopes, it can be save with different autorisatie in DB
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")

        read_row = forms.first
        read_row.get_by_label("Catalogi API", exact=True).check()
        read_scope = read_row.locator(f'input[value="{SCOPE_CATALOGI_READ}"]')
        read_scope.check()

        page.get_by_role("link", name="Nog Autorisaties toevoegen").click()
        expect(forms).to_have_count(2)

        write_row = forms.nth(1)
        write_row.get_by_label("Catalogi API", exact=True).check()
        expect(write_row.locator('input[type="checkbox"]:checked')).to_have_count(0)
        write_row.locator(f'input[value="{SCOPE_CATALOGI_WRITE}"]').check()

        expect(page.locator('input[name="form-TOTAL_FORMS"]')).to_have_value("2")
        expect(read_scope).to_be_checked()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        expect(page).to_have_url(
            self.live_reverse(
                "admin:authorizations_applicatie_change", args=(applicatie.pk,)
            )
        )

        expect(page.locator(".messagelist li.success")).to_have_text(
            f"De autorisaties voor applicatie ‘{applicatie}’ zijn met succes gewijzigd."
        )

        self.assertCountEqual(
            Autorisatie.objects.filter(applicatie=applicatie).values_list(
                "component", "scopes"
            ),
            [
                (ComponentTypes.ztc, [str(SCOPE_CATALOGI_READ)]),
                (ComponentTypes.ztc, [str(SCOPE_CATALOGI_WRITE)]),
            ],
        )
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_saves_two_notificaties_components_with_different_scopes(self):
        # When selecting notificaties component (NRC) with different scopes, it can be save with different autorisatie in DB
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")

        consumer_row = forms.first
        consumer_row.get_by_label("Notificaties API", exact=True).check()
        consumer_scope = consumer_row.locator(
            f'input[value="{SCOPE_NOTIFICATIES_CONSUMEREN_LABEL}"]'
        )
        consumer_scope.check()

        page.get_by_role("link", name="Nog Autorisaties toevoegen").click()
        expect(forms).to_have_count(2)

        publisher_row = forms.nth(1)
        publisher_row.get_by_label("Notificaties API", exact=True).check()
        expect(publisher_row.locator('input[type="checkbox"]:checked')).to_have_count(0)
        publisher_row.locator(
            f'input[value="{SCOPE_NOTIFICATIES_PUBLICEREN_LABEL}"]'
        ).check()

        expect(page.locator('input[name="form-TOTAL_FORMS"]')).to_have_value("2")
        expect(consumer_scope).to_be_checked()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        expect(page).to_have_url(
            self.live_reverse(
                "admin:authorizations_applicatie_change", args=(applicatie.pk,)
            )
        )

        expect(page.locator(".messagelist li.success")).to_have_text(
            f"De autorisaties voor applicatie ‘{applicatie}’ zijn met succes gewijzigd."
        )

        self.assertCountEqual(
            Autorisatie.objects.filter(applicatie=applicatie).values_list(
                "component", "scopes"
            ),
            [
                (ComponentTypes.nrc, [SCOPE_NOTIFICATIES_CONSUMEREN_LABEL]),
                (ComponentTypes.nrc, [SCOPE_NOTIFICATIES_PUBLICEREN_LABEL]),
            ],
        )
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_saves_two_autorisaties_components_with_different_scopes(self):
        # When selecting autorisaties component (AC) with different scopes, it can be save with different autorisatie in DB
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")

        read_row = forms.first
        read_row.get_by_label("Autorisaties API", exact=True).check()
        read_scope = read_row.locator(f'input[value="{SCOPE_AUTORISATIES_LEZEN}"]')
        read_scope.check()

        page.get_by_role("link", name="Nog Autorisaties toevoegen").click()
        expect(forms).to_have_count(2)

        write_row = forms.nth(1)
        write_row.get_by_label("Autorisaties API", exact=True).check()
        expect(write_row.locator('input[type="checkbox"]:checked')).to_have_count(0)
        write_row.locator(f'input[value="{SCOPE_AUTORISATIES_BIJWERKEN}"]').check()

        expect(page.locator('input[name="form-TOTAL_FORMS"]')).to_have_value("2")
        expect(read_scope).to_be_checked()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        expect(page).to_have_url(
            self.live_reverse(
                "admin:authorizations_applicatie_change", args=(applicatie.pk,)
            )
        )

        expect(page.locator(".messagelist li.success")).to_have_text(
            f"De autorisaties voor applicatie ‘{applicatie}’ zijn met succes gewijzigd."
        )

        self.assertCountEqual(
            Autorisatie.objects.filter(applicatie=applicatie).values_list(
                "component", "scopes"
            ),
            [
                (ComponentTypes.ac, [str(SCOPE_AUTORISATIES_LEZEN)]),
                (ComponentTypes.ac, [str(SCOPE_AUTORISATIES_BIJWERKEN)]),
            ],
        )
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_same_component_with_overlapping_scopes_shows_error(self):
        # Two rows with the same component and the same scope may not be saved
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")

        forms.first.get_by_label("Catalogi API", exact=True).check()
        forms.first.locator(f'input[value="{SCOPE_CATALOGI_READ}"]').check()

        page.get_by_role("link", name="Nog Autorisaties toevoegen").click()
        expect(forms).to_have_count(2)

        forms.nth(1).get_by_label("Catalogi API", exact=True).check()
        forms.nth(1).locator(f'input[value="{SCOPE_CATALOGI_READ}"]').check()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        # Form is re-rendered with errors instead of redirecting
        self.assertEqual(save_response.value.status, 200)
        expect(page).to_have_url(authorization_url)
        expect(page.locator(".errornote")).to_be_visible()
        expect(page.locator(".errorlist").first).to_contain_text(
            _("Scopes in {component} may not be duplicated.").format(
                component=ComponentTypes.ztc
            )
        )
        expect(page.locator(".messagelist li.success")).to_have_count(0)

        self.assertFalse(applicatie.autorisaties.exists())
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_component_with_missing_extra_parameters_shows_error(self):
        # Zaken API requires a catalogus selection and a vertrouwelijkheidaanduiding
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()
        CatalogusFactory.create()

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        form = page.locator(".autorisatie-form").first
        form.get_by_label("Zaken API", exact=True).check()
        form.locator(f'input[value="{SCOPE_ZAKEN_ALLES_LEZEN}"]').check()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 200)
        expect(page).to_have_url(authorization_url)
        expect(page.locator(".errornote")).to_be_visible()

        # The errors are shown inside the component form
        form = page.locator(".autorisatie-form").first
        expect(form.get_by_label("Zaken API", exact=True)).to_be_checked()
        expect(
            form.locator(".errorlist").filter(
                has_text=_("Je moet een keuze opgeven voor het veld: {field}").split(
                    "{"
                )[0]
            )
        ).not_to_have_count(0)
        expect(page.locator(".messagelist li.success")).to_have_count(0)

        self.assertFalse(applicatie.autorisaties.exists())
        self.assertFalse(
            CatalogusAutorisatie.objects.filter(applicatie=applicatie).exists()
        )
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_save_with_existing_data_without_changes_shows_no_message_or_error(self):
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()
        AutorisatieFactory.create(
            applicatie=applicatie,
            component=ComponentTypes.ztc,
            scopes=[str(SCOPE_CATALOGI_READ)],
        )

        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        # Existing autorisatie is pre-filled
        form = page.locator(".autorisatie-form").first
        expect(form.get_by_label("Catalogi API", exact=True)).to_be_checked()
        expect(form.locator(f'input[value="{SCOPE_CATALOGI_READ}"]')).to_be_checked()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        expect(page).to_have_url(
            self.live_reverse(
                "admin:authorizations_applicatie_change", args=(applicatie.pk,)
            )
        )

        expect(page.locator(".messagelist li")).to_have_count(0)
        expect(page.locator(".errornote")).to_have_count(0)
        expect(page.locator(".errorlist")).to_have_count(0)

        self.assertCountEqual(
            applicatie.autorisaties.values_list("component", "scopes"),
            [(ComponentTypes.ztc, [str(SCOPE_CATALOGI_READ)])],
        )
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    @override_settings(
        SITE_DOMAIN="testserver", ALLOWED_HOSTS=["testserver", "localhost"]
    )
    def test_zrc_and_drc_components_are_saved_by_scope_and_confidentiality(
        self,
    ):
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()
        catalogus = CatalogusFactory.create()
        first_iot, second_iot, third_iot, fourth_iot = (
            InformatieObjectTypeFactory.create_batch(4, catalogus=catalogus)
        )
        first_zaaktype, second_zaaktype = ZaakTypeFactory.create_batch(
            2, catalogus=catalogus
        )
        va_openbaar = VertrouwelijkheidsAanduiding.openbaar
        va_vertrouwelijk = VertrouwelijkheidsAanduiding.vertrouwelijk
        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        # The first two DRC rows share a scope and confidentiality setting
        # The third differs in confidentiality and the fourth differs in scope
        document_rows = [
            (first_iot, SCOPE_DOCUMENTEN_ALLES_LEZEN, va_openbaar),
            (second_iot, SCOPE_DOCUMENTEN_ALLES_LEZEN, va_openbaar),
            (third_iot, SCOPE_DOCUMENTEN_ALLES_LEZEN, va_vertrouwelijk),
            (fourth_iot, SCOPE_DOCUMENTEN_LOCK, va_vertrouwelijk),
        ]
        rows = [
            ("Documenten API", "informatieobjecttypen", iot.id, scope, confidentiality)
            for iot, scope, confidentiality in document_rows
        ] + [
            (
                "Zaken API",
                "zaaktypen",
                zaaktype.id,
                SCOPE_ZAKEN_ALLES_LEZEN,
                va_openbaar,
            )
            for zaaktype in (first_zaaktype, second_zaaktype)
        ]
        forms = page.locator(".autorisatie-form")
        for index, (
            component,
            type_field,  # type (e.g besluittypen, informatieobjecttypen, zaaktypen)
            type_id,
            scope,
            confidentiality,
        ) in enumerate(rows):
            if index:
                page.get_by_role("link", name="Nog Autorisaties toevoegen").click()
            form = forms.nth(index)
            form.get_by_label(component, exact=True).check()
            form.locator(f'input[value="{scope}"]').check()
            form.locator('input[value="manual_select"]').check()
            form.locator(f'input[name$="-{type_field}"][value="{type_id}"]').check()
            form.locator(f'input[value="{confidentiality}"]').check()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        # Each selected type has its own database record, even when rows are grouped
        authorizations = Autorisatie.objects.filter(applicatie=applicatie)
        self.assertEqual(authorizations.count(), len(rows))

        # Type URLs are stored with a host, so identify each type by its API path
        document_authorizations = authorizations.filter(component=ComponentTypes.drc)
        for iot, scope, confidentiality in document_rows:
            authorization = document_authorizations.get(
                informatieobjecttype__endswith=iot.get_absolute_api_url()
            )
            self.assertEqual(authorization.scopes, [str(scope)])
            self.assertEqual(
                authorization.max_vertrouwelijkheidaanduiding, confidentiality
            )

        zaaktype_authorizations = authorizations.filter(component=ComponentTypes.zrc)
        for zaaktype in (first_zaaktype, second_zaaktype):
            authorization = zaaktype_authorizations.get(
                zaaktype__endswith=zaaktype.get_absolute_api_url()
            )
            self.assertEqual(authorization.scopes, [str(SCOPE_ZAKEN_ALLES_LEZEN)])
            self.assertEqual(authorization.max_vertrouwelijkheidaanduiding, va_openbaar)

        page.goto(authorization_url)

        # Reopening the form groups entries by component, scope, and confidentiality
        drc_forms = forms.filter(
            has=page.get_by_role("radio", name="Documenten API", checked=True)
        )
        expect(drc_forms).to_have_count(3)

        # Expect to have 3 rows for iot and 1 row for zaaktype
        for scope, confidentiality, iots in (
            (SCOPE_DOCUMENTEN_ALLES_LEZEN, va_openbaar, [first_iot, second_iot]),
            (SCOPE_DOCUMENTEN_ALLES_LEZEN, va_vertrouwelijk, [third_iot]),
            (SCOPE_DOCUMENTEN_LOCK, va_vertrouwelijk, [fourth_iot]),
        ):
            grouped_form = drc_forms.filter(
                has=page.locator(f'input[value="{scope}"]:checked')
            ).filter(has=page.locator(f'input[value="{confidentiality}"]:checked'))
            selected_iots = grouped_form.locator(
                'input[name$="-informatieobjecttypen"]:checked'
            )
            expect(selected_iots).to_have_count(len(iots))
            for iot in iots:
                expect(
                    selected_iots.and_(page.locator(f'input[value="{iot.pk}"]'))
                ).to_be_checked()

        zrc_forms = forms.filter(
            has=page.get_by_role("radio", name="Zaken API", checked=True)
        )
        expect(zrc_forms).to_have_count(1)
        expect(zrc_forms.locator('input[name$="-zaaktypen"]:checked')).to_have_count(2)
        self.assertEqual(page.page_errors(), [])

    @tag("gh-2647")
    def test_invalid_component_change_keeps_selected_component_and_scope(self):
        # The form keeps the new component and scope visible after a validation error
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        catalogus_autorisatie = CatalogusAutorisatieFactory.create(
            component=ComponentTypes.zrc,
            scopes=[str(SCOPE_ZAKEN_ALLES_LEZEN)],
            max_vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        AutorisatieFactory.create(
            applicatie=catalogus_autorisatie.applicatie,
            component=ComponentTypes.ztc,
            scopes=[str(SCOPE_CATALOGI_READ)],
        )
        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties",
            args=(catalogus_autorisatie.applicatie_id,),
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")
        component_field = page.locator('input[value="zrc"]:checked').get_attribute(
            "name"
        )
        form = forms.filter(has=page.locator(f'input[name="{component_field}"]'))
        other_form = forms.filter(has=page.locator('input[value="ztc"]:checked'))
        other_scope = other_form.locator(f'input[value="{SCOPE_CATALOGI_WRITE}"]')
        other_scope.check()

        # Leave the required document component settings blank to trigger validation
        documenten_api = form.get_by_label("Documenten API", exact=True)
        documenten_scope = form.locator(
            f'input[value="{SCOPE_DOCUMENTEN_ALLES_LEZEN}"]'
        )
        documenten_api.check()
        documenten_scope.check()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 200)
        expect(page.locator(".errornote")).to_contain_text(
            _("Please correct the error(s) below.")
        )
        expect(form.locator(".errorlist").first).to_be_visible()
        expect(other_scope).to_be_checked()
        expect(documenten_api).to_be_checked()
        expect(documenten_scope).to_be_checked()

        # The invalid submission leaves the saved zaken component authorization untouched
        self.assertCountEqual(
            CatalogusAutorisatie.objects.filter(
                applicatie_id=catalogus_autorisatie.applicatie_id
            ).values_list("pk", "component", "scopes"),
            [
                (
                    catalogus_autorisatie.pk,
                    ComponentTypes.zrc,
                    [str(SCOPE_ZAKEN_ALLES_LEZEN)],
                )
            ],
        )

        page.goto(authorization_url)
        expect(page.locator(".errornote")).to_have_count(0)
        expect(form.get_by_label("Zaken API", exact=True)).to_be_checked()
        expect(
            form.locator(f'input[value="{SCOPE_ZAKEN_ALLES_LEZEN}"]')
        ).to_be_checked()
        expect(form.locator('input[value="select_catalogus"]')).to_be_checked()
        expect(
            form.locator(
                f'input[name$="-catalogi"][value="{catalogus_autorisatie.catalogus_id}"]'
            )
        ).to_be_checked()
        expect(
            form.locator(f'input[value="{VertrouwelijkheidsAanduiding.openbaar}"]')
        ).to_be_checked()
        expect(other_scope).not_to_be_checked()

    @tag("gh-2647")
    def test_failed_save_preserves_unsaved_authorization_edits(
        self,
    ):
        # A failed save keeps the submitted values so the user can correct the errors
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        catalogus_autorisatie = CatalogusAutorisatieFactory.create(
            component=ComponentTypes.zrc,
            scopes=[str(SCOPE_ZAKEN_ALLES_LEZEN)],
            max_vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        AutorisatieFactory.create(
            applicatie=catalogus_autorisatie.applicatie,
            component=ComponentTypes.ztc,
            scopes=[str(SCOPE_CATALOGI_READ)],
        )
        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties",
            args=(catalogus_autorisatie.applicatie_id,),
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")
        form = forms.filter(has=page.locator('input[value="zrc"]:checked'))
        other_form = forms.filter(has=page.locator('input[value="ztc"]:checked'))
        other_scope = other_form.locator(f'input[value="{SCOPE_CATALOGI_WRITE}"]')
        other_scope.check()

        manual_selection = form.locator('input[value="manual_select"]')
        external_type = form.locator('input[name$="-externe_typen"]')
        removal_scope = form.locator(f'input[value="{SCOPE_ZAKEN_ALLES_VERWIJDEREN}"]')
        confidentiality = form.locator(
            f'input[value="{VertrouwelijkheidsAanduiding.vertrouwelijk}"]'
        )
        manual_selection.check()
        external_type.fill("not a valid URL")
        removal_scope.check()
        confidentiality.check()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 200)
        expect(page.locator(".errornote")).to_contain_text(
            _("Please correct the error(s) below.")
        )
        expect(form.locator(".errorlist").first).to_be_visible()
        expect(other_scope).to_be_checked()
        expect(form.get_by_label("Zaken API", exact=True)).to_be_checked()
        expect(removal_scope).to_be_checked()
        expect(manual_selection).to_be_checked()
        expect(external_type).to_have_value("not a valid URL")
        expect(confidentiality).to_be_checked()

        self.assertCountEqual(
            CatalogusAutorisatie.objects.filter(
                applicatie_id=catalogus_autorisatie.applicatie_id
            ).values_list("pk", "component", "scopes"),
            [
                (
                    catalogus_autorisatie.pk,
                    ComponentTypes.zrc,
                    [str(SCOPE_ZAKEN_ALLES_LEZEN)],
                )
            ],
        )

    @tag("gh-2647")
    def test_reopening_form_after_failed_save_shows_saved_authorizations(self):
        # A fresh visit loads the saved values from before the failed submission
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        catalogus_autorisatie = CatalogusAutorisatieFactory.create(
            component=ComponentTypes.zrc,
            scopes=[str(SCOPE_ZAKEN_ALLES_LEZEN)],
            max_vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        AutorisatieFactory.create(
            applicatie=catalogus_autorisatie.applicatie,
            component=ComponentTypes.ztc,
            scopes=[str(SCOPE_CATALOGI_READ)],
        )
        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties",
            args=(catalogus_autorisatie.applicatie_id,),
        )
        page.goto(authorization_url)

        forms = page.locator(".autorisatie-form")
        form = forms.filter(has=page.locator('input[value="zrc"]:checked'))
        other_form = forms.filter(has=page.locator('input[value="ztc"]:checked'))
        other_scope = other_form.locator(f'input[value="{SCOPE_CATALOGI_WRITE}"]')
        other_scope.check()

        manual_selection = form.locator('input[value="manual_select"]')
        external_type = form.locator('input[name$="-externe_typen"]')
        removal_scope = form.locator(f'input[value="{SCOPE_ZAKEN_ALLES_VERWIJDEREN}"]')
        confidentiality = form.locator(
            f'input[value="{VertrouwelijkheidsAanduiding.vertrouwelijk}"]'
        )
        manual_selection.check()
        external_type.fill("not a valid URL")
        removal_scope.check()
        confidentiality.check()

        page.locator('input[name="_save"]').click()
        expect(page.locator(".errornote")).to_contain_text(
            _("Please correct the error(s) below.")
        )

        page.goto(authorization_url)
        expect(page.locator(".errornote")).to_have_count(0)
        expect(form.get_by_label("Zaken API", exact=True)).to_be_checked()
        expect(
            form.locator(f'input[value="{SCOPE_ZAKEN_ALLES_LEZEN}"]')
        ).to_be_checked()
        expect(form.locator('input[value="select_catalogus"]')).to_be_checked()
        expect(
            form.locator(
                f'input[name$="-catalogi"][value="{catalogus_autorisatie.catalogus_id}"]'
            )
        ).to_be_checked()
        expect(
            form.locator(f'input[value="{VertrouwelijkheidsAanduiding.openbaar}"]')
        ).to_be_checked()
        expect(removal_scope).not_to_be_checked()
        expect(other_scope).not_to_be_checked()

    @tag("gh-2647")
    def test_changing_component_deletes_previous_authorization(self):
        # Changing a different component in the same row replaces the previous component authorization
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        previous = CatalogusAutorisatieFactory.create(
            component=ComponentTypes.zrc,
            scopes=[str(SCOPE_ZAKEN_ALLES_LEZEN)],
            max_vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        applicatie = previous.applicatie
        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
        )
        page.goto(authorization_url)

        form = page.locator(".autorisatie-form").first
        expect(form.get_by_label("Zaken API", exact=True)).to_be_checked()
        form.get_by_label("Catalogi API", exact=True).check()
        form.locator(f'input[value="{SCOPE_CATALOGI_READ}"]').check()

        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        # Saving catalogi component replaces the existing zaken component authorization
        self.assertFalse(applicatie.catalogusautorisatie_set.exists())
        self.assertCountEqual(
            applicatie.autorisaties.values_list("component", "scopes"),
            [(ComponentTypes.ztc, [str(SCOPE_CATALOGI_READ)])],
        )

    @tag("gh-2647")
    def test_restores_settings_when_switching_back_to_a_component(self):
        # Switching back restores each component’s settings before the form is saved
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        autorisatie = CatalogusAutorisatieFactory.create(
            component=ComponentTypes.zrc,
            scopes=[str(SCOPE_ZAKEN_ALLES_LEZEN)],
            max_vertrouwelijkheidaanduiding=VertrouwelijkheidsAanduiding.openbaar,
        )
        documenten_catalogus = CatalogusFactory.create()
        authorization_url = self.live_reverse(
            "admin:authorizations_applicatie_autorisaties",
            args=(autorisatie.applicatie_id,),
        )
        page.goto(authorization_url)

        form = page.locator(".autorisatie-form").first
        zaken = form.get_by_label("Zaken API", exact=True)
        documenten = form.get_by_label("Documenten API", exact=True)
        zaken_scope = form.locator(f'input[value="{SCOPE_ZAKEN_ALLES_LEZEN}"]')
        documenten_scope = form.locator(
            f'input[value="{SCOPE_DOCUMENTEN_ALLES_LEZEN}"]'
        )
        extra = form.locator("fieldset:enabled")
        type_selection = extra.locator('input[name$="-related_type_selection"]:checked')
        confidentiality = extra.locator(
            'input[name$="-vertrouwelijkheidaanduiding"]:checked'
        )

        expect(zaken).to_be_checked()
        expect(zaken_scope).to_be_checked()
        expect(type_selection).to_have_value("select_catalogus")
        expect(confidentiality).to_have_value(VertrouwelijkheidsAanduiding.openbaar)

        # Select settings for document component while keeping the catalogus autorisatie of zaken component settings
        documenten.check()
        expect(documenten).to_be_checked()
        expect(type_selection).to_have_count(0)
        expect(confidentiality).to_have_count(0)
        expect(documenten_scope).not_to_be_checked()
        documenten_scope.check()

        extra.locator('input[value="select_catalogus"]').check()
        documenten_catalogus_choice = extra.locator(
            f'input[name$="-catalogi"][value="{documenten_catalogus.pk}"]'
        )
        documenten_catalogus_choice.check()
        extra.locator(
            f'input[value="{VertrouwelijkheidsAanduiding.vertrouwelijk}"]'
        ).check()

        # Each component restores its own settings when selected again
        zaken.check()
        expect(zaken).to_be_checked()
        expect(zaken_scope).to_be_checked()
        expect(type_selection).to_have_value("select_catalogus")
        expect(confidentiality).to_have_value(VertrouwelijkheidsAanduiding.openbaar)
        expect(
            extra.locator(
                f'input[name$="-catalogi"][value="{autorisatie.catalogus_id}"]'
            )
        ).to_be_checked()

        documenten.check()
        expect(documenten_scope).to_be_checked()
        expect(type_selection).to_have_value("select_catalogus")
        expect(documenten_catalogus_choice).to_be_checked()
        expect(confidentiality).to_have_value(
            VertrouwelijkheidsAanduiding.vertrouwelijk
        )

        # Saving the settings for the active component
        with page.expect_response(
            lambda response: response.url == authorization_url
            and response.request.method == "POST"
        ) as save_response:
            page.locator('input[name="_save"]').click()

        self.assertEqual(save_response.value.status, 302)
        expect(page).to_have_url(
            self.live_reverse(
                "admin:authorizations_applicatie_change",
                args=(autorisatie.applicatie_id,),
            )
        )
        self.assertCountEqual(
            CatalogusAutorisatie.objects.filter(
                applicatie_id=autorisatie.applicatie_id
            ).values_list(
                "component", "scopes", "catalogus_id", "max_vertrouwelijkheidaanduiding"
            ),
            [
                (
                    ComponentTypes.drc,
                    [str(SCOPE_DOCUMENTEN_ALLES_LEZEN)],
                    documenten_catalogus.pk,
                    VertrouwelijkheidsAanduiding.vertrouwelijk,
                )
            ],
        )

    @tag("gh-2647")
    def test_new_authorization_row_starts_with_unchecked_scopes(self):
        # A checked scope in an added row must stay unchecked in the next row
        context = self.browser.new_context(storage_state=self.login_state)
        self.addCleanup(context.close)
        page = context.new_page()
        applicatie = ApplicatieFactory.create()
        page.goto(
            self.live_reverse(
                "admin:authorizations_applicatie_autorisaties", args=(applicatie.pk,)
            )
        )

        forms = page.locator(".autorisatie-form")
        add_authorization = page.get_by_role("link", name="Nog Autorisaties toevoegen")
        scope_selector = f'input[type="checkbox"][value="{SCOPE_CATALOGI_READ}"]'

        add_authorization.click()
        expect(forms).to_have_count(2)
        first_added_row = forms.nth(1)
        first_added_row.get_by_label("Catalogi API", exact=True).check()
        checked_scope = first_added_row.locator(scope_selector)
        checked_scope.check()

        add_authorization.click()
        expect(forms).to_have_count(3)
        new_row = forms.nth(2)
        new_row.get_by_label("Catalogi API", exact=True).check()

        new_scope = new_row.locator(scope_selector)
        expect(new_scope).to_be_visible()
        expect(new_scope).not_to_be_checked()
        expect(checked_scope).to_be_checked()
