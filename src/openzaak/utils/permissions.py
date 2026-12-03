# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
from typing import Sequence
from urllib.parse import urlparse

from django.core.exceptions import (
    FieldDoesNotExist,
    ImproperlyConfigured,
    ValidationError as DjangoValidationError,
)
from django.db.models import Model, ObjectDoesNotExist
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

import structlog
from django_loose_fk.fields import FkOrURLField
from django_loose_fk.virtual_models import ProxyMixin
from rest_framework import exceptions, permissions
from rest_framework.fields import SkipField
from rest_framework.relations import PKOnlyObject
from rest_framework.request import Request
from rest_framework.serializers import ValidationError, as_serializer_error
from rest_framework.viewsets import ViewSetMixin
from vng_api_common.permissions import bypass_permissions, get_required_scopes
from vng_api_common.scopes import Scope
from vng_api_common.utils import get_resource_for_path, get_viewset_for_path

logger = structlog.stdlib.get_logger(__name__)


class AuthRequired(permissions.BasePermission):
    """
    Look at the scopes required for the current action
    and check that they are present in the AC for this client
    """

    permission_fields = ()
    main_resource = None

    def get_component(self, view) -> str:
        return view.queryset.model._meta.app_label

    def get_fields(self, data, permission_fields):
        if not isinstance(data, dict):
            raise exceptions.ParseError()
        return {field: data.get(field) for field in permission_fields}

    def format_data(
        self, obj, request, main_resource, permission_fields: Sequence[str]
    ) -> dict:
        serializer = main_resource.serializer_class(obj, context={"request": request})
        data = {}
        for name in permission_fields:
            field = serializer.fields[name]
            try:
                attribute = field.get_attribute(obj)
            except SkipField:
                continue
            value = attribute.pk if isinstance(attribute, PKOnlyObject) else attribute
            data[name] = None if value is None else field.to_representation(attribute)
        return data

    def get_main_resource(self, main_resource):
        if not main_resource:
            raise ImproperlyConfigured(
                "'%s' should either include a `main_resource` "
                "attribute, or override the `get_main_resource()` method."
                % self.__class__.__name__
            )
        return import_string(main_resource)

    def get_main_object(self, obj, permission_main_object):
        return getattr(obj, permission_main_object)

    def has_handler(self, request, view):
        if not hasattr(view, request.method.lower()):
            view.http_method_not_allowed(request)

    def has_main_object_permission(self, request: Request, main_object: Model) -> bool:
        """
        Checks on the main object beyond its ``permission_fields``. The
        resource's own endpoints and ``expand`` both call this, so an embedded
        object passes the same checks as a direct read.
        """
        return True

    def validate_create(
        self,
        request,
        view,
        main_object_data,
        permission_fields,
        main_resource,
        serializer_class,
    ):
        if view.__class__ is main_resource:
            fields = self.get_fields(main_object_data, permission_fields)
            # validate fields, since it's a user input
            non_empty_fields = {name: value for name, value in fields.items() if value}
            if non_empty_fields:
                serializer = serializer_class(
                    data=non_empty_fields,
                    partial=True,
                    context={"request": request},
                )
                serializer.is_valid(raise_exception=True)

                # Left out, the vertrouwelijkheidaanduiding becomes the type's
                # default on create: check that one, since has_auth doesn't
                # filter on None.
                on_create = getattr(
                    serializer, "vertrouwelijkheidaanduiding_on_create", None
                )
                if on_create and (
                    "vertrouwelijkheidaanduiding" in fields
                    and fields["vertrouwelijkheidaanduiding"] is None
                ):
                    fields["vertrouwelijkheidaanduiding"] = on_create(
                        serializer.validated_data
                    )

        else:
            resource = None
            try:
                main_object_url = main_object_data[view.permission_main_object]
                main_object_path = urlparse(main_object_url).path
                main_object = get_resource_for_path(main_object_path)
                resource = get_viewset_for_path(main_object_path).__class__
            except KeyError:
                raise ValidationError(
                    {
                        view.permission_main_object: _(
                            "{} is required for permissions"
                        ).format(view.permission_main_object),
                    },
                    code="required",
                )
            except ObjectDoesNotExist:
                raise ValidationError(
                    {
                        view.permission_main_object: ValidationError(
                            _("The object does not exist in the database"),
                            code="object-does-not-exist",
                        ).detail
                    }
                )
            except DjangoValidationError as exc:
                err_dict = as_serializer_error(
                    ValidationError({view.permission_main_object: exc})
                )
                raise ValidationError(err_dict)

            if resource != main_resource:
                raise ValidationError(
                    {
                        view.permission_main_object: _(
                            "Incorrect resource. Expected: {expected}"
                        ).format(expected=main_resource.queryset.model.__name__)
                    },
                    code="incorrect_match",
                )

            main_object_data = self.format_data(
                main_object, request, main_resource, permission_fields
            )
            fields = self.get_fields(main_object_data, permission_fields)

        return fields

    def has_permission(self, request: Request, view) -> bool:
        # permission checks run before the handler is determined. if there is no handler,
        # a "method is not allowed" must be raised, not an HTTP 403 (see #385)
        # this implementation works for both APIView and viewsets
        self.has_handler(request, view)

        if bypass_permissions(request):
            return True

        scopes_required = get_required_scopes(request, view)
        component = self.get_component(view)

        if not self.permission_fields:
            return request.jwt_auth.has_auth(scopes_required, component)

        if view.action == "create":
            fields = self.validate_create(
                request,
                view,
                request.data,
                self.permission_fields,
                self.get_main_resource(self.main_resource),
                view.get_serializer_class(),
            )
            return request.jwt_auth.has_auth(scopes_required, component, **fields)

        # detect if this is an unsupported method - if it's a viewset and the
        # action was not mapped, it's not supported and DRF will catch it
        if view.action is None and isinstance(view, ViewSetMixin):
            return True

        # by default - check if the action is allowed at all
        return request.jwt_auth.has_auth(scopes_required, component)

    def has_object_permission(self, request: Request, view, obj) -> bool:
        if bypass_permissions(request):
            return True

        scopes_required = get_required_scopes(request, view)
        component = self.get_component(view)

        if not self.permission_fields:
            return request.jwt_auth.has_auth(scopes_required, component)

        main_resource = self.get_main_resource(self.main_resource)

        if view.__class__ is main_resource:
            main_object = obj
        else:
            main_object = self.get_main_object(obj, view.permission_main_object)

        main_object_data = self.format_data(
            main_object, request, main_resource, self.permission_fields
        )
        fields = self.get_fields(main_object_data, self.permission_fields)
        return request.jwt_auth.has_auth(
            scopes_required, component, **fields
        ) and self.has_main_object_permission(request, main_object)


class MultipleObjectsAuthRequired(AuthRequired):
    permission_fields: dict[str, Sequence[str]]
    main_resources: dict
    actions: dict[str, str]

    def get_field_viewset(self, viewset, action):
        field_viewset = import_string(viewset)()
        field_viewset.action = action

        return field_viewset

    def has_permission(self, request, view):
        self.has_handler(request, view)

        if bypass_permissions(request):
            return True

        # detect if this is an unsupported method - if it's a viewset and the
        # action was not mapped, it's not supported and DRF will catch it
        if view.action is None and isinstance(view, ViewSetMixin):
            return True

        if not getattr(view, "viewset_classes", None):
            return False  # TODO could raise ImproperlyConfigured, permission_main_object can also be forgotten on viewset

        for field, viewset in view.viewset_classes.items():
            # CatalogusAutorisatie (_autorisaties) is cached in JWTAuth
            if hasattr(request.jwt_auth, "_autorisaties"):
                del request.jwt_auth._autorisaties

            fieldset_view = self.get_field_viewset(
                viewset,
                view.action if not hasattr(view, "actions") else view.actions[field],
            )

            scopes_required = get_required_scopes(request, fieldset_view)

            if hasattr(view, "extra_scopes") and view.extra_scopes.get(field):
                scopes_required &= view.extra_scopes.get(field)

            component = self.get_component(fieldset_view)
            fields = {}

            permission_fields = self.permission_fields.get(field)

            if permission_fields and view.action == "create":
                fields = self.validate_create(
                    request,
                    fieldset_view,
                    request.data.get(field, {}),
                    permission_fields,
                    self.get_main_resource(self.main_resources.get(field)),
                    fieldset_view.get_serializer_class(),
                )

            if not request.jwt_auth.has_auth(scopes_required, component, **fields):
                return False

        return True  # all field viewsets where valid

    def has_object_permission(self, request: Request, view, obj) -> bool:
        if bypass_permissions(request):
            return True

        if not getattr(view, "viewset_classes", None):
            return False

        for field, viewset in view.viewset_classes.items():
            fieldset_view = self.get_field_viewset(
                viewset,
                view.action if not hasattr(view, "actions") else view.actions[field],
            )

            scopes_required = get_required_scopes(request, fieldset_view)

            if hasattr(view, "extra_scopes") and view.extra_scopes.get(field):
                scopes_required &= view.extra_scopes.get(field)

            component = self.get_component(fieldset_view)
            fields = {}

            permission_fields = self.permission_fields.get(field)

            main_resource = self.get_main_resource(self.main_resources.get(field))

            if permission_fields:
                if fieldset_view.__class__ is main_resource:
                    main_object = obj
                else:
                    # currently unused by convenience endpoints that use MultipleObjectsAuthRequired
                    main_object = obj.get(view.permission_main_object)

                main_object_data = self.format_data(
                    main_object, request, main_resource, permission_fields
                )
                fields = self.get_fields(main_object_data, permission_fields)

            if not request.jwt_auth.has_auth(scopes_required, component, **fields):
                return False

        return True


class AuthScopesRequired(permissions.BasePermission):
    """A DRF Permission class for APIViews/Viewsets that have no Model.

    The view needs these attributes
      - required_scopes: Mapping[action_or_method_str, Scope]
      - component: ComponentType

    """

    def has_permission(self, request: Request, view) -> bool:
        component = getattr(view, "component", None)
        assert component, f"View {view=} should define a component!"

        if bypass_permissions(request):
            return True

        scopes_required = get_required_scopes(request, view)
        return request.jwt_auth.has_auth(scopes_required, component=component)


def _expand_permission_classes(viewset_class) -> list:
    """
    Field-checking ``AuthRequired`` permission classes configured on
    ``viewset_class``, skipping classes that check multiple objects at once
    (``MultipleObjectsAuthRequired``, used for composite actions, not single
    resources reached through ``expand``).
    """
    return [
        permission_class
        for permission_class in getattr(viewset_class, "permission_classes", ())
        if (
            issubclass(permission_class, AuthRequired)
            and not issubclass(permission_class, MultipleObjectsAuthRequired)
            and permission_class.permission_fields
        )
    ]


def _authorization_field_value(main_object, name: str, request):
    """
    Read one ``permission_fields`` entry directly off ``main_object``, the
    same value ``has_auth`` is checked against, instead of invoking its full
    serializer (as ``AuthRequired.format_data`` does) just to read it. The
    object embedded under ``_expand`` is already being serialized in full by
    the expand mechanism itself; serializing it again here would redo that
    work (and any queries it triggers) a second time for every object expand
    touches.

    A loose-fk field (e.g. ``zaaktype``) needs special handling: reading it
    the normal way resolves the related object, which for an *external*
    reference means an actual HTTP fetch of that remote resource -- wasted
    work (and a new failure mode) when only its URL is needed here. Read
    that URL directly off the field's own local/external storage attributes
    instead, exactly as ``ExpandLoader._loose_fk_field_inclusions`` already
    does for the same reason.
    """
    if isinstance(main_object, ProxyMixin):
        return main_object._initial_data.get(name)

    try:
        model_field = main_object._meta.get_field(name)
    except FieldDoesNotExist:
        model_field = None

    if isinstance(model_field, FkOrURLField):
        url_value = getattr(main_object, model_field.url_field, None)
        if url_value:
            return url_value
        local_pk = getattr(main_object, f"{model_field.fk_field}_id", None)
        if local_pk is None:
            return None
        local_object = getattr(main_object, model_field.fk_field)
        return local_object.get_absolute_api_url(request=request)

    value = getattr(main_object, name, None)
    get_url = getattr(value, "get_absolute_api_url", None)
    return get_url(request=request) if callable(get_url) else value


def _authorization_field_values(main_object, permission_fields, request) -> dict:
    return {
        name: _authorization_field_value(main_object, name, request)
        for name in permission_fields
    }


def has_expand_object_permission(request: Request, viewset_class, obj) -> bool:
    """
    Check whether ``request``'s token may read ``obj`` directly, using the
    same object-level authorization (zaaktype/informatieobjecttype/besluittype
    plus vertrouwelijkheidaanduiding) that ``viewset_class`` enforces on its
    own detail endpoint.

    This is used by the ``expand`` mechanism: every object embedded under
    ``_expand`` must independently pass the authorization check its own
    resource normally requires, the same as the list filter and the detail
    endpoint's object permission check already enforce. Without this, a
    client could read zaken/informatieobjecten/besluiten outside its
    authorizations simply by reaching them through a related zaak it may
    read directly (see security-issues#13).
    """
    view = viewset_class()
    view.request = request
    view.action = "retrieve"
    view.format_kwarg = None

    for permission_class in _expand_permission_classes(viewset_class):
        permission = permission_class()
        main_resource = permission.get_main_resource(permission.main_resource)

        if main_resource is viewset_class:
            main_object = obj
        else:
            main_object = permission.get_main_object(
                obj, viewset_class.permission_main_object
            )

        fields = _authorization_field_values(
            main_object, permission.permission_fields, request
        )
        # ``has_auth`` doesn't filter on a field that is None, so it would
        # match an Autorisatie for any type or vertrouwelijkheidaanduiding
        if any(value is None for value in fields.values()):
            return False

        scopes_required = get_required_scopes(request, view)
        component = permission.get_component(view)
        if not request.jwt_auth.has_auth(scopes_required, component, **fields):
            return False

        if not permission.has_main_object_permission(request, main_object):
            return False

    return True


class ExpandAuthRequired(permissions.BasePermission):
    """
    Permission class that ensures users have read access to the resources
    included through the ``expand`` query parameter.

    Since expanding related resources is only supported for read requests,
    this permission checks that the user has the ``<component>.lezen`` scope
    for each component associated with the expanded resource.
    """

    def __init__(self, expand_serializers: list | None = None):
        self.expand_serializers = expand_serializers or []

    @staticmethod
    def get_component_from_serializer(serializer) -> str | None:
        model = getattr(getattr(serializer, "Meta", None), "model", None)

        if model is None:
            logger.warning(
                "serializer_missing_meta_model", serializer=serializer.__name__
            )
            return None

        return model._meta.app_label

    def has_permission(self, request: Request, view) -> bool:
        """Check whether the request has read permissions for expanded serializers."""
        if bypass_permissions(request):
            return True

        if not self.expand_serializers:
            return True

        components = {
            component
            for serializer_class in self.expand_serializers
            if (component := self.get_component_from_serializer(serializer_class))
            is not None
        }
        for component in components:
            # The "expand" query parameter is only allowed on read requests,
            # so the required scope is always the read scope (.lezen)
            if not request.jwt_auth.has_auth(Scope(f"{component}.lezen"), component):
                return False

        return True

    def has_object_permission(self, request: Request, view, obj) -> bool:
        """Allow object-level permission checks after permissions were validated."""
        return True
