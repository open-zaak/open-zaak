# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2022 Dimpact
import os

import sentry_sdk
from celery.schedules import crontab
from maykin_common.branding import ProductDefinition
from notifications_api_common.settings import *  # noqa

os.environ["_USE_STRUCTLOG"] = "True"

from open_api_framework.conf.base import *  # noqa
from open_api_framework.conf.utils import get_sentry_integrations
from maykin_common.config import config, DocumentationParams

from upgrade_check import CommandCheck, UpgradeCheck, VersionRange
from upgrade_check.constraints import UpgradePaths

from openzaak.components.documenten.constants import DocumentenBackendTypes
from openzaak.utils.monitoring import filter_sensitive_data

from maykin_common.health_checks import default_health_check_apps

from .api import *  # noqa
from .plugins import PLUGIN_INSTALLED_APPS

# Reinitialize Sentry to add the before_send hook
if SENTRY_DSN:
    SENTRY_CONFIG["before_send"] = filter_sensitive_data
    sentry_sdk.init(
        **SENTRY_CONFIG,
        integrations=get_sentry_integrations(),
        send_default_pii=True,
    )


#
# Core Django settings
#

#
# DATABASE and CACHING setup
#

DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = config(
    "DB_DISABLE_SERVER_SIDE_CURSORS",
    default=False,
    documentation=DocumentationParams(
        help_text=(
            "Whether or not server side cursors should be disabled for Postgres connections. "
            "Setting this to true is required when using a connection pooler in "
            "transaction mode (like PgBouncer). "
            "**WARNING:** the effect of disabling server side cursors on performance has not "
            "been thoroughly tested yet."
        ),
        group="Database",
    ),
)

# Define this variable here to ensure it shows up in the envvar documentation
DATABASES["default"]["ENGINE"] = "django.contrib.gis.db.backends.postgis"

# Geospatial libraries
GEOS_LIBRARY_PATH = config(
    "GEOS_LIBRARY_PATH",
    default=None,
    documentation=DocumentationParams(
        help_text=(
            "Full path to the GEOS library used by GeoDjango. In most circumstances, this can be left empty."
        )
    ),
)
GDAL_LIBRARY_PATH = config(
    "GDAL_LIBRARY_PATH",
    default=None,
    documentation=DocumentationParams(
        help_text=(
            "Full path to the GDAL library used by GeoDjango. In most circumstances, this can be left empty."
        )
    ),
)

CACHES["import_requests"] = {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "import_requests",
}

#
# APPLICATIONS enabled for this project
#
INSTALLED_APPS = (
    INSTALLED_APPS
    + [
        "maykin_common",
        # health check + plugins
        *default_health_check_apps,
        "maykin_common.health_checks.celery",
        # Optional applications.
        "django.contrib.gis",
        # `django.contrib.sites` added at the project level because it has been removed at the packages level.
        # This component is deprecated and should be completely removed.
        # To determine the project's domain, use the `SITE_DOMAIN` environment variable.
        "django.contrib.sites",
        # External applications.
        "django_db_logger",
        "vng_api_common.authorizations",
        "vng_api_common.audittrails",
        "vng_api_common.notifications",
        "vng_api_common.notes",
        "rest_framework_gis",
        "sniplates",  # TODO can this be removed?
        "django_better_admin_arrayfield",  # TODO can this be removed?
        "django_loose_fk",
        "django_celery_beat",
        "capture_tag",
        # Project applications.
        "openzaak.accounts",
        "openzaak.import_data",
        "openzaak.utils",
        "openzaak.components.autorisaties",
        "openzaak.components.zaken",
        "openzaak.components.besluiten",
        "openzaak.components.documenten",
        "openzaak.components.catalogi",
        "openzaak.config",
        "openzaak.selectielijst",
        "openzaak.notifications",
        "openzaak.templatetags",
    ]
    + PLUGIN_INSTALLED_APPS
)

MIDDLEWARE = [
    "openzaak.utils.middleware.OverrideHostMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "sessionprofile.middleware.SessionProfileMiddleware",
    "openzaak.utils.middleware.LogHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    # 'django.middleware.locale.LocaleMiddleware',
    "openzaak.utils.cloudevents.CloudEventSchedulingMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "openzaak.components.autorisaties.middleware.AuthMiddleware",
    "mozilla_django_oidc_db.middleware.SessionRefresh",
    "maykin_2fa.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "csp.contrib.rate_limiting.RateLimitedCSPMiddleware",
    "csp.middleware.CSPMiddleware",
    "openzaak.utils.middleware.APIVersionHeaderMiddleware",
    "openzaak.utils.middleware.DeprecationMiddleware",
    "openzaak.utils.middleware.XWarningMiddleware",
    "openzaak.utils.middleware.EnabledMiddleware",
    "axes.middleware.AxesMiddleware",
    # innermost, so the scope covers the view and its on_commit callbacks
    "openzaak.utils.middleware.SnapshotMiddleware",
]

#
# AUTH settings - user accounts, passwords, backends...
#

# Django-Admin-Index
ADMIN_INDEX_DISPLAY_DROP_DOWN_MENU_CONDITION_FUNCTION = (
    "maykin_common.django_two_factor_auth.should_display_dropdown_menu"
)

#
# Custom settings
#
PROJECT_NAME = "Open Zaak"
SITE_TITLE = "API dashboard"

# if specified, this replaces the host information in the requests, and it is used
# to build absolute URLs.
# This variable is deprecated; the `SITE_DOMAIN` variable should be used instead.
OPENZAAK_DOMAIN = config(
    "OPENZAAK_DOMAIN",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "a [host]:[port] or [host] value indicating the canonical domain where Open Zaak "
            "is hosted/deployed, e.g. ``openzaak.example.com:8443``. This value is used "
            "(together with IS_HTTPS) when fully qualified URLs need to be constructed "
            "without HTTP request context available. "
            "Deriving the domain from the ``OPENZAAK_DOMAIN`` and ``Sites`` configuration will soon be deprecated, "
            "please migrate to the ``SITE_DOMAIN`` setting."
        ),
        auto_display_default=False,
    ),
)

OPENZAAK_REWRITE_HOST = config(
    "OPENZAAK_REWRITE_HOST",
    default=False,
    documentation=DocumentationParams(
        help_text=(
            "whether to rewrite the request host of all incoming requests with the value of "
            "OPENZAAK_DOMAIN, discarding the original Host header or headers set by reverse "
            "proxies. Useful if you provide the services only via the NLX network, "
            "for example. Defaults to False and conflicts with ``USE_X_FORWARDED_HOST``."
        ),
        auto_display_default=False,
    ),
)

# settings for uploading large files
MIN_UPLOAD_SIZE = config(
    "MIN_UPLOAD_SIZE",
    default=4 * 2**30,
    documentation=DocumentationParams(
        help_text=(
            "the max allowed size of POST bodies, in bytes. Defaults to 4GiB. "
            "Note that you should also configure your web server to allow this."
        )
    ),
)
# DRF 3.17.2 now enforces DATA_UPLOAD_MAX_MEMORY_SIZE
DATA_UPLOAD_MAX_MEMORY_SIZE = config(
    "DATA_UPLOAD_MAX_MEMORY_SIZE",
    default=MIN_UPLOAD_SIZE,
    documentation=DocumentationParams(
        help_text=(
            "Maximum request body size in bytes for JSON and form data. "
            "Defaults to MIN_UPLOAD_SIZE (4 GiB unless configured otherwise). "
            "Base64-encoded document content counts towards this limit and is approximately "
            "33% larger than the original file. Large JSON requests are processed in memory "
            "and can exhaust available memory, especially with concurrent uploads. "
            "Use multipart bestandsdelen uploads for large documents. "
            "The web server must also allow the configured request size."
        ),
        auto_display_default=False,
    ),
)
# default to the MIN_UPLOAD_SIZE, as that is typically the maximum post body size configured
# in the webserver
DOCUMENTEN_UPLOAD_CHUNK_SIZE = config(
    "DOCUMENTEN_UPLOAD_CHUNK_SIZE",
    default=MIN_UPLOAD_SIZE,
    documentation=DocumentationParams(
        help_text=(
            "chunk size in bytes for large file uploads - determines the size for a single "
            " upload chunk. Note that making this larger than ``MIN_UPLOAD_SIZE`` breaks large file uploads"
        )
    ),
)
DOCUMENTEN_UPLOAD_READ_CHUNK = config(
    "DOCUMENTEN_UPLOAD_READ_CHUNK",
    default=6 * 2**20,
    documentation=DocumentationParams(
        help_text=(
            "chunk size in bytes for large file uploads - when merging upload chunks, this "
            "determines the number of bytes read to copy to the destination file. Defaults to 6 MiB."
        ),
        auto_display_default=False,
    ),
)  # 6 MB default
DOCUMENTEN_UPLOAD_DEFAULT_EXTENSION = "bin"
# Change the User-Agent value for the outgoing requests
USER_AGENT = "Open Zaak"

# urls for OAS3 specifications

SPEC_URL = {
    "zaken": os.path.join(
        BASE_DIR, "src", "openzaak", "components", "zaken", "openapi.yaml"
    ),
    "besluiten": os.path.join(
        BASE_DIR, "src", "openzaak", "components", "besluiten", "openapi.yaml"
    ),
    "documenten": os.path.join(
        BASE_DIR, "src", "openzaak", "components", "documenten", "openapi.yaml"
    ),
    "catalogi": os.path.join(
        BASE_DIR, "src", "openzaak", "components", "catalogi", "openapi.yaml"
    ),
    "autorisaties": os.path.join(
        BASE_DIR, "src", "openzaak", "components", "autorisaties", "openapi.yaml"
    ),
}


# Default (connection timeout, read timeout) for the requests library (in seconds)
REQUESTS_DEFAULT_TIMEOUT = (10, 30)

##############################
#                            #
# 3RD PARTY LIBRARY SETTINGS #
#                            #
##############################

#
# DJANGO-PRIVATES -- safely serve files after authorization
#

# requires an nginx container running in front
SENDFILE_BACKEND = config(
    "SENDFILE_BACKEND",
    default="django_sendfile.backends.nginx",
    documentation=DocumentationParams(
        help_text=(
            "which backend to use for authorization-secured upload downloads. Defaults to "
            "sendfile.backends.nginx. See `django-sendfile2 <https://pypi.org/project/django-sendfile2/>`_ "
            "for available backends"
        )
    ),
)
SENDFILE_ROOT = PRIVATE_MEDIA_ROOT
SENDFILE_URL = PRIVATE_MEDIA_URL

#
# DJANGO-UPGRADE-CHECK
#
# TODO: set the minimum version to the last release before 2.0.0
UPGRADE_CHECK_PATHS: UpgradePaths = {
    "2.0.0": UpgradeCheck(
        VersionRange(minimum="1.31.0"),
        code_checks=[CommandCheck("check_for_external_resources")],
    ),
}

#
# ZGW-CONSUMERS-OAS
#
ZGW_CONSUMERS_TEST_SCHEMA_DIRS = [
    os.path.join(DJANGO_PROJECT_DIR, "tests", "schemas"),
    os.path.join(DJANGO_PROJECT_DIR, "selectielijst", "tests", "files"),
    os.path.join(DJANGO_PROJECT_DIR, "notifications", "tests", "files"),
]

#
# DJANGO-LOOSE-FK -- handle internal and external API resources
#
DEFAULT_LOOSE_FK_LOADER = "openzaak.loaders.AuthorizedRequestsLoader"
LOOSE_FK_LOCAL_BASE_URLS = config(
    "LOOSE_FK_LOCAL_BASE_URLS",
    split=True,
    default=[],
    documentation=DocumentationParams(
        help_text=(
            "explicitly list the allowed prefixes of local urls. "
            "Defaults to an empty list. This setting can be used to separate local and external urls, when "
            "Open Zaak and other services are deployed within the same domain or API Gateway. "
            "If this setting is not defined, all urls with the same host as in the request are "
            "considered local. Example: "
            "``LOOSE_FK_LOCAL_BASE_URLS=http://api.example.nl/ozgv-t/zaken/,"
            "http://api.example.nl/ozgv-t/catalogi/,http://api.example.nl/ozgv-t/autorisaties/``"
        )
    ),
)

#
# MAYKIN-2FA
#
# Uses django-two-factor-auth under the hood, so relevant upstream package settings
# apply too.
#

# Relying Party name for WebAuthn (hardware tokens)
TWO_FACTOR_WEBAUTHN_RP_NAME = "Open Zaak - admin"

#
# Django setup configuration
#
SETUP_CONFIGURATION_STEPS = [
    "django_setup_configuration.contrib.sites.steps.SitesConfigurationStep",
    "mozilla_django_oidc_db.setup_configuration.steps.AdminOIDCConfigurationStep",
    "zgw_consumers.contrib.setup_configuration.steps.ServiceConfigurationStep",
    "openzaak.config.setup_configuration.steps.SelectielijstAPIConfigurationStep",
    "vng_api_common.contrib.setup_configuration.steps.JWTSecretsConfigurationStep",
    "openzaak.config.setup_configuration.steps.ApplicatieConfigurationStep",
    "notifications_api_common.contrib.setup_configuration.steps.NotificationConfigurationStep",
]

#
# self-certifi
#
# To make sure these variables appear in the documentation
config(
    "EXTRA_VERIFY_CERTS",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "a comma-separated list of paths to certificates to trust, "
            "If you're using self-signed certificates for the services that Open Notificaties "
            "communicates with, specify the path to those (root) certificates here, rather than "
            "disabling SSL certificate verification. Example: "
            "``EXTRA_VERIFY_CERTS=/etc/ssl/root1.crt,/etc/ssl/root2.crt``."
        ),
        auto_display_default=False,
    ),
)
config(
    "CURL_CA_BUNDLE",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "if this variable is set to an empty string, it disables SSL/TLS certificate "
            "verification. Even calls from Open Zaak to other services "
            "such as the `Selectie Lijst`_ will be disabled, so this "
            "variable should be used with care to prevent unwanted side-effects."
        ),
        auto_display_default=False,
    ),
)

CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
# Note that by default UTC times are used here (see `nowfun` kwarg)
CELERY_BEAT_SCHEDULE = {
    "daily-remove-imports": {
        "task": "openzaak.import_data.tasks.remove_imports",
        "schedule": crontab(hour="9"),
    },
    "daily-remove-empty-applications": {
        "task": "openzaak.components.autorisaties.tasks.remove_empty_applications",
        "schedule": crontab(hour="2"),
    },
}
CELERY_RESULT_EXPIRES = config(
    "CELERY_RESULT_EXPIRES",
    default=3600,
    documentation=DocumentationParams(
        help_text=(
            "How long the results of tasks will be stored in Redis (in seconds),"
            " this can be set to a lower duration to lower memory usage for Redis."
        ),
        group="Celery",
    ),
)

#
# DJANGO-CSP
#
CONTENT_SECURITY_POLICY["EXCLUDE_URL_PREFIXES"] = [
    # avoids nonce issues with Redoc
    "/zaken/api/v1/schema",
    "/besluiten/api/v1/schema",
    "/documenten/api/v1/schema",
    "/catalogi/api/v1/schema",
    "/autorisaties/api/v1/schema",
]

CONTENT_SECURITY_POLICY["DIRECTIVES"]["script-src"] += [
    "cdnjs.cloudflare.com",
    "cdn.jsdelivr.net",
]
CONTENT_SECURITY_POLICY["DIRECTIVES"]["img-src"] += [
    "cdnjs.cloudflare.com",
    "tile.openstreetmap.org",
]
CONTENT_SECURITY_POLICY["DIRECTIVES"]["style-src"] += [
    "cdnjs.cloudflare.com",
    "cdn.jsdelivr.net",
]


#
# MAYKIN-COMMON branding
#
MKN_BRANDING_PRODUCT_DEFINITION = ProductDefinition(
    name="Open Zaak",
    hyperlink="https://github.com/open-zaak/open-zaak",
    logo_path="ico/open-zaak-icon.svg",
)

custom_product_name: str = config(
    "CUSTOM_PRODUCT_NAME",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "Specify the custom product name when redistributing the application, e.g. "
            "as part of your own software suite."
        ),
        group="Branding",
    ),
)
custom_product_url: str = config(
    "CUSTOM_PRODUCT_URL",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "Optional link for the custom product when redistributing the "
            "application. If provided, the product name will be clickable."
        ),
        group="Branding",
    ),
)
custom_product_logo_path: str = config(
    "CUSTOM_PRODUCT_LOGO_PATH",
    default="",
    documentation=DocumentationParams(group="Branding"),
)
custom_product_logo_url: str = config(
    "CUSTOM_PRODUCT_LOGO_URL",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "Optional link for the custom product logo when redistributing the "
            "application. When using externally hosted assets, note that you may "
            "need to tweak the Content-Security-Policy settings."
        ),
        group="Branding",
    ),
)
MKN_BRANDING_DERIVED_PRODUCT_DEFINITION = (
    ProductDefinition(
        name=custom_product_name,
        hyperlink=custom_product_url,
        logo_path=custom_product_logo_path,
        logo_url=custom_product_logo_url,
    )
    if custom_product_name
    else None
)

#
# MAYKIN-COMMON health checks
#
MKN_HEALTH_CHECKS_BEAT_LIVENESS_FILE = BASE_DIR / "tmp" / "celery_beat.live"
MKN_HEALTH_CHECKS_WORKER_EVENT_LOOP_LIVENESS_FILE = (
    BASE_DIR / "tmp" / "celery_worker_event_loop.live"
)
MKN_HEALTH_CHECKS_WORKER_READINESS_FILE = BASE_DIR / "tmp" / "celery_worker.ready"


#
# OpenZaak configuration
#


ZAAK_IDENTIFICATIE_GENERATOR_OPTIONS = {
    "use-creation-year": "openzaak.components.zaken.models.identification_classes.CreationYearIdentification",
    "use-start-datum-year": "openzaak.components.zaken.models.identification_classes.StartDatumYearIdentification",
    "use-uwv-identification": "openzaak.components.zaken.models.identification_classes.UWVIdentification",
}

ZAAK_IDENTIFICATIE_GENERATOR = config(
    "ZAAK_IDENTIFICATIE_GENERATOR",
    default="use-start-datum-year",
    documentation=DocumentationParams(
        help_text=(
            "The method of **Zaak.identificatie** generation. Possible values are: "
            f"{', '.join(f'``{opt}``' for opt in ZAAK_IDENTIFICATIE_GENERATOR_OPTIONS)} "
        )
    ),
)

DEFAULT_NOTIFICATIONS_HANDLER = "openzaak.utils.handlers.default"

STORE_FAILED_NOTIFS = True
# silence using upper case in enums
SILENCED_SYSTEM_CHECKS = SILENCED_SYSTEM_CHECKS + ["vng_api_common.enums.W001"]

# Expiry time in seconds for JWT
JWT_EXPIRY = config(
    "JWT_EXPIRY",
    default=3600,
    documentation=DocumentationParams(
        help_text="duration a JWT is considered to be valid, in seconds."
    ),
)
# leeway when comparing timestamps - non-zero value account for clock drift
# This variable is deprecated; the `TIME_LEEWAY` variable should be used for everything instead.
JWT_LEEWAY = config(
    "JWT_LEEWAY",
    default=0,
    documentation=DocumentationParams(
        help_text=(
            "JWT validation has a time aspect, usually in the form of the ``iat`` and "
            "``nbf`` claims. Clock drift between server and client can occur. This setting allows "
            "specifying the leeway in seconds, and defaults to ``0`` (no leeway). It is advised to "
            "not make this larger than a couple of minutes."
            "setting a leeway using ``JWT_LEEWAY`` will soon be deprecated, "
            "please migrate to the ``TIME_LEEWAY`` setting."
        ),
        auto_display_default=False,
    ),
)

TIME_LEEWAY = config(
    "TIME_LEEWAY",
    default=JWT_LEEWAY,
    documentation=DocumentationParams(
        help_text=(
            "Some validation & JWT validation has a time aspect (usually in the form of the ``iat`` and "
            "``nbf`` claims). Clock drift between server and client can occur. This setting allows "
            "specifying the leeway in seconds, and defaults to ``0`` (no leeway). It is advised to "
            "not make this larger than a couple of minutes."
        )
    ),
)

ZAAK_EIGENSCHAP_WAARDE_VALIDATION = config(
    "ZAAK_EIGENSCHAP_WAARDE_VALIDATION",
    default=False,
    documentation=DocumentationParams(
        help_text=(
            "``ZaakEigenschap.waarde`` is always validated against the related "
            "``Eigenschap.specificatie``. By default a mismatch is saved and reported in the "
            "``X-Warning`` response header (as in the Zaken API 1.7 standard). If this variable "
            "is set to ``true``, ``yes`` or ``1``, a mismatch is rejected with a "
            "``waarde-incorrect-format`` error instead."
        )
    ),
)

# Import settings
IMPORT_RETENTION_DAYS = config(
    "IMPORT_RETENTION_DAYS",
    default=7,
    documentation=DocumentationParams(
        help_text=(
            "an integer which specifies the number of days after which ``Import`` "
            "instances will be deleted."
        ),
        group="Documenten import",
    ),
)
IMPORT_DOCUMENTEN_BASE_DIR = config(
    "IMPORT_DOCUMENTEN_BASE_DIR",
    default=BASE_DIR / "import-data",
    documentation=DocumentationParams(
        help_text=(
            "a string value which specifies the absolute path "
            "of a directory used for bulk importing ``EnkelvoudigInformatieObject``'s. This "
            "value is used to determine the file path for each row in the import metadata "
            "file. Make sure this is an isolated directory, only used for the documenten import. "
            "By default this ``BASE_DIR / import-data`` (e.g. ``/app/import-data`` "
            "in a container)."
        ),
        auto_display_default=False,
        group="Documenten import",
    ),
)

if IMPORT_DOCUMENTEN_BASE_DIR == BASE_DIR:
    # ImproperlyConfigured seems to get swallowed when accessing django.conf.settings,
    # which causes the app to crash on not finding `CELERY_BROKER_URL` on the settings
    # object, so we raise RuntimeError instead
    raise RuntimeError(
        "Make sure IMPORT_DOCUMENTEN_BASE_DIR is an isolated directory "
        f"and *not* equal to BASE_DIR (currently: {IMPORT_DOCUMENTEN_BASE_DIR})"
    )

IMPORT_DOCUMENTEN_BATCH_SIZE = config(
    "IMPORT_DOCUMENTEN_BATCH_SIZE",
    default=500,
    documentation=DocumentationParams(
        help_text=(
            "is the number of rows that will be processed at a time. "
            "Used for bulk importing ``EnkelvoudigInformatieObject``'s."
        ),
        group="Documenten import",
    ),
)

NOTIFICATIONS_API_GET_DOMAIN = "openzaak.utils.get_openzaak_domain"

ENABLE_CLOUD_EVENTS = config(
    "ENABLE_CLOUD_EVENTS",
    default="False",
    cast=bool,
    documentation=DocumentationParams(
        help_text="**EXPERIMENTAL**: indicates whether or not cloud events should be sent to the configured endpoint for specific operations on Zaak (not ready for use in production)"
    ),
)

NOTIFICATIONS_SOURCE = config(
    "NOTIFICATIONS_SOURCE",
    default="",
    documentation=DocumentationParams(
        help_text="**EXPERIMENTAL**: the identifier of this application to use as the source in notifications and cloudevents"
    ),
)

LOG_NOTIFICATIONS_IN_DB = config(
    "LOG_NOTIFICATIONS_IN_DB",
    default=True,
    documentation=DocumentationParams(
        help_text="Indicates whether or not failed notifications/cloud events should be saved to the database"
    ),
)

NOTIFICATION_NUMBER_OF_DAYS_RETAINED = config(
    "NOTIFICATION_NUMBER_OF_DAYS_RETAINED",
    default=60,
    documentation=DocumentationParams(
        help_text="the number of days for which you wish to keep failed notifications/cloud events in the database"
    ),
)

SEND_NOTIFICATIONS_ON_DEPRECATED_CHANNELS = config(
    "SEND_NOTIFICATIONS_ON_DEPRECATED_CHANNELS",
    default=True,
    documentation=DocumentationParams(
        help_text="**EXPERIMENTAL**: indicates whether or not notifications should sent be over deprecated channels"
    ),
)


#
# SECURITY settings
#
CSRF_FAILURE_VIEW = "maykin_common.views.csrf_failure"

# This setting is used by the csrf_failure view (accounts app).
# You can specify any path that should match the request.path
# Note: the LOGIN_URL Django setting is not used because you could have
# multiple login urls defined.
LOGIN_URLS = [reverse_lazy("admin:login")]

#
# DOCUMENTEN API BACKEND CONFIGURATION
#
DOCUMENTEN_API_BACKEND = config(
    "DOCUMENTEN_API_BACKEND",
    default=DocumentenBackendTypes.filesystem,
    documentation=DocumentationParams(
        help_text=(
            "Indicates which backend should be used for the Documenten API. "
            "**WARNING**: if documents already exist in one of these backends, switching "
            "to another backend does not automatically migrate the files. "
            f"Possible options: {', '.join(f'``{v}``' for v in DocumentenBackendTypes.values)}"
        ),
        group="Documenten API",
    ),
)

#
# DOCUMENTEN API AZURE BLOB STORAGE INTEGRATION
#
AZURE_ACCOUNT_NAME = config(
    "AZURE_ACCOUNT_NAME",
    default=None,
    documentation=DocumentationParams(
        help_text=("Name of the Azure storage account."),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_CLIENT_ID = config(
    "AZURE_CLIENT_ID",
    default=None,
    documentation=DocumentationParams(
        help_text=(
            "Application (client) ID of the app registered in Azure for Open Zaak."
        ),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_TENANT_ID = config(
    "AZURE_TENANT_ID",
    default=None,
    documentation=DocumentationParams(
        help_text=("Directory (tenant) ID of the Azure AD instance."),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_CLIENT_SECRET = config(
    "AZURE_CLIENT_SECRET",
    default=None,
    documentation=DocumentationParams(
        help_text=("Client secret of the app registered in Azure for Open Zaak."),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_CONTAINER = config(
    "AZURE_CONTAINER",
    default="openzaak",
    documentation=DocumentationParams(
        help_text=(
            "Name of the Azure blob storage container where the content of Documenten will be stored. "
            "This container must already exist in Azure. "
            "**WARNING**: changing this name after documents have already been created "
            "in the old container requires manual migration of those documents."
        ),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_LOCATION = config(
    "AZURE_LOCATION",
    default="documenten",
    documentation=DocumentationParams(
        help_text=(
            "Location where the uploaded Documenten content will be stored. "
            "**WARNING**: changing this location after documents have already been created "
            "at the old location requires manual migration of those documents."
        ),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_CONNECTION_TIMEOUT_SECS = config(
    "AZURE_CONNECTION_TIMEOUT_SECS",
    default=5,
    documentation=DocumentationParams(
        help_text=(
            "Number of seconds before a timeout will be raised when making requests to "
            "Azure."
        ),
        group="Documenten API Azure Blob Storage",
    ),
)
AZURE_STORAGE_API_VERSION = config(
    "AZURE_STORAGE_API_VERSION",
    default="",
    documentation=DocumentationParams(
        help_text=(
            "The Storage API version to use for requests. Default value is the most recent "
            "service version that is compatible with the current SDK. Setting to an older "
            "version may result in reduced feature compatibility. "
            "See https://learn.microsoft.com/en-us/rest/api/storageservices/versioning-for-the-azure-storage-services "
            "for more information."
        ),
        auto_display_default=False,
        group="Documenten API Azure Blob Storage",
    ),
)

if AZURE_STORAGE_API_VERSION:
    # Only override the version if it's explicitly set, that way we can rely on the
    # default version specified by the azure-sdk if it's not explicitly set
    AZURE_CLIENT_OPTIONS = {"api_version": AZURE_STORAGE_API_VERSION}

AZURE_URL_EXPIRATION_SECS = config(
    "AZURE_URL_EXPIRATION_SECS",
    default=60,
    documentation=DocumentationParams(
        help_text=(
            "Seconds before a URL to a blob expires, set to ``None`` to never expire it. "
            "Be aware the container must have public read permissions in order to access "
            "a URL without expiration date."
        ),
        group="Documenten API Azure Blob Storage",
    ),
)


#
# DOCUMENTEN API S3 STORAGE INTEGRATION
#

# Constants
AWS_S3_USE_SSL = True
AWS_S3_VERIFY = True

# Authentication Settings
AWS_S3_ACCESS_KEY_ID = config(
    "S3_ACCESS_KEY_ID",
    default=None,
    documentation=DocumentationParams(
        help_text=("Access key ID used to authenticate with S3 storage."),
        group="Documenten API S3 Storage",
    ),
)
AWS_S3_SECRET_ACCESS_KEY = config(
    "S3_SECRET_ACCESS_KEY",
    default=None,
    documentation=DocumentationParams(
        help_text=(
            "Secret access key used together with S3_ACCESS_KEY_ID to authenticate to S3 storage."
        ),
        group="Documenten API S3 Storage",
    ),
)

# General Settings
AWS_STORAGE_BUCKET_NAME = config(
    "S3_STORAGE_BUCKET_NAME",
    default="openzaak",
    documentation=DocumentationParams(
        help_text=(
            "The name of the S3 bucket that will host the files."
            " Note: the bucket must exist already, because Open Zaak will not create it automatically."
        ),
        group="Documenten API S3 Storage",
    ),
)
AWS_S3_MAX_MEMORY_SIZE = config(
    "S3_MAX_MEMORY_SIZE",
    default=0,
    documentation=DocumentationParams(
        help_text=(
            "The maximum amount of memory (in bytes) a file can take up before being rolled over into a temporary file on disk. "
            "``0`` means that files will never roll over."
        ),
        group="Documenten API S3 Storage",
    ),
)
AWS_QUERYSTRING_EXPIRE = config(
    "S3_QUERYSTRING_EXPIRE",
    default=60,
    documentation=DocumentationParams(
        help_text=("The number of seconds that a generated URL is valid for."),
        group="Documenten API S3 Storage",
    ),
)
AWS_S3_FILE_OVERWRITE = config(
    "S3_FILE_OVERWRITE",
    default=False,
    documentation=DocumentationParams(
        help_text=(
            "By default files with the same name will have extra characters appended to avoid overwriting. "
            "Set this to ``True`` to ensure that files are overwritten instead."
        ),
        group="Documenten API S3 Storage",
    ),
)
AWS_LOCATION = config(
    "S3_LOCATION",
    default="documenten/",
    documentation=DocumentationParams(
        help_text=("A path prefix that will be prepended to all uploads."),
        group="Documenten API S3 Storage",
    ),
)
AWS_S3_REGION_NAME = config(
    "S3_REGION_NAME",
    default=None,
    documentation=DocumentationParams(
        help_text=("Name of the S3 storage region to use (eg. ``eu-west-1``)"),
        group="Documenten API S3 Storage",
    ),
)
AWS_S3_ENDPOINT_URL = config(
    "S3_ENDPOINT_URL",
    default=None,
    documentation=DocumentationParams(
        help_text=(
            "Custom S3 URL to use when connecting to S3, including scheme. Overrides region_name and use_ssl."
            "To avoid AuthorizationQueryParametersError errors, region_name should also be set."
        ),
        group="Documenten API S3 Storage",
    ),
)
AWS_S3_CUSTOM_DOMAIN = config(
    "S3_CUSTOM_DOMAIN",
    default=None,
    documentation=DocumentationParams(
        help_text=("Set this to specify a custom domain for constructed URLs."),
        group="Documenten API S3 Storage",
    ),
)
