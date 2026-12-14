# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2026 Dimpact
from django.test import TestCase
from django.urls import reverse

from maykin_2fa.test import disable_admin_mfa
from vng_api_common.audittrails.models import AuditTrail
from vng_api_common.notes.constants import NotitieStatus, NotitieType

from openzaak.components.zaken.models import ZaakNotitie
from openzaak.tests.utils import AdminTestMixin

from ..factories import ZaakFactory, ZaakNotitieFactory
from ..utils import get_operation_url


@disable_admin_mfa()
class ZaakNotitieAdminAuditTrailTests(AdminTestMixin, TestCase):
    heeft_alle_autorisaties = True

    def _assert_admin_audittrail(self, audittrail, action, notitie):
        zaak_url = get_operation_url("zaak_read", uuid=notitie.gerelateerd_aan.uuid)
        notitie_url = get_operation_url("zaaknotitie_read", uuid=notitie.uuid)

        self.assertEqual(audittrail.bron, "ZRC")
        self.assertEqual(audittrail.actie, action)
        self.assertEqual(audittrail.resultaat, 0)
        self.assertEqual(audittrail.applicatie_weergave, "admin")
        self.assertEqual(audittrail.gebruikers_id, f"{self.user.id}")
        self.assertEqual(audittrail.gebruikers_weergave, self.user.get_full_name())
        self.assertEqual(audittrail.hoofd_object, f"http://testserver{zaak_url}")
        self.assertEqual(audittrail.resource, "zaaknotitie")
        self.assertEqual(audittrail.resource_url, f"http://testserver{notitie_url}")
        self.assertEqual(audittrail.resource_weergave, notitie.unique_representation())

    def _form_data(self, notitie, **overrides):
        return {
            "gerelateerd_aan": notitie.gerelateerd_aan.id,
            "onderwerp": notitie.onderwerp,
            "tekst": notitie.tekst,
            "aangemaakt_door": notitie.aangemaakt_door,
            "notitie_type": notitie.notitie_type,
            "status": notitie.status,
            **overrides,
        }

    def test_create_zaaknotitie(self):
        zaak = ZaakFactory.create()
        data = {
            "gerelateerd_aan": zaak.id,
            "onderwerp": "onderwerp",
            "tekst": "tekst",
            "aangemaakt_door": "aangemaakt_door",
            "notitie_type": NotitieType.INTERN,
            "status": NotitieStatus.CONCEPT,
        }

        self.client.post(reverse("admin:zaken_zaaknotitie_add"), data)

        notitie = ZaakNotitie.objects.get()
        audittrail = AuditTrail.objects.get()
        self._assert_admin_audittrail(audittrail, "create", notitie)
        self.assertIsNone(audittrail.oud)
        self.assertEqual(audittrail.nieuw["onderwerp"], "onderwerp")

    def test_change_zaaknotitie(self):
        notitie = ZaakNotitieFactory.create(onderwerp="old")
        change_url = reverse("admin:zaken_zaaknotitie_change", args=(notitie.pk,))

        self.client.post(change_url, self._form_data(notitie, onderwerp="new"))

        notitie.refresh_from_db()
        self.assertEqual(notitie.onderwerp, "new")
        audittrail = AuditTrail.objects.get()
        self._assert_admin_audittrail(audittrail, "update", notitie)
        self.assertEqual(audittrail.oud["onderwerp"], "old")
        self.assertEqual(audittrail.nieuw["onderwerp"], "new")

    def test_delete_zaaknotitie(self):
        notitie = ZaakNotitieFactory.create(tekst="some text")
        delete_url = reverse("admin:zaken_zaaknotitie_delete", args=(notitie.pk,))

        self.client.post(delete_url, {"post": "yes"})

        self.assertFalse(ZaakNotitie.objects.exists())
        audittrail = AuditTrail.objects.get()
        self._assert_admin_audittrail(audittrail, "destroy", notitie)
        self.assertEqual(audittrail.oud["tekst"], "some text")
        self.assertIsNone(audittrail.nieuw)

    def test_delete_zaaknotitie_action(self):
        notitie = ZaakNotitieFactory.create(tekst="some text")
        data = {
            "action": "delete_selected",
            "_selected_action": [notitie.id],
            "post": "yes",
        }

        self.client.post(reverse("admin:zaken_zaaknotitie_changelist"), data)

        self.assertFalse(ZaakNotitie.objects.exists())
        audittrail = AuditTrail.objects.get()
        self._assert_admin_audittrail(audittrail, "destroy", notitie)
        self.assertEqual(audittrail.oud["tekst"], "some text")
        self.assertIsNone(audittrail.nieuw)
