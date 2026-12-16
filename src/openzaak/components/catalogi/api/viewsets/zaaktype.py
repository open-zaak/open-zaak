# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact

import structlog
from drf_spectacular.utils import extend_schema, extend_schema_view, inline_serializer
from notifications_api_common.viewsets import NotificationViewSetMixin
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from vng_api_common.caching import conditional_retrieve
from vng_api_common.serializers import FoutSerializer
from vng_api_common.viewsets import CheckQueryParamsMixin

from openzaak.utils.expansion import EXPAND_QUERY_PARAM
from openzaak.utils.mixins import CacheQuerysetMixin, ExpandMixin
from openzaak.utils.pagination import ExactPagination
from openzaak.utils.permissions import AuthRequired
from openzaak.utils.schema import COMMON_ERROR_RESPONSES, VALIDATION_ERROR_RESPONSES
from openzaak.utils.serializer_fields import ZaakDetailSchemaField

from ...models import (
    ZaakType,
)
from ..filters import ZaakTypeDetailFilter, ZaakTypeFilter
from ..kanalen import KANAAL_ZAAKTYPEN
from ..scopes import (
    SCOPE_CATALOGI_FORCED_DELETE,
    SCOPE_CATALOGI_FORCED_WRITE,
    SCOPE_CATALOGI_READ,
    SCOPE_CATALOGI_WRITE,
)
from ..serializers import (
    ZaakTypePublishSerializer,
    ZaakTypeSerializer,
)
from .mixins import (
    ConceptDestroyMixin,
    ConceptFilterMixin,
    ConceptPublishMixin,
    M2MConceptDestroyMixin,
)

logger = structlog.stdlib.get_logger(__name__)


@extend_schema_view(
    list=extend_schema(
        summary="Alle ZAAKTYPEn opvragen.",
        description="Deze lijst kan gefilterd wordt met query-string parameters.",
    ),
    retrieve=extend_schema(
        summary="Een specifieke ZAAKTYPE opvragen.",
        description="Een specifieke ZAAKTYPE opvragen.",
    ),
    create=extend_schema(
        summary="Maak een ZAAKTYPE aan.",
        description=(
            "Maak een ZAAKTYPE aan.\n"
            "\n"
            "Er wordt gevalideerd op:\n"
            "- geldigheid `catalogus` URL, dit moet een catalogus binnen dezelfde API zijn\n"
            "- Uniciteit `catalogus` en `identificatie`. Dezelfde identificatie mag enkel "
            "opnieuw gebruikt worden als het zaaktype een andere geldigheidsperiode "
            "kent dan bestaande zaaktypen.\n"
            "- `deelzaaktypen` moeten tot dezelfde catalogus behoren als het ZAAKTYPE."
        ),
    ),
    update=extend_schema(
        summary="Werk een ZAAKTYPE in zijn geheel bij.",
        description=(
            "Werk een ZAAKTYPE in zijn geheel bij. Dit kan alleen als het een concept "
            "betreft.\n"
            "\n"
            "Er wordt gevalideerd op:\n"
            "- `deelzaaktypen` moeten tot dezelfde catalogus behoren als het ZAAKTYPE."
        ),
    ),
    partial_update=extend_schema(
        summary="Werk een ZAAKTYPE deels bij.",
        description=(
            "Werk een ZAAKTYPE deels bij. Dit kan alleen als het een concept betreft.\n"
            "\n"
            "Er wordt gevalideerd op:\n"
            "- `deelzaaktypen` moeten tot dezelfde catalogus behoren als het ZAAKTYPE."
        ),
    ),
    destroy=extend_schema(
        summary="Verwijder een ZAAKTYPE.",
        description="Verwijder een ZAAKTYPE. Dit kan alleen als het een concept betreft.",
    ),
)
@conditional_retrieve(variant_params={EXPAND_QUERY_PARAM})
class ZaakTypeViewSet(
    CacheQuerysetMixin,  # should be applied before other mixins
    CheckQueryParamsMixin,
    ExpandMixin,
    ConceptPublishMixin,
    ConceptDestroyMixin,
    ConceptFilterMixin,
    M2MConceptDestroyMixin,
    NotificationViewSetMixin,
    viewsets.ModelViewSet,
):
    """
    Opvragen en bewerken van ZAAKTYPEn nodig voor ZAKEN in de Zaken API.

    Een ZAAKTYPE beschrijft het geheel van karakteristieke eigenschappen van
    zaken van eenzelfde soort.
    """

    queryset = (
        ZaakType.objects.select_related("catalogus")
        .prefetch_related(
            "statustypen",
            "zaaktypenrelaties",
            "informatieobjecttypen",
            "resultaattypen",
            "eigenschap_set",
            "roltype_set",
            "deelzaaktypen",
            "besluittypen",
            "zaakobjecttype_set",
        )
        .with_dates("identificatie")
        .order_by("-pk")
    )

    inclusion_viewsets = {
        "zaakobjecttypen": (
            "zaakobjecttype_set",
            "openzaak.components.catalogi.api.viewsets.zaakobjecttype.ZaakObjectTypeViewSet",
        ),
        "catalogus": (
            "catalogus",
            "openzaak.components.catalogi.api.viewsets.catalogus.CatalogusViewSet",
        ),
        "statustypen": (
            "statustypen",
            "openzaak.components.catalogi.api.viewsets.statustype.StatusTypeViewSet",
        ),
        "resultaattypen": (
            "resultaattypen",
            "openzaak.components.catalogi.api.viewsets.resultaattype.ResultaatTypeViewSet",
        ),
        "eigenschappen": (
            "eigenschap_set",
            "openzaak.components.catalogi.api.viewsets.eigenschap.EigenschapViewSet",
        ),
        "informatieobjecttypen": (
            "informatieobjecttypen",
            "openzaak.components.catalogi.api.viewsets.informatieobjecttype.InformatieObjectTypeViewSet",
        ),
        "roltypen": (
            "roltype_set",
            "openzaak.components.catalogi.api.viewsets.roltype.RolTypeViewSet",
        ),
        "besluittypen": (
            "besluittypen",
            "openzaak.components.catalogi.api.viewsets.besluittype.BesluitTypeViewSet",
        ),
        "deelzaaktypen": (
            "deelzaaktypen",
            "openzaak.components.catalogi.api.viewsets.zaaktype.ZaakTypeViewSet",
        ),
    }

    serializer_class = ZaakTypeSerializer
    publish_serializer = ZaakTypePublishSerializer
    lookup_field = "uuid"
    pagination_class = ExactPagination
    permission_classes = (AuthRequired,)
    required_scopes = {
        "list": SCOPE_CATALOGI_READ,
        "retrieve": SCOPE_CATALOGI_READ,
        "zaakdetailschema": SCOPE_CATALOGI_READ,
        "create": SCOPE_CATALOGI_WRITE,
        "update": SCOPE_CATALOGI_WRITE | SCOPE_CATALOGI_FORCED_WRITE,
        "partial_update": SCOPE_CATALOGI_WRITE | SCOPE_CATALOGI_FORCED_WRITE,
        "destroy": SCOPE_CATALOGI_WRITE | SCOPE_CATALOGI_FORCED_DELETE,
        "publish": SCOPE_CATALOGI_WRITE,
    }
    notifications_kanaal = KANAAL_ZAAKTYPEN
    concept_related_fields = ["besluittypen", "informatieobjecttypen"]

    def get_queryset(self):
        qs = super().get_queryset()

        # codepath via the the `get_viewset_for_path` utilities in various libraries
        # does not always initialize a request, which causes self.action to not be set.
        # FIXME: extract that utility into a separate library to unify it
        action = getattr(self, "action", None)
        if action != "list":
            # ⚡️ drop the prefetches when only selecting a single record. If the data
            # is needed, the queries will be done during serialization and the amount
            # of queries will be the same.
            qs = qs.prefetch_related(None)
        return qs

    @property
    def filterset_class(self):
        """
        support expand in the detail endpoint
        """
        if self.detail:
            return ZaakTypeDetailFilter
        return ZaakTypeFilter

    def perform_create(self, serializer):
        super().perform_create(serializer)
        instance = serializer.instance
        logger.info(
            "zaaktype_created",
            client_id=self.request.jwt_auth.client_id,
            uuid=str(instance.uuid),
        )

    def perform_update(self, serializer):
        if not serializer.partial:
            serializer.instance.zaaktypenrelaties.all().delete()
        super().perform_update(serializer)
        instance = serializer.instance
        logger.info(
            "zaaktype_updated",
            client_id=self.request.jwt_auth.client_id,
            uuid=str(instance.uuid),
            partial=serializer.partial,
        )

    def perform_destroy(self, instance):
        uuid = str(instance.uuid)
        super().perform_destroy(instance)
        logger.info(
            "zaaktype_deleted",
            client_id=self.request.jwt_auth.client_id,
            uuid=uuid,
        )

    @extend_schema(
        summary="Het zaakdetailschema van deze zaaktypeversie opvragen.",
        description="Geeft het JSON-schema terug, of null als er geen schema is ingesteld.",
        responses={
            status.HTTP_200_OK: inline_serializer(
                name="ZaakDetailSchema",
                fields={"zaakdetailschema": ZaakDetailSchemaField(allow_null=True)},
            ),
            status.HTTP_404_NOT_FOUND: FoutSerializer,
            **COMMON_ERROR_RESPONSES,
        },
    )
    @action(detail=True, methods=["get"])
    def zaakdetailschema(self, request, *args, **kwargs):
        zaaktype = self.get_object()
        return Response({"zaakdetailschema": zaaktype.zaakdetailschema})

    @extend_schema(
        summary="Publiceer het concept ZAAKTYPE.",
        description=(
            "Publiceren van het zaaktype zorgt ervoor dat dit in een Zaken API kan gebruikt "
            "worden. Na het publiceren van een zaaktype zijn geen inhoudelijke wijzigingen "
            "meer mogelijk - ook niet de statustypen, eigenschappen... etc. Indien er na het "
            "publiceren nog wat gewijzigd moet worden, dan moet je een nieuwe versie "
            "aanmaken."
        ),
        request=None,
        responses={
            status.HTTP_200_OK: ZaakTypeSerializer,
            **VALIDATION_ERROR_RESPONSES,
            **COMMON_ERROR_RESPONSES,
        },
    )
    @action(detail=True, methods=["post"], name="zaaktype_publish")
    def publish(self, request, *args, **kwargs):
        response = super()._publish(request, *args, **kwargs)
        logger.info(
            "zaaktype_published",
            client_id=request.jwt_auth.client_id,
            uuid=kwargs.get("uuid"),
        )
        return response
