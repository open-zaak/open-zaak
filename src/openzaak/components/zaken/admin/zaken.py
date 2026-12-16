# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2022 Dimpact
from django import forms
from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin
from django.db import transaction
from django.db.models import CharField, F, Prefetch
from django.db.models.functions import Concat
from django.utils.translation import gettext_lazy as _

from openzaak.forms.widgets import JSONSuitWidget
from openzaak.utils.admin import (
    AuditTrailAdminMixin,
    EditInlineAdminMixin,
    ListObjectActionsAdminMixin,
    UUIDAdminMixin,
    ZaakDetailDisplayMixin,
    link_to_related_objects,
)
from openzaak.utils.jsonschema_validators import validate_zaakdetail

from ...besluiten.models import Besluit
from ..api.validators import match_eigenschap_specificatie
from ..constants import AardZaakRelatie
from ..models import (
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
    ZaakInformatieObject,
    ZaakNotitie,
    ZaakObject,
    ZaakRelatie,
    ZaakVerzoek,
)
from ..models.zaken import ZaakDetail, ZaakKenmerk
from .betrokkenen import (
    MedewerkerInline,
    NatuurlijkPersoonInline,
    NietNatuurlijkPersoonInline,
    OrganisatorischeEenheidInline,
    VestigingInline,
)
from .objecten import (
    AdresInline,
    BuurtInline,
    GemeenteInline,
    GemeentelijkeOpenbareRuimteInline,
    HuishoudenInline,
    InrichtingselementInline,
    KadastraleOnroerendeZaakInline,
    KunstwerkdeelInline,
    MaatschappelijkeActiviteitInline,
    OpenbareRuimteInline,
    OverigeInline,
    PandInline,
    SpoorbaandeelInline,
    TerreindeelInline,
    TerreinGebouwdObjectInline,
    WaterdeelInline,
    WegdeelInline,
    WijkInline,
    WoonplaatsInline,
    WozDeelobjectInline,
    WozObjectInline,
    WozWaardeInline,
    ZakelijkRechtInline,
)


class StatusForm(forms.ModelForm):
    class Meta:
        model = Status
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_statustype") and not cleaned_data.get(
            "_statustype_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een statustype opgeven: "
                "selecteer een statustype uit de catalogus of vul een externe URL in."
            )

        return cleaned_data


class SubStatusForStatusInline(EditInlineAdminMixin, admin.TabularInline):
    model = SubStatus
    fk_name = "status"
    extra = 0
    fields = ["zaak", "omschrijving", "tijdstip", "doelgroep"]


@admin.register(Status)
class StatusAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ("zaak", "datum_status_gezet")
    list_select_related = ("zaak", "_statustype", "_statustype_base_url")
    list_filter = ("datum_status_gezet",)
    search_fields = (
        "uuid",
        "zaak__identificatie",
        "zaak__uuid",
        "statustoelichting",
    )
    form = StatusForm
    ordering = ("datum_status_gezet",)
    date_hierarchy = "datum_status_gezet"
    raw_id_fields = ("zaak", "_statustype", "_statustype_base_url", "gezetdoor")
    viewset = "openzaak.components.zaken.api.viewsets.StatusViewSet"
    inlines = [SubStatusForStatusInline]


@admin.register(SubStatus)
class SubStatusAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ["zaak", "status"]
    list_select_related = ["zaak", "status"]
    search_fields = (
        "uuid",
        "zaak__identificatie",
        "zaak__uuid",
        "status__uuid",
    )
    raw_id_fields = ["zaak", "status"]
    viewset = "openzaak.components.zaken.api.viewsets.SubStatusViewSet"


@admin.register(ZaakObject)
class ZaakObjectAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ("zaak", "object_type", "object", "relatieomschrijving")
    list_select_related = ("zaak",)
    list_filter = ("object_type",)
    search_fields = (
        "uuid",
        "object",
        "relatieomschrijving",
        "zaak__identificatie",
        "zaak__uuid",
    )
    ordering = ("object_type", "object")
    raw_id_fields = ("zaak", "_zaakobjecttype_base_url", "_zaakobjecttype")
    viewset = "openzaak.components.zaken.api.viewsets.ZaakObjectViewSet"
    inlines = [
        AdresInline,
        BuurtInline,
        GemeenteInline,
        GemeentelijkeOpenbareRuimteInline,
        HuishoudenInline,
        InrichtingselementInline,
        KadastraleOnroerendeZaakInline,
        KunstwerkdeelInline,
        MaatschappelijkeActiviteitInline,
        OpenbareRuimteInline,
        OverigeInline,
        PandInline,
        SpoorbaandeelInline,
        TerreindeelInline,
        TerreinGebouwdObjectInline,
        WaterdeelInline,
        WegdeelInline,
        WijkInline,
        WoonplaatsInline,
        WozDeelobjectInline,
        WozObjectInline,
        WozWaardeInline,
        ZakelijkRechtInline,
        NatuurlijkPersoonInline,
        NietNatuurlijkPersoonInline,
        OrganisatorischeEenheidInline,
        VestigingInline,
        MedewerkerInline,
    ]


@admin.register(KlantContact)
class KlantContactAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ("zaak", "identificatie", "datumtijd", "kanaal")
    list_select_related = ("zaak",)
    list_filter = ("datumtijd",)
    search_fields = (
        "uuid",
        "identificatie",
        "toelichting",
        "kanaal",
        "zaak__identificatie",
        "zaak__uuid",
    )
    date_hierarchy = "datumtijd"
    ordering = ("-identificatie", "datumtijd")
    raw_id_fields = ("zaak",)
    viewset = "openzaak.components.zaken.api.viewsets.KlantContactViewSet"


class ZaakEigenschapForm(forms.ModelForm):
    class Meta:
        model = ZaakEigenschap
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_eigenschap") and not cleaned_data.get(
            "_eigenschap_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een eigenschap opgeven: "
                "selecteer een eigenschap uit de catalogus of vul een externe URL in."
            )

        # for now check waarde only for local eigenschap
        eigenschap = cleaned_data.get("_eigenschap")
        waarde = cleaned_data.get("waarde")

        if not eigenschap or not waarde:
            return cleaned_data

        if not match_eigenschap_specificatie(
            eigenschap.specificatie_van_eigenschap, waarde
        ):
            raise forms.ValidationError(
                _(
                    "The 'waarde' value doesn't match the related eigenschap.specificatie"
                )
            )

        return cleaned_data


@admin.register(ZaakEigenschap)
class ZaakEigenschapAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = (
        "zaak",
        "_eigenschap",
        "_eigenschap_base_url",
        "_eigenschap_relative_url",
        "waarde",
    )
    list_select_related = ("zaak", "_eigenschap", "_eigenschap_base_url")
    list_filter = ("_naam",)
    search_fields = (
        "uuid",
        "_naam",
        "zaak__identificatie",
        "zaak__uuid",
    )
    form = ZaakEigenschapForm
    ordering = (
        "zaak",
        "_eigenschap",
        "_eigenschap_base_url",
        "_eigenschap_relative_url",
    )
    raw_id_fields = ("zaak", "_eigenschap", "_eigenschap_base_url")
    viewset = "openzaak.components.zaken.api.viewsets.ZaakEigenschapViewSet"


class ZaakInformatieObjectForm(forms.ModelForm):
    class Meta:
        model = ZaakInformatieObject
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_informatieobject") and not cleaned_data.get(
            "_informatieobject_base_url"
        ):
            raise forms.ValidationError(
                _(
                    "Je moet een informatieobject opgeven: "
                    "selecteer een informatieobject of vul een externe URL in."
                )
            )

        if canonical := cleaned_data.get("_informatieobject"):
            if canonical.latest_version is None:
                raise forms.ValidationError(_("Het informatieobject heeft geen versie"))

        return cleaned_data

    def _post_clean(self):
        """
        django calls eio __str__ within _post_clean which fails if new object does not have IO set
        clean() did add the error but post clean is done regardless by default
        """
        if self.errors:
            return
        super()._post_clean()


@admin.register(ZaakInformatieObject)
class ZaakInformatieObjectAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = (
        "zaak",
        "_informatieobject",
        "_informatieobject_base_url",
        "_informatieobject_relative_url",
        "registratiedatum",
        "titel",
        "beschrijving",
    )
    list_select_related = (
        "zaak",
        "_informatieobject",
        "_informatieobject_base_url",
        "status",
    )
    list_filter = ("aard_relatie",)
    search_fields = (
        "uuid",
        "zaak__identificatie",
        "zaak__uuid",
        "_informatieobject__enkelvoudiginformatieobject__uuid",
        "_informatieobject__enkelvoudiginformatieobject__identificatie",
        "informatieobject_url",
    )
    form = ZaakInformatieObjectForm
    date_hierarchy = "registratiedatum"
    ordering = (
        "zaak",
        "_informatieobject",
        "_informatieobject_base_url",
        "_informatieobject_relative_url",
    )
    raw_id_fields = (
        "zaak",
        "_informatieobject",
        "_informatieobject_base_url",
        "status",
    )
    viewset = "openzaak.components.zaken.api.viewsets.ZaakInformatieObjectViewSet"

    def get_queryset(self, request):
        """
        annotate queryset with composite url field for search purposes
        """
        queryset = super().get_queryset(request)
        return queryset.annotate(
            informatieobject_url=Concat(
                F("_informatieobject_base_url__api_root"),
                F("_informatieobject_relative_url"),
                output_field=CharField(),
            )
        )


class ResultaatForm(forms.ModelForm):
    class Meta:
        model = Resultaat
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_resultaattype") and not cleaned_data.get(
            "_resultaattype_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een resultaattype opgeven: "
                "selecteer een resultaattype uit de catalogus of vul een externe URL in."
            )

        return cleaned_data


@admin.register(Resultaat)
class ResultaatAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ("zaak", "toelichting")
    list_select_related = ("zaak", "_resultaattype", "_resultaattype_base_url")
    search_fields = (
        "uuid",
        "toelichting",
        "_resultaattype__uuid",
        "resultaattype_url",
        "zaak__identificatie",
        "zaak__uuid",
    )
    form = ResultaatForm
    ordering = ("zaak",)
    raw_id_fields = ("zaak", "_resultaattype", "_resultaattype_base_url")
    viewset = "openzaak.components.zaken.api.viewsets.ResultaatViewSet"

    def get_queryset(self, request):
        """
        annotate queryset with composite url field for search purposes
        """
        queryset = super().get_queryset(request)
        return queryset.annotate(
            resultaattype_url=Concat(
                F("_resultaattype_base_url__api_root"),
                F("_resultaattype_relative_url"),
                output_field=CharField(),
            )
        )


class RolForm(forms.ModelForm):
    class Meta:
        model = Rol
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_roltype") and not cleaned_data.get(
            "_roltype_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een roltype opgeven: "
                "selecteer een roltype uit de catalogus of vul een externe URL in."
            )

        return cleaned_data


@admin.register(Rol)
class RolAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ("zaak", "betrokkene", "betrokkene_type")
    list_select_related = ("zaak", "_roltype", "_roltype_base_url")
    list_filter = ("betrokkene_type", "indicatie_machtiging", "registratiedatum")
    search_fields = (
        "uuid",
        "zaak__identificatie",
        "zaak__uuid",
        "betrokkene",
        "omschrijving",
        "roltoelichting",
    )
    form = RolForm
    date_hierarchy = "registratiedatum"
    ordering = ("registratiedatum", "betrokkene")
    raw_id_fields = ("zaak", "_roltype", "_roltype_base_url")
    viewset = "openzaak.components.zaken.api.viewsets.RolViewSet"
    inlines = [
        NatuurlijkPersoonInline,
        NietNatuurlijkPersoonInline,
        OrganisatorischeEenheidInline,
        VestigingInline,
        MedewerkerInline,
    ]


class RelevanteZaakRelatieForm(forms.ModelForm):
    class Meta:
        model = RelevanteZaakRelatie
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_relevant_zaak") and not cleaned_data.get(
            "_relevant_zaak_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een relevante zaak opgeven: "
                "selecteer een zaak of vul een externe URL in."
            )

        if cleaned_data.get(
            "aard_relatie"
        ) == AardZaakRelatie.overig and not cleaned_data.get("overige_relatie"):
            raise forms.ValidationError(
                "Het veld `overigeRelatie` is verplicht als de relatie aard `overig` is."
            )

        return cleaned_data


class ZaakRelatieForm(forms.ModelForm):
    class Meta:
        model = ZaakRelatie
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_gerelateerde_zaak") and not cleaned_data.get(
            "_gerelateerde_zaak_base_url"
        ):
            raise forms.ValidationError(
                _(
                    "Je moet een gerelateerde zaak opgeven: "
                    "selecteer een zaak of vul een externe URL in."
                )
            )

        return cleaned_data


@admin.register(RelevanteZaakRelatie)
class RelevanteZaakRelatieAdmin(admin.ModelAdmin):
    list_display = (
        "zaak",
        "_relevant_zaak",
        "_relevant_zaak_base_url",
        "_relevant_zaak_relative_url",
        "aard_relatie",
    )
    list_filter = ("aard_relatie",)
    search_fields = (
        "zaak__uuid",
        "zaak__identificatie",
        "_relevant_zaak__uuid",
        "_relevant_zaak__identificatie",
        "relevant_zaak_url",
    )
    form = RelevanteZaakRelatieForm
    ordering = (
        "zaak",
        "_relevant_zaak",
        "_relevant_zaak_base_url",
        "_relevant_zaak_relative_url",
    )
    raw_id_fields = ("zaak", "_relevant_zaak", "_relevant_zaak_base_url")
    list_select_related = ("zaak", "_relevant_zaak", "_relevant_zaak_base_url")

    def get_queryset(self, request):
        """
        annotate queryset with composite url field for search purposes
        """
        queryset = super().get_queryset(request)
        return queryset.annotate(
            relevant_zaak_url=Concat(
                F("_relevant_zaak_base_url__api_root"),
                F("_relevant_zaak_relative_url"),
                output_field=CharField(),
            )
        )


@admin.register(ZaakRelatie)
class ZaakRelatieAdmin(admin.ModelAdmin):
    list_display = (
        "zaak",
        "_gerelateerde_zaak",
        "_gerelateerde_zaak_base_url",
        "_gerelateerde_zaak_relative_url",
    )
    search_fields = (
        "zaak__uuid",
        "zaak__identificatie",
        "_gerelateerde_zaak__uuid",
        "_gerelateerde_zaak__identificatie",
        "relevant_zaak_url",
    )
    form = ZaakRelatieForm
    ordering = (
        "zaak",
        "_gerelateerde_zaak",
        "_gerelateerde_zaak_base_url",
        "_gerelateerde_zaak_relative_url",
    )
    raw_id_fields = ("zaak", "_gerelateerde_zaak", "_gerelateerde_zaak_base_url")
    list_select_related = ("zaak", "_gerelateerde_zaak", "_gerelateerde_zaak_base_url")

    def get_queryset(self, request):
        """
        annotate queryset with composite url field for search purposes
        """
        queryset = super().get_queryset(request)
        return queryset.annotate(
            relevant_zaak_url=Concat(
                F("_gerelateerde_zaak_base_url__api_root"),
                F("_gerelateerde_zaak_relative_url"),
                output_field=CharField(),
            )
        )


class ZaakBesluitForm(forms.ModelForm):
    class Meta:
        model = ZaakBesluit
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_besluit") and not cleaned_data.get(
            "_besluit_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een besluit opgeven: "
                "selecteer een besluit of vul een externe URL in."
            )

        return cleaned_data


@admin.register(ZaakBesluit)
class ZaakBesluitAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    is_nested_action = True

    list_display = ("zaak", "_besluit", "_besluit_base_url", "_besluit_relative_url")
    list_select_related = ("zaak", "_besluit", "_besluit_base_url")
    search_fields = (
        "uuid",
        "zaak__uuid",
        "zaak__identificatie",
        "_besluit__uuid",
        "_besluit__identificatie",
        "besluit_url",
    )
    form = ZaakBesluitForm
    ordering = ("zaak", "_besluit", "_besluit_base_url", "_besluit_relative_url")
    raw_id_fields = ("zaak", "_besluit", "_besluit_base_url")
    viewset = "openzaak.components.zaken.api.viewsets.ZaakBesluitViewSet"

    def get_queryset(self, request):
        """
        annotate queryset with composite url field for search purposes
        """
        queryset = super().get_queryset(request)
        return queryset.annotate(
            besluit_url=Concat(
                F("_besluit_base_url__api_root"),
                F("_besluit_relative_url"),
                output_field=CharField(),
            )
        )

    def delete_model(self, request, obj):
        """
        Deleting the relation also removes the zaak from the (local) besluit,
        because Besluit.zaak is the source of truth for ZaakBesluit.
        """
        with transaction.atomic():
            super().delete_model(request, obj)

            if not obj._besluit_id:
                return

            besluit = Besluit.objects.get(pk=obj._besluit_id)
            if besluit.zaak == obj.zaak:
                besluit.zaak = None
                besluit.save()


@admin.register(ZaakContactMoment)
class ZaakContactMomentAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ["zaak", "contactmoment"]
    list_select_related = ["zaak"]
    search_fields = (
        "uuid",
        "zaak__identificatie",
        "zaak__uuid",
        "contactmoment",
    )
    raw_id_fields = ["zaak"]
    viewset = "openzaak.components.zaken.api.viewsets.ZaakContactMomentViewSet"


@admin.register(ZaakVerzoek)
class ZaakVerzoekAdmin(AuditTrailAdminMixin, UUIDAdminMixin, admin.ModelAdmin):
    list_display = ["zaak", "verzoek"]
    list_select_related = ["zaak"]
    search_fields = (
        "uuid",
        "zaak__identificatie",
        "zaak__uuid",
        "verzoek",
    )
    raw_id_fields = ["zaak"]
    viewset = "openzaak.components.zaken.api.viewsets.ZaakVerzoekViewSet"


@admin.register(ZaakKenmerk)
class ZaakKenmerkAdmin(admin.ModelAdmin):
    list_display = ["zaak", "kenmerk", "bron"]
    list_select_related = ["zaak"]
    search_fields = ("zaak__identificatie", "zaak__uuid", "kenmerk", "bron")
    raw_id_fields = ["zaak"]


@admin.register(ZaakNotitie)
class ZaakNotitieAdmin(admin.ModelAdmin):
    list_display = [
        "onderwerp",
        "notitie_type",
        "status",
        "aanmaakdatum",
    ]
    readonly_fields = ("uuid", "aanmaakdatum", "wijzigingsdatum")
    list_select_related = ["gerelateerd_aan"]
    search_fields = (
        "gerelateerd_aan__identificatie",
        "gerelateerd_aan__uuid",
        "onderwerp",
        "tekst",
    )
    list_filter = (
        "notitie_type",
        "status",
    )
    raw_id_fields = ["gerelateerd_aan"]


class ZaakDetailForm(forms.ModelForm):
    class Meta:
        model = ZaakDetail
        fields = ("zaak", "detail")
        widgets = {"detail": JSONSuitWidget}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Preserve the original value as a fallback for invalid JSON
        if "detail" in self.fields:
            self.fields["detail"].widget.initial = self.initial.get("detail")

    def clean(self):
        cleaned_data = super().clean()
        zaak = cleaned_data.get("zaak")

        if zaak is not None and "detail" in cleaned_data:
            if zaak.is_closed:
                raise forms.ValidationError(
                    _("Het zaakdetail van een afgesloten zaak is alleen-lezen."),
                    code="zaak-closed",
                )
            schema = zaak._zaaktype.zaakdetailschema if zaak._zaaktype else None
            try:
                validate_zaakdetail(cleaned_data["detail"], schema)
            except forms.ValidationError as exc:
                self.add_error("detail", exc)
        return cleaned_data


@admin.register(ZaakDetail)
class ZaakDetailAdmin(ZaakDetailDisplayMixin, admin.ModelAdmin):
    list_display = [
        "zaak",
        "zaak___zaaktype",
        "zaak_is_closed",
    ]
    list_select_related = ["zaak"]
    search_fields = ("zaak__identificatie", "zaak___zaaktype__identificatie")
    raw_id_fields = ["zaak"]
    form = ZaakDetailForm
    actions = None

    def has_change_permission(self, request, obj=None):
        if obj is not None and (obj.zaak.is_closed or not obj.zaak.zaaktype.concept):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and (obj.zaak.is_closed or not obj.zaak.zaaktype.concept):
            return False
        return super().has_delete_permission(request, obj)

    def get_fields(self, request, obj=None):
        if obj is not None and not self.has_change_permission(request, obj):
            return ("zaak", "formatted_detail")
        return ("zaak", "detail")

    @admin.display(boolean=True, description=_("Zaak afgesloten"))
    def zaak_is_closed(self, obj: ZaakDetail) -> bool:
        return obj.zaak.is_closed


# inline classes for Zaak
class StatusInline(EditInlineAdminMixin, admin.TabularInline):
    model = Status
    fields = StatusAdmin.list_display
    fk_name = "zaak"


class SubStatusInline(EditInlineAdminMixin, admin.TabularInline):
    model = SubStatus
    fields = SubStatusAdmin.list_display
    fk_name = "zaak"


class ZaakObjectInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakObject
    fields = ZaakObjectAdmin.list_display
    fk_name = "zaak"


class ZaakEigenschapInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakEigenschap
    fields = ZaakEigenschapAdmin.list_display
    fk_name = "zaak"


class ZaakInformatieObjectInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakInformatieObject
    fields = ZaakInformatieObjectAdmin.list_display
    fk_name = "zaak"


class KlantContactInline(EditInlineAdminMixin, admin.TabularInline):
    model = KlantContact
    fields = KlantContactAdmin.list_display
    fk_name = "zaak"


class RolInline(EditInlineAdminMixin, admin.TabularInline):
    model = Rol
    fields = RolAdmin.list_display
    fk_name = "zaak"


class ResultaatInline(EditInlineAdminMixin, admin.TabularInline):
    model = Resultaat
    fields = ResultaatAdmin.list_display
    fk_name = "zaak"


class RelevanteZaakRelatieInline(EditInlineAdminMixin, admin.TabularInline):
    model = RelevanteZaakRelatie
    fields = RelevanteZaakRelatieAdmin.list_display
    fk_name = "zaak"


class ZaakRelatieInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakRelatie
    fields = ZaakRelatieAdmin.list_display
    fk_name = "zaak"


class ZaakBesluitInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakBesluit
    fields = ZaakBesluitAdmin.list_display
    fk_name = "zaak"


class ZaakContactMomentInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakContactMoment
    fields = ZaakContactMomentAdmin.list_display
    fk_name = "zaak"


class ZaakVerzoekInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakVerzoek
    fields = ZaakVerzoekAdmin.list_display
    fk_name = "zaak"


class ZaakKenmerkInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakKenmerk
    fields = ZaakKenmerkAdmin.list_display
    fk_name = "zaak"


class ZaakNotitieInline(EditInlineAdminMixin, admin.TabularInline):
    model = ZaakNotitie
    fields = ZaakNotitieAdmin.list_display
    fk_name = "gerelateerd_aan"


class ZaakDetailInline(ZaakDetailDisplayMixin, admin.TabularInline):
    model = ZaakDetail
    form = ZaakDetailForm
    verbose_name_plural = _("zaakdetail")
    extra = 1
    max_num = 1
    can_delete = False
    show_change_link = True

    def get_formset(self, request, obj=None, **kwargs):
        kwargs["validate_max"] = True
        return super().get_formset(request, obj, **kwargs)

    @staticmethod
    def _has_saved_detail(obj: Zaak | None) -> bool:
        # A failed inline submission can cache an unsaved detail on the zaak
        detail = getattr(obj, "detail", None)
        return detail is not None and detail.pk is not None

    def has_add_permission(self, request, obj):
        if obj is not None and obj.is_closed:
            return False
        return super().has_add_permission(request, obj) and not self._has_saved_detail(
            obj
        )

    def get_extra(self, request, obj=None, **kwargs):
        return self.extra if self.has_add_permission(request, obj) else 0

    def get_fields(self, request, obj=None):
        if self._has_saved_detail(obj):
            return ("formatted_detail",)
        return ("detail",)


class ZaakForm(forms.ModelForm):
    class Meta:
        model = Zaak
        fields = "__all__"
        exclude = ("_id", "_bronorganisatie", "_identificatie")  # legacy fields

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get("_zaaktype") and not cleaned_data.get(
            "_zaaktype_base_url"
        ):
            raise forms.ValidationError(
                "Je moet een zaaktype opgeven: "
                "selecteer een zaaktype of vul een externe URL in."
            )

        # The existing detail was validated against this zaaktype version's
        # schema and may be invalid for a different zaaktype
        if hasattr(self.instance, "detail") and {
            "_zaaktype",
            "_zaaktype_base_url",
            "_zaaktype_relative_url",
        }.intersection(self.changed_data):
            raise forms.ValidationError(
                _(
                    "Het zaaktype van een zaak met een zaakdetail kan niet worden gewijzigd."
                )
            )

        return cleaned_data


@admin.register(Zaak)
class ZaakAdmin(
    AuditTrailAdminMixin, ListObjectActionsAdminMixin, UUIDAdminMixin, GISModelAdmin
):
    list_display = (
        "identificatie",
        "get_zaaktype",
        "registratiedatum",
        "created_on",
        "startdatum",
        "einddatum",
        "get_status",
        "get_resultaat",
        "archiefstatus",
    )
    list_select_related = ("_zaaktype", "_zaaktype_base_url")
    search_fields = (
        "identificatie",
        "uuid",
        "zaaktype_url",
        "_zaaktype__identificatie",
        "_zaaktype__zaaktype_omschrijving",
        "rol__natuurlijkpersoon__inp_bsn",
        "rol__nietnatuurlijkpersoon__inn_nnp_id",
    )
    readonly_fields = (
        "created_on",
        "laatst_gemuteerd",
        "laatst_geopend",
        "opschorting_eerdere_opschorting",
    )
    form = ZaakForm
    date_hierarchy = "registratiedatum"
    list_filter = ("startdatum", "archiefstatus", "vertrouwelijkheidaanduiding")
    ordering = ("-identificatie", "startdatum")
    inlines = [
        ZaakDetailInline,
        StatusInline,
        SubStatusInline,
        ZaakObjectInline,
        ZaakInformatieObjectInline,
        ZaakContactMomentInline,
        ZaakKenmerkInline,
        ZaakVerzoekInline,
        ZaakEigenschapInline,
        RolInline,
        ResultaatInline,
        RelevanteZaakRelatieInline,
        ZaakRelatieInline,
        ZaakBesluitInline,
        KlantContactInline,
        ZaakNotitieInline,
    ]
    raw_id_fields = ("_zaaktype", "hoofdzaak", "_zaaktype_base_url")
    viewset = "openzaak.components.zaken.api.viewsets.ZaakViewSet"

    @admin.display(description="Zaaktype")
    def get_zaaktype(self, obj) -> str:
        if not obj._zaaktype:
            return ""

        return obj._zaaktype.identificatie

    @admin.display(description="Resultaat")
    def get_resultaat(self, obj) -> str:
        try:
            resultaat = obj.resultaat
            resultaattype = resultaat._resultaattype
            return resultaattype.omschrijving if resultaattype else ""
        except Resultaat.DoesNotExist:
            return ""

    @admin.display(description="Status")
    def get_status(self, obj) -> str:
        status = obj.current_status

        if not status or not status._statustype:
            return ""

        statustype = status._statustype
        return statustype.statustype_omschrijving

    def get_object_actions(self, obj):
        return (
            link_to_related_objects(Status, obj),
            link_to_related_objects(Rol, obj),
            link_to_related_objects(ZaakEigenschap, obj),
            link_to_related_objects(Resultaat, obj),
            link_to_related_objects(ZaakObject, obj),
            link_to_related_objects(ZaakInformatieObject, obj),
            link_to_related_objects(KlantContact, obj),
            link_to_related_objects(ZaakKenmerk, obj),
            link_to_related_objects(ZaakBesluit, obj),
            link_to_related_objects(RelevanteZaakRelatie, obj, rel_field_name="zaak"),
            link_to_related_objects(ZaakNotitie, obj, rel_field_name="gerelateerd_aan"),
        )

    def get_queryset(self, request):
        """
        annotate queryset with composite url field for search purposes
        """
        queryset = super().get_queryset(request)

        status_prefetch = Prefetch(
            "status_set",
            queryset=(
                Status.objects.select_related("_statustype")
                .filter(_statustype__isnull=False)
                .order_by("-datum_status_gezet")
            ),
        )

        resultaat_prefetch = Prefetch(
            "resultaat",
            queryset=(
                Resultaat.objects.select_related("_resultaattype").filter(
                    _resultaattype__isnull=False
                )
            ),
        )

        return (
            queryset.select_related("_zaaktype")
            .prefetch_related(resultaat_prefetch, status_prefetch)
            .annotate(
                zaaktype_url=Concat(
                    F("_zaaktype_base_url__api_root"),
                    F("_zaaktype_relative_url"),
                    output_field=CharField(),
                )
            )
        )
