# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
from django.utils.translation import gettext_lazy as _

from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers
from vng_api_common.serializers import CachedHyperlinkedRelatedField
from vng_api_common.utils import get_help_text

from ...models import BesluitType, InformatieObjectType
from ..validators import (
    ConceptUpdateValidator,
    GeldigheidPublishValidator,
    GeldigheidValidator,
    M2MConceptCreateValidator,
    M2MConceptUpdateValidator,
    RelationCatalogValidator,
)


@extend_schema_serializer(deprecate_fields=["begin_object", "einde_object"])
class BesluitTypeSerializer(serializers.HyperlinkedModelSerializer):
    informatieobjecttypen = CachedHyperlinkedRelatedField(
        view_name="informatieobjecttype-detail",
        many=True,
        lookup_field="uuid",
        queryset=InformatieObjectType.objects.all(),
        help_text=get_help_text("catalogi.BesluitType", "informatieobjecttypen"),
    )

    zaaktypen = CachedHyperlinkedRelatedField(
        many=True,
        view_name="zaaktype-detail",
        lookup_field="uuid",
        read_only=True,
        help_text=get_help_text("catalogi.BesluitType", "zaaktypen"),
    )

    resultaattypen = CachedHyperlinkedRelatedField(
        many=True,
        view_name="resultaattype-detail",
        lookup_field="uuid",
        read_only=True,
        help_text=_(
            "Het RESULTAATTYPE van resultaten die gepaard gaan met besluiten"
            " van het BESLUITTYPE."
        ),
    )
    resultaattypen_omschrijving = serializers.SlugRelatedField(
        many=True,
        source="resultaattypen",
        read_only=True,
        slug_field="omschrijving",
        help_text=_("Omschrijving van de aard van resultaten van het RESULTAATTYPE."),
    )

    vastgelegd_in = serializers.SlugRelatedField(
        many=True,
        source="informatieobjecttypen",
        read_only=True,
        slug_field="omschrijving",
        help_text=_(
            "Omschrijving van de aard van informatieobjecten van dit INFORMATIEOBJECTTYPE."
        ),
    )
    begin_object = serializers.DateField(
        read_only=True,
        allow_null=True,
        help_text=_("De datum waarop de eerst versie van het object ontstaan is."),
    )
    einde_object = serializers.DateField(
        read_only=True,
        allow_null=True,
        help_text=_("De datum van de aller laatste versie van het object."),
    )
    zaaktype_identificaties = serializers.SlugRelatedField(
        source="zaaktypen",
        many=True,
        read_only=True,
        slug_field="identificatie",
        help_text=_(
            "De identificaties van ZAAKTYPEs met ZAAKen die relevant kunnen zijn "
            "voor dit BESLUITTYPE."
        ),
    )
    informatieobjecttype_omschrijvingen = serializers.SlugRelatedField(
        source="informatieobjecttypen",
        many=True,
        read_only=True,
        slug_field="omschrijving",
        help_text=_(
            "De omschrijvingen van INFORMATIEOBJECTTYPEs van informatieobjecten "
            "waarin besluiten van dit BESLUITTYPE worden vastgelegd."
        ),
    )

    inclusion_serializers = {
        "catalogus": "openzaak.components.catalogi.api.serializers.CatalogusSerializer",
        "zaaktypen": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "informatieobjecttypen": "openzaak.components.catalogi.api.serializers.InformatieObjectTypeSerializer",
        "resultaattypen": "openzaak.components.catalogi.api.serializers.ResultaatTypeSerializer",
    }

    class Meta:
        model = BesluitType
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "catalogus": {"lookup_field": "uuid"},
            "begin_geldigheid": {"source": "datum_begin_geldigheid"},
            "einde_geldigheid": {"source": "datum_einde_geldigheid"},
            "concept": {"read_only": True},
        }
        fields = (
            "url",
            "catalogus",
            "zaaktypen",
            "omschrijving",
            "omschrijving_generiek",
            "besluitcategorie",
            "reactietermijn",
            "publicatie_indicatie",
            "publicatietekst",
            "publicatietermijn",
            "toelichting",
            "informatieobjecttypen",
            "begin_geldigheid",
            "einde_geldigheid",
            "concept",
            "resultaattypen",
            "resultaattypen_omschrijving",
            "vastgelegd_in",
            "begin_object",
            "einde_object",
            "zaaktype_identificaties",
            "informatieobjecttype_omschrijvingen",
        )
        validators = [
            GeldigheidValidator(),
            RelationCatalogValidator("informatieobjecttypen"),
            ConceptUpdateValidator(),
            M2MConceptCreateValidator(["informatieobjecttypen"]),
            M2MConceptUpdateValidator(["informatieobjecttypen"]),
        ]


class BesluitTypePublishSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = BesluitType
        fields = ("concept",)
        validators = [
            GeldigheidPublishValidator(),
        ]
