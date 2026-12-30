# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2022 Dimpact
from django.db import transaction
from django.db.models.base import ModelBase
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver
from django.utils import timezone

import structlog

from openzaak.components.besluiten.models import Besluit
from openzaak.utils import build_fake_request
from openzaak.utils.cloudevents import get_scheduled_event_registry

from .api.cloudevents import (
    ZAAK_GEMUTEERD,
    ZAAK_VERWIJDEREN,
    send_zaak_cloudevent,
)
from .models import (
    Resultaat,
    Status,
    SubStatus,
    Zaak,
    ZaakBesluit,
    ZaakInformatieObject,
    ZaakObject,
)

logger = structlog.stdlib.get_logger(__name__)


def schedule_zaak_gemuteerd(instance: Zaak):
    registry = get_scheduled_event_registry()

    registry.setdefault(ZAAK_GEMUTEERD, set())
    if instance.pk in registry[ZAAK_GEMUTEERD]:
        return

    registry[ZAAK_GEMUTEERD].add(instance.pk)

    def send():
        try:
            send_zaak_cloudevent(ZAAK_GEMUTEERD, instance, build_fake_request())
        finally:
            registry[ZAAK_GEMUTEERD].discard(instance.pk)

    transaction.on_commit(send)


def schedule_zaak_verwijderd(instance: Zaak):
    registry = get_scheduled_event_registry()

    registry.setdefault(ZAAK_VERWIJDEREN, set())
    if instance.pk in registry[ZAAK_VERWIJDEREN]:
        return

    registry[ZAAK_VERWIJDEREN].add(instance.pk)

    def send():
        try:
            send_zaak_cloudevent(
                ZAAK_VERWIJDEREN,
                instance,
                build_fake_request(),
            )
        finally:
            registry[ZAAK_VERWIJDEREN].discard(instance.pk)

    transaction.on_commit(send)


@receiver(post_save, sender=Besluit, dispatch_uid="zaken.sync_zaakbesluit")
def sync_zaakbesluit(sender: ModelBase, instance: Besluit, **kwargs) -> None:
    """
    Synchronize instances of ZaakBesluit with Besluit.

    Business logic:
    * updates are not allowed
    * creating a Besluit with zaak creates the ZaakBesluit
    * deleting a Besluit with zaak deletes the ZaakBesluit. This is not done here:
      ``ZaakBesluit._besluit`` has ``on_delete=CASCADE``. Depending on the other
      objects related to the Besluit, the ZaakBesluit is already deleted before the
      ``post_delete`` signal of the Besluit is sent, so it can't be looked up then.
    """

    # loading fixtures -> skip
    if kwargs["raw"]:
        return
    # Skip saving when only the ETag is being updated
    if kwargs.get("update_fields") == frozenset({"_etag"}):
        return

    created = kwargs["created"]

    # check for post_save that's not create -> block it
    if not created:
        if instance.zaak == instance.previous_zaak:
            return

        if instance.previous_zaak:
            ZaakBesluit.objects.delete_for(instance, previous=True)

    if instance.zaak:
        ZaakBesluit.objects.create_from(instance)


@receiver(post_save, sender=Zaak, dispatch_uid="zaken.zaak.send_zaak_gemuteerd_event")
def send_zaak_gemuteerd_event(sender, instance, created, **kwargs):
    if created:
        return

    if kwargs.get("update_fields") in (
        frozenset({"laatst_gemuteerd"}),
        frozenset({"laatst_geopend"}),
    ):
        return

    schedule_zaak_gemuteerd(instance)


@receiver(
    pre_delete,
    sender=Zaak,
    dispatch_uid="zaken.zaak.send_zaak_verwijderd_event",
)
def send_zaak_verwijderd_event(sender, instance, **kwargs):
    schedule_zaak_verwijderd(instance)


def zaak_related_resource_trigger_zaak_gemuteerd(sender, instance, **kwargs):
    if kwargs.get("update_fields") in (
        frozenset({"laatst_gemuteerd"}),
        frozenset({"laatst_geopend"}),
    ):
        return

    zaak = instance.zaak
    zaak.laatst_gemuteerd = timezone.now()
    zaak.save(update_fields=["laatst_gemuteerd"])

    schedule_zaak_gemuteerd(zaak)


_post_save = (
    (Status, "zaken.status.trigger_zaak_gemuteerd"),
    (ZaakInformatieObject, "zaken.zio.trigger_zaak_gemuteerd"),
    (Resultaat, "zaken.resultaat.trigger_zaak_gemuteerd"),
    (SubStatus, "zaken.substatus.trigger_zaak_gemuteerd"),
    (ZaakObject, "zaken.zaakobject.trigger_zaak_gemuteerd"),
)
_pre_delete = (
    (ZaakInformatieObject, "zaken.zio.delete.trigger_zaak_gemuteerd"),
    (ZaakObject, "zaken.zaakobject.delete.trigger_zaak_gemuteerd"),
    (Resultaat, "zaken.resultaat.delete.trigger_zaak_gemuteerd"),
)

for model, dispatch_uid in _post_save:
    post_save.connect(
        zaak_related_resource_trigger_zaak_gemuteerd, model, dispatch_uid=dispatch_uid
    )

for model, dispatch_uid in _pre_delete:
    pre_delete.connect(
        zaak_related_resource_trigger_zaak_gemuteerd, model, dispatch_uid=dispatch_uid
    )
