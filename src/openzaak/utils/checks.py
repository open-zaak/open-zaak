# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact

from collections.abc import Iterator, Sequence

from django.conf import settings
from django.core.checks import CheckMessage, Error, Tags, Warning, register
from django.http.request import validate_host
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils.module_loading import import_string

from furl.furl import furl


@register
def check_openzaak_domain(app_configs, **kwargs):
    if settings.SITE_DOMAIN:
        domain = settings.SITE_DOMAIN
    elif settings.OPENZAAK_DOMAIN:
        domain = settings.OPENZAAK_DOMAIN
    else:
        domain = ""

    errors = []

    try:
        parsed = furl(netloc=domain)
    except ValueError:
        invalid_netloc = True
    else:
        invalid_netloc = (
            parsed.scheme or parsed.path or parsed.username or parsed.password
        )

    if invalid_netloc:
        errors.append(
            Error(
                "The OPENZAAK_DOMAIN setting is invalid, it must be a valid DNS name "
                "with an optional port according to the pattern HOST[:PORT].",
                hint="Do not include scheme or path components.",
                id="openzaak.settings.E001",
            )
        )

    else:  # check against ALLOWED_HOSTS
        host = parsed.host.lower()
        if settings.OPENZAAK_REWRITE_HOST and not validate_host(
            host, settings.ALLOWED_HOSTS
        ):
            errors.append(
                Error(
                    f"The OPENZAAK_DOMAIN host ({host}) is not present in the "
                    "ALLOWED_HOSTS setting.",
                    hint=f"Add {host} to the ALLOWED_HOSTS setting.",
                    id="openzaak.settings.E002",
                )
            )

    if settings.OPENZAAK_REWRITE_HOST and settings.USE_X_FORWARDED_HOST:
        errors.append(
            Warning(
                "Setting OPENZAAK_REWRITE_HOST together with USE_X_FORWARDED_HOST causes "
                "the X-Forwarded-Host header to be ignored.",
                hint="Disable USE_X_FORWARDED_HOST or OPENZAAK_REWRITE_HOST",
                id="openzaak.settings.W001",
            )
        )

    return errors


@register
def check_zaak_identificatie_generator(app_configs, **kwargs):
    errors = []

    generator = settings.ZAAK_IDENTIFICATIE_GENERATOR
    options = settings.ZAAK_IDENTIFICATIE_GENERATOR_OPTIONS

    if generator not in options:
        errors.append(
            Error(
                f"`{generator}` is not a valid value for the environment variable ZAAK_IDENTIFICATIE_GENERATOR.",
                hint=f"Set ZAAK_IDENTIFICATIE_GENERATOR to one of the following values: {list(options.keys())}.",
                id="openzaak.settings.E003",
            )
        )

    return errors


def _served_viewsets(
    patterns: Sequence[URLPattern | URLResolver],
) -> Iterator[type]:
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            yield from _served_viewsets(pattern.url_patterns)
        elif (viewset := getattr(pattern.callback, "cls", None)) is not None:
            yield viewset


@register(Tags.urls)
def check_expand_inclusion_viewsets(app_configs, **kwargs) -> list[CheckMessage]:
    """
    ``expand`` authorizes an embedded object with the viewset its path maps to
    in ``inclusion_viewsets``, and denies an object at a path without one. A
    viewset whose permission checks another resource (a status's zaak) finds
    it through ``permission_main_object``.
    """
    from .expansion import split_inclusion_viewset
    from .mixins import ExpandMixin
    from .permissions import _expand_permission_classes

    errors: list[CheckMessage] = []
    expanded_at: dict[type, list[str]] = {}
    viewsets = {
        viewset
        for viewset in _served_viewsets(get_resolver().url_patterns)
        if issubclass(viewset, ExpandMixin)
    }
    for viewset in sorted(viewsets, key=lambda viewset: viewset.__qualname__):
        serializer_class = getattr(viewset, "serializer_class", None)
        paths = getattr(serializer_class, "inclusion_serializers", {})
        entries = viewset.inclusion_viewsets or {}
        for path in paths:
            if path not in entries:
                errors.append(
                    Error(
                        f"{viewset.__qualname__} offers `expand={path}` without "
                        "an `inclusion_viewsets` entry, so expanding it is "
                        "always denied.",
                        hint="Add the viewset of the objects at that path; use "
                        "`(None, viewset)` to skip its prefetch.",
                        obj=viewset,
                        id="openzaak.expand.E001",
                    )
                )
        for path, entry in entries.items():
            _, viewset_path = split_inclusion_viewset(path, entry)
            try:
                target = import_string(viewset_path)
            except ImportError:
                errors.append(
                    Error(
                        f"{viewset.__qualname__}.inclusion_viewsets[{path!r}] "
                        f"names {viewset_path}, which can't be imported.",
                        obj=viewset,
                        id="openzaak.expand.E002",
                    )
                )
            else:
                expanded_at.setdefault(target, []).append(
                    f"{viewset.__qualname__}:{path}"
                )
    for target, paths in sorted(
        expanded_at.items(), key=lambda item: item[0].__qualname__
    ):
        if getattr(target, "permission_main_object", None) is not None:
            continue
        # ``has_expand_object_permission`` reads ``permission_main_object``
        # when a permission class checks another resource, as a status's zaak
        permissions = [
            permission_class()
            for permission_class in _expand_permission_classes(target)
        ]
        if any(
            permission.get_main_resource(permission.main_resource) is not target
            for permission in permissions
        ):
            errors.append(
                Error(
                    f"{target.__qualname__} is expanded at {', '.join(paths)} "
                    "without the `permission_main_object` its permission "
                    "classes need, so expanding it fails.",
                    hint="Name the attribute of its objects that holds the main "
                    "object its permission classes check, e.g. "
                    '`permission_main_object = "zaak"`.',
                    obj=target,
                    id="openzaak.expand.E003",
                )
            )
    return errors
