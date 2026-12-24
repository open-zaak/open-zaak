# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2020 Dimpact
from typing import Optional

from django.db import models
from django.shortcuts import get_object_or_404

from rest_framework import serializers
from rest_framework.response import Response
from vng_api_common.caching import batched_invalidation
from vng_api_common.constants import ComponentTypes
from vng_api_common.viewsets import NestedViewSetMixin

from openzaak.components.zaken.api.scopes import SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN
from openzaak.components.zaken.models import Zaak

from .exceptions import ZaakClosed
from .serializers import ZaakSerializer


class BatchedWritesMixin:
    """
    Write in a batch, for resources whose signals save their zaak too: see
    ``zaak_related_resource_trigger_zaak_gemuteerd``.

    Outside a batch, such a write locks the zaak's stored ETag before the zaak's row,
    and deadlocks with a save of the zaak, which locks them the other way round.
    """

    def perform_create(self, serializer: serializers.ModelSerializer) -> None:
        with batched_invalidation():
            super().perform_create(serializer)

    def perform_update(self, serializer: serializers.ModelSerializer) -> None:
        with batched_invalidation():
            super().perform_update(serializer)

    def perform_destroy(self, instance: models.Model) -> None:
        with batched_invalidation():
            super().perform_destroy(instance)


class ClosedZaakMixin:
    def _has_override(self, zaak: Zaak) -> bool:
        jwt_auth = self.request.jwt_auth
        zaak_data = ZaakSerializer(zaak, context={"request": self.request}).data

        return jwt_auth.has_auth(
            scopes=SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN,
            zaaktype=zaak_data["zaaktype"],
            vertrouwelijkheidaanduiding=zaak_data["vertrouwelijkheidaanduiding"],
            component=ComponentTypes.zrc,
        )

    def _check_zaak_closed(self, zaak: Optional[Zaak] = None) -> None:
        """
        Raise ZaakClosed if an attempt is made to modify a closed zaak.

        Unless you have the scope SCOPE_ZAKEN_GEFORCEERD_BIJWERKEN, an application
        is not allowed to mutate a closed zaak.
        """
        # if there is no zaak involved, nothing to do
        if not zaak:
            return

        # zaak open -> don't raise exceptions
        if not zaak.is_closed:
            return

        # zaak is closed - do we have the special i-can-do-anything permission?
        if self._has_override(zaak):
            return

        raise ZaakClosed()

    def perform_create(self, serializer: serializers.ModelSerializer) -> None:
        """
        Block the create if the related zaak is closed.

        :raises: PermissionDenied if the related Zaak is closed.
        """
        zaak = serializer.validated_data.get("zaak")
        self._check_zaak_closed(zaak)
        super().perform_create(serializer)

    def perform_update(self, serializer: serializers.ModelSerializer) -> None:
        """
        Block the update if the related zaak is closed.

        :raises: PermissionDenied if the related Zaak is closed.
        """
        zaak = serializer.instance.zaak
        self._check_zaak_closed(zaak)
        super().perform_update(serializer)

    def perform_destroy(self, instance: models.Model) -> None:
        """
        Block the destroy if the related zaak is closed.

        :raises: PermissionDenied if the related Zaak is closed.
        """
        zaak = instance.zaak
        self._check_zaak_closed(zaak)
        super().perform_destroy(instance)


class UpdateOnlyModelMixin:
    """
    Update mixin, which supports PUT but doesn't support PATCH
    Copied from DRF
    """

    def update(self, request, *args, **kwargs):
        kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=False)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        if getattr(instance, "_prefetched_objects_cache", None):
            # If 'prefetch_related' has been applied to a queryset, we need to
            # forcibly invalidate the prefetch cache on the instance.
            instance._prefetched_objects_cache = {}

        return Response(serializer.data)

    def perform_update(self, serializer):
        serializer.save()


class NestedZaakMixin(NestedViewSetMixin, ClosedZaakMixin):
    """
    Scope nested resources to the zaak in the URL and enforce closed zaak rules
    """

    def get_queryset(self):
        if "zaak_uuid" not in self.kwargs:  # Schema generation
            return self.queryset.none()
        return super().get_queryset()

    def _get_zaak(self):
        if not hasattr(self, "_zaak"):
            self._zaak = get_object_or_404(Zaak, uuid=self.kwargs["zaak_uuid"])
        return self._zaak

    def initialize_request(self, request, *args, **kwargs):
        # Skip drf-nested's injection of the parent UUID into data and query params.
        return super(NestedViewSetMixin, self).initialize_request(
            request, *args, **kwargs
        )
