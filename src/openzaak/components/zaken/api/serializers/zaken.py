# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2022 Dimpact
from datetime import date
from typing import Optional
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import (
    CharField,
    DateField,
    DurationField,
    ExpressionWrapper,
    F,
    OuterRef,
    Prefetch,
    Subquery,
    Value,
    prefetch_related_objects,
)
from django.db.models.functions import Cast
from django.utils.dateparse import parse_datetime
from django.utils.encoding import force_str
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

import structlog
from django_loose_fk.virtual_models import ProxyMixin
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from drf_writable_nested import NestedCreateMixin, NestedUpdateMixin, UniqueFieldsMixin
from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail
from rest_framework_gis.fields import GeometryField
from rest_framework_nested.serializers import NestedHyperlinkedModelSerializer
from vng_api_common.caching import batched_invalidation, invalidating_update
from vng_api_common.constants import (
    Archiefnominatie,
    Archiefstatus,
    BrondatumArchiefprocedureAfleidingswijze as Afleidingswijze,
    RelatieAarden,
    RolOmschrijving,
    RolTypes,
)
from vng_api_common.notes.api.serializers import NotitieSerializerMixin
from vng_api_common.notes.constants import NotitieStatus
from vng_api_common.polymorphism import Discriminator, PolymorphicSerializer
from vng_api_common.serializers import (
    CachedHyperlinkedIdentityField,
    CachedHyperlinkedRelatedField,
    CachedNestedHyperlinkedRelatedField,
    GegevensGroepSerializer,
    NestedGegevensGroepMixin,
    add_choice_values_help_text,
)
from vng_api_common.utils import get_help_text
from vng_api_common.validators import (
    IsImmutableValidator,
    UntilNowValidator,
)

from openzaak.components.documenten.api.fields import EnkelvoudigInformatieObjectField
from openzaak.components.zaken.archiving import calculate_archiving_data
from openzaak.components.zaken.validators import CorrectZaaktypeValidator
from openzaak.contrib.verzoeken.validators import verzoek_validator
from openzaak.utils.api import (
    create_remote_objectcontactmoment,
    create_remote_objectverzoek,
    create_remote_oio,
)
from openzaak.utils.auth import get_auth
from openzaak.utils.exceptions import DetermineProcessEndDateException
from openzaak.utils.help_text import mark_experimental
from openzaak.utils.serializer_fields import (
    FKOrServiceUrlField,
    ZoekFieldsSerializer,
    zoek_fields_schema,
)
from openzaak.utils.serializers import (
    ConvenienceSerializer,
    ReadOnlyMixin,
    SubSerializerMixin,
)
from openzaak.utils.validators import (
    LooseFkIsImmutableValidator,
    LooseFkResourceValidator,
    ObjecttypeInformatieobjecttypeRelationValidator,
    PublishValidator,
    ResourceValidator,
    UniqueTogetherValidator,
)

from ...brondatum import BrondatumCalculator
from ...constants import (
    AardZaakRelatie,
    BetalingsIndicatie,
    IndicatieMachtiging,
    RichtingZaakRelatie,
)
from ...models import (
    KlantContact,
    RelevanteZaakRelatie,
    Resultaat,
    Rol,
    Status,
    SubStatus,
    Zaak,
    ZaakBesluit,
    ZaakContactMoment,
    ZaakEigenschap,
    ZaakIdentificatie,
    ZaakInformatieObject,
    ZaakKenmerk,
    ZaakNotitie,
    ZaakVerzoek,
)
from ...models.identification_classes import get_base_identification_class
from ..validators import (
    DateNotInFutureValidator,
    DeelzaakReopenValidator,
    EndStatusDeelZakenValidator,
    EndStatusIOsIndicatieGebruiksrechtValidator,
    EndStatusIOsUnlockedValidator,
    EndStatusNotAllowedOnEndpointValidator,
    EndStatusRequiredValidator,
    HoofdZaaktypeRelationValidator,
    HoofdzaakValidator,
    NotSelfValidator,
    OverigeRelevanteZaakRelatieValidator,
    RolIndicatieMachtigingValidator,
    RolOccurenceValidator,
    StatusBelongsToZaakValidator,
    StatusRolValidator,
    UniekeIdentificatieValidator,
    ZaakArchiefStatusValidator,
    ZaakArchiveIOsArchivedValidator,
    ZaakEigenschapValueValidator,
)
from . import ZaakObjectSerializer, ZaakObjectSubSerializer
from .betrokkenen import (
    RolMedewerkerSerializer,
    RolNatuurlijkPersoonSerializer,
    RolNietNatuurlijkPersoonSerializer,
    RolOrganisatorischeEenheidSerializer,
    RolVestigingSerializer,
)

logger = structlog.stdlib.get_logger(__name__)


# Zaak API
class ZaakKenmerkSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = ZaakKenmerk
        fields = ("kenmerk", "bron")


class VerlengingSerializer(GegevensGroepSerializer):
    class Meta:
        model = Zaak
        gegevensgroep = "verlenging"
        extra_kwargs = {"reden": {"label": _("Reden")}, "duur": {"label": _("Duur")}}

    def to_representation(self, instance) -> Optional[dict]:
        # if no duration is set -> the entire group is empty
        if not instance["duur"]:
            return None
        return super().to_representation(instance)


class OpschortingSerializer(GegevensGroepSerializer):
    class Meta:
        model = Zaak
        gegevensgroep = "opschorting"
        extra_kwargs = {
            "indicatie": {"label": _("Indicatie")},
            "eerdere_opschorting": {
                "label": _("Eerdere opschorting"),
                "read_only": True,
            },
            "reden": {"label": _("Reden"), "allow_blank": True},
        }


class RelevanteZaakSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = RelevanteZaakRelatie
        fields = ("url", "aard_relatie", "overige_relatie", "toelichting")
        extra_kwargs = {
            "url": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator("Zaak", settings.ZRC_API_STANDARD)
                ],
            },
        }
        validators = [OverigeRelevanteZaakRelatieValidator()]

    def get_fields(self):
        fields = super().get_fields()

        value_display_mapping = add_choice_values_help_text(AardZaakRelatie)
        fields["aard_relatie"].help_text += f"\n\n{value_display_mapping}"

        return fields


def _zaak_relatie_key(relatie: RelevanteZaakRelatie | dict, inkomend=False) -> tuple:
    """
    Identify a relation to another zaak, by the other zaak and the kind of relation.

    :param relatie: a relation, or the validated data of one
    :param inkomend: whether the other zaak is the zaak the relation is registered on
    """
    if isinstance(relatie, RelevanteZaakRelatie):
        if inkomend:
            other = relatie.zaak_id
        else:
            other = relatie._relevant_zaak_id or relatie._relevant_zaak_url
        return (
            other,
            relatie.aard_relatie,
            relatie.overige_relatie,
            relatie.toelichting,
        )

    url = relatie["url"]
    return (
        url.pk if isinstance(url, Zaak) else url,
        relatie["aard_relatie"],
        relatie.get("overige_relatie", ""),
        relatie.get("toelichting", ""),
    )


# A relation between two zaken, as seen from one of them. The relations are stored as
# `RelevanteZaakRelatie`: outgoing relations are the `relevanteAndereZaken` of the zaak,
# incoming relations are the `relevanteAndereZaken` of other zaken that refer to it.
class GerelateerdeZaakSerializer(RelevanteZaakSerializer):
    richting = serializers.ChoiceField(
        choices=RichtingZaakRelatie.choices,
        default=RichtingZaakRelatie.uitgaand,
        help_text=_(
            "De richting van de relatie, gezien vanuit deze ZAAK. Alleen relaties met "
            "richting `uitgaand` kunnen aangemaakt of gewijzigd worden, `inkomend` "
            "relaties worden beheerd via de andere ZAAK. Bestaande `inkomend` relaties "
            "mogen ongewijzigd meegestuurd worden."
        ),
    )

    class Meta(RelevanteZaakSerializer.Meta):
        fields = ("url", "richting", "aard_relatie", "overige_relatie", "toelichting")

    def get_fields(self):
        fields = super().get_fields()

        value_display_mapping = add_choice_values_help_text(RichtingZaakRelatie)
        fields["richting"].help_text += f"\n\n{value_display_mapping}"

        return fields

    def to_representation(self, instance: RelevanteZaakRelatie) -> dict:
        data = super().to_representation(instance)
        # an incoming relation refers to the zaak it was registered on
        if getattr(instance, "richting", None) == RichtingZaakRelatie.inkomend:
            data["url"] = self.fields["url"].to_representation(instance.zaak)
        return data


class GenerateZaakIdentificatieSerializer(serializers.ModelSerializer):
    startdatum = serializers.DateField()

    class Meta:
        model = ZaakIdentificatie
        fields = ("bronorganisatie", "startdatum")

    def create(self, validated_data):
        identification_class = import_string(
            settings.ZAAK_IDENTIFICATIE_GENERATOR_OPTIONS.get(
                settings.ZAAK_IDENTIFICATIE_GENERATOR,
                settings.ZAAK_IDENTIFICATIE_GENERATOR_OPTIONS.get(
                    "use-start-datum-year"
                ),
            )
        )
        return identification_class(**validated_data).generate()

    def update(self, instance, data):  # pragma:nocover
        raise NotImplementedError("Updating is not supported in this serializer")


class ReserveZaakIdentificatieSerializer(serializers.ModelSerializer):
    aantal = serializers.IntegerField(
        min_value=1,
        default=1,
        required=False,
        write_only=True,
        help_text=_("Het aantal identificaties om te reserveren."),
    )

    class Meta:
        model = ZaakIdentificatie
        fields = (
            "zaaknummer",
            "bronorganisatie",
            "aantal",
        )

        extra_kwargs = {
            "zaaknummer": {
                "source": "identificatie",
                "read_only": True,
            },
            "bronorganisatie": {
                "write_only": True,
            },
        }

    def create(self, validated_data):
        aantal = validated_data.pop("aantal")
        bronorganisatie = validated_data["bronorganisatie"]
        today = date.today()

        identification_class = get_base_identification_class()

        created_identifications = identification_class(
            bronorganisatie, date=today
        ).generate_bulk(
            aantal,
        )

        return created_identifications[0] if aantal == 1 else created_identifications

    def update(self, instance, data):  # pragma:nocover
        raise NotImplementedError("Updating is not supported in this serializer")


class ProcessobjectSerializer(GegevensGroepSerializer):
    class Meta:
        model = Zaak
        gegevensgroep = "processobject"


@extend_schema_serializer(deprecate_fields="relevante_andere_zaken")
class ZaakSerializer(
    NestedGegevensGroepMixin,
    UniqueFieldsMixin,
    NestedCreateMixin,
    NestedUpdateMixin,
    serializers.HyperlinkedModelSerializer,
):
    url = CachedHyperlinkedIdentityField(view_name="zaak-detail", lookup_field="uuid")
    eigenschappen = CachedNestedHyperlinkedRelatedField(
        many=True,
        read_only=True,
        lookup_field="uuid",
        view_name="zaakeigenschap-detail",
        parent_lookup_kwargs={"zaak_uuid": "zaak__uuid"},
        source="zaakeigenschap_set",
        help_text=_("URL-referenties naar ZAAK-EIGENSCHAPPen."),
    )
    rollen = CachedHyperlinkedRelatedField(
        many=True,
        read_only=True,
        lookup_field="uuid",
        view_name="rol-detail",
        source="rol_set",
        help_text=_("URL-referenties naar ROLLen."),
    )
    status = CachedHyperlinkedRelatedField(
        source="current_status",
        read_only=True,
        allow_null=True,
        view_name="status-detail",
        lookup_field="uuid",
        help_text=_("Indien geen status bekend is, dan is de waarde 'null'"),
    )
    zaakinformatieobjecten = CachedHyperlinkedRelatedField(
        many=True,
        read_only=True,
        lookup_field="uuid",
        view_name="zaakinformatieobject-detail",
        source="zaakinformatieobject_set",
        help_text=_("URL-referenties naar ZAAKINFORMATIEOBJECTen."),
    )
    zaakobjecten = CachedHyperlinkedRelatedField(
        many=True,
        read_only=True,
        lookup_field="uuid",
        view_name="zaakobject-detail",
        source="zaakobject_set",
        help_text=_("URL-referenties naar ZAAKOBJECTen."),
    )

    kenmerken = ZaakKenmerkSerializer(
        source="zaakkenmerk_set",
        many=True,
        required=False,
        help_text="Lijst van kenmerken. Merk op dat refereren naar gerelateerde objecten "
        "beter kan via `ZaakObject`.",
    )

    betalingsindicatie_weergave = serializers.SerializerMethodField(
        source="get_betalingsindicatie_display",
        read_only=True,
        help_text=_("Uitleg bij `betalingsindicatie`."),
    )

    verlenging = VerlengingSerializer(
        required=False,
        allow_null=True,
        help_text=_(
            "Gegevens omtrent het verlengen van de doorlooptijd van de behandeling van de ZAAK"
        ),
    )

    opschorting = OpschortingSerializer(
        required=False,
        allow_null=True,
        help_text=_(
            "Gegevens omtrent het tijdelijk opschorten van de behandeling van de ZAAK"
        ),
    )

    deelzaken = CachedHyperlinkedRelatedField(
        read_only=True,
        many=True,
        view_name="zaak-detail",
        lookup_url_kwarg="uuid",
        lookup_field="uuid",
        help_text=_("URL-referenties naar deel ZAAKen."),
    )

    resultaat = CachedHyperlinkedRelatedField(
        read_only=True,
        allow_null=True,
        view_name="resultaat-detail",
        lookup_url_kwarg="uuid",
        lookup_field="uuid",
        help_text=_(
            "URL-referentie naar het RESULTAAT. Indien geen resultaat bekend is, dan is de waarde 'null'"
        ),
    )

    relevante_andere_zaken = RelevanteZaakSerializer(
        many=True,
        required=False,
        help_text=_(
            "Een lijst van relevante andere zaken. **LET OP**: Dit attribuut zal verwijderd worden in "
            "versie 2.0, maak in plaats van dit attribuut gebruik van `gerelateerdeZaken`."
        ),
    )
    gerelateerde_zaken = GerelateerdeZaakSerializer(
        many=True,
        required=False,
        help_text=mark_experimental(
            _(
                "Lijst van zaken die gerelateerd zijn aan deze zaak. Bij het lezen worden "
                "zowel de `uitgaand` relaties (van deze zaak naar een andere zaak) als de "
                "`inkomend` relaties (van een andere zaak uit hetzelfde zaaksysteem naar "
                "deze zaak) getoond. Bij het schrijven kunnen alleen `uitgaand` relaties "
                "opgegeven worden; deze vervangen de bestaande `uitgaand` relaties. "
                "Ongewijzigde `inkomend` relaties mogen meegestuurd worden, deze worden "
                "genegeerd. `gerelateerdeZaken` en `relevanteAndereZaken` delen dezelfde "
                "gegevens en kunnen niet in hetzelfde verzoek allebei gewijzigd worden."
            )
        ),
    )

    processobject = ProcessobjectSerializer(
        required=False,
        allow_null=True,
        help_text=_(
            "Specificatie van de attribuutsoort van het object, subject of gebeurtenis "
            " waarop, vanuit archiveringsoptiek, de zaak betrekking heeft en dat "
            "bepalend is voor de start van de archiefactietermijn."
        ),
    )

    inclusion_serializers = {
        # 1 level
        "zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "hoofdzaak": "openzaak.components.zaken.api.serializers.ZaakSerializer",
        "deelzaken": "openzaak.components.zaken.api.serializers.ZaakSerializer",
        "eigenschappen": "openzaak.components.zaken.api.serializers.ZaakEigenschapSerializer",
        "status": "openzaak.components.zaken.api.serializers.StatusSerializer",
        "resultaat": "openzaak.components.zaken.api.serializers.ResultaatSerializer",
        "rollen": "openzaak.components.zaken.api.serializers.RolSerializer",
        "zaakinformatieobjecten": "openzaak.components.zaken.api.serializers.ZaakInformatieObjectSerializer",
        "zaakobjecten": "openzaak.components.zaken.api.serializers.ZaakObjectSerializer",
        # 2 and 3 level
        "hoofdzaak.zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "hoofdzaak.status": "openzaak.components.zaken.api.serializers.StatusSerializer",
        "hoofdzaak.status.statustype": "openzaak.components.catalogi.api.serializers.StatusTypeSerializer",
        "hoofdzaak.resultaat": "openzaak.components.zaken.api.serializers.ResultaatSerializer",
        "hoofdzaak.resultaat.resultaattype": "openzaak.components.catalogi.api.serializers.ResultaatTypeSerializer",
        "hoofdzaak.rollen": "openzaak.components.zaken.api.serializers.RolSerializer",
        "hoofdzaak.rollen.roltype": "openzaak.components.catalogi.api.serializers.RolTypeSerializer",
        "hoofdzaak.zaakinformatieobjecten": "openzaak.components.zaken.api.serializers.ZaakInformatieObjectSerializer",
        "hoofdzaak.zaakobjecten": "openzaak.components.zaken.api.serializers.ZaakObjectSerializer",
        "deelzaken.zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "deelzaken.status": "openzaak.components.zaken.api.serializers.StatusSerializer",
        "deelzaken.status.statustype": "openzaak.components.catalogi.api.serializers.StatusTypeSerializer",
        "deelzaken.resultaat": "openzaak.components.zaken.api.serializers.ResultaatSerializer",
        "deelzaken.resultaat.resultaattype": "openzaak.components.catalogi.api.serializers.ResultaatTypeSerializer",
        "deelzaken.rollen": "openzaak.components.zaken.api.serializers.RolSerializer",
        "deelzaken.rollen.roltype": "openzaak.components.catalogi.api.serializers.RolTypeSerializer",
        "deelzaken.zaakinformatieobjecten": "openzaak.components.zaken.api.serializers.ZaakInformatieObjectSerializer",
        "deelzaken.zaakobjecten": "openzaak.components.zaken.api.serializers.ZaakObjectSerializer",
        "eigenschappen.eigenschap": "openzaak.components.catalogi.api.serializers.EigenschapSerializer",
        "status.statustype": "openzaak.components.catalogi.api.serializers.StatusTypeSerializer",
        "resultaat.resultaattype": "openzaak.components.catalogi.api.serializers.ResultaatTypeSerializer",
        "rollen.roltype": "openzaak.components.catalogi.api.serializers.RolTypeSerializer",
        # Use for _zoek endpoint
        "zaaktype.catalogus": "openzaak.components.catalogi.api.serializers.CatalogusSerializer",
        "zaakinformatieobjecten.informatieobject": "openzaak.components.documenten.api.serializers.EnkelvoudigInformatieObjectSerializer",
    }

    class Meta:
        model = Zaak
        fields = (
            "url",
            "uuid",
            "identificatie",
            "bronorganisatie",
            "omschrijving",
            "toelichting",
            "zaaktype",
            "registratiedatum",
            "verantwoordelijke_organisatie",
            "startdatum",
            "einddatum",
            "einddatum_gepland",
            "uiterlijke_einddatum_afdoening",
            "publicatiedatum",
            "laatst_gemuteerd",
            "laatst_geopend",
            "communicatiekanaal",
            "communicatiekanaal_naam",
            "tsaverwijzing",
            # TODO: add shape validator once we know the shape
            "producten_of_diensten",
            "vertrouwelijkheidaanduiding",
            "betalingsindicatie",
            "betalingsindicatie_weergave",
            "laatste_betaaldatum",
            "zaakgeometrie",
            "verlenging",
            "opschorting",
            "selectielijstklasse",
            "hoofdzaak",
            "deelzaken",
            "relevante_andere_zaken",
            "gerelateerde_zaken",
            "eigenschappen",
            # read-only veld, on-the-fly opgevraagd
            "rollen",
            "status",
            "zaakinformatieobjecten",
            "zaakobjecten",
            # Writable inline resource, as opposed to eigenschappen for demo
            # purposes. Eventually, we need to choose one form.
            "kenmerken",
            # Archiving
            "archiefnominatie",
            "archiefstatus",
            "archiefactiedatum",
            "resultaat",
            "opdrachtgevende_organisatie",
            "processobjectaard",
            "startdatum_bewaartermijn",
            "processobject",
        )
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaaktype": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator("ZaakType", settings.ZTC_API_STANDARD),
                    LooseFkIsImmutableValidator(),
                    PublishValidator(),
                ],
            },
            "zaakgeometrie": {
                "help_text": "Punt, lijn of (multi-)vlak geometrie-informatie, in GeoJSON. (long, lat volgorde)"
            },
            "identificatie": {
                "required": False,
                "label": _("Identificatie"),
                "validators": [IsImmutableValidator()],
            },
            "einddatum": {"read_only": True, "allow_null": True},
            "laatst_gemuteerd": {"read_only": True},
            "laatst_geopend": {
                "required": False,
                "validators": [DateNotInFutureValidator()],
            },
            "communicatiekanaal": {
                "validators": [
                    ResourceValidator(
                        "CommunicatieKanaal", settings.REFERENTIELIJSTEN_API_STANDARD
                    )
                ]
            },
            "vertrouwelijkheidaanduiding": {
                "required": False,
                "help_text": _(
                    "Aanduiding van de mate waarin het zaakdossier van de "
                    "ZAAK voor de openbaarheid bestemd is. Optioneel - indien "
                    "geen waarde gekozen wordt, dan wordt de waarde van het "
                    "ZAAKTYPE overgenomen. Dit betekent dat de API _altijd_ een "
                    "waarde teruggeeft."
                ),
            },
            "selectielijstklasse": {
                "validators": [
                    ResourceValidator(
                        "Resultaat",
                        settings.SELECTIELIJST_API_STANDARD,
                        get_auth=get_auth,
                    )
                ]
            },
            "hoofdzaak": {
                "lookup_field": "uuid",
                "queryset": Zaak.objects.all(),
                "validators": [NotSelfValidator(), HoofdzaakValidator()],
            },
            "laatste_betaaldatum": {"validators": [UntilNowValidator()]},
            "relevante_andere_zaken": {"swagger_schema_fields": {"deprecated": True}},
            "tsaverwijzing": {
                # Preserve whitespace so invalid URNs are rejected instead of trimmed
                "trim_whitespace": False,
            },
        }
        validators = [
            # Replace a default "unique together" constraint.
            UniekeIdentificatieValidator(),
            HoofdZaaktypeRelationValidator(),
            ZaakArchiveIOsArchivedValidator(),
            HoofdZaaktypeRelationValidator(),
        ]

    def get_betalingsindicatie_weergave(self, obj: Zaak) -> str:
        """
        Display the label of the betalingsindicatie choice for the Zaak
        """
        if (
            not obj.betalingsindicatie
            or obj.betalingsindicatie not in BetalingsIndicatie
        ):
            return ""

        return BetalingsIndicatie[obj.betalingsindicatie].label

    def get_fields(self):
        fields = super().get_fields()

        value_display_mapping = add_choice_values_help_text(BetalingsIndicatie)
        fields["betalingsindicatie"].help_text += f"\n\n{value_display_mapping}"

        value_display_mapping = add_choice_values_help_text(Archiefstatus)
        fields["archiefstatus"].help_text += f"\n\n{value_display_mapping}"

        value_display_mapping = add_choice_values_help_text(Archiefnominatie)
        fields["archiefnominatie"].help_text += f"\n\n{value_display_mapping}"

        return fields

    def validate(self, attrs):
        super().validate(attrs)

        self._validate_zaak_relaties(attrs)

        default_betalingsindicatie = (
            self.instance.betalingsindicatie if self.instance else None
        )
        betalingsindicatie = attrs.get("betalingsindicatie", default_betalingsindicatie)
        if betalingsindicatie == BetalingsIndicatie.nvt and attrs.get(
            "laatste_betaaldatum"
        ):
            raise serializers.ValidationError(
                {
                    "laatste_betaaldatum": _(
                        'Laatste betaaldatum kan niet gezet worden als de betalingsindicatie "nvt" is'
                    )
                },
                code="betaling-nvt",
            )

        # check that productenOfDiensten are part of the ones on the zaaktype
        default_zaaktype = self.instance.zaaktype if self.instance else None
        zaaktype = attrs.get("zaaktype", default_zaaktype)
        assert zaaktype, "Should not have passed validation - a zaaktype is needed"

        producten_of_diensten = attrs.get("producten_of_diensten")
        if producten_of_diensten:
            if not set(producten_of_diensten).issubset(
                set(zaaktype.producten_of_diensten)
            ):
                raise serializers.ValidationError(
                    {
                        "producten_of_diensten": _(
                            "Niet alle producten/diensten komen voor in "
                            "de producten/diensten op het zaaktype"
                        )
                    },
                    code="invalid-products-services",
                )

        return attrs

    def to_representation(self, instance: Zaak) -> dict:
        # `relevanteAndereZaken` and `gerelateerdeZaken` both show the outgoing
        # relations: fetch them once, if they weren't prefetched for a list already
        cache = getattr(instance, "_prefetched_objects_cache", {})
        if missing := [
            prefetch
            for prefetch in (
                Prefetch(
                    "relevante_andere_zaken",
                    queryset=RelevanteZaakRelatie.objects.select_related(
                        "_relevant_zaak"
                    ),
                ),
                Prefetch(
                    "inkomende_relevante_zaken",
                    queryset=RelevanteZaakRelatie.objects.select_related("zaak"),
                ),
            )
            if prefetch.prefetch_to not in cache
        ]:
            prefetch_related_objects([instance], *missing)

        return super().to_representation(instance)

    def _validate_zaak_relaties(self, attrs: dict) -> None:
        """
        Validate ``relevanteAndereZaken`` and ``gerelateerdeZaken``.

        Both attributes show the same (outgoing) relations, so only one of them may
        change them in a request. Sending both unchanged, e.g. a zaak that was read and
        is written back, is allowed. Only outgoing relations can be written: incoming
        relations are managed on the other zaak, and may only be sent unchanged.

        Attributes that don't change anything are removed from ``attrs``, the incoming
        relations are removed from ``gerelateerdeZaken``.
        """
        relevante_andere_zaken = attrs.get("relevante_andere_zaken")
        gerelateerde_zaken = attrs.get("gerelateerde_zaken")
        if relevante_andere_zaken is None and gerelateerde_zaken is None:
            return

        current_uitgaand = set()
        current_inkomend = set()
        if self.instance:
            current_uitgaand = {
                _zaak_relatie_key(relatie)
                for relatie in self.instance.relevante_andere_zaken.all()
            }
            current_inkomend = {
                _zaak_relatie_key(relatie, inkomend=True)
                for relatie in self.instance.inkomende_relevante_zaken.all()
            }

        if gerelateerde_zaken is not None:
            errors = []
            for data in gerelateerde_zaken:
                is_inkomend = data["richting"] == RichtingZaakRelatie.inkomend
                if is_inkomend and _zaak_relatie_key(data) not in current_inkomend:
                    errors.append(
                        {
                            "richting": [
                                ErrorDetail(
                                    _(
                                        "Relaties met richting `inkomend` kunnen niet "
                                        "aangemaakt of gewijzigd worden, dit kan "
                                        "alleen vanuit de andere zaak."
                                    ),
                                    code="richting-inkomend",
                                )
                            ]
                        }
                    )
                else:
                    errors.append({})
            if any(errors):
                raise serializers.ValidationError({"gerelateerde_zaken": errors})

            gerelateerde_zaken = attrs["gerelateerde_zaken"] = [
                data
                for data in gerelateerde_zaken
                if data["richting"] == RichtingZaakRelatie.uitgaand
            ]

        changes = {
            field: {_zaak_relatie_key(data) for data in value} != current_uitgaand
            for field, value in (
                ("relevante_andere_zaken", relevante_andere_zaken),
                ("gerelateerde_zaken", gerelateerde_zaken),
            )
            if value is not None
        }
        if len(changes) == 2 and all(changes.values()):
            raise serializers.ValidationError(
                {
                    "gerelateerde_zaken": _(
                        "`relevanteAndereZaken` en `gerelateerdeZaken` kunnen niet "
                        "tegelijk gewijzigd worden."
                    )
                },
                code="relevante-andere-zaken-and-gerelateerde-zaken",
            )

        # nothing to write for unchanged relations, when both attributes were sent
        if len(changes) == 2:
            for field, changed in changes.items():
                if not changed:
                    del attrs[field]

    def create(self, validated_data: dict):
        # set the derived value from ZTC
        if "vertrouwelijkheidaanduiding" not in validated_data:
            zaaktype = validated_data["zaaktype"]
            validated_data["vertrouwelijkheidaanduiding"] = (
                zaaktype.vertrouwelijkheidaanduiding
            )

        # set by the ZaakViewSet via create and get_serializer_context
        if generated_identificatie := self.context["generated_identificatie"]:
            validated_data.update(
                {
                    "identificatie_ptr": generated_identificatie,
                    "identificatie": generated_identificatie.identificatie,
                }
            )

        zaaktype = validated_data["zaaktype"]
        startdatum = validated_data["startdatum"]

        if (
            not validated_data.get("einddatum_gepland")
            and zaaktype.servicenorm_behandeling
        ):
            validated_data["einddatum_gepland"] = (
                startdatum + zaaktype.servicenorm_behandeling
            )

        if (
            not validated_data.get("uiterlijke_einddatum_afdoening")
            and zaaktype.doorlooptijd_behandeling
        ):
            validated_data["uiterlijke_einddatum_afdoening"] = (
                startdatum + zaaktype.doorlooptijd_behandeling
            )

        gerelateerde_zaken = validated_data.pop("gerelateerde_zaken", None)

        # the nested relations, and the relations to other zaken, would each invalidate
        # the ETags of the zaken they affect on their own
        with batched_invalidation(savepoint=False):
            obj = super().create(validated_data)
            if gerelateerde_zaken:
                self._set_gerelateerde_zaken(obj, gerelateerde_zaken, created=True)

        # ⚡️ - a just created zaak cannot have a result, so we can avoid this DB query
        # by caching it as absent. Assigning None to a reverse one-to-one descriptor
        # clears its cache instead.
        type(obj).resultaat.related.set_cached_value(obj, None)
        # ⚡️ - avoid status query for just created zaak
        obj.current_status_uuid = None
        # ⚡️ - a just created zaak cannot have incoming relations yet
        obj.__dict__.setdefault("_prefetched_objects_cache", {})[
            "inkomende_relevante_zaken"
        ] = RelevanteZaakRelatie.objects.none()

        # ⚡️ - on create, we _know_ that there are no existing relations yet (i.e.
        # objects that are related TO the zaak being created), so we can avoid doing
        # the queries to look up related objects for serialization by doing a .none()
        # query. kenmerken & relevant_andere_zaken can be written as inline resources,
        # so we can't guarantee these would be empty
        empty_relation_fields = (
            "eigenschappen",
            "deelzaken",
        )
        for field in empty_relation_fields:
            # point to the .none() queryset for output serialization
            self.fields[field].source_attrs.append("none")

        return obj

    def update(self, instance: Zaak, validated_data: dict) -> Zaak:
        gerelateerde_zaken = validated_data.pop("gerelateerde_zaken", None)

        with batched_invalidation(savepoint=False):
            instance = super().update(instance, validated_data)
            if gerelateerde_zaken is not None:
                self._set_gerelateerde_zaken(instance, gerelateerde_zaken)

        return instance

    @staticmethod
    def _set_gerelateerde_zaken(
        zaak: Zaak, gerelateerde_zaken: list[dict], created: bool = False
    ) -> None:
        """
        Make the outgoing relations of ``zaak`` match ``gerelateerde_zaken``.

        Relations that are unchanged are kept, others are removed or created. Duplicate
        relations in ``gerelateerde_zaken`` are only created once.

        :param created: whether ``zaak`` was just created, and has no relations yet
        """

        wanted = {}
        for data in gerelateerde_zaken:
            relatie = {
                "url": data["url"],
                "aard_relatie": data["aard_relatie"],
                "overige_relatie": data.get("overige_relatie", ""),
                "toelichting": data.get("toelichting", ""),
            }
            wanted.setdefault(_zaak_relatie_key(relatie), relatie)

        existing_relaties = (
            RelevanteZaakRelatie.objects.none()
            if created
            else RelevanteZaakRelatie.objects.filter(zaak=zaak).select_related(
                "_relevant_zaak_base_url"
            )
        )
        to_delete = []
        for existing in existing_relaties:
            key = _zaak_relatie_key(existing)
            if key in wanted:
                del wanted[key]
            else:
                to_delete.append(existing.pk)

        if to_delete:
            RelevanteZaakRelatie.objects.filter(pk__in=to_delete).delete()
        for relatie in wanted.values():
            RelevanteZaakRelatie.objects.create(zaak=zaak, **relatie)

        # the relations may have been prefetched before they were changed
        getattr(zaak, "_prefetched_objects_cache", {}).pop(
            "relevante_andere_zaken", None
        )


class ZaakSubSerializer(SubSerializerMixin, ZaakSerializer):
    pass


class ZaakOpschortingSerializer(ReadOnlyMixin, ZaakSerializer):
    opschorting = OpschortingSerializer(
        required=True,
        allow_null=True,
        help_text=_(
            "Gegevens omtrent het tijdelijk opschorten van de behandeling van de ZAAK"
        ),
    )

    writable_fields = {"opschorting"}


class ZaakVerlengingSerializer(ReadOnlyMixin, ZaakSerializer):
    verlenging = VerlengingSerializer(
        required=True,
        allow_null=True,
        help_text=_(
            "Gegevens omtrent het verlengen van de doorlooptijd van de behandeling van de ZAAK"
        ),
    )

    writable_fields = {"verlenging"}


class ZaakOpschortingSubSerializer(SubSerializerMixin, ZaakOpschortingSerializer):
    pass


class ZaakVerlengingSubSerializer(SubSerializerMixin, ZaakVerlengingSerializer):
    pass


class GeoWithinSerializer(serializers.Serializer):
    within = GeometryField(required=False)


@extend_schema_field(
    zoek_fields_schema(
        example=[
            "url",
            "uuid",
            "identificatie",
            "bronorganisatie",
            {
                "zaaktype": [
                    "identificatie",
                    "omschrijving",
                    {"catalogus": ["domein"]},
                ],
                "status": [{"statustype": "volgnummer"}, "datumStatusGezet"],
                "resultaat": ["*"],
                "zaakinformatieobjecten": [
                    {
                        "informatieobject": [
                            "inhoud",
                            "bestandsnaam",
                            "bestandsomvang",
                        ]
                    }
                ],
                "processobject": ["identificatie"],
            },
        ]
    )
)
class ZaakZoekFieldsSerializer(ZoekFieldsSerializer):
    parent_serializer_class = ZaakSerializer


class ZaakZoekSerializer(serializers.Serializer):
    fields = ZaakZoekFieldsSerializer(
        required=False,
        help_text=_(
            "De elementen (fields) die worden teruggegeven in de response"
            " conform het expand-mechanisme. Het voorbeeld geeft aan hoe het werkt."
            ' Hierin betekent "*" dat alle elementen van een resource worden teruggegeven.'
            "\n\nVoor gerelateerde resources uit de Catalogi API is `catalogi.lezen` nodig;"
            " voor informatieobjecten uit de Documenten API is `documenten.lezen` nodig."
            '\n\n**Let op:** Het gebruik van het "fields" en "expand" element is'
            " mutual exclusive. Of je gebruikt de één of de ander maar nooit te gelijk."
        ),
    )
    zaakgeometrie = GeoWithinSerializer(required=False)
    uuid__in = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        help_text=_("Array of unieke resource identifiers (UUID4)"),
    )
    zaaktype__in = serializers.ListField(
        child=FKOrServiceUrlField(),
        required=False,
        help_text=_("Array van zaaktypen."),
    )
    zaaktype__not_in = serializers.ListField(
        child=FKOrServiceUrlField(),
        required=False,
        help_text=mark_experimental("Array van zaaktypen."),
    )

    class Meta:
        model = Zaak


POSTPONABLE_AFLEIDINGSWIJZES = {
    Afleidingswijze.vervaldatum_besluit,
    Afleidingswijze.eigenschap,
    Afleidingswijze.ander_datumkenmerk,
    Afleidingswijze.zaakobject,
}


class StatusSerializer(serializers.HyperlinkedModelSerializer):
    inclusion_serializers = {
        "zaak": "openzaak.components.zaken.api.serializers.ZaakSerializer",
        "zaak.zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "statustype": "openzaak.components.catalogi.api.serializers.StatusTypeSerializer",
        "gezetdoor": "openzaak.components.zaken.api.serializers.RolSerializer",
        "gezetdoor.roltype": "openzaak.components.catalogi.api.serializers.RolTypeSerializer",
        "zaakinformatieobjecten": "openzaak.components.zaken.api.serializers.ZaakInformatieObjectSerializer",
        "zaakinformatieobjecten.informatieobject": "openzaak.components.documenten.api.serializers.EnkelvoudigInformatieObjectSerializer",
    }

    class Meta:
        model = Status
        fields = (
            "url",
            "uuid",
            "zaak",
            "statustype",
            "datum_status_gezet",
            "statustoelichting",
            "indicatie_laatst_gezette_status",
            "gezetdoor",
            "zaakinformatieobjecten",
        )
        validators = [
            UniqueTogetherValidator(
                queryset=Status.objects.all(),
                fields=("zaak", "datum_status_gezet"),
            ),
            CorrectZaaktypeValidator("statustype"),
            EndStatusIOsUnlockedValidator(),
            EndStatusIOsIndicatieGebruiksrechtValidator(),
            EndStatusDeelZakenValidator(),
            DeelzaakReopenValidator(),
            StatusRolValidator(),
            ZaakArchiefStatusValidator(),
        ]
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "datum_status_gezet": {"validators": [DateNotInFutureValidator()]},
            "statustype": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator("StatusType", settings.ZTC_API_STANDARD),
                ],
            },
            "indicatie_laatst_gezette_status": {
                "read_only": True,
                "help_text": _(
                    "Het gegeven is afleidbaar uit de historie van de attribuutsoort Datum "
                    "status gezet van van alle statussen bij de desbetreffende zaak."
                ),
            },
            "gezetdoor": {"lookup_field": "uuid"},
            "zaakinformatieobjecten": {
                "lookup_field": "uuid",
                "read_only": True,
                "many": True,
                "help_text": _("URL-referenties naar ZAAKINFORMATIEOBJECTen."),
            },
        }

    def to_internal_value(self, data: dict) -> dict:
        """
        Convert the data to native Python objects.

        This runs before self.validate(...) is called.
        """
        attrs = super().to_internal_value(data)

        statustype = attrs["statustype"]

        if isinstance(statustype, ProxyMixin):
            attrs["__is_eindstatus"] = statustype._initial_data["is_eindstatus"]
        else:
            attrs["__is_eindstatus"] = statustype.is_eindstatus()
        return attrs

    def validate(self, attrs):
        validated_attrs = super().validate(attrs)

        if not validated_attrs.get("__is_eindstatus"):
            self.context["brondatum_calculator"] = None
            return validated_attrs

        zaak = validated_attrs["zaak"]

        afleidingswijze = (
            zaak.resultaat.resultaattype.brondatum_archiefprocedure_afleidingswijze
            if hasattr(zaak, "resultaat")
            else None
        )

        if zaak.hoofdzaak and afleidingswijze == Afleidingswijze.hoofdzaak:
            self.context["brondatum_calculator"] = None
            return validated_attrs

        brondatum_calculator = BrondatumCalculator(
            zaak, validated_attrs["datum_status_gezet"]
        )

        try:
            archiefactiedatum = brondatum_calculator.calculate()

        except Resultaat.DoesNotExist as exc:
            raise serializers.ValidationError(
                exc.args[0],
                code="resultaat-does-not-exist",
            )

        except DetermineProcessEndDateException as exc:
            raise serializers.ValidationError(
                exc.args[0],
                code="archiefactiedatum-error",
            )

        if archiefactiedatum is None:
            if afleidingswijze in POSTPONABLE_AFLEIDINGSWIJZES:
                logger.info(
                    "calculating_archiving_parameters_postponed",
                    reason="missing-brondatum",
                    zaak_uuid=str(zaak.uuid),
                    afleidingswijze=str(afleidingswijze),
                )
                brondatum_calculator = None

            elif (
                brondatum_calculator.get_archiefnominatie()
                == Archiefnominatie.blijvend_bewaren
            ):
                brondatum_calculator = None

            else:
                raise serializers.ValidationError(
                    _("De archiefactiedatum kon niet worden bepaald."),
                    code="archiefactiedatum-error",
                )
            # validate that all deelzaken have a result
        if zaak.deelzaken.filter(resultaat__isnull=True).exists():
            raise serializers.ValidationError(code="deelzaak-resultaat-does-not-exist")
            # nasty to pass state around...
        self.context["brondatum_calculator"] = brondatum_calculator
        return validated_attrs

    def create(self, validated_data):
        """
        Perform additional business logic

        Ideally, this would be encapsulated in some utilities for a clear in-output
        system, but for now we need to put a bandage on it.

        NOTE: avoid doing queries outside of the transaction block - we want
        everything or nothing to succeed and no limbo states.
        """
        zaak = validated_data["zaak"]
        _zaak_fields_changed = ["einddatum"]

        is_eindstatus = validated_data.pop("__is_eindstatus")
        brondatum_calculator = self.context.pop("brondatum_calculator", None)

        # are we re-opening the case?
        is_reopening = zaak.einddatum and not is_eindstatus

        # if the eindstatus is being set, we need to calculate some more things:
        # 1. zaak.einddatum, which may be relevant for archiving purposes
        # 2. zaak.archiefactiedatum, if not explicitly filled in
        if is_eindstatus:
            # zaak.einddatum is date, but status.datum_status_gezet is a datetime with tz support
            # during validation step 'datum_status_gezet' was already converted to the
            # default timezone (UTC).
            # We want to take into consideration the client timezone before saving 'zaak.einddatum',
            # therefore we convert 'datum_status_gezet' back to the client timezone before taking its
            # date part.
            local_datum_status_gezet = parse_datetime(
                self.initial_data["datum_status_gezet"]
            )
            zaak.einddatum = local_datum_status_gezet.date()
        else:
            zaak.einddatum = None

        afleidingswijze_deelzaak = (
            zaak.hoofdzaak
            and hasattr(zaak, "resultaat")
            and zaak.resultaat.resultaattype.brondatum_archiefprocedure_afleidingswijze
            == Afleidingswijze.hoofdzaak
        )

        if not afleidingswijze_deelzaak:
            if is_eindstatus:
                # in case of eindstatus - retrieve archive parameters from resultaattype
                archiving_data = calculate_archiving_data(
                    zaak,
                    datum_status_gezet=validated_data["datum_status_gezet"],
                )

                # Archiving: apply calculated archive fields
                for field, value in archiving_data.items():
                    setattr(zaak, field, value)

                _zaak_fields_changed.extend(archiving_data.keys())

            elif is_reopening:
                # reset archiving fields when reopening a zaak
                zaak.archiefnominatie = None
                zaak.archiefactiedatum = None
                zaak.startdatum_bewaartermijn = None
                _zaak_fields_changed.extend(
                    [
                        "archiefnominatie",
                        "archiefactiedatum",
                        "startdatum_bewaartermijn",
                    ]
                )

        with transaction.atomic():
            obj = super().create(validated_data)

            # Save updated information on the ZAAK
            zaak.save(update_fields=list(set(_zaak_fields_changed)))

            # Update deelzaken only if hoofdzaak changed to or from it's eind status.
            if (is_eindstatus or is_reopening) and zaak.deelzaken.exists():
                brondatum = (
                    brondatum_calculator.brondatum
                    if is_eindstatus and brondatum_calculator
                    else None
                )

                self.update_deelzaken(zaak.is_closed, zaak.deelzaken, brondatum)

        return obj

    def update_deelzaken(self, hoofdzaak_closed: bool, qs, brondatum: date | None):
        """
        Updates archiefactiedatum & startdatum_bewaartermijn.

        Archiefnominatie is based on the resulttype and is set when the deelzaak itself is closed.
        """
        self._update_deelzaken_with_internal_catalogi(
            hoofdzaak_closed,
            qs.filter(_zaaktype__isnull=False),
            brondatum,
        )
        self._update_deelzaken_with_external_catalogi(
            hoofdzaak_closed,
            qs.filter(_zaaktype_relative_url__isnull=False),
            brondatum,
        )

    def _update_deelzaken_with_internal_catalogi(
        self, hoofdzaak_closed: bool, qs, brondatum: date | None
    ):
        resultaat_qs = Resultaat.objects.filter(zaak_id=OuterRef("pk"))

        resultaattype_archiefactietermijn = resultaat_qs.annotate(
            archief_termijn_duration=Cast(
                "_resultaattype__archiefactietermijn", DurationField()
            )
        ).values("archief_termijn_duration")[:1]

        resultaattype_archiefnominatie = resultaat_qs.values(
            "_resultaattype__archiefnominatie"
        )[:1]

        qs = qs.annotate(
            termijn=Subquery(
                resultaattype_archiefactietermijn, output_field=DurationField()
            ),
            resultaattype_archiefnominatie=Subquery(
                resultaattype_archiefnominatie, output_field=CharField()
            ),
            computed_archiefactiedatum=ExpressionWrapper(
                Value(brondatum, DateField()) + F("termijn"),
                output_field=DateField(),
            ),
        )

        invalidating_update(
            qs.filter(
                resultaat___resultaattype__brondatum_archiefprocedure_afleidingswijze=Afleidingswijze.hoofdzaak
            ),
            # If the hoofdzaak is closed with `blijvend_bewaren`, the brondatum will be
            # empty, but the `archiefnominatie` still has to be set for deelzaken
            archiefnominatie=F("resultaattype_archiefnominatie")
            if hoofdzaak_closed
            else None,
            archiefactiedatum=F("computed_archiefactiedatum") if brondatum else None,
            startdatum_bewaartermijn=brondatum,
        )

    @batched_invalidation(savepoint=False)
    def _update_deelzaken_with_external_catalogi(
        self, hoofdzaak_closed: bool, qs, brondatum: date | None
    ):
        for deelzaak in qs.iterator():
            resultaattype = deelzaak.resultaat.resultaattype

            if (
                resultaattype.brondatum_archiefprocedure_afleidingswijze
                == Afleidingswijze.hoofdzaak
            ):
                deelzaak.archiefactiedatum = (
                    brondatum + resultaattype.archiefactietermijn
                    if brondatum
                    else brondatum
                )
                deelzaak.startdatum_bewaartermijn = brondatum
                # If the hoofdzaak is closed with `blijvend_bewaren`, the brondatum will be
                # empty, but the `archiefnominatie` still has to be set for deelzaken
                deelzaak.archiefnominatie = (
                    resultaattype.archiefnominatie if hoofdzaak_closed else None
                )
                deelzaak.save(
                    update_fields=[
                        "archiefnominatie",
                        "archiefactiedatum",
                        "startdatum_bewaartermijn",
                    ]
                )


class StatusSubSerializer(SubSerializerMixin, StatusSerializer):
    class Meta(StatusSerializer.Meta):
        read_only_fields = ("zaak",)


class SubStatusSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = SubStatus
        fields = (
            "url",
            "uuid",
            "zaak",
            "status",
            "omschrijving",
            "tijdstip",
            "doelgroep",
        )
        validators = [StatusBelongsToZaakValidator()]
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "status": {"lookup_field": "uuid", "required": False},
            "tijdstip": {"validators": [DateNotInFutureValidator()]},
        }

    def validate(self, data):
        status = data.get("status")
        zaak = data.get("zaak")

        if status is None:
            from openzaak.components.zaken.models import Status

            if not Status.objects.filter(zaak=zaak).exists():
                raise serializers.ValidationError(
                    {
                        "status": (
                            "No status was provided and the case has no associated status. "
                            "A substatus can only be created if there is at least one status."
                        )
                    }
                )

        return data

    def create(self, validated_data):
        """
        Set status if not explicitly passed
        """
        zaak = validated_data["zaak"]
        status = validated_data.get("status")

        if not status:
            # FIXME for some reason, `zaak.status_set` is not ordered by
            # `-datum_status_gezet` here
            validated_data["status"] = zaak.status_set.order_by(
                "-datum_status_gezet"
            ).first()

        obj = super().create(validated_data)
        return obj


class ZaakInformatieObjectSerializer(serializers.HyperlinkedModelSerializer):
    inclusion_serializers = {
        "zaak": "openzaak.components.zaken.api.serializers.ZaakSerializer",
        "zaak.zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "status": "openzaak.components.zaken.api.serializers.StatusSerializer",
        "status.statustype": "openzaak.components.catalogi.api.serializers.StatusTypeSerializer",
        "status.gezetdoor": "openzaak.components.zaken.api.serializers.RolSerializer",
        "informatieobject": "openzaak.components.documenten.api.serializers.EnkelvoudigInformatieObjectSerializer",
    }

    aard_relatie_weergave = serializers.ChoiceField(
        source="get_aard_relatie_display",
        read_only=True,
        choices=[(force_str(value), key) for key, value in RelatieAarden.choices],
    )
    informatieobject = EnkelvoudigInformatieObjectField(
        validators=[
            LooseFkIsImmutableValidator(instance_path="canonical"),
            LooseFkResourceValidator(
                "EnkelvoudigInformatieObject", settings.DRC_API_STANDARD
            ),
        ],
        max_length=1000,
        help_text=get_help_text("zaken.ZaakInformatieObject", "informatieobject"),
    )

    class Meta:
        model = ZaakInformatieObject
        fields = (
            "url",
            "uuid",
            "informatieobject",
            "zaak",
            "aard_relatie_weergave",
            "titel",
            "beschrijving",
            "registratiedatum",
            "vernietigingsdatum",
            "status",
        )
        validators = [
            UniqueTogetherValidator(
                queryset=ZaakInformatieObject.objects.all(),
                fields=["zaak", "informatieobject"],
            ),
            ObjecttypeInformatieobjecttypeRelationValidator(),
            ZaakArchiefStatusValidator(),
        ]
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid", "validators": [IsImmutableValidator()]},
            "status": {"lookup_field": "uuid"},
        }

    def create(self, validated_data):
        # a batch, as the ZIO's signals save its zaak too: see
        # zaak_related_resource_trigger_zaak_gemuteerd
        with batched_invalidation():
            zio = super().create(validated_data)

        # we now expect to be in autocommit mode, i.e. - the transaction before has been
        # committed to the database as well. This makes it so that the remote DRC can
        # actually retrieve this ZIO we just created, to validate that we did indeed
        # create the relation information on our end.
        # XXX: would be nice to change the standard to rely on notifications for this
        # sync-machinery

        # Can't actually make the assertion because tests run in atomic transactions
        # assert (
        #     transaction.get_autocommit()
        # ), "Expected to be in autocommit mode at this point"

        # local FK - nothing to do -> our signals create the OIO
        if zio.informatieobject.pk:
            return zio

        # we know that we got valid URLs in the initial data
        io_url = self.initial_data["informatieobject"]
        zaak_url = self.initial_data["zaak"]

        # manual transaction management - documents API checks that the ZIO
        # exists, so that transaction must be committed.
        # If it fails in any other way, we need to handle that by rolling back
        # the ZIO creation.
        try:
            response = create_remote_oio(io_url, zaak_url)
        except Exception:
            with batched_invalidation():
                zio.delete()
            logger.exception(
                "Could not create remote relation due to an unexpected error"
            )
            raise serializers.ValidationError(
                {
                    "informatieobject": _(
                        "Could not create remote relation due to an unexpected error"
                    )
                },
                code="pending-relations",
            )
        else:
            zio._objectinformatieobject_url = response["url"]
            with batched_invalidation():
                zio.save(update_fields=["_objectinformatieobject_url"])

        return zio


class ZaakInformatieObjectSubSerializer(
    SubSerializerMixin, ZaakInformatieObjectSerializer
):
    informatieobject = EnkelvoudigInformatieObjectField(
        max_length=1000,
        help_text=get_help_text("zaken.ZaakInformatieObject", "informatieobject"),
        required=False,
        read_only=True,
    )


class ZaakInformatieObjectSubZaakSerializer(
    SubSerializerMixin, ZaakInformatieObjectSerializer
):
    class Meta(ZaakInformatieObjectSerializer.Meta):
        read_only_fields = ("zaak",)


class ZaakEigenschapSerializer(NestedHyperlinkedModelSerializer):
    parent_lookup_kwargs = {"zaak_uuid": "zaak__uuid"}
    zaak = CachedHyperlinkedRelatedField(
        queryset=Zaak.objects.all(),
        view_name="zaak-detail",
        lookup_field="uuid",
        validators=[IsImmutableValidator()],
    )

    class Meta:
        model = ZaakEigenschap
        fields = ("url", "uuid", "zaak", "eigenschap", "naam", "waarde")
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "naam": {"source": "_naam", "read_only": True},
            "eigenschap": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator("Eigenschap", settings.ZTC_API_STANDARD),
                    LooseFkIsImmutableValidator(),
                ],
            },
        }
        validators = [
            CorrectZaaktypeValidator("eigenschap"),
            ZaakArchiefStatusValidator(),
            ZaakEigenschapValueValidator(),
        ]

    def validate(self, attrs):
        super().validate(attrs)

        # assign _naam only when creating zaak eigenschap
        if not self.instance:
            eigenschap = attrs["eigenschap"]
            attrs["_naam"] = eigenschap.eigenschapnaam

        return attrs


class KlantContactSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = KlantContact
        fields = (
            "url",
            "uuid",
            "zaak",
            "identificatie",
            "datumtijd",
            "kanaal",
            "onderwerp",
            "toelichting",
        )
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "identificatie": {"required": False},
            "zaak": {"lookup_field": "uuid"},
            "datumtijd": {"validators": [DateNotInFutureValidator()]},
        }


class ContactPersoonRolSerializer(GegevensGroepSerializer):
    class Meta:
        model = Rol
        gegevensgroep = "contactpersoon_rol"


class RolSerializer(PolymorphicSerializer):
    inclusion_serializers = {
        "zaak": "openzaak.components.zaken.api.serializers.ZaakSerializer",
        "zaak.zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "roltype": "openzaak.components.catalogi.api.serializers.RolTypeSerializer",
        "statussen": "openzaak.components.zaken.api.serializers.StatusSerializer",
        "statussen.statustype": "openzaak.components.catalogi.api.serializers.StatusTypeSerializer",
    }

    discriminator = Discriminator(
        discriminator_field="betrokkene_type",
        mapping={
            RolTypes.natuurlijk_persoon: RolNatuurlijkPersoonSerializer(),
            RolTypes.niet_natuurlijk_persoon: RolNietNatuurlijkPersoonSerializer(),
            RolTypes.vestiging: RolVestigingSerializer(),
            RolTypes.organisatorische_eenheid: RolOrganisatorischeEenheidSerializer(),
            RolTypes.medewerker: RolMedewerkerSerializer(),
        },
        same_model=False,
    )
    contactpersoon_rol = ContactPersoonRolSerializer(
        allow_null=True,
        required=False,
        help_text=_(
            "De gegevens van de persoon die anderen desgevraagd in contact brengt "
            "met medewerkers van de BETROKKENE, een NIET-NATUURLIJK PERSOON of "
            "VESTIGING zijnde, of met BETROKKENE zelf, een NATUURLIJK PERSOON zijnde "
            ", vanuit het belang van BETROKKENE in haar ROL bij een ZAAK."
        ),
    )

    class Meta:
        model = Rol
        fields = (
            "url",
            "uuid",
            "zaak",
            "betrokkene",
            "betrokkene_type",
            "afwijkende_naam_betrokkene",
            "roltype",
            "omschrijving",
            "omschrijving_generiek",
            "roltoelichting",
            "registratiedatum",
            "indicatie_machtiging",
            "contactpersoon_rol",
            "statussen",
            "begin_geldigheid",
            "einde_geldigheid",
        )
        validators = [
            RolOccurenceValidator(RolOmschrijving.initiator, max_amount=1),
            RolOccurenceValidator(RolOmschrijving.zaakcoordinator, max_amount=1),
            CorrectZaaktypeValidator("roltype"),
            ZaakArchiefStatusValidator(),
            RolIndicatieMachtigingValidator(),
        ]
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "betrokkene": {"required": False},
            "roltype": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator("RolType", settings.ZTC_API_STANDARD),
                    LooseFkIsImmutableValidator(),
                ],
                "help_text": get_help_text("zaken.Rol", "roltype"),
            },
            "statussen": {
                "lookup_field": "uuid",
                "read_only": True,
                "help_text": _(
                    "De BETROKKENE die in zijn/haar ROL in een ZAAK heeft geregistreerd "
                    "dat STATUSsen in die ZAAK bereikt zijn."
                ),
            },
            "betrokkene_type": {
                "help_text": "Betrokkene type `vestiging` is **DEPRECATED**."
            },
        }

    def get_fields(self):
        fields = super().get_fields()

        value_display_mapping = add_choice_values_help_text(IndicatieMachtiging)
        fields["indicatie_machtiging"].help_text += f"\n\n{value_display_mapping}"

        value_display_mapping = add_choice_values_help_text(RolTypes)
        fields["betrokkene_type"].help_text += f"\n\n{value_display_mapping}"

        value_display_mapping = add_choice_values_help_text(RolOmschrijving)
        fields["omschrijving_generiek"].help_text += f"\n\n{value_display_mapping}"

        return fields

    def validate(self, attrs):
        validated_attrs = super().validate(attrs)
        betrokkene = validated_attrs.get("betrokkene", None)
        betrokkene_identificatie = validated_attrs.get("betrokkene_identificatie", None)

        if not betrokkene and not betrokkene_identificatie:
            raise serializers.ValidationError(
                _("betrokkene or betrokkeneIdentificatie must be provided"),
                code="invalid-betrokkene",
            )

        if (begin_geldigheid := validated_attrs.get("begin_geldigheid")) and (
            einde_geldigheid := validated_attrs.get("einde_geldigheid")
        ):
            if einde_geldigheid < begin_geldigheid:
                raise serializers.ValidationError(
                    {
                        "einde_geldigheid": _(
                            "`eindeGeldigheid` date cannot be before `beginGeldigheid` date"
                        )
                    },
                    code="einde-geldigheid-before-begin-geldigheid",
                )

        return validated_attrs

    @transaction.atomic
    def create(self, validated_data):
        group_data = validated_data.pop("betrokkene_identificatie", None)
        contactpersoon_rol = validated_data.pop("contactpersoon_rol", None)

        rol = super().create(validated_data)

        discriminated_serializer = self.discriminator.mapping[
            validated_data["betrokkene_type"]
        ]
        assert isinstance(discriminated_serializer, serializers.ModelSerializer)

        if group_data:
            serializer = discriminated_serializer.fields["betrokkene_identificatie"]
            group_data["rol"] = rol
            serializer.create(group_data)

        if contactpersoon_rol:
            rol.contactpersoon_rol = contactpersoon_rol
            rol.save()

        return rol

    @transaction.atomic
    def update(self, instance, validated_data):
        group_data = validated_data.pop("betrokkene_identificatie", None)
        contactpersoon_rol = validated_data.pop("contactpersoon_rol", None)

        # delete the existing betrokkene_identificatie instance
        if not instance.betrokkene:
            instance.betrokkene_identificatie.delete()

        rol = super().update(instance, validated_data)

        discriminated_serializer = self.discriminator.mapping[
            validated_data["betrokkene_type"]
        ]
        assert isinstance(discriminated_serializer, serializers.ModelSerializer)

        # recreate betrokkene_identificatie
        if group_data:
            serializer = discriminated_serializer.fields["betrokkene_identificatie"]
            group_data["rol"] = rol
            serializer.create(group_data)

        if contactpersoon_rol:
            rol.contactpersoon_rol = contactpersoon_rol
            rol.save()

        return rol


class RolSubSerializer(SubSerializerMixin, RolSerializer):
    # TODO https://github.com/maykinmedia/commonground-api-common/issues/119
    # See ZaakObjectSubSerializer
    discriminator = RolSerializer.discriminator

    class Meta(RolSerializer.Meta):
        read_only_fields = ("zaak",)


class RolUpdateSubSerializer(RolSubSerializer):
    discriminator = RolSerializer.discriminator

    class Meta(RolSubSerializer.Meta):
        extra_kwargs = {
            **RolSubSerializer.Meta.extra_kwargs,
            "uuid": {"required": False},
        }


class ResultaatSerializer(serializers.HyperlinkedModelSerializer):
    inclusion_serializers = {
        "zaak": "openzaak.components.zaken.api.serializers.ZaakSerializer",
        "zaak.zaaktype": "openzaak.components.catalogi.api.serializers.ZaakTypeSerializer",
        "resultaattype": "openzaak.components.catalogi.api.serializers.ResultaatTypeSerializer",
    }

    class Meta:
        model = Resultaat
        fields = ("url", "uuid", "zaak", "resultaattype", "toelichting")
        validators = [
            CorrectZaaktypeValidator("resultaattype"),
            ZaakArchiefStatusValidator(),
        ]
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "resultaattype": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator(
                        "ResultaatType", settings.ZTC_API_STANDARD
                    ),
                    LooseFkIsImmutableValidator(),
                ],
            },
        }


class ResultaatSubSerializer(SubSerializerMixin, ResultaatSerializer):
    class Meta(ResultaatSerializer.Meta):
        read_only_fields = ("zaak",)


class ZaakBesluitSerializer(NestedHyperlinkedModelSerializer):
    """
    Serializer the reverse relation between Besluit-Zaak.
    """

    inclusion_serializers = {
        "besluit": "openzaak.components.besluiten.api.serializers.BesluitSerializer",
    }

    parent_lookup_kwargs = {"zaak_uuid": "zaak__uuid"}

    class Meta:
        model = ZaakBesluit
        fields = ("url", "uuid", "besluit")
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "besluit": {
                "lookup_field": "uuid",
                "max_length": 1000,
                "min_length": 1,
                "validators": [
                    LooseFkResourceValidator("Besluit", settings.BRC_API_STANDARD),
                ],
            },
        }
        validator = [ZaakArchiefStatusValidator()]

    def create(self, validated_data):
        validated_data["zaak"] = self.context["parent_object"]
        return super().create(validated_data)


class ZaakContactMomentSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = ZaakContactMoment
        fields = ("url", "uuid", "zaak", "contactmoment")
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "contactmoment": {
                "validators": [
                    ResourceValidator(
                        "ContactMoment", settings.CMC_API_STANDARD, get_auth=get_auth
                    )
                ]
            },
        }
        validators = [ZaakArchiefStatusValidator()]

    def create(self, validated_data):
        with transaction.atomic():
            zaakcontactmoment = super().create(validated_data)

        # we now expect to be in autocommit mode, i.e. - the transaction before has been
        # committed to the database as well. This makes it so that the remote
        # Contactmomenten API can actually retrieve this ZaakContactmomenten we just
        # created, to validate that we did indeed create the relation information on our
        # end.

        # we know that we got valid URLs in the initial data
        contactmoment_url = self.initial_data["contactmoment"]
        zaak_url = self.initial_data["zaak"]

        # manual transaction management - contactmomenten API checks that the
        # ZaakContactMoment exists, so that transaction must be committed.
        # If it fails in any other way, we need to handle that by rolling back
        # the ZaakContactMoment creation.
        try:
            response = create_remote_objectcontactmoment(contactmoment_url, zaak_url)
        except Exception:
            zaakcontactmoment.delete()
            logger.exception(
                "Could not create remote relation due to an unexpected error"
            )
            raise serializers.ValidationError(
                {
                    "contactmoment": _(
                        "Could not create remote relation due to an unexpected error"
                    )
                },
                code="pending-relations",
            )
        else:
            zaakcontactmoment._objectcontactmoment = response["url"]
            zaakcontactmoment.save()

        return zaakcontactmoment


class ZaakVerzoekSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = ZaakVerzoek
        fields = ("url", "uuid", "zaak", "verzoek")
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "uuid": {"read_only": True},
            "zaak": {"lookup_field": "uuid"},
            "verzoek": {"validators": [verzoek_validator]},
        }
        validators = [ZaakArchiefStatusValidator()]

    def create(self, validated_data):
        with transaction.atomic():
            zaakverzoek = super().create(validated_data)

        # we now expect to be in autocommit mode, i.e. - the transaction before has been
        # committed to the database as well. This makes it so that the remote
        # Verzoeken API can actually retrieve this ZaakVerzoek we just
        # created, to validate that we did indeed create the relation information on our
        # end.

        # we know that we got valid URLs in the initial data
        verzoek_url = self.initial_data["verzoek"]
        zaak_url = self.initial_data["zaak"]

        # manual transaction management - verzoeken API checks that the
        # ZaakVerzoek exists, so that transaction must be committed.
        # If it fails in any other way, we need to handle that by rolling back
        # the ZaakVerzoek creation.
        try:
            response = create_remote_objectverzoek(verzoek_url, zaak_url)
        except Exception:
            zaakverzoek.delete()
            logger.exception(
                "Could not create remote relation due to an unexpected error"
            )
            raise serializers.ValidationError(
                {
                    "verzoek": _(
                        "Could not create remote relation due to an unexpected error"
                    )
                },
                code="pending-relations",
            )
        else:
            zaakverzoek._objectverzoek = response["url"]
            zaakverzoek.save()

        return zaakverzoek


class ZaakNotitieSerializer(
    serializers.HyperlinkedModelSerializer, NotitieSerializerMixin
):
    gerelateerd_aan = CachedHyperlinkedRelatedField(
        queryset=Zaak.objects.all(),
        lookup_field="uuid",
        view_name="zaak-detail",
        help_text=_("URL-referentie naar een ZAAK."),
    )

    class Meta(NotitieSerializerMixin.Meta):
        model = ZaakNotitie
        fields = fields = ("url",) + NotitieSerializerMixin.Meta.fields
        extra_kwargs = {
            "url": {"lookup_field": "uuid"},
            "gerelateerd_aan": {"lookup_field": "uuid"},
        }

    def update(self, instance, validated_data):
        if instance.status != NotitieStatus.CONCEPT:
            raise serializers.ValidationError(
                {"status": _("Notitie can only be modified when status is `concept`.")},
                code="invalid",
            )
        return super().update(instance, validated_data)


class ZaakRegistrerenSerializer(ConvenienceSerializer):
    zaak = ZaakSubSerializer()
    rollen = RolSubSerializer(many=True)
    zaakinformatieobjecten = ZaakInformatieObjectSubZaakSerializer(
        many=True, required=False
    )
    zaakobjecten = ZaakObjectSubSerializer(many=True, required=False)
    status = StatusSubSerializer()

    def _get_zaak_context(self, data):
        context = {"generated_identificatie": None}

        if not data.get("identificatie") and data.get("bronorganisatie"):
            with transaction.atomic():
                serializer = GenerateZaakIdentificatieSerializer(data=data)
                serializer.is_valid(raise_exception=True)
                context["generated_identificatie"] = serializer.save()

        return context

    @transaction.atomic
    def create(self, validated_data):
        zaak_serializer = ZaakSerializer(
            data=self.initial_data["zaak"],
            context=self._get_zaak_context(validated_data["zaak"]) | self.context,
        )
        zaak_serializer.is_valid()
        self._handle_errors(zaak=zaak_serializer.errors)
        zaak = zaak_serializer.save()

        zaak_data = {"zaak": zaak.get_absolute_api_url(request=self.context["request"])}

        status_serializer = StatusSerializer(
            data=self.initial_data.get("status") | zaak_data, context=self.context
        )
        status_serializer.is_valid()
        self._handle_errors(status=status_serializer.errors)
        status = status_serializer.save()

        rollen = []
        for i, rol in enumerate(self.initial_data.get("rollen") or []):
            rol_serializer = RolSerializer(data=rol | zaak_data, context=self.context)
            rol_serializer.is_valid()
            self._handle_errors(index=i, rollen=rol_serializer.errors)
            rollen.append(rol_serializer.save())

        zios = []
        for i, zio in enumerate(self.initial_data.get("zaakinformatieobjecten") or []):
            zio_serializer = ZaakInformatieObjectSerializer(
                data=zio | zaak_data, context=self.context
            )
            zio_serializer.is_valid()
            self._handle_errors(index=i, zaakinformatieobjecten=zio_serializer.errors)
            zios.append(zio_serializer.save())

        zaakobjecten = []
        for i, zaakobject in enumerate(self.initial_data.get("zaakobjecten") or []):
            zaakobject_serializer = ZaakObjectSerializer(
                data=zaakobject | zaak_data, context=self.context
            )
            zaakobject_serializer.is_valid()
            self._handle_errors(index=i, zaakobjecten=zaakobject_serializer.errors)
            zaakobjecten.append(zaakobject_serializer.save())

        # statusSerializer changes zaak fields when closing or reopening
        zaak.refresh_from_db()

        return {
            "zaak": zaak,
            "rollen": rollen,
            "zaakinformatieobjecten": zios,
            "zaakobjecten": zaakobjecten,
            "status": status,
        }


class ZaakOpschortenSerializer(ConvenienceSerializer):
    zaak = ZaakOpschortingSubSerializer()
    status = StatusSubSerializer()

    @transaction.atomic
    def update(self, instance, validated_data):
        """
        instance is zaak only
        """

        zaak_serializer = ZaakOpschortingSerializer(
            instance=instance,
            data=self.initial_data.get("zaak"),
            context=self.context,
        )
        zaak_serializer.is_valid()

        zaak_data = {
            "zaak": instance.get_absolute_api_url(request=self.context["request"])
        }

        status_serializer = StatusSerializer(
            data=self.initial_data.get("status") | zaak_data, context=self.context
        )
        status_serializer.validators.append(EndStatusNotAllowedOnEndpointValidator())
        status_serializer.is_valid()

        self._handle_errors(
            zaak=zaak_serializer.errors, status=status_serializer.errors
        )

        zaak = zaak_serializer.save()
        status = status_serializer.save()

        # statusSerializer changes zaak fields when closing or reopening
        zaak.refresh_from_db()

        return {
            "zaak": zaak,
            "status": status,
        }


class ZaakAfsluitenSerializer(ConvenienceSerializer):
    zaak = ZaakSubSerializer(required=True, partial=True)
    resultaat = ResultaatSubSerializer(required=True)
    status = StatusSubSerializer(required=True)

    @transaction.atomic
    def update(self, instance, validated_data):
        """
        instance is zaak only
        """

        zaak_serializer = ZaakSerializer(
            instance=instance,
            data=self.initial_data.get("zaak", {}),
            partial=True,
            context=self.context,
        )
        zaak_serializer.is_valid()
        self._handle_errors(zaak=zaak_serializer.errors)
        zaak = zaak_serializer.save()

        zaak_data = {"zaak": zaak.get_absolute_api_url(request=self.context["request"])}

        resultaat_serializer = ResultaatSerializer(
            data=self.initial_data.get("resultaat") | zaak_data, context=self.context
        )
        resultaat_serializer.is_valid()
        self._handle_errors(resultaat=resultaat_serializer.errors)
        resultaat = resultaat_serializer.save()

        status_serializer = StatusSerializer(
            data=self.initial_data.get("status") | zaak_data, context=self.context
        )
        status_serializer.validators.append(EndStatusRequiredValidator())
        status_serializer.is_valid()
        self._handle_errors(status=status_serializer.errors)
        status = status_serializer.save()

        # statusSerializer changes zaak fields when closing or reopening
        zaak.refresh_from_db()

        return {
            "zaak": zaak,
            "resultaat": resultaat,
            "status": status,
        }


class ZaakBijwerkenSerializer(ConvenienceSerializer):
    zaak = ZaakSubSerializer(required=False, partial=True)
    rollen = RolUpdateSubSerializer(many=True, required=False)
    status = StatusSubSerializer()

    def validate_rollen(self, rollen):
        errors = {}
        existing_uuids = set(self.instance.rol_set.values_list("uuid", flat=True))
        seen_uuids = set()

        for i, rol in enumerate(rollen):
            uuid = rol.get("uuid")

            if uuid is None:
                continue
            else:
                uuid = UUID(hex=uuid)

            if uuid in existing_uuids:
                if uuid in seen_uuids:
                    errors[f"{i}.uuid"] = ErrorDetail(
                        _("Dubbel uuid: {}.").format(uuid), code="duplicate"
                    )
                seen_uuids.add(uuid)
            else:
                try:
                    Rol.objects.get(uuid=uuid)
                    errors[f"{i}.uuid"] = ErrorDetail(
                        _("uuid {} is niet onderdeel van de zaak.").format(uuid),
                        code="missing-relation",
                    )
                except Rol.DoesNotExist:
                    errors[f"{i}.uuid"] = ErrorDetail(
                        _("uuid {} bestaat niet.").format(uuid), code="does-not-exist"
                    )
        if errors:
            raise serializers.ValidationError(errors)

    @transaction.atomic
    def update(self, instance, validated_data):
        """
        instance is zaak only
        """

        zaak_serializer = ZaakSerializer(
            instance=instance,
            data=self.initial_data.get("zaak", {}),
            partial=True,
            context=self.context,
        )
        zaak_serializer.is_valid()
        self._handle_errors(zaak=zaak_serializer.errors)
        zaak = zaak_serializer.save()

        zaak_data = {"zaak": zaak.get_absolute_api_url(request=self.context["request"])}

        status_serializer = StatusSerializer(
            data=self.initial_data.get("status") | zaak_data, context=self.context
        )
        status_serializer.validators.append(EndStatusNotAllowedOnEndpointValidator())
        status_serializer.is_valid()
        self._handle_errors(status=status_serializer.errors)
        status = status_serializer.save()

        rollen = []
        if self.initial_data.get("rollen") is not None:
            existing_rol_uuids = set(zaak.rol_set.values_list("uuid", flat=True))
            for i, rol in enumerate(self.initial_data.get("rollen")):
                rol_uuid = rol.pop("uuid", None)

                if rol_uuid is None:
                    rol_serializer = RolSerializer(
                        data=rol | zaak_data, context=self.context
                    )
                else:
                    existing_rol = Rol.objects.get(uuid=rol_uuid)
                    rol_serializer = RolSerializer(
                        data=rol | zaak_data,
                        context=self.context,
                        instance=existing_rol,
                    )
                    existing_rol_uuids.remove(existing_rol.uuid)

                rol_serializer.is_valid()
                self._handle_errors(index=i, rollen=rol_serializer.errors)
                rollen.append(rol_serializer.save())

            zaak.rol_set.filter(uuid__in=existing_rol_uuids).delete()

        # statusSerializer changes zaak fields when closing or reopening
        zaak.refresh_from_db()

        return {
            "zaak": zaak,
            "rollen": rollen,
            "status": status,
        }


class ZaakVerlengenSerializer(ConvenienceSerializer):
    zaak = ZaakVerlengingSubSerializer()
    status = StatusSubSerializer()

    @transaction.atomic
    def update(self, instance, validated_data):
        """
        instance is zaak only
        """

        zaak_serializer = ZaakVerlengingSerializer(
            instance=instance,
            data=self.initial_data.get("zaak"),
            context=self.context,
        )
        zaak_serializer.is_valid()

        zaak_data = {
            "zaak": instance.get_absolute_api_url(request=self.context["request"])
        }

        status_serializer = StatusSerializer(
            data=self.initial_data.get("status") | zaak_data, context=self.context
        )
        status_serializer.validators.append(EndStatusNotAllowedOnEndpointValidator())
        status_serializer.is_valid()

        self._handle_errors(
            zaak=zaak_serializer.errors, status=status_serializer.errors
        )

        zaak = zaak_serializer.save()
        status = status_serializer.save()

        # statusSerializer changes zaak fields when closing or reopening
        zaak.refresh_from_db()

        return {
            "zaak": zaak,
            "status": status,
        }
