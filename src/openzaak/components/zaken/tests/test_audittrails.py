# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2022 Dimpact
from copy import deepcopy

from django.test import override_settings, tag

from freezegun import freeze_time
from privates.test import temp_private_root
from rest_framework import status
from rest_framework.test import APITestCase
from vng_api_common.audittrails.models import AuditTrail
from vng_api_common.authorizations.utils import generate_jwt
from vng_api_common.constants import (
    BrondatumArchiefprocedureAfleidingswijze,
    CommonResourceAction,
    RolOmschrijving,
    RolTypes,
    VertrouwelijkheidsAanduiding,
    ZaakobjectTypes,
)
from vng_api_common.tests import reverse
from vng_api_common.utils import get_uuid_from_path

from openzaak.components.catalogi.tests.factories import (
    InformatieObjectTypeFactory,
    ResultaatTypeFactory,
    RolTypeFactory,
    StatusTypeFactory,
    ZaakTypeFactory,
    ZaakTypeInformatieObjectTypeFactory,
)
from openzaak.components.documenten.tests.factories import (
    EnkelvoudigInformatieObjectFactory,
)
from openzaak.tests.utils import JWTAuthMixin

from ..models import Resultaat, Rol, Zaak, ZaakInformatieObject, ZaakObject
from .factories import (
    RolFactory,
    ZaakEigenschapFactory,
    ZaakFactory,
    ZaakNotitieFactory,
    ZaakObjectFactory,
)
from .test_rol import BETROKKENE
from .utils import ZAAK_WRITE_KWARGS


@temp_private_root()
class AuditTrailTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True

    def _create_zaak(self, zaaktype=None, **headers):
        url = reverse(Zaak)
        zaaktype = zaaktype or ZaakTypeFactory.create(concept=False)
        zaaktype_url = reverse(zaaktype)
        zaak_data = {
            "zaaktype": f"http://testserver{zaaktype_url}",
            "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.openbaar,
            "bronorganisatie": "517439943",
            "verantwoordelijkeOrganisatie": "517439943",
            "registratiedatum": "2018-12-24",
            "startdatum": "2018-12-24",
            "productenOfDiensten": ["https://example.com/product/123"],
        }
        response = self.client.post(url, zaak_data, **ZAAK_WRITE_KWARGS, **headers)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        return response.data

    def test_create_zaak_audittrail(self):
        zaak_response = self._create_zaak()

        audittrails = AuditTrail.objects.filter(hoofd_object=zaak_response["url"])
        self.assertEqual(audittrails.count(), 1)

        # Verify that the audittrail for the Zaak creation contains the correct
        # information
        zaak_create_audittrail = audittrails.get()
        self.assertEqual(zaak_create_audittrail.bron, "ZRC")
        self.assertEqual(zaak_create_audittrail.actie, "create")
        self.assertEqual(zaak_create_audittrail.resultaat, 201)
        self.assertEqual(zaak_create_audittrail.oud, None)
        self.assertEqual(zaak_create_audittrail.nieuw, zaak_response)

    @tag("convenience-endpoints")
    def test_register_zaak_audittrails(self):
        informatieobjecttype = InformatieObjectTypeFactory.create(concept=False)

        zaaktype = ZaakTypeFactory.create(
            concept=False, catalogus=informatieobjecttype.catalogus
        )
        zaaktype_url = self.check_for_instance(zaaktype)

        ZaakTypeInformatieObjectTypeFactory.create(
            zaaktype=zaaktype, informatieobjecttype=informatieobjecttype
        )

        roltype = RolTypeFactory(
            zaaktype=zaaktype, omschrijving_generiek=RolOmschrijving.adviseur
        )
        roltype_url = self.check_for_instance(roltype)

        statustype = StatusTypeFactory.create(zaaktype=zaaktype)
        statustype_url = self.check_for_instance(statustype)

        StatusTypeFactory.create(zaaktype=zaaktype)

        informatieobject = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype=informatieobjecttype
        )
        informatieobject_url = reverse(informatieobject)

        informatieobject_2 = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype=informatieobjecttype
        )
        informatieobject_url_2 = reverse(informatieobject_2)

        url = reverse("registreerzaak-list")

        data = {
            "zaak": {
                "zaaktype": zaaktype_url,
                "vertrouwelijkheidaanduiding": VertrouwelijkheidsAanduiding.openbaar,
                "bronorganisatie": "517439943",
                "verantwoordelijkeOrganisatie": "517439943",
                "registratiedatum": "2011-06-11",
                "startdatum": "2018-06-11",
                "toelichting": "toelichting",
            },
            "rollen": [
                {
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype_url,
                    "roltoelichting": "awerw",
                },
                {
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype_url,
                    "roltoelichting": "test",
                },
            ],
            "zaakinformatieobjecten": [
                {
                    "informatieobject": f"http://testserver{informatieobject_url}",
                    "titel": "string",
                    "beschrijving": "string",
                    "vernietigingsdatum": "2011-08-24T14:15:22Z",
                },
                {
                    "informatieobject": f"http://testserver{informatieobject_url_2}",
                    "titel": "string",
                    "beschrijving": "string",
                    "vernietigingsdatum": "2011-08-24T14:15:22Z",
                },
            ],
            "zaakobjecten": [
                {
                    "objectType": ZaakobjectTypes.overige,
                    "objectTypeOverige": "test",
                    "relatieomschrijving": "test",
                    "objectIdentificatie": {"overigeData": {"someField": "some value"}},
                },
                {
                    "objectType": ZaakobjectTypes.overige,
                    "objectTypeOverige": "test",
                    "relatieomschrijving": "test",
                    "objectIdentificatie": {"overigeData": {"someField": "test"}},
                },
            ],
            "status": {
                "statustype": statustype_url,
                "datumStatusGezet": "2011-01-01T00:00:00",
            },
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 201)

        self.assertEqual(AuditTrail.objects.count(), 8)

        zaak_audittrail = AuditTrail.objects.get(resource="zaak")

        self.assertEqual(zaak_audittrail.bron, "ZRC")
        self.assertEqual(zaak_audittrail.actie, "create")
        self.assertEqual(zaak_audittrail.oud, None)
        self.assertEqual(zaak_audittrail.nieuw, response.data["zaak"])
        self.assertEqual(zaak_audittrail.hoofd_object, response.data["zaak"]["url"])

        status_audittrail = AuditTrail.objects.get(resource="status")

        self.assertEqual(status_audittrail.bron, "ZRC")
        self.assertEqual(status_audittrail.actie, "create")
        self.assertEqual(status_audittrail.resource, "status")
        self.assertEqual(status_audittrail.oud, None)
        self.assertEqual(status_audittrail.nieuw, response.data["status"])
        self.assertEqual(status_audittrail.hoofd_object, response.data["zaak"]["url"])

        for trail in AuditTrail.objects.filter(resource="rol"):
            self.assertEqual(trail.bron, "ZRC")
            self.assertEqual(trail.actie, "create")
            self.assertEqual(trail.oud, None)

        for trail in AuditTrail.objects.filter(resource="zaakobject"):
            self.assertEqual(trail.bron, "ZRC")
            self.assertEqual(trail.actie, "create")
            self.assertEqual(trail.oud, None)

        for trail in AuditTrail.objects.filter(resource="zaakinformatieobject"):
            self.assertEqual(trail.bron, "ZRC")
            self.assertEqual(trail.actie, "create")
            self.assertEqual(trail.oud, None)

    def test_create_and_delete_resultaat_audittrails(self):
        zaak_response = self._create_zaak()
        zaak = Zaak.objects.get()

        resultaattype = ResultaatTypeFactory.create(zaaktype=zaak.zaaktype)
        resultaattype_url = reverse(resultaattype)
        url = reverse(Resultaat)
        resultaat_data = {
            "zaak": zaak_response["url"],
            "resultaattype": f"http://testserver{resultaattype_url}",
        }

        response = self.client.post(url, resultaat_data, **ZAAK_WRITE_KWARGS)

        resultaat_response = response.data

        audittrails = AuditTrail.objects.filter(
            hoofd_object=zaak_response["url"]
        ).order_by("pk")
        self.assertEqual(audittrails.count(), 2)

        # Verify that the audittrail for the Resultaat creation contains the
        # correct information
        resultaat_create_audittrail = audittrails[1]
        self.assertEqual(resultaat_create_audittrail.bron, "ZRC")
        self.assertEqual(resultaat_create_audittrail.actie, "create")
        self.assertEqual(resultaat_create_audittrail.resultaat, 201)
        self.assertEqual(resultaat_create_audittrail.oud, None)
        self.assertEqual(resultaat_create_audittrail.nieuw, resultaat_response)

        response = self.client.delete(resultaat_response["url"], **ZAAK_WRITE_KWARGS)
        self.assertEqual(audittrails.count(), 3)

        # Verify that the audittrail for the Resultaat deletion contains the
        # correct information
        resultaat_delete_audittrail = audittrails[2]
        self.assertEqual(resultaat_delete_audittrail.bron, "ZRC")
        self.assertEqual(resultaat_delete_audittrail.actie, "destroy")
        self.assertEqual(resultaat_delete_audittrail.resultaat, 204)
        self.assertEqual(resultaat_delete_audittrail.oud, resultaat_response)
        self.assertEqual(resultaat_delete_audittrail.nieuw, None)

    def test_update_zaak_audittrails(self):
        zaak_data = self._create_zaak()

        modified_data = deepcopy(zaak_data)
        url = modified_data.pop("url")
        modified_data.pop("verlenging")
        modified_data.pop("processobject")
        modified_data["toelichting"] = "aangepast"

        response = self.client.put(url, modified_data, **ZAAK_WRITE_KWARGS)
        zaak_response = response.data

        audittrails = AuditTrail.objects.filter(
            hoofd_object=zaak_response["url"]
        ).order_by("id")
        self.assertEqual(audittrails.count(), 2)

        # Verify that the audittrail for the Zaak update contains the correct
        # information
        zaak_update_audittrail = audittrails[1]
        self.assertEqual(zaak_update_audittrail.bron, "ZRC")
        self.assertEqual(zaak_update_audittrail.actie, "update")
        self.assertEqual(zaak_update_audittrail.resultaat, 200)
        self.assertEqual(zaak_update_audittrail.oud, zaak_data)
        self.assertEqual(zaak_update_audittrail.nieuw, zaak_response)

    def test_partial_update_zaak_audittrails(self):
        zaak_data = self._create_zaak()

        response = self.client.patch(
            zaak_data["url"], {"toelichting": "aangepast"}, **ZAAK_WRITE_KWARGS
        )
        zaak_response = response.data

        audittrails = AuditTrail.objects.filter(
            hoofd_object=zaak_response["url"]
        ).order_by("id")
        self.assertEqual(audittrails.count(), 2)

        # Verify that the audittrail for the Zaak partial_update contains the
        # correct information
        zaak_update_audittrail = audittrails[1]
        self.assertEqual(zaak_update_audittrail.bron, "ZRC")
        self.assertEqual(zaak_update_audittrail.actie, "partial_update")
        self.assertEqual(zaak_update_audittrail.resultaat, 200)
        self.assertEqual(zaak_update_audittrail.oud, zaak_data)
        self.assertEqual(zaak_update_audittrail.nieuw, zaak_response)

    @tag("convenience-endpoints")
    def test_zaak_opschorten_audittrails(self):
        zaaktype = ZaakTypeFactory.create(concept=False)

        statustype = StatusTypeFactory.create(zaaktype=zaaktype)
        statustype_url = self.check_for_instance(statustype)

        StatusTypeFactory.create(zaaktype=zaaktype)

        zaak_data = self._create_zaak(zaaktype)

        url = reverse(
            "zaakopschorten",
            kwargs={
                "uuid": zaak_data["uuid"],
            },
        )

        data = {
            "zaak": {
                "opschorting": {"indicatie": True, "reden": "test"},
            },
            "status": {
                "statustype": statustype_url,
                "datumStatusGezet": "2011-01-01T00:00:00",
            },
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(AuditTrail.objects.count(), 3)  # zaak create as well

        zaak_audittrail = AuditTrail.objects.get(
            resource="zaak", actie="partial_update"
        )

        self.assertEqual(zaak_audittrail.bron, "ZRC")
        self.assertEqual(zaak_audittrail.oud, zaak_data)
        self.assertEqual(zaak_audittrail.nieuw, response.data["zaak"])
        self.assertEqual(zaak_audittrail.hoofd_object, response.data["zaak"]["url"])
        self.assertEqual(
            zaak_audittrail.nieuw["status"], response.data["status"]["url"]
        )

        status_audittrail = AuditTrail.objects.get(resource="status")

        self.assertEqual(status_audittrail.bron, "ZRC")
        self.assertEqual(status_audittrail.actie, "create")
        self.assertEqual(status_audittrail.resource, "status")
        self.assertEqual(status_audittrail.oud, None)
        self.assertEqual(status_audittrail.nieuw, response.data["status"])
        self.assertEqual(status_audittrail.hoofd_object, response.data["zaak"]["url"])

    @tag("convenience-endpoints")
    def test_zaak_bijwerken_audittrails(self):
        zaaktype = ZaakTypeFactory.create(concept=False)

        roltype = RolTypeFactory(
            zaaktype=zaaktype, omschrijving_generiek=RolOmschrijving.adviseur
        )
        roltype_url = self.check_for_instance(roltype)

        statustype = StatusTypeFactory.create(zaaktype=zaaktype)
        statustype_url = self.check_for_instance(statustype)

        StatusTypeFactory.create(zaaktype=zaaktype)

        zaak_data = self._create_zaak(zaaktype)

        url = reverse(
            "zaakbijwerken",
            kwargs={
                "uuid": zaak_data["uuid"],
            },
        )

        data = {
            "zaak": {
                "toelichting": "toelichting",
            },
            "rollen": [
                {
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype_url,
                    "roltoelichting": "awerw",
                },
                {
                    "betrokkene": BETROKKENE,
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype_url,
                    "roltoelichting": "test",
                },
            ],
            "status": {
                "statustype": statustype_url,
                "datumStatusGezet": "2011-01-01T00:00:00",
            },
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(AuditTrail.objects.count(), 5)  # zaak create as well

        zaak_audittrail = AuditTrail.objects.get(
            resource="zaak", actie="partial_update"
        )

        self.assertEqual(zaak_audittrail.bron, "ZRC")
        self.assertEqual(zaak_audittrail.oud, zaak_data)
        self.assertEqual(zaak_audittrail.nieuw, response.data["zaak"])
        self.assertEqual(zaak_audittrail.hoofd_object, response.data["zaak"]["url"])

        status_audittrail = AuditTrail.objects.get(resource="status")

        self.assertEqual(status_audittrail.bron, "ZRC")
        self.assertEqual(status_audittrail.actie, "create")
        self.assertEqual(status_audittrail.resource, "status")
        self.assertEqual(status_audittrail.oud, None)
        self.assertEqual(status_audittrail.nieuw, response.data["status"])
        self.assertEqual(status_audittrail.hoofd_object, response.data["zaak"]["url"])

        for trail in AuditTrail.objects.filter(resource="rol"):
            self.assertEqual(trail.bron, "ZRC")
            self.assertEqual(trail.actie, "create")
            self.assertEqual(trail.oud, None)

    @tag("convenience-endpoints")
    def test_zaak_bijwerken_rollen_audittrails(self):
        zaaktype = ZaakTypeFactory.create(concept=False)

        roltype = RolTypeFactory(
            zaaktype=zaaktype, omschrijving_generiek=RolOmschrijving.belanghebbende
        )
        roltype_url = self.check_for_instance(roltype)

        statustype = StatusTypeFactory.create(zaaktype=zaaktype)
        statustype_url = self.check_for_instance(statustype)

        StatusTypeFactory.create(zaaktype=zaaktype)

        zaak_data = self._create_zaak(zaaktype)

        zaak = Zaak.objects.get(uuid=zaak_data["uuid"])

        existing_rol = RolFactory.create(
            zaak=zaak,
            roltoelichting="OLD",
            betrokkene="http://www.betrokkene.org/updating",
            betrokkene_type=RolTypes.natuurlijk_persoon,
            roltype=roltype,
        )
        to_be_deleted_rol = RolFactory.create(
            zaak=zaak,
            roltoelichting="BEFORE UPDATE",
            betrokkene="http://www.betrokkene.org/deleting",
            betrokkene_type=RolTypes.natuurlijk_persoon,
            roltype=roltype,
        )

        url = reverse(
            "zaakbijwerken",
            kwargs={
                "uuid": zaak_data["uuid"],
            },
        )

        data = {
            "zaak": {
                "toelichting": "toelichting",
            },
            "rollen": [
                {
                    "betrokkene": "http://www.betrokkene.org/creating",
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype_url,
                    "roltoelichting": "NEW",
                },
                {
                    "uuid": existing_rol.uuid,
                    "betrokkene": "http://www.betrokkene.org/updating",
                    "betrokkene_type": RolTypes.natuurlijk_persoon,
                    "roltype": roltype_url,
                    "roltoelichting": "UPDATED",
                },
            ],
            "status": {
                "statustype": statustype_url,
                "datumStatusGezet": "2011-01-01T00:00:00",
            },
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        self.assertEqual(AuditTrail.objects.count(), 6)  # zaak create as well

        zaak_audittrail = AuditTrail.objects.get(
            resource="zaak", actie="partial_update"
        )

        self.assertCountEqual(
            zaak_audittrail.oud["rollen"],
            [
                self.check_for_instance(existing_rol),
                self.check_for_instance(to_be_deleted_rol),
            ],
        )

        self.assertCountEqual(
            zaak_audittrail.nieuw["rollen"],
            [
                self.check_for_instance(existing_rol),
                self.check_for_instance(Rol.objects.get(roltoelichting="NEW")),
            ],
        )

        self.assertEqual(AuditTrail.objects.filter(resource="rol").count(), 3)

        deleted_rol_trail = AuditTrail.objects.get(
            resource_weergave__contains="deleting"
        )
        self.assertEqual(deleted_rol_trail.actie, CommonResourceAction.destroy)
        self.assertIsNotNone(deleted_rol_trail.oud)
        self.assertIsNone(deleted_rol_trail.nieuw)

        updated_rol_trail = AuditTrail.objects.get(
            resource_weergave__contains="updating"
        )
        self.assertEqual(updated_rol_trail.actie, CommonResourceAction.update)
        self.assertIsNotNone(updated_rol_trail.oud)
        self.assertIsNotNone(updated_rol_trail.nieuw)

        created_rol_trail = AuditTrail.objects.get(
            resource_weergave__contains="creating"
        )
        self.assertEqual(created_rol_trail.actie, CommonResourceAction.create)
        self.assertIsNone(created_rol_trail.oud)
        self.assertIsNotNone(created_rol_trail.nieuw)

    @tag("convenience-endpoints")
    def test_zaak_afsluiten_audittrails(self):
        zaaktype = ZaakTypeFactory.create(concept=False)

        statustype = StatusTypeFactory.create(zaaktype=zaaktype)
        statustype_url = self.check_for_instance(statustype)

        resultaattype = ResultaatTypeFactory.create(
            zaaktype=zaaktype,
            brondatum_archiefprocedure_afleidingswijze=BrondatumArchiefprocedureAfleidingswijze.afgehandeld,
        )
        resultaattype_url = self.check_for_instance(resultaattype)

        zaak_data = self._create_zaak(zaaktype)

        url = reverse(
            "zaakafsluiten",
            kwargs={"uuid": zaak_data["uuid"]},
        )

        data = {
            "zaak": {},
            "resultaat": {
                "resultaattype": resultaattype_url,
                "toelichting": "Zaak succesvol afgerond",
            },
            "status": {
                "statustype": statustype_url,
                "datumStatusGezet": "2020-01-01T00:00:00Z",
            },
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(AuditTrail.objects.count(), 4)  # zaak create as well

        zaak_audittrail = AuditTrail.objects.get(
            resource="zaak", actie="partial_update"
        )
        self.assertEqual(zaak_audittrail.bron, "ZRC")
        self.assertEqual(zaak_audittrail.oud, zaak_data)
        self.assertEqual(zaak_audittrail.nieuw, response.data["zaak"])
        self.assertEqual(zaak_audittrail.hoofd_object, response.data["zaak"]["url"])
        self.assertEqual(
            zaak_audittrail.nieuw["status"], response.data["status"]["url"]
        )

        self.assertEqual(
            zaak_audittrail.nieuw["resultaat"], response.data["resultaat"]["url"]
        )

        resultaat_audittrail = AuditTrail.objects.get(resource="resultaat")
        self.assertEqual(resultaat_audittrail.bron, "ZRC")
        self.assertEqual(resultaat_audittrail.actie, "create")
        self.assertEqual(resultaat_audittrail.oud, None)
        self.assertEqual(resultaat_audittrail.nieuw, response.data["resultaat"])
        self.assertEqual(
            resultaat_audittrail.hoofd_object, response.data["zaak"]["url"]
        )

        status_audittrail = AuditTrail.objects.get(resource="status")
        self.assertEqual(status_audittrail.bron, "ZRC")
        self.assertEqual(status_audittrail.actie, "create")
        self.assertEqual(status_audittrail.oud, None)
        self.assertEqual(status_audittrail.nieuw, response.data["status"])
        self.assertEqual(status_audittrail.hoofd_object, response.data["zaak"]["url"])

    @tag("convenience-endpoints")
    def test_zaak_verlengen_audittrails(self):
        zaaktype = ZaakTypeFactory.create(concept=False)

        statustype = StatusTypeFactory.create(zaaktype=zaaktype)
        statustype_url = self.check_for_instance(statustype)

        StatusTypeFactory.create(zaaktype=zaaktype)

        zaak_data = self._create_zaak(zaaktype)

        url = reverse(
            "zaakverlengen",
            kwargs={
                "uuid": zaak_data["uuid"],
            },
        )

        data = {
            "zaak": {
                "verlenging": {"duur": "P5D", "reden": "reden"},
            },
            "status": {
                "statustype": statustype_url,
                "datumStatusGezet": "2011-01-01T00:00:00",
            },
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(AuditTrail.objects.count(), 3)  # zaak create as well

        zaak_audittrail = AuditTrail.objects.get(
            resource="zaak", actie="partial_update"
        )

        self.assertEqual(zaak_audittrail.bron, "ZRC")
        self.assertEqual(zaak_audittrail.oud, zaak_data)
        self.assertEqual(zaak_audittrail.nieuw, response.data["zaak"])
        self.assertEqual(zaak_audittrail.hoofd_object, response.data["zaak"]["url"])

        status_audittrail = AuditTrail.objects.get(resource="status")

        self.assertEqual(status_audittrail.bron, "ZRC")
        self.assertEqual(status_audittrail.actie, "create")
        self.assertEqual(status_audittrail.resource, "status")
        self.assertEqual(status_audittrail.oud, None)
        self.assertEqual(status_audittrail.nieuw, response.data["status"])
        self.assertEqual(status_audittrail.hoofd_object, response.data["zaak"]["url"])

    def test_create_zaakinformatieobject_audittrail(self):
        zaak_data = self._create_zaak()
        zaak = Zaak.objects.get()
        io = EnkelvoudigInformatieObjectFactory.create(
            informatieobjecttype__concept=False
        )
        io_url = reverse(io)
        ZaakTypeInformatieObjectTypeFactory.create(
            informatieobjecttype=io.informatieobjecttype, zaaktype=zaak.zaaktype
        )
        url = reverse(ZaakInformatieObject)

        response = self.client.post(
            url,
            {
                "zaak": zaak_data["url"],
                "informatieobject": f"http://testserver{io_url}",
            },
        )
        zaakinformatieobject_response = response.data

        audittrails = AuditTrail.objects.filter(hoofd_object=zaak_data["url"]).order_by(
            "pk"
        )
        self.assertEqual(audittrails.count(), 2)

        # Verify that the audittrail for the ZaakInformatieObject creation
        # contains the correct information
        zio_create_audittrail = audittrails[1]
        self.assertEqual(zio_create_audittrail.bron, "ZRC")
        self.assertEqual(zio_create_audittrail.actie, "create")
        self.assertEqual(zio_create_audittrail.resultaat, 201)
        self.assertEqual(zio_create_audittrail.oud, None)
        self.assertEqual(zio_create_audittrail.nieuw, zaakinformatieobject_response)

    def test_delete_zaak_cascade_audittrails(self):
        zaak_data = self._create_zaak()

        # Delete the Zaak
        response = self.client.delete(zaak_data["url"], **ZAAK_WRITE_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        # Verify that deleting the Zaak deletes all related AuditTrails
        audittrails = AuditTrail.objects.filter(hoofd_object=zaak_data["url"])
        self.assertFalse(audittrails.exists())

    def test_audittrail_applicatie_information(self):
        zaak_response = self._create_zaak()

        audittrail = AuditTrail.objects.filter(hoofd_object=zaak_response["url"]).get()

        # Verify that the application id stored in the AuditTrail matches
        # the id of the Application used for the request
        self.assertEqual(audittrail.applicatie_id, str(self.applicatie.uuid))

        # Verify that the application representation stored in the AuditTrail
        # matches the label of the Application used for the request
        self.assertEqual(audittrail.applicatie_weergave, self.applicatie.label)

    def test_audittrail_user_information(self):
        zaak_response = self._create_zaak()

        audittrail = AuditTrail.objects.filter(hoofd_object=zaak_response["url"]).get()

        # Verify that the user id stored in the AuditTrail matches
        # the user id in the JWT token for the request
        self.assertIn(audittrail.gebruikers_id, self.user_id)

        # Verify that the user representation stored in the AuditTrail matches
        # the user representation in the JWT token for the request
        self.assertEqual(audittrail.gebruikers_weergave, self.user_representation)

    def test_audittrail_toelichting(self):
        toelichting = "blaaaa"
        zaak_response = self._create_zaak(HTTP_X_AUDIT_TOELICHTING=toelichting)

        audittrail = AuditTrail.objects.filter(hoofd_object=zaak_response["url"]).get()

        # Verify that the toelichting stored in the AuditTrail matches
        # the X-Audit-Toelichting header in the HTTP request
        self.assertEqual(audittrail.toelichting, toelichting)

    def test_read_audittrail(self):
        self._create_zaak()

        zaak = Zaak.objects.get()
        audittrails = AuditTrail.objects.get()
        audittrails_url = reverse(audittrails, kwargs={"zaak_uuid": zaak.uuid})

        response_audittrails = self.client.get(audittrails_url)

        self.assertEqual(response_audittrails.status_code, status.HTTP_200_OK)

    def test_audittrail_resource_weergave(self):
        zaak_response = self._create_zaak()

        zaak_uuid = get_uuid_from_path(zaak_response["url"])
        zaak_unique_representation = Zaak.objects.get(
            uuid=zaak_uuid
        ).unique_representation()

        audittrail = AuditTrail.objects.filter(hoofd_object=zaak_response["url"]).get()

        # Verify that the resource weergave stored in the AuditTrail matches
        # the unique representation as defined in the Zaak model
        self.assertIn(audittrail.resource_weergave, zaak_unique_representation)

    def test_delete_rol(self):
        rol = RolFactory.create()

        rol_url = reverse(rol)
        zaak_url = reverse(rol.zaak)

        # Delete the Rol
        response = self.client.delete(rol_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        audittrail = AuditTrail.objects.get()
        self.assertEqual(audittrail.hoofd_object, f"http://testserver{zaak_url}")
        self.assertEqual(audittrail.resource_url, f"http://testserver{rol_url}")

    @override_settings(LINK_FETCHER="vng_api_common.mocks.link_fetcher_200")
    def test_create_zaakobject(self):
        url = reverse(ZaakObject)
        zaak = ZaakFactory.create()
        zaak_url = reverse(zaak)
        data = {
            "zaak": zaak_url,
            "object": "http://example.org/api/zaakobjecten/8768c581-2817-4fe5-933d-37af92d819dd",
            "objectType": ZaakobjectTypes.besluit,
            "relatieomschrijving": "test",
        }

        response = self.client.post(url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        zaakobject_url = response.json()["url"]

        audittrail = AuditTrail.objects.get()
        self.assertEqual(audittrail.hoofd_object, f"http://testserver{zaak_url}")
        self.assertEqual(audittrail.resource_url, zaakobject_url)

    def test_delete_zaakobject(self):
        zaakobject = ZaakObjectFactory.create()

        zaakobject_url = reverse(zaakobject)
        zaak_url = reverse(zaakobject.zaak)

        # Delete the Rol
        response = self.client.delete(zaakobject_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        audittrail = AuditTrail.objects.get()
        self.assertEqual(audittrail.hoofd_object, f"http://testserver{zaak_url}")
        self.assertEqual(audittrail.resource_url, f"http://testserver{zaakobject_url}")

    def _zaakeigenschap_case(self):
        zaakeigenschap = ZaakEigenschapFactory.create(
            waarde="old", eigenschap__specificatie_van_eigenschap__lengte=30
        )
        url = reverse(zaakeigenschap, kwargs={"zaak_uuid": zaakeigenschap.zaak.uuid})
        zaak_url = f"http://testserver{reverse(zaakeigenschap.zaak)}"

        def get_data(old, value):
            return {"zaak": zaak_url, "eigenschap": old["eigenschap"], "waarde": value}

        return zaakeigenschap, url, zaak_url, "waarde", get_data

    def _zaakobject_case(self):
        zaakobject = ZaakObjectFactory.create(
            relatieomschrijving="old", object_type=ZaakobjectTypes.besluit
        )
        url = reverse(zaakobject)
        zaak_url = f"http://testserver{reverse(zaakobject.zaak)}"

        def get_data(old, value):
            return {
                "zaak": old["zaak"],
                "object": old["object"],
                "objectType": old["objectType"],
                "relatieomschrijving": value,
            }

        return zaakobject, url, zaak_url, "relatieomschrijving", get_data

    def _zaaknotitie_case(self):
        notitie = ZaakNotitieFactory.create(onderwerp="old")
        url = reverse("zaaknotitie-detail", kwargs={"uuid": notitie.uuid})
        zaak_url = f"http://testserver{reverse(notitie.gerelateerd_aan)}"

        def get_data(old, value):
            return {
                "onderwerp": value,
                "tekst": old["tekst"],
                "gerelateerdAan": zaak_url,
            }

        return notitie, url, zaak_url, "onderwerp", get_data

    def _audittrail_cases(self):
        return {
            "zaakeigenschap": self._zaakeigenschap_case,
            "zaakobject": self._zaakobject_case,
            "zaaknotitie": self._zaaknotitie_case,
        }

    @override_settings(LINK_FETCHER="vng_api_common.mocks.link_fetcher_200")
    def test_update_audittrails(self):
        for resource, make_case in self._audittrail_cases().items():
            for method, action in (("put", "update"), ("patch", "partial_update")):
                with self.subTest(resource=resource, action=action):
                    AuditTrail.objects.all().delete()
                    instance, url, zaak_url, field, get_data = make_case()
                    old = self.client.get(url).json()

                    response = getattr(self.client, method)(
                        url,
                        get_data(old, f"new {action}"),
                        HTTP_X_AUDIT_TOELICHTING="changed",
                    )

                    self.assertEqual(response.status_code, status.HTTP_200_OK)
                    audittrail = AuditTrail.objects.get()
                    self.assertEqual(audittrail.actie, action)
                    self.assertEqual(audittrail.resource, resource)
                    self.assertEqual(audittrail.resultaat, 200)
                    self.assertEqual(audittrail.hoofd_object, zaak_url)
                    self.assertEqual(audittrail.resource_url, old["url"])
                    self.assertEqual(
                        audittrail.resource_weergave, instance.unique_representation()
                    )
                    self.assertEqual(audittrail.toelichting, "changed")
                    # ``oud`` and ``nieuw`` are stored with snake_case keys
                    self.assertEqual(audittrail.oud[field], "old")
                    self.assertEqual(audittrail.nieuw[field], f"new {action}")

    def test_delete_audittrails(self):
        for resource, make_case in self._audittrail_cases().items():
            with self.subTest(resource=resource):
                AuditTrail.objects.all().delete()
                instance, url, zaak_url, field, _ = make_case()
                old = self.client.get(url).json()

                response = self.client.delete(url, HTTP_X_AUDIT_TOELICHTING="removed")

                self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
                audittrail = AuditTrail.objects.get()
                self.assertEqual(audittrail.actie, "destroy")
                self.assertEqual(audittrail.resource, resource)
                self.assertEqual(audittrail.hoofd_object, zaak_url)
                self.assertEqual(audittrail.resource_url, old["url"])
                self.assertEqual(
                    audittrail.resource_weergave, instance.unique_representation()
                )
                self.assertEqual(audittrail.toelichting, "removed")
                # the deleted resource, e.g. the text of a notitie, is kept
                self.assertEqual(audittrail.oud[field], "old")
                self.assertIsNone(audittrail.nieuw)

    def test_create_zaaknotitie(self):
        zaak = ZaakFactory.create()
        zaak_url = f"http://testserver{reverse(zaak)}"
        data = {
            "onderwerp": "onderwerp",
            "tekst": "tekst",
            "gerelateerdAan": zaak_url,
        }

        response = self.client.post(
            reverse("zaaknotitie-list"), data, HTTP_X_AUDIT_TOELICHTING="added"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        audittrail = AuditTrail.objects.get()
        self.assertEqual(audittrail.actie, "create")
        self.assertEqual(audittrail.resource, "zaaknotitie")
        self.assertEqual(audittrail.hoofd_object, zaak_url)
        self.assertEqual(audittrail.resource_url, response.json()["url"])
        self.assertEqual(
            audittrail.resource_weergave,
            f"({zaak.unique_representation()}) - onderwerp",
        )
        self.assertEqual(audittrail.toelichting, "added")
        self.assertIsNone(audittrail.oud)
        self.assertEqual(audittrail.nieuw["onderwerp"], "onderwerp")

    def test_zaaknotitie_audittrail_removed_with_zaak(self):
        notitie = ZaakNotitieFactory.create()
        zaak_url = reverse(notitie.gerelateerd_aan)
        self.client.delete(reverse("zaaknotitie-detail", kwargs={"uuid": notitie.uuid}))
        self.assertEqual(AuditTrail.objects.count(), 1)

        response = self.client.delete(zaak_url, **ZAAK_WRITE_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(AuditTrail.objects.exists())


class ZaakAuditTrailJWTExpiryTests(JWTAuthMixin, APITestCase):
    heeft_alle_autorisaties = True

    @freeze_time("2019-01-01T12:00:00")
    def setUp(self):
        super().setUp()
        token = generate_jwt(
            self.client_id,
            self.secret,
            self.user_id,
            self.user_representation,
        )
        self.client.credentials(HTTP_AUTHORIZATION=token)

    @override_settings(JWT_EXPIRY=60 * 60)
    @freeze_time("2019-01-01T13:00:00")
    def test_zaak_audittrail_list_jwt_expired(self):
        zaak = ZaakFactory.create()
        url = reverse(zaak)

        AuditTrail.objects.create(hoofd_object=url, resource="Zaak", resultaat=200)

        audit_url = reverse(
            "audittrail-list",
            kwargs={"zaak_uuid": zaak.uuid},
        )

        response = self.client.get(audit_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["code"], "jwt-expired")

    @override_settings(JWT_EXPIRY=60 * 60)
    @freeze_time("2019-01-01T13:00:00")
    def test_zaak_audittrail_detail_jwt_expired(self):
        zaak = ZaakFactory.create()
        url = reverse(zaak)

        audittrail = AuditTrail.objects.create(
            hoofd_object=url, resource="Zaak", resultaat=200
        )

        audit_url = reverse(
            "audittrail-detail",
            kwargs={"zaak_uuid": zaak.uuid, "uuid": audittrail.uuid},
        )

        response = self.client.get(audit_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["code"], "jwt-expired")
