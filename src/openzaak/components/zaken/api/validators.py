# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
import json
import re
from datetime import date, datetime, timedelta
from typing import Iterable, Optional

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models
from django.db.models import F, IntegerField, Max, OuterRef, Subquery
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

import jsonschema
import structlog
from django_loose_fk.virtual_models import ProxyMixin
from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail
from rest_framework.fields import get_error_detail
from vng_api_common.constants import Archiefstatus
from vng_api_common.validators import (
    UniekeIdentificatieValidator as _UniekeIdentificatieValidator,
    URLValidator,
)

from openzaak.components.catalogi.constants import FormaatChoices
from openzaak.components.documenten.constants import Statussen
from openzaak.components.documenten.models import (
    EnkelvoudigInformatieObject,
    EnkelvoudigInformatieObjectCanonical,
)
from openzaak.utils.auth import get_auth
from openzaak.utils.jq_wrappers import (
    JQExecutionError,
    JQInvalidExpressionError,
    get_first_jq_result,
)
from openzaak.utils.jsonschema_validators import validate_zaakdetail
from openzaak.utils.middleware import add_x_warning
from openzaak.utils.serializers import get_from_serializer_data_or_instance
from openzaak.utils.typing import JSONObject

from ...catalogi.models import StatusType, ZaakType
from ..constants import AardZaakRelatie, IndicatieMachtiging
from ..models import Status, Zaak
from .exceptions import ZaakClosed

logger = structlog.stdlib.get_logger(__name__)


class RolOccurenceValidator:
    """
    Validate that max x occurences of a field occur for a related object.

    Should be applied to the serializer class, not to an individual field
    """

    message = _("There are already {num} `{value}` occurences")
    requires_context = True

    def __init__(self, omschrijving_generiek: str, max_amount: int = 1):
        self.omschrijving_generiek = omschrijving_generiek
        self.max_amount = max_amount

    def __call__(self, attrs, serializer):
        instance = getattr(serializer, "instance", None)
        roltype = attrs["roltype"]

        attrs["omschrijving"] = roltype.omschrijving
        attrs["omschrijving_generiek"] = roltype.omschrijving_generiek

        if attrs["omschrijving_generiek"] != self.omschrijving_generiek:
            return

        is_noop_update = (
            instance and instance.omschrijving_generiek == self.omschrijving_generiek
        )
        if is_noop_update:
            return

        existing = (
            attrs["zaak"]
            .rol_set.filter(omschrijving_generiek=self.omschrijving_generiek)
            .count()
        )

        if existing >= self.max_amount:
            message = self.message.format(
                num=existing, value=self.omschrijving_generiek
            )
            raise serializers.ValidationError(
                {"roltype": message}, code="max-occurences"
            )


class UniekeIdentificatieValidator(_UniekeIdentificatieValidator):
    """
    Valideer dat de combinatie van bronorganisatie en zaak uniek is.
    """

    message = _(
        "Deze identificatie ({identificatie}) bestaat al voor deze bronorganisatie"
    )

    def __init__(self):
        super().__init__("bronorganisatie", "identificatie")


class NotSelfValidator:
    code = "self-forbidden"
    message = _("The '{field_name}' may not be a self-reference")
    requires_context = True

    def __call__(self, obj: models.Model, serializer_field):
        instance = getattr(serializer_field.root, "instance", None)
        if instance == obj:
            message = self.message.format(field_name=serializer_field.field_name)
            raise serializers.ValidationError(message, code=self.code)


class HoofdzaakValidator:
    code = "deelzaak-als-hoofdzaak"
    message = _("Deelzaken van deelzaken wordt niet ondersteund.")

    def __call__(self, obj: models.Model):
        if obj.hoofdzaak_id is not None:
            raise serializers.ValidationError(self.message, code=self.code)


class HoofdZaaktypeRelationValidator:
    code = "invalid-deelzaaktype"
    message = _("Zaaktype niet vastgelegd in deelzaaktypen van hoofdzaak.zaaktype")
    requires_context = True

    def __call__(self, attrs, serializer):
        hoofdzaak = get_from_serializer_data_or_instance("hoofdzaak", attrs, serializer)
        zaaktype = get_from_serializer_data_or_instance("zaaktype", attrs, serializer)

        # keys may be missing because of earlier validation
        if not hoofdzaak or not zaaktype:
            return

        if zaaktype not in hoofdzaak.zaaktype.deelzaaktypen.all():
            raise serializers.ValidationError(
                {"hoofdzaak": self.message}, code=self.code
            )


class DateNotInFutureValidator:
    code = "date-in-future"
    message = _("Deze datum mag niet in de toekomst zijn")

    def __call__(self, value):
        now = timezone.now() + timedelta(seconds=settings.TIME_LEEWAY)

        if type(value) is date:  # noqa - datetime is subclass of date
            now = now.date()

        if value > now:
            raise serializers.ValidationError(self.message, code=self.code)


class ZaakArchiveIOsArchivedValidator:
    """
    On archival of a zaak, validate that the related documents are archived.
    """

    requires_context = True

    def __call__(self, attrs: dict, serializer: serializers.Serializer):
        instance: Optional[Zaak] = serializer.instance

        default_archiefstatus = (
            instance.archiefstatus if instance else Archiefstatus.nog_te_archiveren
        )
        archiefstatus = attrs.get("archiefstatus", default_archiefstatus)

        # no archiving status set -> nothing to do
        if archiefstatus == Archiefstatus.nog_te_archiveren:
            return

        # create of a zaak, there is no existing data to validate
        if instance is None:
            return

        documents_not_archived_error = serializers.ValidationError(
            {
                "archiefstatus": _(
                    "Er zijn gerelateerde informatieobjecten waarvan de `status` nog niet gelijk is aan "
                    "`gearchiveerd`. Dit is een voorwaarde voor het zetten van de `archiefstatus` "
                    "op een andere waarde dan `nog_te_archiveren`."
                ),
            },
            code="documents-not-archived",
        )

        self.validate_local_eios_archived(attrs, instance, documents_not_archived_error)
        self.validate_remote_eios_archived(
            attrs, instance, documents_not_archived_error
        )
        self.validate_extra_attributes(attrs, instance)

    def validate_local_eios_archived(
        self, attrs: dict, instance: Optional[Zaak], error: serializers.ValidationError
    ):
        # TODO: check remote ZIO.informatieobject
        # search for related informatieobjects with status != 'gearchiveerd'
        canonical_ids = instance.zaakinformatieobject_set.values("_informatieobject_id")
        io_ids = (
            EnkelvoudigInformatieObjectCanonical.objects.filter(
                id__in=Subquery(canonical_ids)
            )
            .annotate(last=Max("enkelvoudiginformatieobject"))
            .values("last")
        )

        if (
            EnkelvoudigInformatieObject.objects.filter(id__in=Subquery(io_ids))
            .exclude(status=Statussen.gearchiveerd)
            .exists()
        ):
            raise error

    def validate_remote_eios_archived(
        self, attrs: dict, instance: Optional[Zaak], error: serializers.ValidationError
    ):
        remote_zios = instance.zaakinformatieobject_set.filter(
            _informatieobject_base_url__isnull=False
        )
        # This is a very naive approach to load all the remote objects - it happens
        # sequentially, while futures.concurrent _could_ be used. Let's see first
        # how performance is in this setup. Because we're looping and exiting as
        # soon as an error condition is found, we can reduce unnecessary network
        # calls.
        for zio in remote_zios:
            if zio.informatieobject.status != Statussen.gearchiveerd:
                raise error

    def validate_extra_attributes(self, attrs: dict, instance: Optional[Zaak]):
        for attr in ["archiefnominatie", "archiefactiedatum"]:
            if not attrs.get(attr, getattr(instance, attr) if instance else None):
                raise serializers.ValidationError(
                    {
                        attr: _(
                            "Moet van een waarde voorzien zijn als de 'Archiefstatus' een waarde heeft anders dan "
                            f"'{Archiefstatus.nog_te_archiveren}'."
                        )
                    },
                    code=f"{attr}-not-set",
                )


class EndStatusIOsUnlockedValidator:
    """
    Validate that related InformatieObjects are unlocked when the end status is
    being set.

    The serializer sets the __is_eindstatus attribute in the data dict as
    part of the ``to_internal_value`` method.
    """

    code = "informatieobject-locked"
    message = (
        "Er zijn gerelateerde informatieobjecten die nog gelocked zijn."
        "Deze informatieobjecten moet eerst unlocked worden voordat de zaak afgesloten kan worden."
    )

    def __call__(self, attrs: dict):
        if not attrs.get("__is_eindstatus"):
            return

        zaak = attrs.get("zaak")
        # earlier validation failed possibly
        if not zaak:
            return

        local_zios = zaak.zaakinformatieobject_set.filter(
            _informatieobject__isnull=False,
        )
        if local_zios.exclude(_informatieobject__lock="").exists():
            raise serializers.ValidationError(self.message, code=self.code)

        remote_zios = zaak.zaakinformatieobject_set.filter(
            _informatieobject_base_url__isnull=False
        )
        for zio in remote_zios:
            if zio.informatieobject.locked:
                raise serializers.ValidationError(self.message, code=self.code)


class EndStatusNotAllowedOnEndpointValidator:
    code = "eindstatus-not-allowed"
    message = _("Het is niet toegestaan om een zaak te sluiten via deze endpoint")

    def __call__(self, attrs: dict):
        if attrs.get("__is_eindstatus"):
            raise serializers.ValidationError(self.message, code=self.code)


class EndStatusRequiredValidator:
    code = "eindstatus-required"
    message = _("De status moet een eindstatus zijn voor deze actie.")

    def __call__(self, attrs: dict):
        if not attrs.get("__is_eindstatus"):
            raise serializers.ValidationError(self.message, code=self.code)


class DeelzaakReopenValidator:
    """
    Validate that the hoofdzaak is not closed  when a deelzaak is reopened.
    """

    code = "hoofdzaak-closed"
    message = _(
        "Een deelzaak kan alleen worden heropend als de hoofzaak niet afgesloten is."
    )

    def __call__(self, attrs: dict):
        if attrs.get("__is_eindstatus"):
            return

        zaak = attrs.get("zaak")
        if not zaak or not zaak.hoofdzaak or not zaak.hoofdzaak.current_status:
            return

        if zaak.hoofdzaak.current_status.statustype.is_eindstatus():
            raise serializers.ValidationError(self.message, code=self.code)


class EndStatusDeelZakenValidator:
    """
    Validate that related deelzaken are closed when trying to close a hoofdzaak
    (by setting the eindstatus on that zaak)

    The serializer sets the __is_eindstatus attribute in the data dict as
    part of the ``to_internal_value`` method.
    """

    code = "deelzaken-not-closed"
    message = _(
        "Er zijn gerelateerde deelzaken die nog niet afgesloten zijn. "
        "Deze deelzaken moeten eerst afgesloten worden voordat de zaak afgesloten kan worden."
    )

    def __call__(self, attrs: dict):
        if not attrs.get("__is_eindstatus"):
            return

        zaak = attrs.get("zaak")
        # earlier validation failed possibly
        if not zaak or not zaak.deelzaken.exists():
            return

        self.check_status_exists(zaak.deelzaken)
        self.check_internal_status_types(zaak.deelzaken.filter(_zaaktype__isnull=False))
        self.check_external_status_types(
            zaak.deelzaken.filter(_zaaktype_relative_url__isnull=False)
        )

    def check_status_exists(self, qs):
        if qs.filter(status__isnull=True).exists():
            raise serializers.ValidationError(self.message, code=self.code)

    def check_internal_status_types(self, qs):
        eind_statustypevolgnummer = (
            StatusType.objects.filter(zaaktype=OuterRef("_zaaktype"))
            .order_by("-statustypevolgnummer")
            .values("statustypevolgnummer")[:1]
        )

        current_status_volgnummer = (
            Status.objects.filter(zaak=OuterRef("pk"))
            .order_by("-datum_status_gezet")
            .select_related("statustype")
            .values("_statustype__statustypevolgnummer")[:1]
        )

        qs = qs.annotate(
            eind_statustype_max=Subquery(
                eind_statustypevolgnummer, output_field=IntegerField()
            ),
            current_status_volgnummer=Subquery(
                current_status_volgnummer, output_field=IntegerField()
            ),
        ).exclude(current_status_volgnummer=F("eind_statustype_max"))

        if qs.exists():
            raise serializers.ValidationError(self.message, code=self.code)

    def check_external_status_types(self, qs):
        for deelzaak in qs.iterator():
            if not deelzaak.current_status.statustype._initial_data["is_eindstatus"]:
                raise serializers.ValidationError(self.message, code=self.code)


class EndStatusIOsIndicatieGebruiksrechtValidator:
    """
    Validate that related InformatieObjects have ``indicatieGebruiksrecht`` set
    when the end status is being set.

    The serializer sets the __is_eindstatus attribute in the data dict as
    part of the ``to_internal_value`` method.
    """

    code = "indicatiegebruiksrecht-unset"
    message = (
        "Er zijn gerelateerde informatieobjecten waarvoor `indicatieGebruiksrecht` nog niet "
        "gespecifieerd is. Je moet deze zetten voor je de zaak kan afsluiten."
    )

    def __call__(self, attrs: dict):
        if not attrs.get("__is_eindstatus"):
            return

        zaak = attrs.get("zaak")
        # earlier validation failed possibly
        if not zaak:
            return

        self.validate_local_eios_indicatie_set(zaak)
        self.validate_remote_eios_indicatie_set(zaak)

    def validate_local_eios_indicatie_set(self, zaak: Zaak):
        canonical_ids = zaak.zaakinformatieobject_set.values("_informatieobject_id")
        io_ids = (
            EnkelvoudigInformatieObjectCanonical.objects.filter(
                id__in=Subquery(canonical_ids)
            )
            .annotate(last=Max("enkelvoudiginformatieobject"))
            .values("last")
        )

        if (
            EnkelvoudigInformatieObject.objects.filter(id__in=Subquery(io_ids))
            .filter(indicatie_gebruiksrecht__isnull=True)
            .exists()
        ):
            raise serializers.ValidationError(self.message, self.code)

    def validate_remote_eios_indicatie_set(self, zaak: Zaak):
        remote_zios = zaak.zaakinformatieobject_set.filter(
            _informatieobject_base_url__isnull=False
        )
        for zio in remote_zios:
            if zio.informatieobject.indicatie_gebruiksrecht is None:
                raise serializers.ValidationError(self.message, self.code)


class EitherFieldRequiredValidator:
    default_message = _("One of %(fields)s must be provided")
    default_code = "invalid"
    requires_context = True

    def __init__(
        self,
        fields: Iterable[str],
        message: str = "",
        code: str = "",
        skip_for_updates=False,
    ):
        self.fields = fields
        self.message = (message or self.default_message) % {"fields": ", ".join(fields)}
        self.code = code or self.default_code
        self.skip_for_updates = skip_for_updates

    def __call__(self, attrs: dict, serializer):
        if self.skip_for_updates and serializer.instance:
            return

        values = [attrs.get(field) for field in self.fields]
        if not any(values):
            raise serializers.ValidationError(self.message, code=self.code)


class ObjectTypeOverigeDefinitieValidator:
    code = "invalid"

    def __call__(self, attrs: dict):
        object_type_overige_definitie: Optional[dict] = attrs.get(
            "object_type_overige_definitie"
        )
        object_url: str = attrs.get("object", "")

        if not object_type_overige_definitie:
            return

        # object type overige definitie can only be used with object URL reference
        if object_type_overige_definitie and not object_url:
            raise serializers.ValidationError(
                {
                    "object_url": _(
                        "Indien je `objectTypeOverigeDefinitie` gebruikt, dan moet je "
                        "een OBJECT url opgeven."
                    )
                },
                code="required",
            )

        if attrs.get("object_identificatie"):
            logger.warning("use_object_url_instead_of_object_identificatie")
            attrs["object_identificatie"] = None

        # now validate the schema
        url_validator = URLValidator(get_auth=get_auth)

        response = url_validator(object_type_overige_definitie["url"])
        try:
            response.json()
            object_type = response.content
        except json.JSONDecodeError:
            raise serializers.ValidationError(
                {
                    "objectTypeOverigeDefinitie.url": _(
                        "The endpoint did not return valid JSON."
                    )
                },
                code="invalid",
            )

        try:
            json_schema_definition = get_first_jq_result(
                object_type_overige_definitie["schema"], object_type
            )
        except (JQInvalidExpressionError, JQExecutionError):
            logger.exception("object_type_overige_could_not_execute_jq_expression")
            raise serializers.ValidationError(
                {
                    "objectTypeOverigeDefinitie.schema": _(
                        "An error occurred while executing the jq expression."
                    )
                },
                code="invalid",
            )

        if not json_schema_definition:
            raise serializers.ValidationError(
                {
                    "objectTypeOverigeDefinitie.schema": _(
                        "No schema was found at the specified path."
                    )
                },
                code="invalid",
            )

        # validate the object
        object_response = url_validator(object_url)
        try:
            object_response.json()
            object_resource = object_response.content
        except json.JSONDecodeError:
            raise serializers.ValidationError(
                {"object": _("The endpoint did not return valid JSON.")}, code="invalid"
            )

        try:
            object_data = get_first_jq_result(
                object_type_overige_definitie["object_data"], object_resource
            )
        except (JQInvalidExpressionError, JQExecutionError):
            logger.exception("object_type_overige_could_not_execute_jq_expression")
            raise serializers.ValidationError(
                {
                    "objectTypeOverigeDefinitie.objectData": _(
                        "An error occurred while executing the jq expression."
                    )
                },
                code="invalid",
            )

        if object_data is None:
            raise serializers.ValidationError(
                {
                    "objectTypeOverigeDefinitie.objectData": _(
                        "No data was found at the specified path."
                    )
                },
                code="invalid",
            )

        # validate the schema
        try:
            jsonschema.validate(instance=object_data, schema=json_schema_definition)
        except jsonschema.ValidationError:
            raise serializers.ValidationError(
                {"object": _("The object data does not match the specified schema.")},
                code="invalid-schema",
            )


class StatusRolValidator:
    code = "zaak-mismatch"
    message = _("De 'gezetdoor' rol hoort niet bij het zaak.")

    def __call__(self, attrs):
        gezetdoor = attrs.get("gezetdoor")
        zaak = attrs.get("zaak")
        if not gezetdoor:
            return

        if gezetdoor.zaak != zaak:
            raise serializers.ValidationError(self.message, code=self.code)


class ZaakArchiefStatusValidator:
    code = "zaak-archiefstatus-invalid"
    message = _(
        "De huidige zaak archiefstatus staat dit request niet toe. "
        "Archiefstatus moet gelijk zijn aan 'nog_te_archiveren'"
    )
    requires_context = True

    def __call__(self, attrs, serializer):
        zaak = get_from_serializer_data_or_instance("zaak", attrs, serializer)

        if not zaak:
            return

        if zaak.archiefstatus != Archiefstatus.nog_te_archiveren:
            raise serializers.ValidationError(self.message, code=self.code)


def match_eigenschap_specificatie(spec, value: str) -> bool:
    """
    validate value against eigenschap.specificatie
    moved to the separate function to reuse for admin validation
    """
    # enum
    if spec.waardenverzameling:
        return value in spec.waardenverzameling

    if spec.formaat == FormaatChoices.tekst:
        return len(value) <= int(spec.lengte)

    if spec.formaat == FormaatChoices.getal:
        whole_length = spec.lengte.split(",")[0]
        regex = rf"\d{{0,{whole_length}}}"
        if "," in spec.lengte:
            fractional_length = spec.lengte.split(",")[-1]
            regex += rf",?\d{{0,{fractional_length}}}"

        match = re.fullmatch(regex, value)
        return bool(match)

    if spec.formaat == FormaatChoices.datum:
        # according ZGW standard datum should be in 'jjjjmmdd' format
        try:
            datetime.strptime(value, "%Y%m%d")
        except ValueError:
            return False
        else:
            return True

    if spec.formaat == FormaatChoices.datum_tijd:
        # according ZGW standard datum/tijd should be in 'jjjjmmdduummss' format
        try:
            datetime.strptime(value, "%Y%m%d%H%M%S")
        except ValueError:
            return False
        else:
            return True

    return True


class ZaakEigenschapValueValidator:
    code = "waarde-incorrect-format"
    message = _(
        "The 'waarde' value doesn't match the related eigenschap.specificatie '{spec}'"
    )
    requires_context = True

    def __call__(self, attrs, serializer):
        eigenschap = get_from_serializer_data_or_instance(
            "eigenschap", attrs, serializer
        )
        waarde = get_from_serializer_data_or_instance("waarde", attrs, serializer)

        if not eigenschap or not waarde:
            return

        spec = eigenschap.specificatie_van_eigenschap
        if not spec:
            return

        if match_eigenschap_specificatie(spec, waarde):
            return

        message = self.message.format(spec=spec)
        # strict mode: reject the zaakeigenschap
        if settings.ZAAK_EIGENSCHAP_WAARDE_VALIDATION:
            raise serializers.ValidationError(message, code=self.code)

        # standard (Zaken API 1.7): save the zaakeigenschap and warn the client
        add_x_warning(serializer.context["request"], message)


class AuthContextMandateValidator:
    code = "required"
    message = _("The mandate context is required when a representee is specified.")

    def __call__(self, attrs: dict):
        if attrs.get("representee") and not attrs.get("mandate"):
            raise serializers.ValidationError(
                {"mandate": ErrorDetail(self.message, code=self.code)}
            )


class RolIndicatieMachtigingValidator:
    code = "indicatie-machtiging-invalid"
    message = _(
        "`indicatieMachtiging` must be set to 'gemachtigde' when a representee is specified"
    )

    def __call__(self, attrs: dict):
        indicatie_machtiging = attrs.get("indicatie_machtiging")
        authenticatie_context = attrs.get("authenticatie_context")

        if not authenticatie_context:
            return

        if (
            authenticatie_context.get("representee")
            and indicatie_machtiging != IndicatieMachtiging.gemachtigde
        ):
            raise serializers.ValidationError(self.message, code=self.code)


class OverigeRelevanteZaakRelatieValidator:
    code = "overigerelatie-required"
    message = _("`overigeRelatie` is verplicht als de relatie aard overig is.")
    requires_context = True

    def __call__(self, attrs, serializer):
        aard_relatie = get_from_serializer_data_or_instance(
            "aard_relatie", attrs, serializer
        )
        overige_relatie = get_from_serializer_data_or_instance(
            "overige_relatie", attrs, serializer
        )

        if aard_relatie == AardZaakRelatie.overig and not overige_relatie:
            raise serializers.ValidationError(
                {"overige_relatie": self.message}, code=self.code
            )


class StatusBelongsToZaakValidator:
    """
    Validate that a given STATUS belongs to a given ZAAK
    """

    code = "zaak-status-mismatch"
    message = "De opgegeven `status` hoort niet bij de opgegeven `zaak`."

    def __call__(self, attrs: dict):
        if not attrs.get("status"):
            # No status passed, use the current status
            return

        status = attrs["status"]
        zaak = attrs["zaak"]

        if status.zaak != zaak:
            raise serializers.ValidationError(self.message, self.code)


class ZaakDetailValidator:
    def __call__(
        self, detail: JSONObject | None, zaak: Zaak | None, zaaktype: ZaakType
    ) -> None:
        # Explicit null deletes the detail, so it is also a write.
        if zaak is not None and zaak.is_closed:
            raise ZaakClosed()

        # Validate zaakdetail from the zaaktype zaakdetailschema
        if detail is not None:
            schema = (
                zaaktype.zaakdetailschema
                if zaaktype and not isinstance(zaaktype, ProxyMixin)
                else None
            )
            try:
                validate_zaakdetail(detail, schema)
            except DjangoValidationError as exc:
                raise serializers.ValidationError(
                    {"zaakdetail": get_error_detail(exc)}
                ) from exc
