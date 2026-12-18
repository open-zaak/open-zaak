# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
from django.db.models import Model

from rest_framework.request import Request

from openzaak.components.zaken.api.permissions import ZaakAuthRequired
from openzaak.utils.permissions import AuthRequired, MultipleObjectsAuthRequired

from ..models import EnkelvoudigInformatieObject


class InformationObjectAuthRequired(AuthRequired):
    """
    Look at the scopes required for the current action and at informatieobjecttype and vertrouwelijkheidaanduiding
    of current informatieobject and check that they are present in the AC for this client
    """

    permission_fields = ("informatieobjecttype", "vertrouwelijkheidaanduiding")
    main_resource = (
        "openzaak.components.documenten.api.viewsets.EnkelvoudigInformatieObjectViewSet"
    )

    def get_main_object(self, obj, permission_main_object):
        return obj.get_informatieobject(permission_main_object)

    def has_main_object_permission(self, request: Request, main_object: Model) -> bool:
        # Autorisaties API 1.1.0 introduced `alleen_is_gereed_voor_publicatie`
        # When enabled, only include documents with `is_gereed_voor_publicatie=True`
        if not any(
            app.alleen_is_gereed_voor_publicatie for app in request.jwt_auth.applicaties
        ):
            return True

        # None means the readiness isn't known yet. An external document is a
        # loose-fk proxy, a subclass with the field too: None if its response
        # left it out.
        return (
            isinstance(main_object, EnkelvoudigInformatieObject)
            and main_object.is_gereed_voor_publicatie is True
        )


class DocumentRegistrerenAuthRequired(MultipleObjectsAuthRequired):
    permission_fields = {
        "enkelvoudiginformatieobject": InformationObjectAuthRequired.permission_fields,
        "zaakinformatieobject": ZaakAuthRequired.permission_fields,
    }
    main_resources = {
        "enkelvoudiginformatieobject": InformationObjectAuthRequired.main_resource,
        "zaakinformatieobject": ZaakAuthRequired.main_resource,
    }
