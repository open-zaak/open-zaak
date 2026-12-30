Changelog
=========

1.33.0 (unreleased)
-------------------

.. warning::

    Database migrations up to and including Open Zaak 1.28.0 have been squashed.

    Installations running a version older than 1.28.0 must first upgrade to 
    at least 1.28.0 and complete all database migrations before upgrading to 1.33.0 or newer.


1.32.0 (2026-12-18)
-------------------

.. warning::

    Open Zaak no longer falls back to unauthenticated requests when it loads a remote
    resource for which no Service is configured. Make sure a Service is configured for
    every external API whose resources are used.

**Security patches**

* See `GHSA-3f54-3jhw-7477`_ for more information

  * Ensure ``expand`` checks the token's authorizations for every expanded object,
    including external objects and objects whose type or
    ``vertrouwelijkheidaanduiding`` is unknown
  * Ensure a zaak or document created without a ``vertrouwelijkheidaanduiding`` is
    checked against the default ``vertrouwelijkheidaanduiding`` of its type

* [:open-zaak:`2572`] Remove the fallback to unauthenticated requests for remote
  resources without a configured Service, which allowed API clients to make Open Zaak
  send requests to arbitrary URLs

.. _GHSA-3f54-3jhw-7477: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-3f54-3jhw-7477

**ZGW API upgrades**

* Upgrade the Zaken API to version 1.7.0

  * [:open-zaak:`2456`] Zaken API 1.6.0:

    * The maximum length of the ``identificatie`` of a medewerker is now 254
    * Deprecate the misspelled zaakobject ``identificatie`` in favour of
      ``aoaIdentificatie``
    * Fix the spelling of ``europese_cooperatieve_vennootschap``

  * [:open-zaak:`2538`] Add ``expand`` to the list endpoints of ``/resultaten``,
    ``/rollen``, ``/statussen``, ``/zaakinformatieobjecten``, ``/zaakobjecten`` and
    ``/zaken/{uuid}/besluiten``. Open Zaak deviates from the standard: only the documented
    expand paths are supported, up to three levels deep.
  * [:open-zaak:`2539`] Add ``fields`` to ``/zaken/_zoek``. Open Zaak deviates from the
    standard: nested selections are only supported for the documented expand paths.
  * [:open-zaak:`2471`] ``ZaakEigenschap.waarde`` is now always validated against
    ``Eigenschap.specificatie``. If it does not match, the zaakeigenschap is still saved
    and a warning is returned in the ``X-Warning`` response header, as described in the
    standard. With ``ZAAK_EIGENSCHAP_WAARDE_VALIDATION=true`` a mismatch is still rejected
    with a ``waarde-incorrect-format`` error.

* Upgrade the Documenten API to version 1.8.0

  * [:open-zaak:`2455`] Add ``isGereedVoorPublicatie`` to EnkelvoudigInformatieObject
  * [:open-zaak:`2635`] Add ``fields`` to ``/enkelvoudiginformatieobjecten/_zoek``

* Upgrade the Catalogi API to version 1.4.0

  * [:open-zaak:`2479`] Add the following read-only attributes:

    * ``zaaktypeIdentificaties`` on ``/besluittypen``
    * ``besluittypeOmschrijvingen`` on ``/catalogussen``, ``/zaaktypen`` and
      ``/informatieobjecttypen``
    * ``informatieobjecttypeOmschrijvingen`` on ``/besluittypen``, ``/catalogussen`` and
      ``/zaaktypen``
    * ``deelzaaktypeIdentificaties`` on ``/zaaktypen``
    * ``zaaktypeIdentificatie`` on the ``zaaktypenrelaties`` of a zaaktype

  * [:open-zaak:`2478`] Add ``expand`` to ``/besluittypen``, ``/catalogussen``,
    ``/eigenschappen``, ``/informatieobjecttypen``, ``/resultaattypen``, ``/roltypen``,
    ``/statustypen``, ``/zaakobjecttypen``, ``/zaaktype-informatieobjecttypen`` and
    ``/zaaktypen``. Open Zaak deviates from the standard: expansion to an arbitrary depth
    is not supported.
  * [:open-zaak:`2478`] Add ``PUT`` and ``PATCH`` to ``/catalogussen``
  * [:open-zaak:`2636`] Add ``DELETE`` to ``/catalogussen``
  * [:open-zaak:`2636`] Mark the deprecated attributes of ZaakObjectType and
    ``ResultaatType.indicatieSpecifiek`` as deprecated

* [:open-zaak:`2452`] Upgrade the Autorisaties API to version 1.1.0: add
  ``alleenIsGereedVoorPublicatie`` to Applicatie. Applicaties with it only see documents
  (and their zaakinformatieobjecten) that are ``isGereedVoorPublicatie``.

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`2537`] Add ``tsaverwijzing`` to Zaak
* [:open-zaak:`2603`] Add ``referentiecode`` to ResultaatType and StatusType. It must be
  unique, but may be reused across versions of a zaaktype.
* [:open-zaak:`2509`] Add ``primairSysteem`` to ZaakType

**New features**

* [:open-zaak:`2572`] Remote resources are fetched once per request and revalidated
  after a write, instead of being loaded again for every use
* [:open-zaak:`2647`] Only show a success message in the autorisaties admin form when
  something has changed

**Bugfixes**

* [:open-zaak:`2572`] Send ``Accept-Crs`` when loading remote resources, so zaken from
  another Zaken API can be loaded
* [:open-zaak:`2647`] Reset the scopes checkboxes when adding a component in the
  autorisaties admin form
* [:open-zaak:`2668`] Fix valid jq expressions being rejected
* [:open-zaak:`2599`] Fix deleting a ZaakBesluit in the admin: the zaak is now removed
  from the besluit
* [:open-zaak:`2542`] Fix a ``500`` when deleting a besluit linked to a zaak and an
  informatieobject
* [:open-zaak:`2530`] Validate the length of the ``inhoud`` file name of a document, and
  allow file names up to 276 characters
* [:open-zaak:`2654`] Mark the ``Accept-Crs`` header as required in the OAS
* [:open-zaak:`2655`] Fix the template of ``ref/fouten/APIException/``
* [:open-zaak:`2660`] [:open-zaak:`2676`] Fix the URLs to the VNG API specifications
* [:open-zaak:`2652`] Log updates of zaakobjecten, updates and deletions of
  zaakeigenschappen, and all changes to zaaknotities (also in the admin) in the audit
  trail of the zaak

**Project maintenance**

* [:open-api-framework:`236`] Upgrade postgres and postgis support in CI
    * Drop support for postgres 14 (EOL)
    * Drop support for postgis 3.2 and 3.5
    * Add support for postgres 18
    * Add support for postgis 3.6 and 3.7

* [:open-api-framework:`237`] Rely on the structlog setup of ``maykin-common``
* [:open-api-framework:`244`] Fix the CI job that updates the Docker Hub description
* [:open-zaak:`2647`] Replace ``defaultProps`` with default parameters for React 19
  compatibility
* Add a CLA and update the governance documentation

* Upgrade python dependencies

    * ``commonground-api-common`` to 3.2.0
    * ``maykin-common`` to 0.23.0
    * ``notifications-api-common`` to 0.13.2
    * ``djangorestframework`` to 3.18.3
    * ``gitpython`` to 3.2.1
    * ``opentelemetry-api`` to 1.45.2
    * ``opentelemetry-exporter-otlp`` to 1.45.2

    * ``filelock`` to 4.6.1
    * ``django`` to 5.2.20
    * ``virtualenv`` to 21.14.7
    * ``distlib`` to 0.4.5
    * ``platformdirs`` to 4.15.1
    * ``packaging`` to 26.4
    * ``soupsieve`` to 4.1.5
    * ``dnspython`` to 2.9.2
    * ``oauthlib`` to 4.0.1
    * ``tornado`` to 6.6.2
    * ``bracex`` to 3.3
    * ``wcmatch`` to 13.0.1

1.31.2 (2026-11-09)
-------------------

**Bugfixes**

* [:open-zaak:`2631`] Fix issue introduced in 1.31.0 that causes Documenten API requests to
  fail due to their request size exceeding 2.5MB (Django's default request body limit).
* [:open-zaak:`2623`] Fix broken autorisaties admin form.

**Project maintenance**

* [:open-zaak:`2625`] Install libxml2 and xmlsec via their -dev packages in CI
* [:open-zaak:`2625`] Upgrade playwright to 1.64.1
* [:open-zaak:`2616`] Upgrade image: postgis/postgis:17-3.5 in bin-check CI pipeline (on ubuntu-26.04)

1.31.1 (2026-10-23)
-------------------

**Bugfixes**

* [:open-zaak:`2577`] Fix responses with a stale ``ETag``, so a conditional request could
  get a ``304 Not Modified`` for a changed resource. This happened after:

  * deleting a related object, such as a rol or the resultaat of a zaak;
  * closing a hoofdzaak, for the ETags of its deelzaken;
  * adding a bestandsdeel to a document;
  * unlocking documents or resetting a zaaktype's selectielijst in the admin;
  * a deploy that changes how resources are represented.

* [:open-zaak:`2577`] Responses to requests with ``?expand=`` no longer have an ``ETag``,
  and are never a ``304 Not Modified``. Their ``ETag`` was that of the representation
  without ``expand``.
* [:open-zaak:`2577`] Writes no longer recalculate ETags: they only invalidate the ETags of
  the resources they change, and the first ``GET`` after a write calculates the ``ETag``.
  Adding documents to a zaak no longer gets slower the more documents it has.
* [:open-zaak:`2577`] A request that PostgreSQL cancels to resolve a deadlock with a
  concurrent request gets a ``503 Service Unavailable`` with ``Retry-After: 1`` instead
  of a ``500``. Nothing of it was written, so it can be retried.
* [:open-zaak:`2607`] Fix a ``500`` when updating a document's ``informatieobjecttype``
  from an external to a local one, or the other way round.

**Project maintenance**

* [:open-zaak:`2577`] Upgrade ``commonground-api-common`` to 3.1.1
* [`commonground-api-common#190`_] Remove the ``LIST_SERIALIZER_ERRORS_AS_DICT`` workaround,
  now that ``commonground-api-common`` handles DRF 3.18's list-serializer errors
* [:open-zaak:`2607`] Upgrade ``django-loose-fk`` to 2.0.1
* [:open-zaak:`2577`] Upgrade ``certifi`` to 2026.10.19, which no longer trusts the
  eMudhra root certificates
* [:open-zaak:`2577`] Record the S3 test cassettes against moto instead of MinIO, whose
  community edition is abandoned

.. _commonground-api-common#190: https://github.com/maykinmedia/commonground-api-common/issues/190

1.31.0 (2026-10-09)
-------------------

.. warning::

    Manual intervention may be required: documents may have silently lost their content.

    Three bugs could replace a document's content with another document's, without any
    error. Which ones apply depends on the storage backend, set with
    ``DOCUMENTEN_API_BACKEND`` (when unset, it's ``filesystem``):

    ==========================  =====================  ==============  =================
    ``DOCUMENTEN_API_BACKEND``  1. Large file uploads  2. Bulk import  3. Same-name save
    ==========================  =====================  ==============  =================
    ``filesystem`` (default)    affected               affected        not affected
    ``azure_blob_storage``      affected               not affected    not affected
    ``s3_storage``              affected               not affected    affected
    ==========================  =====================  ==============  =================

    #. **Large file uploads** (since 1.8.0): documents with the same ``bestandsnaam``,
       uploaded in ``bestandsdelen`` and unlocked at the same time.
    #. **Bulk import** (since 1.13.0): files with the same name, imported in the same
       month as another file or document with that name.
    #. **Same-name saves** (since 1.27.0): documents with the same name, saved at the
       same time.

    If you switched backends, consider every backend you used since 1.8.0.

    **What to do**

    Run this in an Open Zaak container. It only reads, and can run on a live
    installation:

    .. code-block:: bash

        python src/manage.py detect_overwritten_documents > report.tsv

    On Azure and S3 it makes one request per file, which can take hours for millions of
    documents; run it as a Kubernetes Job, for example. It ends with a summary:

    * **Affected**: these documents almost certainly lost their content. Expect few or
      none. Ask the application that created them to upload them again.
    * **Possible**: the command can't rule these out. Inspect them, by comparing them
      with the originals in the application that uploaded them.
    * **Unlikely**: ruled out by the timing of their uploads, under conservative
      assumptions. There can be many; most installations can leave them.

    A document that isn't listed is fine, apart from a few cases that can't be
    detected. The reasoning behind each check, when it can be wrong, how to estimate the
    remaining risk and those undetectable cases are in
    :ref:`installation_reference_overwritten_documents`.

.. warning::

  This version introduces a bug with uploads via the Documenten API, due to underlying
  library upgrades the maximum API request size is 2.5 MB, which causes issues for documenten
  with ``inhoud`` larger than 2.5MB. Version 1.31.2 fixes this issue and sets the default to
  4 GiB like it was before.

**New features**

* [:open-zaak:`2570`] Additions to Verzending admin UI

  * Display informatieobject in list view
  * Allow searching on informatieobject UUID and identificatie admin list view

* [:open-zaak:`2560`] Add werkprocesnummer postfix to UWV zaak identificatie generation

**ZGW API upgrades**

* [:open-zaak:`2453`] Upgrade Documenten API to 1.5.0

  * Add ``inhoudIsVervallen`` attribute to EnkelvoudigInformatieObject
  * Remove validation mentioned in API spec for EnkelvoudigInformatieObject that disallows PUT/PATCH if status is not ``definitief``

* [:open-zaak:`2454`] Upgrade Documenten API to 1.6.0

  * Add ``expand`` to

    * ``/enkelvoudiginformatieobjecten``
    * ``/gebruiksrechten``
    * ``/objectinformatieobjecten``
    * ``/verzendingen``

  * Add ``tonenAanInitiator`` attribute to EnkelvoudigInformatieObject
  * Update Verzending API spec helptext to correctly reflect validation

**Experimental features** (see :ref:`api_experimental`)

* [:open-archiefbeheer:`1071`] Add webhook for zaakobject date changed cloudevent for archiving purposes
* [:open-archiefbeheer:`1069`] update models and API with 'product' value for ZaakObjectType enum

**Bugfixes**

* [:open-zaak:`2592`] Fix documents with the same file name overwriting each other's content when they are saved at the same time, or imported.
* [:open-zaak:`2586`] Fix context variables not being JSON serializable in the CloudEvent webhook view
* [:open-zaak:`2484`] Fix 500 error that occurred when successfully deleting a Zaak
* [:open-zaak:`2581`] Avoid crashing view config page if configured services are missing JWT secrets
* [:open-zaak:`2570`] Fix very slow verzending admin list view
* [:open-zaak:`2313`] Use service TLS certificates when fetching remote URLs
* [:open-archiefbeheer:`1071`] Fixed a related zaakobject without an end date preventing a zaak from being closed
* [:open-zaak:`2506`] Fix 500 error for writes to ``/statustypen`` with a valid doorlooptijd
* [:open-zaak:`2426`] Fix 500 error that occurred when attempting to add a new service via the Service configuration view in the admin
* [:open-zaak:`2519`] Add constraint to allow only users with change permission to publish data

**Project maintenance**

* [:open-zaak:`2576`] Upgrade python dependencies

  * ``anyio`` to 4.14.2
  * ``commonground-api-common`` to 3.0.0
  * ``django-loose-fk`` to 2.0.0
  * ``django-setup-configuration`` to 0.13.0
  * ``djangorestframework`` to 3.18.1
  * ``djangorestframework-gis`` to 1.3.0
  * ``filelock`` to 4.0.8
  * ``gitpython`` to 3.2.0
  * ``maykin-common`` to 0.22.0
  * ``notifications-api-common`` to 0.13.1
  * ``oauthlib`` to 4.0.0
  * ``open-api-framework`` to 0.16.0
  * ``pip`` to 26.2.1
  * ``pyjwt`` to 2.15.1
  * ``sqlparse`` to 0.6.0
  * ``tornado`` to 6.5.10
  * ``urllib3`` to 2.8.0
  * ``virtualenv`` to 21.14.2
  * ``webob`` to 1.8.11
  * ``zgw-consumers`` to 2.1.0

* [:open-zaak:`2576`] Upgrade NPM dependencies
* [:open-zaak:`2590`] Export ``UWSGI_*`` defaults instead of passing explicit flags
* [:open-zaak:`2027`] Remove ``FUZZY_PAGINATION`` envvar and always use default pagination instead
* [:open-api-workflows:`64`] Add action to generate and update Docker Hub description
* [:open-api-framework:`224`] Migrate frontend toolchain from webpack to esbuild
* Update versions of dependencies used in github actions

**Documentation**

* [:open-zaak:`2592`] Add documentation about the file overwrite issue :ref:`installation_reference_overwritten_documents`.
* Use main branch instead of master for Open Zaak repo in docs

1.30.0 (2026-08-20)
-------------------

**New features**

* [:open-zaak:`2462`] Implement container health checks from ``maykin-common`` (see :ref:`installation_health_checks`).

  * Add ``celery_worker_liveness_probe.sh`` bash script for chart probes.

* [:open-zaak:`2372`] Add custom Zaak identification schema based on elfproef for UWV (see :ref:`case_identification`).

**Bugfixes**

* [:open-zaak:`2165`] Disallow empty duration (e.g. ``P0D``) for zaaktype attribute ``servicenorm`` (``null`` is still allowed).
* [:open-zaak:`2401`] Fix missing upload URLs in bestandsdelen after versioning.
* [:open-zaak:`2426`] Add slug to admin external services form to make sure the form doesn't crash

**Project maintenance**

* [:open-api-workflows:`60`] Upgrade ``open-api-workflows`` to ``v7.0.0`` and reenable OAS workflow and replace spectral-cli with vacuum.
* Configure Dependabot to keep GitHub Actions up to date, group these updates into a single PR and move the
  configuration to the ``.github`` directory.
* Configure ``actions/stale`` to automatically close stale issues and PRs.
* [:open-object:`757`] Migrate FailedNotification model along with reschedule functionality to ``notifications-api-common`` library.
* [:open-api-workflows:`60`] Reenable OAS workflow and replace spectral with vacuum.
* Change Bencher alarms for performance tests in CI to use interquartile range.
* Prevent post install scripts from running in ``.npmrc``.
* Ensure development catalogi fixtures include feature flag to use concept types.
* Upgrade NPM dependencies.
* Upgrade python dependencies.

  * ``bleach`` to 6.4.0
  * ``commonground-api-common`` to 2.14.0
  * ``cryptography`` to 50.0.0
  * ``django`` to 5.2.17
  * ``django-privates`` to 4.0.3
  * ``django-simple-certmanager`` to 4.0.0
  * [:open-api-framework:`223`] ``maykin-common`` to 0.20.1 to add product information
  * ``msal`` to 1.37.0
  * ``notifications-api-common`` to 0.13.0
  * ``open-api-framework`` to 0.14.1
  * ``pyjwt`` to 2.13.0
  * ``pyopenssl`` to 26.4.0
  * ``tornado`` to 6.5.8
  * ``zgw-consumers`` to 2.0.3
  * [:open-zaak:`2497`] ``pygraphviz`` to 2.0.1 to ensure compatibility with newer Ubuntu versions.

**Documentation**

* [:open-zaak:`2406`] Fix several issues in Zaken API and Documenten API OpenAPI specifications.

  * Remove incorrect query_parameters from schema for ``_zoek`` endpoints (zaken and enkelvoudiginformatieobjecten).
  * expand on /zaken/_zoek.

* Fix typo in documenten bulk import upload API spec for content type.

1.29.3 (2026-08-13)
-------------------

**Security patches**

* [CVE ID pending] See `GHSA-v9vp-r9j9-9889`_ for more information

  * Ensure that the API verifies that the used token has permission to read expanded objects when using ``expand``
* [CVE ID pending] See `GHSA-vpvj-hgh4-8389`_ for more information

  * Ensure catalog based authorizations are properly filtered by scope for list views
* [CVE ID pending] See `GHSA-57hf-x26f-5cmh`_ for more information

  * Fix potential DoS via user supplied jq expressions via ``/zaakobjecten`` endpoint
* [CVE ID pending] See `GHSA-7jgm-gwhh-jp8v`_ for more information

  * Fix potential stored XSS in the catalogi admin for published zaaktypen
* [CVE ID pending] See `GHSA-g7g8-qrfj-hqf7`_ for more information

  * Upgrade ``sentry-sdk`` to ``2.67.1`` to ensure that sensitive headers in requests are always scrubbed

.. _GHSA-v9vp-r9j9-9889: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-v9vp-r9j9-9889
.. _GHSA-vpvj-hgh4-8389: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-vpvj-hgh4-8389
.. _GHSA-57hf-x26f-5cmh: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-57hf-x26f-5cmh
.. _GHSA-7jgm-gwhh-jp8v: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-7jgm-gwhh-jp8v
.. _GHSA-g7g8-qrfj-hqf7: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-g7g8-qrfj-hqf7

**Maintenance**

* [:open-api-workflows:`60`] Reenable OAS workflow and replace spectral-cli with vacuum

1.29.2 (2026-07-31)
-------------------

**Bugfixes / QoL**

* [:open-zaak:`2448`] Fix error that made it impossible to close a hoofdzaak with archiefnominatie
  ``blijvend_bewaren`` (because an error occurred during the calculation of the archiving parameters for the deelzaken)
* [:open-zaak:`2448`] Change the message of the error that occurs when trying to
  close a zaak with afleidingswijze ``hoofdzaak`` (while the zaak has no hoofdzaak) from a generic
  message to: ``"De archiefactiedatum kan niet bepaald worden, omdat de
  afleidingswijze hoofdzaak gebruikt wordt, maar de zaak geen hoofdzaak heeft."``

1.29.1 (2026-07-02)
-------------------

**Bugfixes**

* [:open-zaak:`2429` / :open-zaak:`2427`] Allow closing Zaken with ``archiefnominatie=blijvend_bewaren`` when no
  ``archiefactiedatum`` can be determined. In this case the ``archiefnominatie`` is still
  stored while ``archiefactiedatum`` and ``startdatumBewaartermijn`` remain ``null``.

* [:open-zaak:`2415`] Rename environment variable ``UWSGI_PORT`` to ``OPENZAAK_PORT`` to avoid uWSGI strict-mode
  interpreting the environment variable as an unknown configuration directive, preventing
  Open Zaak from starting.

1.29.0 (2026-06-16)
-------------------

.. note::

  This version of Open Zaak contains a datamigration for documents to explicitly add
  a reference from the canonical document to the latest version of that document. This
  migration could take some time to run (it takes ~1 minute for 1 million documents).

.. note::

  The defaults for several environment variables for the ``django-log-outgoing-requests``
  configuration have changed (see :ref:`installation_env_config` > Logging)

  * ``LOG_REQUESTS`` is now ``True`` by default, instead of ``False``
  * ``LOG_OUTGOING_REQUESTS_DB_SAVE_BODY`` is now ``True`` by default, instead of ``False``
  * ``LOG_OUTGOING_REQUESTS_RESET_DB_SAVE_AFTER`` (previously not configurable) has a default of ``60`` minutes

**Security patches**

* [`CVE-2026-54657`_] See `GHSA-f29q-7rpr-jmjx`_ for more information.

  * Ensure results from ``/zaken/_zoek`` and ``/enkelvoudiginformatieobjecten/_zoek``
    endpoints are filtered according to authorizations belonging to the used token
* [`CVE-2026-55836`_] See `GHSA-x5cj-23hr-5r54`_ for more information

  * Ensure document bulk import only allows filepaths relative to the ``IMPORT_DOCUMENTEN_BASE_DIR`` to avoid path traversal
  * Change default ``IMPORT_DOCUMENTEN_BASE_DIR`` to be ``<BASE_DIR>/import-data`` (``/app/import-data`` when
    running a containerized environment) instead of ``BASE_DIR`` and disallow setting it to be equal to ``BASE_DIR``

.. _CVE-2026-54657: https://www.cve.org/CVERecord/SearchResults?query=CVE-2026-54657
.. _GHSA-f29q-7rpr-jmjx: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-f29q-7rpr-jmjx
.. _CVE-2026-55836: https://www.cve.org/CVERecord/SearchResults?query=CVE-2026-55836
.. _GHSA-x5cj-23hr-5r54: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-x5cj-23hr-5r54

**New features**

* [:open-zaak:`1877`] Allow deletion of unused published catalogi resources via admin

**Bugfixes and QoL**

* [:open-zaak:`1653`] Ensure ``ordering`` query parameter on ``/enkelvoudiginformatieobjecten`` endpoint does not
  return duplicates
* [:open-zaak:`2347`] Fix 500 error that occurred when requesting ``/zaakinformatieobjecten``, ``/objectinformatieobjecten``
  or ``/besluitinformatieobjecten`` related to incorrectly deleted EnkelvoudigInformatieObjecten
* [:open-zaak:`2347`] Ensure deleting EnkelvoudigInformatieObjecten via the admin cannot
  result in trailing canonicals
* [:open-zaak:`2347`] Ensure ``Verzending`` admin detail page loads without errors

**Project maintenance**

* [:open-zaak:`2399`] Upgrade python dependencies

  * ``django`` to 5.2.15
  * ``django-log-outgoing-requests`` to 0.9.1
  * ``factory-boy`` to 3.3.3
  * ``gitpython`` to 3.1.50
  * ``idna`` to 3.18
  * ``lxml`` to 6.1.1
  * ``maykin-common`` to 0.19.0
  * ``open-api-framework`` to 0.14.0
  * ``opentelemetry-instrumentation-celery`` to 0.59b0
  * ``opentelemetry-instrumentation-dbapi`` to 0.59b0
  * ``opentelemetry-instrumentation-psycopg`` to 0.59b0
  * ``opentelemetry-instrumentation-redis`` to 0.59b0
  * ``opentelemetry-instrumentation-requests`` to 0.59b0
  * ``pip`` to 26.1.2
  * ``pytest`` to 9.0.3
  * ``python-dotenv`` to 1.2.2
  * ``urllib3`` to 2.7.0
  * ``webob`` to 1.8.10

* [:open-zaak:`2399`] Upgrade NPM dependencies
* [:open-api-framework:`217`] Use new logos and icons in dashboard and documentation
* [:open-api-framework:`218`] Add zizmor action to lint Github actions and apply CI hardening
* [:open-zaak:`2370`] Refactor ``zaak-verwijderen`` logic and move it to signals
* [:open-zaak:`2369`] Rewrite ``config()`` calls to use ``maykin-common``

**Documentation**

* [:open-api-framework:`217`] Use new logos and icons and apply new styling
* [:open-zaak:`2369`] use Sphinx directive from ``maykin-common`` to generate environment variable documentation
* [:open-api-framework:`217`] Replace references to maykinmedia.nl with maykin.nl

1.28.5 (2026-08-13)
-------------------

**Security patches**

* [CVE ID pending] See `GHSA-v9vp-r9j9-9889`_ for more information

  * Ensure that the API verifies that the used token has permission to read expanded objects when using ``expand``
* [CVE ID pending] See `GHSA-vpvj-hgh4-8389`_ for more information

  * Ensure catalog based authorizations are properly filtered by scope for list views
* [CVE ID pending] See `GHSA-57hf-x26f-5cmh`_ for more information

  * Fix potential DoS via user supplied jq expressions via ``/zaakobjecten`` endpoint
* [CVE ID pending] See `GHSA-7jgm-gwhh-jp8v`_ for more information

  * Fix potential stored XSS in the catalogi admin for published zaaktypen
* [CVE ID pending] See `GHSA-g7g8-qrfj-hqf7`_ for more information

  * Upgrade ``sentry-sdk`` to ``2.67.1`` to ensure that sensitive headers in requests are always scrubbed

.. _GHSA-v9vp-r9j9-9889: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-v9vp-r9j9-9889
.. _GHSA-vpvj-hgh4-8389: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-vpvj-hgh4-8389
.. _GHSA-57hf-x26f-5cmh: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-57hf-x26f-5cmh
.. _GHSA-7jgm-gwhh-jp8v: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-7jgm-gwhh-jp8v
.. _GHSA-g7g8-qrfj-hqf7: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-g7g8-qrfj-hqf7

**Maintenance**

* [:open-api-workflows:`60`] Reenable OAS workflow and replace spectral-cli with vacuum

1.28.4 (2026-07-31)
-------------------

**Bugfixes / QoL**

* [:open-zaak:`2448`] Fix error that made it impossible to close a hoofdzaak with archiefnominatie
  ``blijvend_bewaren`` (because an error occurred during the calculation of the archiving parameters for the deelzaken)
* [:open-zaak:`2448`] Change the message of the error that occurs when trying to
  close a zaak with afleidingswijze ``hoofdzaak`` (while the zaak has no hoofdzaak) from a generic
  message to: ``"De archiefactiedatum kan niet bepaald worden, omdat de
  afleidingswijze hoofdzaak gebruikt wordt, maar de zaak geen hoofdzaak heeft."``

1.28.3 (2026-07-02)
-------------------

.. note::

  The environment variable used to configure the uWSGI port in the Docker
  entrypoint has been renamed from ``UWSGI_PORT`` to ``OPENZAAK_PORT``
  (see :ref:`installation_env_config`). Deployments that override the uWSGI
  port need to update their configuration accordingly.

**Bugfixes**

* [:open-zaak:`2429` / :open-zaak:`2427`] Allow closing Zaken with ``archiefnominatie=blijvend_bewaren`` when no
  ``archiefactiedatum`` can be determined. In this case the ``archiefnominatie`` is still
  stored while ``archiefactiedatum`` and ``startdatumBewaartermijn`` remain ``null``.

* [:open-zaak:`2415`] Rename environment variable ``UWSGI_PORT`` to ``OPENZAAK_PORT`` to avoid uWSGI strict-mode
  interpreting the environment variable as an unknown configuration directive, preventing
  Open Zaak from starting.

1.28.2 (2026-06-16)
-------------------

**Security patches**

* [`CVE-2026-54657`_] See `GHSA-f29q-7rpr-jmjx`_ for more information.

  * Ensure results from ``/zaken/_zoek`` and ``/enkelvoudiginformatieobjecten/_zoek``
    endpoints are filtered according to authorizations belonging to the used token
* [`CVE-2026-55836`_] See `GHSA-x5cj-23hr-5r54`_ for more information

  * Ensure document bulk import only allows filepaths relative to the ``IMPORT_DOCUMENTEN_BASE_DIR`` to avoid path traversal
  * Change default ``IMPORT_DOCUMENTEN_BASE_DIR`` to be ``<BASE_DIR>/import-data`` (``/app/import-data`` when
    running a containerized environment) instead of ``BASE_DIR`` and disallow setting it to be equal to ``BASE_DIR``

.. _CVE-2026-54657: https://www.cve.org/CVERecord/SearchResults?query=CVE-2026-54657
.. _GHSA-f29q-7rpr-jmjx: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-f29q-7rpr-jmjx
.. _CVE-2026-55836: https://www.cve.org/CVERecord/SearchResults?query=CVE-2026-55836
.. _GHSA-x5cj-23hr-5r54: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-x5cj-23hr-5r54

1.28.1 (2026-05-04)
-------------------

**Bugfixes**

* Add missing sass dependency that caused failing Docker frontend builds

1.28.0 (2026-04-14)
-------------------

**New features**

* [:open-zaak:`2182`] Ensure Zaak archiving parameters (``startdatumBewaartermijn`` and ``archiefactiedatum``) are
  recalculated if changes are made to related objects (based on the ``afleidingswijze``, see :ref:`archiving`)

  * For afleidingswijze ``ingangsdatum_besluit`` if the related ``Besluit.ingangsdatum`` changes
  * For afleidingswijze ``vervaldatum_besluit`` if the related ``Besluit.vervaldatum`` changes
  * For afleidingswijze ``eigenschap`` if the related ``ZaakEigenschap.waarde`` changes
  * For afleidingswijze ``hoofdzaak`` if the related ``hoofdzaak.einddatum`` changes
  * For afleidingswijze ``zaakobject`` if the related ``ZaakObject`` changes

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`2308`] Ensure ``zaak-gemuteerd`` cloud event is emitted for all changes
  made to a Zaak (or related resources) that could be relevant for the initiator of the Zaak (see :ref:`cloud_events` for more details).
  ``Zaak.laatstGemuteerd`` is updated for the same changes.

**Bugfixes and QoL**

* Fix ``OSError: Too many open files`` for ``/enkelvoudiginformatieobjecten`` endpoint that could occur after performing
  GETs with large page sizes
* [:open-zaak:`2348`] Add ``aanmaakdatum`` column to audittrail admin list view with optional ordering
* [:open-zaak:`2303`] Add missing ``account_blocked.html`` template
* [:open-zaak:`2319`] Fix deletion of ``ObjectInformatieObject`` via the admin interface

**Project maintenance**

* [:open-api-framework:`211`] Optimize memory usage for uWSGI and celery-flower

  * Make sure uWSGI workers restart after 1000 requests
  * Set ``FLOWER_MAX_TASKS=1000`` and ``FLOWER_MAX_WORKERS=50``

* Upgrade python dependencies

  * ``cbor2`` to 5.9.0
  * ``cffi`` to 2.0.0
  * ``commonground-api-common`` to 2.11.0
  * ``cryptography`` to 46.0.7
  * ``django`` to 5.2.13
  * ``markdown`` to 3.10.2
  * ``mozilla-django-oidc`` to 5.0.2
  * ``mozilla-django-oidc-db`` to 2.0.1
  * ``open-api-framework`` to 0.13.4
  * ``pygments`` to 2.20.0
  * ``pyjwt`` to 2.12.1
  * ``pyopenssl`` to 26.0.0
  * ``requests`` to 2.33.1
  * ``sqlparse`` to 0.5.5
  * ``tornado`` to 6.5.5
  * ``sphinx`` to 9.1.0 and remove unused extensions

* Upgrade NPM dependencies
* Add extra catalogi fixtures to test archiving
* Remove unnecessary dev packages from docker build
* Fix CodeQL warning for codeql-analysis action
* Add explicit least privilege permissions for each workflow
* Change setupconfig data for docker-compose setup to be more realistic
* Remove unused ``dump_auth_config`` script
* [:open-zaak:`2334`] Add catalogus fixture for development use
* [:open-zaak:`2334`] Make setupconfig data more usable for docker-compose setup
* [:commonground-api-common:`142`] Use exception handler registry from ``commonground-api-common`` to avoid code duplication

**Documentation**

* Update notification retry parameter defaults (see :ref:`delivery_guarantees`)
* [:open-api-framework:`213`] Consistent styling for documentation for all applications
* [:open-zaak:`2233`] Mention that ``NOTIFICATIONS_SOURCE`` is required in cloud events config documentation
* Regenerate notifcaties documentation to add substatus

1.27.4 (2026-07-31)
-------------------

**Bugfixes / QoL**

* [:open-zaak:`2448`] Fix error that made it impossible to close a hoofdzaak with archiefnominatie
  ``blijvend_bewaren`` (because an error occurred during the calculation of the archiving parameters for the deelzaken)
* [:open-zaak:`2448`] Change the message of the error that occurs when trying to
  close a zaak with afleidingswijze ``hoofdzaak`` (while the zaak has no hoofdzaak) from a generic
  message to: ``"De archiefactiedatum kan niet bepaald worden, omdat de
  afleidingswijze hoofdzaak gebruikt wordt, maar de zaak geen hoofdzaak heeft."``

1.27.3 (2026-07-02)
-------------------

**Bugfixes**

* [:open-zaak:`2429` / :open-zaak:`2427`] Allow closing Zaken with ``archiefnominatie=blijvend_bewaren`` when no
  ``archiefactiedatum`` can be determined. In this case the ``archiefnominatie`` is still
  stored while ``archiefactiedatum`` and ``startdatumBewaartermijn`` remain ``null``.

* [:open-zaak:`2415`] Rename environment variable ``UWSGI_PORT`` to ``OPENZAAK_PORT`` to avoid uWSGI strict-mode
  interpreting the environment variable as an unknown configuration directive, preventing
  Open Zaak from starting.

1.27.2 (2026-06-16)
-------------------

**Security patches**

* [`CVE-2026-54657`_] See `GHSA-f29q-7rpr-jmjx`_ for more information.

  * Ensure results from ``/zaken/_zoek`` and ``/enkelvoudiginformatieobjecten/_zoek``
    endpoints are filtered according to authorizations belonging to the used token
* [`CVE-2026-55836`_] See `GHSA-x5cj-23hr-5r54`_ for more information

  * Ensure document bulk import only allows filepaths relative to the ``IMPORT_DOCUMENTEN_BASE_DIR`` to avoid path traversal
  * Change default ``IMPORT_DOCUMENTEN_BASE_DIR`` to be ``<BASE_DIR>/import-data`` (``/app/import-data`` when
    running a containerized environment) instead of ``BASE_DIR`` and disallow setting it to be equal to ``BASE_DIR``

.. _CVE-2026-54657: https://www.cve.org/CVERecord/SearchResults?query=CVE-2026-54657
.. _GHSA-f29q-7rpr-jmjx: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-f29q-7rpr-jmjx
.. _CVE-2026-55836: https://www.cve.org/CVERecord/SearchResults?query=CVE-2026-55836
.. _GHSA-x5cj-23hr-5r54: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-x5cj-23hr-5r54

1.27.1 (2026-05-01)
-------------------

**Bugfixes**

* Add missing sass dependency that caused failing Docker frontend builds

1.27.0 (2026-02-06)
-------------------

**New features**

* Support new storage backends for Documenten API (next to the default filesystem storage)

  * [:open-zaak:`2217`] Add Azure Blob Storage backend support for Documenten API
    (see :ref:`installation_documenten_azure_blob_storage`)
  * [:open-zaak:`2282`] Add S3 storage backend support for Documenten API
    (see :ref:`installation_documenten_s3_storage`)

* [:open-zaak:`2183`] Changes related to archiving of zaken (calculation of ``startdatumBewaartermijn`` and ``archiefactiedatum``)

  * For ``afleidingswijze=vervaldatum_besluit``: ``Besluit.vervaldatum`` is no longer required at the moment of
    closing the Zaak. Instead, when the ``Besluit.vervaldatum`` is set for a closed Zaak, the archiving parameters are (re)-calculated
  * For ``afleidingswijze=eigenschap``: ``ZaakEigenschap.waarde`` is no longer required at the moment of
    closing the Zaak. Instead, when the ``ZaakEigenschap.waarde`` is set for a closed Zaak, the archiving parameters are (re)-calculated

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`2260`] Add ``gerelateerdeZaken`` attribute to ``/zaken`` endpoint
* [:open-zaak:`2260`] Mark ``Zaak.relevanteAndereZaken`` as deprecated in OAS
* [:open-zaak:`2236`] Increase maximum length for ``Rol.betrokkeneIdentificatie`` fields for ``betrokkeneType=organisatorische_eenheid``

  * ``identificatie`` max length is changed from 24 to 255
  * ``naam`` max length is changed from 50 to 255
  * ``isGehuisvestIn`` max length is changed from 24 to 255

* [:open-zaak:`2263`] Allow afleidingswijze termijn for all procestermijnen except nihil (see :ref:`archiving`)
* [:open-zaak:`2261`] Mark ``ResultaatType.brondatumArchiefprocedure.afleidingswijze=gerelateerde_zaak`` as deprecated in the OAS
* [:open-zaak:`2259`] Add ``data`` to cloudevents with attributes to enable filtering via Open Notificaties
* [:open-zaak:`2121`] Emit cloudevents for functional API endpoints (handelingsendpoints) (see :ref:`cloud_events`)
* [:open-zaak:`2265`] Emit cloud events on for actions via admin interface
* [:open-zaak:`2258`] Only emit ``zaak-gemuteerd`` for POST on ``/statussen``
* [:open-zaak:`2251` / :open-zaak:`2279`] Add handlers for ``zaak-gekoppeld`` and ``zaak-ontkoppeld`` events
  to create ZaakObjecten

.. warning::

    The ``zaak-gekoppeld`` and ``zaak-ontkoppeld`` pattern is still under active development
    and could be subject to change in future releases. It is not recommended to rely on this pattern
    in production yet.

**Bugfixes and QoL**

* [:open-zaak:`2275`] Fix 500 error when trying to download content for ``EnkelvoudigInformatieObject`` without inhoud via API
* [:open-zaak:`2274`] Properly remove the related ``inhoud`` file when an ``EnkelvoudigInformatieObject`` is removed
* [:open-zaak:`2283`] Add link to show ``Zaaknotities`` in the admin interface for the Zaken list
* [:open-zaak:`2230`] Fix PATCH operation for ``/zaaknotities`` endpoint
* [:open-zaak:`1962`] Fix 500 error in Resultaattype admin page in case the resultaattype omschrijving URL is invalid
* [:open-zaak:`2268`] Fix button to show audittrail changes in admin interface
* Fix celery logger name
* Avoid using ``event`` key in uwsgi logs

**Project maintenance**

* Upgrade python dependencies

  * ``cbor2`` to 5.8.0
  * ``django`` to 5.2.11
  * ``azure-core`` to 1.38.0
  * ``urllib3`` to 2.6.3
  * ``zgw-consumers`` to 1.2.0
  * ``notifications-api-common`` to 0.10.1
  * ``commonground-api-common`` to 2.10.7
  * ``protobuf`` to 6.33.5
  * ``virtualenv`` to 20.36.1
  * ``filelock`` to 3.20.3
  * ``pip`` to 26.0.1

* [:open-zaak:`2268`] Add playwright to testing tools to test admin interface
* Improve setup for bencher to more properly monitor performance on the ``main`` branch

**Documentation**

* Describe versioning policy in documentation (see :ref:`versioning_policy`)
* [:open-api-framework:`197`] Document maximum value of ``pageSize`` query parameter in OAS
* [:open-zaak:`2233`] Document required configuration for cloud events (see :ref:`cloud_events_configuration`)
* [:open-zaak:`2276`] Fix broken sequence diagram image for bulk import documentation

1.26.0 (2025-12-01)
-------------------

.. warning::

    Changes to format of ``setup_configuration`` data for OpenID connect

    In this release, ``mozilla-django-oidc-db`` has been updated to version 1.1.0, which requires the new data format.
    The old format is deprecated and will be removed in future releases.

    The new configuration must be used, as it splits the previous solo model configuration into ``OIDCProvider`` and ``OIDCClient``
    configurations, making it easier to re-use identity provider settings across multiple client IDs.

    Additionally, any configuration using ``django-setup-configuration`` must be updated to reflect these changes,
    as it is now split into two distinct sections: one for ``providers`` and one for ``clients``.
    This separation also exists in the admin interface, so both sections can be configured directly through the user interface.
    For example:

    .. code-block:: yaml

        providers:
          - identifier: example-provider
            # other provider settings

        clients:
          - identifier: admin-oidc
            oidc_provider_identifier: example-provider
            # other client settings

    For detailed configuration, see :ref:`Admin OIDC Configuration Step  <ref_step_mozilla_django_oidc_db.setup_configuration.steps.AdminOIDCConfigurationStep>`.
    Make sure to check which fields are marked as ``DEPRECATED`` and replace them with the fields that are mentioned as replacements.

**New features**

* [:open-api-framework:`152`] Add Open Telemetry support

  .. note::

    The OpenTelemetry SDK is **enabled by default**.

    If you do not have an endpoint to send system telemetry to, update your deployment to **disable it** by setting the environment variable:

    .. code-block:: bash

        OTEL_SDK_DISABLED=true

    If this is not done, warnings will be emitted to the container logs. The application will continue to function normally.

    All available metrics and details can be found in the :ref:`Observability documentation <installation_observability_index>`.

* [:open-api-framework:`188`] Add CSV option to ``dump_data.sh`` script (see :ref:`scripts` for more information)
* [:open-zaak:`2219`] Add support for oauth2 when making requests to external services
* [:open-zaak:`1621`] Add the ability to add a Zaaktype to an already published Besluittype
  (by adding a ``besluittypen`` field to the Zaaktype admin)

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`2203`] Add ``omschrijving__icontains`` query parameter on ``/api/v1/informatieobjecttypen``
* [:open-zaak:`2204`] Add ``omschrijving__icontains`` and ``identificatie__icontains`` query parameters on ``/api/v1/zaaktypen``
* [:open-zaak:`2178`] Add ``status`` query parameter to ``/api/v1/zaakobjecttypen``
* [:open-zaak:`2194`] Add simplified ``Zaak.betalingsindicatie`` enum values and deprecate the old values

  * ``gefactureerd``: Invoice order sent
  * ``gecrediteerd``: Credit order sent
  * ``betaald``: Payment established (for example via online checkout with direct application)
  * ``nvt``: No costs involved

* [:open-zaak:`2179`] Add ``laatstGemuteerd`` and ``laatstGeopend`` fields for Zaak
* [:open-zaak:`2179`] Emit cloud events when creating a Zaak, deleting a Zaak and setting a new Status for a Zaak (see :ref:`cloud_events`)

  * ``zaak-gemuteerd``: when creating a Zaak or setting a new Status for a Zaak
  * ``zaak-verwijderd``: when deleting a Zaak
  * ``zaak-geopend``: when the Zaak information is seen by the end user (can be triggered with a PATCH on only ``Zaak.laatstGeopend``)

.. warning::

  Cloud events are still under active development, hence they are disabled by default and considered not ready for production use!

**Bugfixes/QOL**

* [:open-zaak:`1925`] Make sure ``zaken.geforceerd-bijwerken`` scope enables adding a Besluit to a closed Zaak
* [:open-zaak:`1878`] Fix OAS for gegevensgroepen (e.g. nested objects like ``Rol.contactpersoonRol``) to be in line with reference OAS

  * Serialize gegevensgroepen as ``null`` if all of the values inside it are empty or ``null``
  * Make sure fields inside gegevensgroepen that are optional in the reference OAS are also optional in Open Zaak

* [:commonground-api-common:`134`] Ensure API errors are sent to Sentry
* [:open-zaak:`2239`] Fix bug which made it impossible to create a Rol with ``betrokkeneType=niet_natuurlijk_persoon`` with a ``verblijfsadres``
* [:open-zaak:`2215`] Raise proper 400 errors when supplying the wrong resource type in API calls
* [:open-zaak:`2200`] Fix dark mode on application authorisations admin page
* [:commonground-api-common:`127`] Regenerate API schema for ``innNnpId`` and ``inpBsn`` fields (``min_length`` was changed from 0 to 9)
* [:open-zaak:`2140`] Make sure GET on zaaktype returns ``broncatalogus`` and ``bronzaaktype`` fields

**Maintenance**

* [:open-api-framework:`191`] Upgrade nodejs to v24
* Upgrade python dependencies

  * [:open-zaak:`2219`] ``zgw-consumers`` to 1.1.0 and install oauth2 deps
  * ``pip`` to 25.3
  * ``django`` to 5.2.8
  * [:open-zaak:`1878` / :open-zaak:`2191`] ``commonground-api-common`` to 2.10.5
  * ``open-api-framework`` to 0.13.2
  * [:open-api-framework:`176`] ``django-setup-configuration`` to 0.11.0
  * [:open-api-framework:`176`] ``mozilla-django-oidc-db`` to 1.1.0
  * ``uwsgi`` to 2.0.31
  * Add OTel dependencies

* Upgrade nodejs dependencies

  * ``js-yaml`` to 4.1.1

* [:open-api-framework:`188`] Update frontend base Docker image to trixie-slim
* [:open-api-workflows:`32`] upgrade CodeQL action to v4
* [:open-zaak:`1908`] Remove deprecated CMIS integration & references
* [:open-api-workflows:`30`] add API design rules spectral ruleset and make changes to conform to rules
* [:open-api-framework:`163`] Integrate ``maykin-common``

  * New template for the landing page
  * Remove duplicate classes and functions that are already exists in the library

* Change log level from WARNING to DEBUG for log event when making request to service without configured authentication


**Documentation**

* Update configuration steps documentation for Open Notificaties API
* Revise PG hardware requirements and performance metrics

1.25.0 (2025-10-03)
-------------------

.. warning::

     The default number of ``UWSGI_THREADS`` has been changed to 4.

**New features**

* [:open-zaak:`1805`] Automatically calculate values of two date fields on ``Zaak`` if they are empty

  * ``einddatumGepland`` = ``startdatum`` + ``ZaakType.servicenormBehandeling``
  * ``uiterlijkeEinddatumAfdoening`` = ``startdatum`` + ``ZaakType.doorlooptijdBehandeling``

* [:open-api-framework:`175`] Changes to logging of handled and unhandled exceptions
  (see :ref:`manual_logging_exceptions` for more information)

  * Log events for handled API exceptions (e.g. HTTP 400) now include ``invalid_params``
  * Log events for unhandled API exceptions (e.g. HTTP 500) now include the traceback via ``exception``

* [:open-api-framework:`184`] ``setup_configuration`` now supports pulling values from
  environment variables in YAML configuration by using ``value_from`` (see `documentation`_ for more information)

.. TODO should be reference to readthedocs
.. _documentation: https://github.com/maykinmedia/django-setup-configuration/blob/main/README.rst#environment-variable-substitution

**Project maintenance**

* Upgrade dependencies

  * ``django`` to 5.2.7
  * ``pip`` to 25.2
  * ``open-api-framework`` to 0.13.1
  * ``django-csp`` to 4.0
  * [:open-api-framework:`175`] ``commonground-api-common`` to 2.10.1
  * [:open-api-framework:`184`] ``django-setup-configuration`` to 0.9.0

* [:open-api-framework:`172`] Clean up unnecessary ``mock_service_oas_get`` calls

1.24.0 (2025-09-02)
-------------------

**Experimental features** (see :ref:`api_experimental`)

* Add more convenience endpoints:

  * [:open-zaak:`2060`] ``/zaak_registreren``
  * [:open-zaak:`2062`] ``/zaak_bijwerken``
  * [:open-zaak:`2068`] ``/zaak_afsluiten``
  * [:open-zaak:`2066`] ``/zaak_verlengen``
  * [:open-zaak:`2065`] ``/zaak_opschorten``

**Bugfixes/QOL**

* Fix spelling mistake and added missing space in ``deelzaken-not-closed`` error message
* Send notification in ``send_test_notification`` command as JSON

**Project maintenance**

* [:open-api-framework:`114`] Upload performance tests results to bencher.dev to track regressions
* [:open-zaak:`2110`] Add missing tests for ``ClosedZaakMixin``
* [:open-api-framework:`179`] Monkeypatch ``requests`` to set default timeout for every request
* Upgrade dependencies:

  * [:open-api-framework:`172`] Upgrade ``zgw-consumers`` to 1.0.0
  * ``zgw-consumers-oas`` to 1.1.0
  * ``commonground-api-common`` to 2.9.0
  * ``bleach`` to 6.2.0
  * ``django-cors-headers`` to 4.7.0
  * ``django-markup`` to 1.9.1
  * ``redis`` to 6.2.0
  * ``django-redis`` to 6.0.0
  * ``djangorestframework-gis`` to 1.2.0
  * ``notifications-api-common`` to 0.8.2
  * ``prometheus-client`` to 0.22.1
  * ``tornado`` to 6.5.1
  * ``uwsgi`` to 2.0.30

**Documentation**

* [:open-zaak:`2148`] Use kubernetes environment for performance testing
* [:open-api-framework:`159`] Add UML diagrams for data models (see :ref:`uml_diagrams`)

1.23.0 (2025-08-05)
-------------------

**New features**

* [:open-zaak:`2132`] Expose ``CELERY_RESULT_EXPIRES`` environment variable (see :ref:`installation_env_config` > Celery for more information)
* [:open-api-framework:`157`] Add ``dump_data`` command for management information (see :ref:`scripts`)
* [:open-zaak:`2058`] Add logging events for write operations on all API endpoints

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`2071`] Add ``/zaaknotities`` endpoint to Zaken API
* [:open-zaak:`1946`] Add ``status__statustype`` and ``resultaat__resultaattype`` filters to ``/zaken`` endpoint

* Add convenience endpoints that combine multiple API calls into one:

  * [:open-zaak:`2067`] add ``/besluit_verwerken`` endpoint to Besluiten API
  * [:open-zaak:`2064`] add ``/document_registreren`` endpoint to Documenten API

**Bugfixes/QOL**

* [:open-zaak:`2098`] Fix 500 error when deelzaak changes status without resultaat
* [:open-zaak:`2102`] Fix 500 error when not specifying optional ``ResultaatType.brondatumArchiefprocedure`` attributes
* [:open-zaak:`2088`] Fix issue that caused Elastic APM to not show time spent on queries when connection pooling is enabled
* [:open-zaak:`2085`] Make sure read_only fields are marked as required in API schemas

**Maintenance**

* Upgrade python dependencies

  * ``celery`` to 5.5.3 (to fix Redis reconnection issues)
  * ``kombu`` to 5.5.4 (to fix Redis reconnection issues)
  * ``billiard`` to 4.2.1
  * ``tzdata`` to 2025.2
  * ``django-privates`` to 3.1.1
  * ``commonground-api-common`` to 2.8.0
  * ``notifications-api-common`` to 0.8.1

* Move database connection pooling envvars to ``open-api-framework``
* Generate autorisaties for all APIs via ``generate_data`` command

**Documentation**

* [:open-zaak:`2105`] Add description how versions are defined for zaaktypen, informatieobjecttypen and besluittypen
* [:open-zaak:`2036`] Add latest Open Zaak API specifications to docs
* Fix incorrect default in docs for ``DB_CONN_MAX_AGE``
* [:open-api-framework:`118`] Remove deployment tooling/docs

1.22.0 (2025-07-22)
-------------------

**New features**

.. note::

  The logging format has been changed from unstructured to structured with `structlog <https://www.structlog.org/en/stable/>`_.
  For more information on the available log events and their context, see :ref:`manual_logging`.

* [:open-zaak:`2045`] Add log events for create/update/delete operations for the ``/zaken`` endpoint
* [:open-zaak:`635`] Add ``TIME_LEEWAY`` environment variable to define leeway for
  time based validation via the API and JWT time validation (see :ref:`installation_env_config` > Optional for more information)

.. warning::

  ``TIME_LEEWAY`` is a replacement for the existing ``JWT_LEEWAY`` environment variable,
  ``JWT_LEEWAY`` is now marked as deprecated and will be removed in the next major release

* [:open-zaak:`1852`] Add database connection pooling environment variables (see :ref:`installation_env_config` > Database for more information)

  * ``DB_POOL_ENABLED``
  * ``DB_POOL_MIN_SIZE``
  * ``DB_POOL_MAX_SIZE``
  * ``DB_POOL_TIMEOUT``
  * ``DB_POOL_MAX_WAITING``
  * ``DB_POOL_MAX_LIFETIME``
  * ``DB_POOL_MAX_IDLE``
  * ``DB_POOL_RECONNECT_TIMEOUT``
  * ``DB_POOL_NUM_WORKERS``

.. warning::

  The connection pooling settings apply to each uWSGI process and each replica, this means
  that when running with 2 replicas and 4 processes for example, there will effectively be 8
  connection pools with the above settings. See :ref:`database_connections` for more information.

  **Experimental:** — connection pooling is *not yet recommended for production use*.
  It may not behave as expected when running uWSGI with multiple processes or threads.
  Use this feature cautiously and test thoroughly before deployment.
  See the :ref:`documentation <database_connections>` for details.

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`1148`] Add ``/substatussen`` endpoint for new ``Substatus`` resource
* [:open-zaak:`2080`] Add alias ``/zaaknummer_reserveren`` for ``/reserveer_zaaknummer`` endpoint
  and mention that ``/reserveer_zaaknummer`` will be removed in the next major release
* [:open-zaak:`2018`] Add ``/documentnummer_reserveren`` endpoint for ``EnkelvoudigInformatieObject``
* [:open-zaak:`2019`] Add optional ``amount`` attribute to ``documentnummer_reserveren`` to allow reserving identifications in bulk
* [:open-zaak:`2020`] Add optional ``amount`` attribute to ``zaaknummer_reserveren`` to allow reserving identifications in bulk

**Bugfixes and QoL**

* [:open-api-framework:`149`] Add missing theme toggle in admin interface
* [:open-api-framework:`149`] Fix light/dark themes for admin interface
* [:open-zaak:`2098`] Fix error when deelzaak changes status without resultaat

**Project maintenance**

* Add environment variable ``DB_DISABLE_SERVER_SIDE_CURSORS`` to disable server side cursors (see :ref:`installation_env_config` > Database for more information)
* [:open-api-framework:`139`] Integrate django-upgrade-check
* Upgrade dependencies

  * ``vcrpy`` to 7.0.0
  * ``Django`` to 5.2.3
  * ``requests`` to 2.32.4
  * ``urllib3`` to 2.5.0
  * ``requests-cache`` to 1.2.1
  * ``open-api-framework`` to 0.12.0
  * ``commonground-api-common`` to 2.6.7

**Documentation**

* Add documentation for archiving (see :ref:`archiving`):

  * [:open-zaak:`2002`] Add procestermijn -> afleidingswijze table to archiving documentation
  * [:open-zaak:`2002`] Add documentation on resultaattype selectielijstklasse & afleidingswijze validation

1.21.2 (2025-07-04)
-------------------

**Bugfixes and QoL**

* [:open-zaak:`2072`] Ensure archiving parameters for deelzaken are set to ``null`` when hoofdzaak is reopened
* [:open-zaak:`2041`] Add condition to fix 500 error when hoofdzaak with deelzaken changes to non eindstatus

1.21.1 (2025-05-27)
-------------------

**Bugfixes and QoL**

* [:open-zaak:`2030`] Ensure ``ondertekening`` and ``integriteit`` are not reset when doing PATCH requests on ``/enkelvoudiginformatieobjecten``
* [:open-zaak:`1907`] Ensure requests-cache does not use sqlite backend when performing catalogi/zaaktypen imports
* [:open-zaak:`2025`] Avoid doing unnecessary database query in ``EnabledMiddleware`` for non-API requests
* Do not use ``save_outgoing_requests`` log handler if ``LOG_REQUESTS`` is set to false

**Project maintenance**

* Point to main branch for README CI action badges
* Upgrade dependencies

  * [:open-api-framework:`140`] python to 3.12
  * tornado to 6.5.0
  * open-api-framework to 0.10.1
  * commonground-api-common to 2.6.4
  * django-sendfile2 to 0.7.2

* [:open-api-framework:`132`] Remove pytest and check_sphinx.py, replace with simpler commands
* Replace OAS GitHub actions workflows with single workflow
* Replace ``black``, ``isort`` and ``flake8`` with ``ruff`` and update code-quality workflow

1.21.0 (2025-05-13)
-------------------

.. warning::

    This release upgrades Django to version 5.2.1, which requires PostgreSQL version 14 or higher.
    Attempting to deploy with PostgreSQL <14 will cause errors during deployment.

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`1933`] Add query parameter to ``/roltypen`` filter on ``Roltype.omschrijving``
* [:open-zaak:`1920`] Add ``Zaak.opschorting.eerdere_opschorting`` attribute, to indicate
  whether or not a ``Zaak`` has been suspended in the past
* [:open-zaak:`1930`] Add query parameters to ``/zaken`` endpoint to filter by ``Zaak.kenmerken`` (``kenmerk__bron`` and ``kenmerk``)
* [:open-zaak:`1859`] ``Rol.betrokkeneIdentificatie.identificatie`` maximum length is changed from 24 to 128 for ``betrokkeneType: "medewerker"``

**Performance improvements**

Several changes have been implemented to reduce API response times, focused on the ``/zaken`` endpoint.

*Query optimizations:*

* [:open-zaak:`1937`] Simplify database queries to filter ``Zaak`` list based on authorizations
* [:open-zaak:`1960`] Replace ``zaak._zaaktype`` ``select_related`` with prefetch to prevent
  retrieval of a lot of duplicate data in the ``zaken`` query
* [:open-zaak:`1960`] Remove ``select_related`` on ``Zaak._zaaktype.catalogus`` for read operations,
  to reduce the number of queries
* Reduce the number of database queries (by using ``prefetch_related`` / ``select_related``)
  to speed up base performance of the following endpoints:

  * ``/besluittypen``
  * ``/informatieobjecttypen``
  * ``/statustypen``
  * ``/resultaattypen``
  * ``/zaaktypen``
  * ``/statussen``
  * ``/zaakobjecten``
  * ``/rollen``

*Other optimizations:*

* [:open-zaak:`1965`] Don't run ``expand`` related code if expand query param is unused
* [:open-zaak:`1954`] Upgrade ``django-loose-fk`` to 1.1.2 to avoid initializing the same
  serializer fields more than necessary
* [:open-zaak:`1970`] Optimize hyperlinked serializer fields by caching base endpoints to avoid overhead
* [:open-zaak:`1976`] Cache the result of ``get_queryset`` per request to avoid constructing the same queryset multiple times
* [:open-zaak:`1999`] Optimize ``current_status`` serialization by storing prefetch result on instance

**Bugfixes and QoL**

* [:open-zaak:`1837`] Fix memory retention caused by expand parameter
* [:open-zaak:`1839`] Fix closing of ``deelzaken`` that have ``afleidingswijze`` ``hoofdzaak``:

  * If a ``Zaak`` with ``afleidingswijze`` ``hoofdzaak`` is closed, the ``archiefactiedatum`` is not calculated yet
  * Once the ``hoofdzaak`` is closed, the ``archiefactiedatum`` is calculated for all
    ``deelzaken`` by using the ``startdatumBewaartermijn`` from the ``hoofdzaak``

* [:open-zaak:`1839`] Add validation to ``Zaak`` to only allows closing a ``hoofdzaak`` if all ``deelzaken`` are closed
* [:open-zaak:`1839`] Add validation to ``Zaak`` to only allow re-opening of ``deelzaken`` if the ``hoofdzaak`` is not closed
* [:open-zaak:`1962`] Fix Resultaattype admin page crashing if ``selectielijstklasse`` was not defined in Selectielijst API service
* [:open-zaak:`2011`] Show appropriate ``Zaak.betalingsindicatieWeergave`` via serializer
* [:open-zaak:`2003`] Fix broken logout button in admin interface
* [:open-zaak:`1965`] Add empty ``_expand`` attribute for detail operation if query parameter is unused, to comply with OAS
* [:open-zaak:`1949`] Add validation to ``RolType`` admin to indicate that ``ZaakType`` is a required field
* [:open-zaak:`1973`] Add missing permissions to read and delete session profiles to default groups fixture
* [:open-zaak:`1940`] Fix data migrations for large number of objects

**Project maintenance**

* Upgraded dependencies

  * Django to version 5.2.1
  * commonground-api-common to version 2.6.2
  * django-loose-fk to version 1.1.2

* Add options to ``src/manage.py generate_data`` command to generate API credentials

  * ``--generate-superuser-credentials``: client ID ``superuser`` / secret ``superuser``
  * ``--generate-superuser-credentials``:

    * client ID ``non_superuser`` / secret ``non_superuser``: has read access to the first 15 zaaktypen
    * client ID ``non_superuser_many_types`` / secret ``non_superuser_many_types``: has read access to all except the last 5 zaaktypen


1.20.0 (2025-04-03)
-------------------

**New features**

* [:open-api-framework:`59`] Add ``SITE_DOMAIN`` environment variable which will replace ``OPENZAAK_DOMAIN`` in version 3.0 (see :ref:`installation_env_config` > Optional for more information)
* [:open-zaak:`1820`] Add validation when creating/updating a ``Zaak`` / ``Status`` / ``Rol`` via the admin

**Experimental features** (see :ref:`api_experimental`)

* [:open-zaak:`1809`] Add experimental ``Rol.beginGeldigheid`` and ``Rol.eindeGeldigheid`` attributes
* [:open-zaak:`1935`] Add ``vestigingsNummer`` to ``Rol.betrokkeneIdentificatie`` for ``betrokkeneType`` ``niet_natuurlijk_persoon``
  and add deprecation warnings for ``betrokkeneType`` ``vestiging`` (will be removed in version 3.0). Additional query parameters
  to filter on ``vestigingsNummer`` were also added.

.. note::

  To migrate existing ``Rol`` objects with ``betrokkeneType`` ``vestiging`` to ``niet_natuurlijk_persoon``,
  a management command was added which can be executed using ``python src/manage.py migrate_vestigingen_to_nnps``


**Project maintenance**

* Upgrade dependencies

  * django to 5.1.7
  * jinja2 to 3.1.6
  * several NPM dependencies to fix security vulnerabilities

* Add basic performance test for Zaken list endpoint
* [:open-zaak:`1712`] More improvements to CI pipeline to speed up total run time
* Remove tj-actions/changed-files action from CI and replace it with a script
* [:open-api-framework:`115`] Always run OAS check in CI


1.19.0 (2025-03-04)
-------------------

**New features**

* [:open-zaak:`1905`] Confirm support for Postgres versions 15 and 16 and Postgis 3.4 and 3.5
* [:open-zaak:`1616`] Add ``ZAAK_IDENTIFICATIE_GENERATOR`` environment variable to support different ways
  to generate ``Zaak.identificatie``, see :ref:`installation_env_config` for more information (under "Optional").
* [:open-zaak:`1812`] Automatically fill in ``Zaak.startdatum_bewaartermijn`` when closing a ``Zaak`` (if it was
  not explicitly specified) and always use that to calculate ``Zaak.archiefactiedatum``

**Experimental features**

* [:open-notificaties:`231`] Add new kenmerk ``besluittype.catalogus`` to ``besluiten`` kanaal and ``informatieobjecttype.catalogus`` to ``documenten`` kanaal

.. warning::

    In order to use these new kenmerken, Open Notificaties must be updated to at least version 1.8.0
    and the ``src/manage.py register_kanalen`` command must be run in Open Zaak to update
    the ``besluiten`` & ``documenten`` kanaal with this new kenmerk

.. warning::

    If you are using ``django-setup-configuration`` to configure Open Zaak and Open Notificaties,
    make sure to add ``besluittype.catalogus`` to the filters of the ``besluiten`` kanaal & ``informatieobjecttype.catalogus``
    to the filters of the ``documenten`` kanaal in ``notifications_kanalen_config``.

**Bugfixes and QOL**

* [:open-zaak:`1907`] Fix import mechanism incorrectly using sqlite as cache backend

**Project maintenance**

* Upgrade dependencies:

  * django to 4.2.19
  * open-api-framework to 0.9.3
  * cryptography to 44.0.1

* [:open-zaak:`1907`] Run testsuite in CI in parallel to speed up the pipeline
* [:open-api-framework:`100`] Add quick-start workflow to test docker-compose.yml

1.18.0 (2025-02-14)
-------------------

**New features**

* [:open-zaak:`1821`] Add support for new version of ``django-setup-configuration``, the following steps were
  added/updated. For more information on how to provide configuration for these steps, see
  :ref:`installation_configuration_cli`

    * Configuration of OpenID Connect authentication for admin users (Single Sign On)
    * Configuration of ``Sites``
    * Configuration of external ``Services``
    * Configuration for notifications (which ``Service`` to use and retry settings)
    * Configuration of Selectielijst API
    * Configuration of client credentials and ``Applicaties`` for other applications to access Open Zaak
* [:open-zaak:`1581`] add audit trail for ``ZaakObject`` delete

**Experimental features**

* [:open-zaak:`1835`] add PUT endpoint for ``Rol`` resource
* [:open-zaak:`1855`] add ``zaaktype`` query param for ``informatieobjecttypen`` endpoint
* [:open-zaak:`1831`] Make ``Rol.roltoelichting`` accept empty strings and no longer required
* [:open-zaak:`1816`] add query params with partial search for ``Zaak`` resource

    * ``identificatie__icontains``
    * ``omschrijving``
    * ``zaaktype__omschrijving``
* [:open-zaak:`1827`] Add extra attributes to ``Zaak.relevanteAndereZaken``

    * ``aardRelatie``: new option ``overig``
    * ``overigeRelatie``
    * ``toelichting``
* [:open-zaak:`1836`] add zaak identity reservation endpoint ``/api/v1/reserveer_zaaknummer``

**Bugfixes and QOL**

* [:open-zaak:`1826`] Add clarification to ``RelevanteZaakRelatie.url`` help_text to explain that the ZaakTypen of the related zaken do not have to be related to eachother
* [:open-zaak:`1793`] add ``statustype_omschrijving`` to ``generate_data`` status types
* [:open-zaak:`1832`] add CSP headers to fix map on Zaak admin changeview

**Project maintenance**

* [:open-api-framework:`44`] Add github action to automatically make pull requests to update Open API Framework to the latest version

**Documentation**

* [:open-zaak:`1854`] List experimental features in :ref:`api_experimental`

1.17.0 (2025-01-17)
-------------------

**New features**

* [open-zaak/open-notificaties#156] Define kenmerk for Zaak.zaaktype.catalogus

.. warning::

    In order to use this new kenmerk, Open Notificaties must be updated to version 1.8.0
    and the ``src/manage.py register_kanalen`` command must be run in Open Zaak to update
    the ``zaken`` kanaal with this new kenmerk

.. warning::

    If you are using ``django-setup-configuration`` to configure Open Zaak and Open Notificaties,
    make sure to add ``zaaktype.catalogus`` to the filters of the ``zaken`` kanaal in ``notifications_kanalen_config``.

* [#1815] Allow files bigger than 2GB


**Bugfixes and QOL**

* [#1802] fix ``CELERY_LOGLEVEL`` not working

.. warning::

    ``LOG_STDOUT`` configuration variable now defaults to ``True`` instead of ``False``

* [maykinmedia/open-api-framework#66] updated commonground-api-common to 2.1.0
* [maykinmedia/open-api-framework#66] updated zgw-consumers to 0.35.1
* [#1830] Fix ZIO.informatieobject filter with external doc with the same host

.. warning::

    Configuring external services is now done through the `Service` model. This
    replaces the `APICredential` model in the admin interface. A data migration
    was added to move to the `Service` model. It is advised to verify the `Service`
    instances in the admin to check that the data migration was ran as expected.

    Additionally, it is advised to check the `Selectielijstconfiguratie` to see if a service
    is configured for it.

**Project maintenance**

* [maykinmedia/open-api-framework#93] install security updates for dependencies
* [maykinmedia/objects-api#463] Add trivy image scan
* [maykinmedia/open-api-framework#81] change to UV compile
* [maykinmedia/open-api-framework#92] Fix docker latest tag publish

1.16.0 (2024-11-25)
-------------------

**New features**

* [#1733] Add experimental support for registering authentication context with mandates (machtiging)
  and searching through them
* [#1783] Add ``zaaktype__not_in`` filter to ``/zaken/api/v1/zaken/_zoek`` endpoint
* [#1774] Add ``trefwoorden__overlap`` filter to ``/documenten/api/v1/enkelvoudiginformatieobjecten`` endpoint
* [#1776] Support searching zaken on ``zaaktype.omschrijving`` in the Admin
* [#1611] Add importing authorization data via yaml files as a configuration step
* [#1817] Updated OAF version to 0.9.0. This upgrade allows admin users managing their sessions through the admin.

**Bugfixes and QOL**

* [#1741] Clean orphaned ``JwtSecret`` objects when related Applicatie objects are bulk deleted in the Admin

**Project maintenance**

* [#1798] Add ``resultaattype.resultaattypeomschrijving`` into ``generate_data`` command
* [#1730] Implement `open-api-workflows <https://github.com/maykinmedia/open-api-workflows/>`_

**Documentation**

* [#1785] Add hardware requirements to the performance documentation


1.15.0 (2024-10-04)
-------------------

**New features**

* API:

  * [#1762] add dynamic pagination with ``pageSize`` parameter

**Bugfixes and QOL**

* [#1772] Change SameSite session cookie to lax to fix OIDC login not working
* [#1772] Fix API schema not showing caused by CSP errors
* [#1771] Fix migration to delete canonical documenten objects without latest versions
* [#1781] Fix setting NOTIFICATIONS_DISABLED via envvar
* [#1769] Fixed adding Authorization with catalog in the admin page
* [#1768] Change all setup configuration to disabled by default

.. warning::

    If you use configuration steps you need to explicitly set \*_ENABLE environment variables to True
    (such as SITES_CONFIG_ENABLE or NOTIF_OPENZAAK_CONFIG_ENABLE. You can find them in the documentation https://open-zaak.readthedocs.io/en/latest/installation/config/openzaak_config_cli.html )

**Documentation**

* [#1725] Document envvars
* [#1775] Add performance results for OZ versions
* [#1768] Change setup configuration description
* [#1790, #1772, #1770] remove broken links from docs

**Project maintenance**

* [#1791] Temporarily disable trivy image scan
* [#1782] Fix failing CI due to openapitools issue
* [#1763] Add zaaktype.selectielijst_procestype into generate_data command
* [#1761] Add zaaktype.identificatie into generate_data command


1.14.0 (2024-09-02)
-------------------

**New features**

* API:

    * [#1692] Added a ``DELETE`` endpoint for the ``Import`` resource and a periodic task  which removes
      ``Import`` instances older than the days specified in the environment variable ``IMPORT_RETENTION_DAYS``
    * [#1353] Allowed nested ``datumkenmerk`` for "afleidingswijze" zaakobject
    * [#1574] Optimized list endpoints by implementing fuzzy pagination which doesn't calculate "count".
      It can be turned on with ``FUZZY_PAGINATION`` environment variable
    * [#1707] Restricted creating ZaakInformatieObject and BesluitInformatieObject when EnkelvoudigInformatieObject
      canonical object doesn't have versions

* Admin:

    * [#1648] Added an option to keep same UUIDs when importing zaaktypen in the Admin
    * [#1650] Registered Audittrail model in the Admin
    * [#1661] Assigned authorizations on a per-catalogus basis
    * [#1707] Restricted creating EnkelvoudigInformatieObject canonical object without versions

.. warning::

    A periodic task to remove finished import processes required Celery Beat and
    a separate Celery Beat container to be ran (see ``docker-compose.yml``).


**Bugfixes and QOL**

* [1306] Removed non-alphanumeric validation from ``ZaakType.identificatie`` and
  ``EnkelvoudigInformatieObject.identificatie``
* [#1686] Fixed 500 status when publishing overlapping informatieobjecttypen
* [#1705] Fixed CSS style for help-text icon in the Admin
* [#1256] Showed conflicting identification number when returning a "identificatie-niet-uniek" error
* [#1695] Fixed redirect after 2FA
* [#1743] Fixed 2FA app title
* [#1737] Cleaned temporary folders in import tests

**Documentation**

* [#1691] Updated documentation for Open Zaak and Open Notificaties configuration
* [#1742] Updated documentation for Authorizations based on Catalogi

**Project maintenance**

* [#1629] Refactored Settings module to use generic settings provided by Open API Framework
* [#1701] Updated Python to 3.11
* [#1747] updated open-api-framework to 0.8.0, which includes adding CSRF, CSP and HSTS settings.
* [#1747, #1738] Bumped python dependencies due to security issues: celery, django, djangorestframework,
  mozilla-django-oidc-db, requests, sentry-sdk, setuptools, sqlparse and others
* [#1708] Added OAS checks to CI
* [#1721] Added ``DISABLE_2FA`` environment variable into "docker-compose.yml"
* [#1727] Added celery healthcheck, the example how to use it can be found in ``docker-compose.yml``
* [#1732] Filled more zaaktype attributes with ``generate_data`` command

.. warning::

    SECURE_HSTS_SECONDS has been added with a default of 31536000 seconds, ensure that
    before upgrading to this version of open-api-framework, your entire application is served
    over HTTPS, otherwise this setting can break parts of your application (see https://docs.djangoproject.com/en/4.2/ref/middleware/#http-strict-transport-security)



1.13.0 (2024-06-19)
-------------------

**New features**

* API:

  * [#1596] Added bulk import of documents (**NOTE** this change is not supported when CMIS is enabled)
  * [#1630] Added new experimental field ``communicatiekanaal_naam`` for ``Zaak`` resource
  * [#1479] Validated ``ZaakEigenschap.waarde`` by ``Eigennschap.specificatie``
  * [#1569] Added filter and sorting parameters for ``EnkelvoudigInformatieObjecten`` endpoint
  * [#1619] Changed "User-Agent" header for outgoing requests to "Open Zaak"

* Admin:

  * [#1637] Introduced two-factor authentification (2FA) for the Admin, which can be disabled by the environment variable ``DISABLE_2FA``
  * [#1382] Added ``ZaakKenmerk`` to the Admin
  * [#1587] Added read-only field ``created_on`` for ``Zaak``

**Bugfixes and QOL**

* [#1577] Allowed empty ``Zaaktype.doorlooptijd`` in the Admin
* [#1594] Checked for missing scopes in the Authorization admin form
* [#1627] Allowed ``verblijfsadres.aoaIdentificatie`` to be blank
* [#1642] Fixed cleaning autorisaties when related zaaktypen are removed
* [#1256] Showed identification number in validation errors

**Documentation**

* [#1670-#1676] Fixed typos in the documentation
* [#1679] Documented the bulk import of documents
* [#1626] Added examples how to generate JWT in several programming languages
* [#1593] Added a link to the help text for ``Zaaktype.referentieprocess.naam``
* [#1598] Converted "Environment configuration" page from .md to .rst

**Project maintenance**

* [#1597] Updated django to 4.2
* [#1666] Added `open-api-framework` dependency
* [#1582] Discontinued Foundation for Public Code stewardship
* [#1606] Removed default Notification Service
* [#1656] Updated DB image in docker-compose

.. warning::

    Two-factor authentication is enabled by default. The ``DISABLE_2FA`` environment variable
    can be used to disable it if needed.


1.12.4 (2024-05-30)
-------------------

Open Zaak 1.12.4 is a patch release:

* [#1662] Supported subpaths when rewriting host for API requests


1.12.3 (2024-05-16)
-------------------

Open Zaak 1.12.3 is a patch release:

* [#1588] Restricted rewriting host for only API requests


1.12.2 (2024-05-14)
-------------------

Open Zaak 1.12.2 is a patch release:

* [#1636] Fixed changing authorizations in the Admin


1.12.1 (2024-04-05)
-------------------

**Bugfixes and QOL**

* [#1592] Added environment variable ``LOOSE_FK_LOCAL_BASE_URLS``, which
  explicitly list allowed prefixes for local urls to fine-tune resolving
  local and remote urls, now they can be hosted within the same domain
* [#1602] Replaced `docker-compose` with `docker compose` in the CI and docs
* [#1599] Restored Nginx config for ``docker-compose.yml``.
* [#1609] Changed GH issue templates from .md to .yml


1.12.0 (2024-03-25)
-------------------

**New features**

* [#1531] Supported user-defined prefixes for Zaaktype.identificatie during zaaktype import.
* [#1533] Added a checkbox in the Catalogi admin page to auto-publish resources related to zaaktypen.
* [#1535] Refactored validation of overlapping dates for concept objects in Catalogi component.
  Now concept objects are allowed to be added without specifying an end date for the published objects.
  The validation for overlapping dates is restricted only for published objects.
* [#1572] Refactored management command ``setup_configuration`` and added support of environment variables there

**Bugfixes and QOL**

* [#1571] Fixed access to the history pages in the Admin
* [#1579] Added a unittest to ensure that ``ZaakTypeInformatieObjectType.volgnummer`` is imported correctly
* [#1504] Showed warnings to the user if no zaaktype was imported during the import process

**Documentation**

* [#1517] Restore full descriptions of enum fields in the OAS

**Project maintenance**

* [#1510] Replaced ``drf-yasg`` library to generate OAS with ``drf-spectacular``


1.11.0 (2024-02-01)
-------------------

Open Zaak 1.11.0 is a release focused on supporting the latest versions of the ZGW API standards.

Open Zaak now supports:

  * Catalogi API 1.3
  * Documenten API 1.4
  * Zaken API 1.5

**New features**

* [#1466] `Catalogi API 1.3 <https://vng-realisatie.github.io/gemma-zaken/standaard/catalogi/release_notes.html>`_
  features implemented:

    - [#1555] Removed `informatieobjecttypeOmschrijving` property from `ZaakTypeInformatieObjectType` resource
    - [#1558] Changed `besluittype.zaaktypen` property to read-only

* [#1464] `Documenten API 1.4 <https://vng-realisatie.github.io/gemma-zaken/standaard/documenten/release_notes.html>`_
  features implemented:

    - [#1545] Added `trefwoorden` property to `Enkelvoudiginformatieobject` resource, also add it as query param (**NOTE** this change is not supported when CMIS is enabled)
    - [#1522] Added `expand` query param to `enkelvoudiginformatieobjecten`, `gebruiksrechten`, `verzendingen` list and detail endpoints (**NOTE** this change is not supported when CMIS is enabled)
    - [#1522] Added `expand query param to enkelvoudiginformatieobjecten `zoek` endpoint (**NOTE** this change is not supported when CMIS is enabled)
    - [#1548] Removed validation `status!='definitief'` from update/patch for enkelvoudiginformatieobjecten
    - [#1547] Added 'DEPRECATED' mark for `verzenddatum` and `ontvangstdatum` properties of `Enkelvoudiginformatieobject` resource
    - [#1550] Added `lock` field to `BestandsDeel` response
    - [#1525] Added 'enkelvoudiginformatieobjecten' list query params to `zoek` endpoint

* [#1465] `Zaken API 1.5 <https://vng-realisatie.github.io/gemma-zaken/standaard/zaken/release_notes.html>`_
  features implemented:

    - [#1152, #1537] Added `expand` query param into zaken list and detail endpoints
    - [#1152] Add `expand` query param into zaken `_zoek` endpoint
    - [#1543] Removed `resultaattoelichting` from Zaak

**Bugfixes and QOL**

* [#1474] Fixed creating zaaktypen without catalogus in the Admin
* [#1481] Changed error code from 403 to 400 when creating zaak with incorrect zaaktype
* [#1509] Fixed importing informatieobjecttypen with empty `omschrijving_generiek` in the Admin
* [#1518] Improved Trivy configuration
* [#1497] Improved importing zaaktypen in the Admin: added sorting in the dropdown
* [#1561] Added `CSRF_TRUSTED_ORIGINS` environment variable


1.10.3 (2024-01-15)
-------------------

* [#1540] Upgraded mozilla-django-oidc-db to 0.14.1

1.10.2 (2023-12-06)
-------------------

Open Zaak 1.10.2 is a patch release

* [#1527] Added missing CSS styles for the dashboard

1.10.1 (2023-11-28)
-------------------

Open Zaak 1.10.1 is a patch release focused on security.

* [#1493] Preselected related informatieobjecttypen when importing zaaktypen in the Admin
* [#1506] Changed default for `LOG_REQUESTS` setting to `False`
* [#1507] Added Trivy into the CI as an docker image scaner
* [#1512] Moved the project from Python 3.9 to Python 3.10
* [#1512] Removed Bootstrap and jQuery from the web interface
* [#1512] Switched to Debian 12 as a base for the docker image

1.10.0 (2023-11-01)
-------------------

Open Zaak 1.10.0 is a release focused on supporting the latest versions of the ZGW API standards.

Open Zaak now supports:

  * Besluiten API 1.1
  * Catalogi API 1.2
  * Documenten API 1.3
  * Zaken API 1.4

**New features**

* [#1412] `Besluiten API 1.1 <https://vng-realisatie.github.io/gemma-zaken/standaard/besluiten/release_notes_1.1.0.html>`_
  features implemented:

    - [#1413] Added HTTP cache-related ``ETag`` header support

* [#1411] `Catalogi API 1.2 <https://vng-realisatie.github.io/gemma-zaken/standaard/catalogi/release_notes.html>`_
  features implemented:

    - [#1415] Added 'Correcties' - new permission claim for update and partial_update
    - [#1419] Added new resource `ZaakObjectType`
    - [#1485] Added query parameters `datumGeldigheid`, `omschrijving` and `zaaktypeIdentificatie`
    - [#1420] Added new date properties `beginGeldigheid`, `eindeGeldigheid`, `beginObject` and `eindeObject`
    - [#1423] Added new property `zaaktypeIdentificatie`
    - [#1421] Added new property `catalogus`
    - [#1476] Added new resource-specific properties
    - [#1483] Changed `ResultaatType.omschrijving` max length from 20 to 30
    - [#1486] Replaced unique constraint of `ZaakType.omschrijving` & `ZaakType.catalogus` with `ZaakType.identificatie` & `ZaakType.catalogus`

* [#1410] `Documenten API 1.3 <https://vng-realisatie.github.io/gemma-zaken/standaard/documenten/release_notes.html>`_
  features implemented:

    - [#1424] Added a new claim `documenten.geforceerd-bijwerken`
    - [#1433] Added a new `__zoek` endpoint for `EnkelvoudigInformatieObject`
    - [#1435] Added a new resource `Verzending` (**NOTE** this change is not supported when CMIS is enabled)
    - [#1437] Added a new property`EnkelvoudigInformatieObject.verschijningsvorm` (**NOTE** this change is not supported when CMIS is enabled)
    - [#1431] Changed description of `EnkelvoudigInformatieObject.taal`
    - [#1429] Added validation: locked documents cannot be deleted
    - [#1439] Removed validation: `EnkelvoudigInformatieObject.informatieobject` is now mutable

* [#1407] `Zaken API 1.4 <https://vng-realisatie.github.io/gemma-zaken/standaard/zaken/release_notes.html>`_
  features implemented:

    - [#1075] Added new query params `zaak_list` for rollen:
    - [#1046] Added new query param `ordering` in `zaak_list`
    - [#1446] Added new properties to `Zaak` to show subresources: `rollen`, `zaakinformatieobjecten`, `zaakobjecten`
    - [#1448] Added new archive properties to `Zaak`: `processobjectaard`
    - [#1450] Added new date query params to `zaak_list` #1450
    - [#1452] Added new properties to `Status`: `indicatieLaatstGezetteStatus`,`gezetdoor` and `zaakinformatieobjecten`
    - [#1455] Added new properties to `Rol`: `contactpersoonRol`, `afwijkendeNaamBetrokkene`, `statussen` and `Vestiging.kvkNummer`
    - [#1452] Added new properties to `ZaakInformatieObject`: `vernietigingsdatum` and `status`
    - [#1457] Added `zaakobjecttype` to `ZaakObject`
    - [#1458] Added validation of the `Zaak` with a `gearchiveerd` status
    - [#1450] Added query params to `zaak_list`: `bronorganisatie__in`, `archiefactiedatum__isnull`, `einddatum__isnull`
    - [#1460] Added values `registratiedatum` and `identificatie` to query param `ordering` in `zaak_list`
    - [#1462] Added `zaaktype__in` to `zaak__zoek` request

**Bugfixes**

  * [#1441] Fixed saving `Enkelvoudiginformatieobject` with empty `informatieobjecttype` in the Admin

**Project maintenance**

  * [#1418] Replaced `Django-Choices` with native django `TextChoices`
  * [#1417] Added `django-log-outgoing-requests` library to log outgoing requests
  * [#1471] Suported configuring `GEOS_LIBRARY_PATH` with environment variables
  * Bumped django to latest available security patch
  * Updated some other third party dependencies to newer versions

**Documentation**

  * [#1442] Updated Standard for public code assessment to 0.7.1

1.9.1 (2025-03-17)
------------------

**Bugfixes**

* [#1940] Fix data migrations for large number of objects

1.9.0 (2023-07-17)
------------------

Open Zaak 1.9.0 is a release focused on bugfixes, performance and quality of life.

**New features**

* [#1310] Added support for Elastic APM
* [#1345] Made '2020' a default year for `ReferentieLijstConfig`

**Performance**

* [#1344] Added management command to generate large amount of data for performance test
* [#1361] Optimized `GET zaken` endpoint with more efficient pagination calculation
* [#1363] Optimized `GET enkelvoudiginformatieobjecten` endpoint removing excessive DB queries for
  `BestandsDeel` objecten and calculating pagination count more efficient
* [#1365] Optimized list endpoints with more efficient pagination calculation and speeding up
  authorization filtering
* [#1370] Optimized `GET zaaktypen` endpoint adding `deelzaaktypen` to `prefetch_related`
* [#1367] Optimized `GET statussen` endpoint adding index for `datum_status_gezet`
* [#1400] Optimized `GET besluiten` endpoint removing excessive DB hits for `Besluit.previous_zaak`
* [#1374] Optimized `POST besluiten` endpoint adding index for `identificatie` field

**Bugfixes**

* [#1326] Fixed regression which appeared after URL references to external data (e.g. external
  documenten API) have been normalized in Open Zaak 1.8. Due to this regression the additional
  configuration for local services had to be introduced. Now it is resolved for all cases except
  CMIS usage.
* [#1354] Made `ObjectInformatieObject.verzoek` field optional in the admin
* [#1341] Supported spaces in `Eigenschap.specificatie.group`
* [#959] support client timezone when closing zaak and setting `Zaak.einddatum`
* [#1060] Fixed mad widget for `Zaak.zaakgeometrie` in the admin
* [#1258] Fixed 500 error when accessing documents in the admin with enabled CMIS.
  The user is notified that the documents should be accessed in the DMS
* [#1392] Showed autorisatie in the admin even if zaaktypen were not created yet

**Documentation**

* [#1309, #1383] Added performance report for sending notifications and its auto-retry mechanism
* [#1327] Documented external services configuration

**Project maintenance**

* [#1307] Moved serializer field descriptions from `__init__` to `get_fields` method
* [#1349] Updated Standard for Public Code assessment to 0.5.0
* [#1359] Updated Postman tests reference and mocks

1.8.2 (2023-02-22)
------------------

* [#1333] Fixed crash in relative URL validation in the admin
* [#1335] Fixed crash in PUT of documenten without size/content in the body
* [#1321] Fixed bug causing failed notifications to not be logged in the database anymore
* Bumped dependencies with latest (security) patches

1.8.1 (2023-01-19)
------------------

Fixed some regressions introduced in 1.8.0

* Fix EXTRA_CERTS_ENVVAR crash due to multiple imports
* [#1314] Fixed broken "Show <related objects>" links in Zaken admin

1.8.0 (2023-01-09)
------------------

Open Zaak 1.8.0 is a long-awaited feature release.

The notable new features are:

* Updated Zaken API from 1.1.2 to 1.2.0
* Updated Documenten API from to 1.1.0 (support for chunked uploads)
* Assured-delivery for notifications (see the release notes below)
* Better support for updating pointers to data in external systems that change base URL

**New features**

* [#1218] `Zaken API 1.2 <https://vng-realisatie.github.io/gemma-zaken/standaard/zaken/release_notes.html>`_
  features implemented

    - ``ZaakObject.objectTypeOverigeDefinitie`` which can refer to object type and
      object registrations not part of (existing) standards while ensuring strict
      schema validation / information for clients to visualize the data.

    - Added PUT, PATCH and DELETE operations to ``ZaakEigenschap`` and ``ZaakObject``
      resources

* [#1223] `Documenten API 1.1 <https://vng-realisatie.github.io/gemma-zaken/standaard/documenten/release_notes.html>`_
  features implemented

    - Added support for "large file uploads" via file chunking
    - Added HTTP cache-related ``ETag`` header support
    - Added ``verzoek`` type for ``ObjectInformatieObject`` object types enum
    - Remaining patches from upstream standard (see their changelog)

* [#1204] Implemented assured-delivery for notifications

    - API (and catalogus admin) actions trigger notifications that other parties may be
      subscribed to
    - Delivery of the notification to the configured Notifications API is now retried
      if it does not initially succeed
    - The amount of retries and exponential backoff parameters can be configured in the
      admin
    - Notification publishing is now async, which requires deploying background task
      worker containers (see below).

* [#1209] URL references to external data (e.g. external documenten API) are now normalized:

    - You must define an external ``Service`` for each external API that is used
    - If the external service changes their base URL, you only need to update the service
    - Provides foundation for future support for mTLS-based services

* [#1215] Added ``bin/dump_configuration.sh`` script to dump the runtime configuration
  which can then be loaded into another instance.
* [#669] Re-implemented the ``setup_configuration`` management command:

    - Added extensive command line self-documentation (available via ``--help`` flag)
    - Command actions now self-test their outcome and report problems
    - Command can be run headless for fully automated Open Zaak installations (
      deployment + runtime configuration)

* [#1280] Allow providing the ``ENVIRONMENT`` via envvar to Sentry
* [#1020] Added support for API gateways (like NLX) where Open Zaak has no publicly
  available URL. Through ``OPENZAAK_DOMAIN`` and ``OPENZAAK_REWRITE_HOST`` you can now
  configure the canonical domain without exposing internal service DNS names.
* [#621] Open Zaak no longer requires a network connection to
  ``raw.githubusercontent.com``
* [#1271] Substantially improved performance of zaak-create endpoint

**Bugfixes**

* [#1213] Ensured that the zaak status ordering is explicitly defined (most recent first)
* [#1227] Added missing validation for remote side of ``ObjectInformatieObject`` relation
* [#1233] Fixed broken OIDC session refresh
* Fixed exports of large catalogi again by reverting #998
* [#1228] return null for empty verlenging information instead of object with empty fields
* [#1247] Fixed visual regression hiding the datepicker calendar in the admin
* [#1198] Fixed broken ordering filter in the ``zaak_zoek`` operations
* [#1264] Fixed saving einddatum for published zaaktypen
* [#621] Added envvar support for the ``NOTIFICATIONS_DISABLED`` configuration parameter.
  Note that disabling notifications makes you *not compliant* with the upstream standard.
* Fixed crash for audittrail representation generation exceeding maximum allowed length
* The admin index fixture is now loaded after every migrate action, fixing missing menu
  entries in upgraded installations.
* [#1275] Fixed publishing of objects with duration widgets via the admin
* [#1281] Fixed selectielijst year in zaaktype form not being used correctly in the admin
* [#1056] Fixed incorrect notification action for IOType create
* [#1271] Fixed race condition during concurrent ``zaak.identificatie`` generation
  operations

**Documentation**

* Fixed deprecated VNG standaarden links in docs/API schemas a couple of times
* [#669] Added documentation for the ``setup_configuration`` management command and
  favour this approach over point-and-click configuration in the admin.
* [#644] Removed completed items from roadmap

**Project maintenance**

* Swapped out vng-api-common for commonground-api-common and implemented some cleanups
  there
* Extracted notifications tooling into notifications-api-common and added the dependency
* Bumped django and django-sendfile2 to latest available security patches
* Updated some other third party dependencies to newer versions
* Cleaned up test suite utilities by centralizing them in the correct package
* Added ``cmis_required`` decorator for CMIS-related tests, which automatically skips
  them if the CMIS provider is not available.
* [#1139] Removed ``django-auth-adfs*`` dependencies, finalizing the replacement started
  in 1.7.0
* Upgraded CodeQL to v2 in CI
* Show docker logs if postman tests fail in CI
* Updated notificationsconfig fixture for CI
* Refactored templates/URL structure for component landing pages
* Removed obsolete pep8/pylint config files
* Update to Standard for Public Code 0.4.0
* Don't measure the coverage of tests themselves

.. warning::

   Deployment tooling updates required - additional containers needed.

   The publishing of notifications by Open Zaak to the Notifications API is now done
   via a task queue and background workers. You need to update your deployment tooling
   to start (and monitor) these background workers.

   An example docker-compose entry (taken from our ``docker-compose.yml`` in
   github.com/open-zaak/open-zaak):

   .. code-block:: yaml

       # existing containers
       # ...

       # new container
       services:
         celery:
           image: openzaak/open-zaak:latest
           environment: *app-env
           command: /celery_worker.sh
           volumes: *app-volumes
           depends_on:
             - db
             - redis

.. warning::

   Manual intervention required for ADFS/AAD users.

   In Open Zaak 1.7.x we replaced the ADFS/Azure AD integration with the generic OIDC
   integration. If you are upgrading from an older version, you must first upgrade to
   the 1.7.x release series before upgrading to 1.8, and follow the manual intervention
   steps in the 1.7 release notes.

   After upgrading to 1.8, you can clean up the ADFS database entries by executing the
   ``bin/uninstall_adfs.sh`` script on your infrastructure.

   .. tabs::

     .. group-tab:: single-server

       .. code-block:: bash

           docker exec openzaak-0 ./bin/uninstall_adfs.sh

     .. group-tab:: Kubernetes

       .. code-block:: bash

           $ kubectl get pods
           NAME                        READY   STATUS    RESTARTS   AGE
           cache-79455b996-jxk9r       1/1     Running   0          2d9h
           nginx-8579d9dfbd-gdtbf      1/1     Running   0          2d9h
           nginx-8579d9dfbd-wz6wn      1/1     Running   0          2d9h
           openzaak-7b696c8fd5-hchbq   1/1     Running   0          2d9h
           openzaak-7b696c8fd5-kz2pb   1/1     Running   0          2d9h

           $ kubectl exec openzaak-7b696c8fd5-hchbq -- ./bin/uninstall_adfs.sh


1.7.5 (2022-11-10)
------------------

Bugfix release for zaaktype admin

* [#1275] Fixed duration fields not being saved when publishing zaaktypen
* [#1275] Fixed displaying 'empty' duration fields in a human-friendly way

1.7.4 (2022-09-28)
------------------

Bugfix release

* [#1264] Fixed updating/saving published zaaktypen via admin (for real now)
* Fixed excessively long unique representation for ``Rol`` resource in some cases,
  causing crashes due to audittrail saving.

1.7.3 (2022-09-01)
------------------

Bugfix release

* [#1233] Fixed a crash when using single-sign on via OpenID Connect
* Fixed docker-compose setup (thanks Bart Jeukendrup)
* Bumped django and django-sendfile2 to latest security patches
* Applied workaround for large catalogus export crashes
* [#1228] Made response data for empty Zaak.verlenging uniform - now always
  returns ``null`` if there is no extension
* [#1247, #1248] Fixed datepicker calendar being hidden behind another layer in the UI
* [#1198] Fixed ``ordering`` parameter in ``zaak__zoek`` POST body not being respected

1.7.2 (2022-07-26)
------------------

Fixed some issues discovered when upgrading from 1.6 or older

* [#1227] Added missing OIO relation validation when using remote resources
* [#1213] Add missing migration for Status.Meta changes
* Fixed issue in migration order

1.7.1 (2022-07-19)
------------------

Open Zaak 1.7.1 fixes some bugs discovered in 1.7.0

* [#1211] Fixed not being able to create a new version of a published zaaktype
* [#1213] Made the ordering for zaak.status explicit

1.7.0 (2022-07-08)
------------------

Open Zaak 1.7.0 is a rather big feature release.

The biggest changes are:

* Updated Zaken API from 1.0.3 to 1.1.2
* Updated Catalogi API from 1.0.0 to 1.1.1
* Admin UI improvements

**New features**

* [#1109 and #1157] Implemented Zaken API 1.1.2 - please check the upstream VNG API standards for
  more information
* [#1109] Implemented Catalogi API 1.1.1 - please check the upstream VNG API standards
  for more information
* [#1145] the log level is now configurable through environment variables
* [#1105 and #1182] Improved performance of catalogus imports
* [#510] allow filtering zaaktypen on geldigheid and publish status
* [#970] improved the handling of selectielijst in zaaktypen/resultaattypen - the admin
  now protects you better from making invalid configurations
* [#1030] The selectielijst procestypes are now refreshed when the selectielijst-year
  is changed and the selectielijstklasse choices for a resultaattype are now updated
  if the zaaktype is changed or set
* [#1085] the admin now runs more extensive validation on zaaktype publish to prevent
  misconfiguration:

    - checks that there is at least one roltype
    - checks that there is at least one resultaattype
    - checks that there are at least two status types (initial + closing)
* [#1119] the Open Zaak version number is now displayed in the in admin footer
* [#1183] updated EN -> NL translations

**Bugfixes**

* [#1130] added missing error documents
* [#1107] aligned admin validation of resultaattype-archiefprocedure with API validation
* [#979] Prevent cascading deletes when deleting a zaaktype, which would delete related
  zaken before
* [#983] allow concept zaaktype updates with published documenttypes
* [#981] allow null for eindeGeldigheid in Catalogi API
* [#992] run deelzaaktype validation for zaak.hoofdzaak.zaaktype
* [#1023] fixed zaak list returning duplicated zaken
* [#1080] fixed displaying authorization (specs) if there are no related objects
  (zaaktype/documenttype/besluittype) yet
* [#1081] Added test to confirm autorisaties are deleted when documenttypes are deleted
* [#1169] Ensure the selectielijst procestype year is derived and stored when importing
  zaaktypen
* [#1042] Fixed a number of bypasses that allowed you to edit published zaaktypen
* [#1108] Fixed crash while validating document archival status on Zaak create

**Documentation**

* Documented the API parity policy - there are now procedures for adding experimental
  features to Open Zaak
* [#1001] restructurd deployment documentation
* Documented buildkit requirement in docker-compose install
* Updated documentation for which API versions Open Zaak implements

**Project maintenance**

* [#1129] Fixed the failing api-test.nl build
* [#1136 and #1207] Bump to the latest security releases of Django
* [#1139] Refactor ADFS/AAD usage to generic OIDC library
* Update to Python 3.9
* Improved test isolation in CI build
* Replace set_context with new context system DRF (ongoing work)
* Replace raw requests usage with Service wrapper
* Remove some duplicated/bad patterns in test code
* Upgraded PyJWT dependency
* Upgraded frontend dependencies for security issues
* Removed the zds-client library mocking utility usage
* Cleaned up requests mock usage to prevent real HTTP calls from being made
* Refactored API spec mocking in tests to remove duplication and custom code
* API spec references for data validation are now pinned to release tags rather than
  commit hashes
* Reduced docker build context and image size
* Upgraded to gemma-zds-client 1.0.1
* [#1099] Added ZGW OAS tests to CI pipeline

.. warning::

   Manual intervention required for ADFS/AAD users.

   Open Zaak replaces the ADFS/Azure AD integration with the generic OIDC integration.
   On update, Open Zaak will attempt to automatically migrate your ADFS configuration,
   but this may fail for a number of reasons.

   We advise you to:

   * back up/write down the ADFS configuration BEFORE updating
   * verify the OIDC configuration after updating and correct if needed

   Additionally, on the ADFS/Azure AD side of things, you must update the Redirect URIs:
   ``https://open-zaak.gemeente.nl/adfs/callback`` becomes
   ``https://open-zaak.gemeente.nl/oidc/callback``.

   In release 1.8.0 you will be able to finalize the removal by dropping the relevant
   tables.

1.6.0 (2022-03-31)
------------------

**New features**

* Upgraded to Django 3.2 LTS version (#1098)
* Confirmed support for Postgres 13 and 14 and Postgis 3.2

**Bugfixes**

* Fixed a crash in the validation path for "zaak sluiten" where the archive status of
  related documents is checked.
* Fixed missing JWT expiry validation for audittrail endpoints and nested zaak resources
* Real IP address detection in brute-force protection should be fixed if configured
  correctly (#643)
* Fixed a wrong name in the ``ROL`` list endpoint filter parameters
* Updated the Docker base images to use slim-bullseye instead of stretch (#1097)
* Fixed NLX integration after their breaking changes and removed a bunch of custom
  code in the process (#1082)
* Fixed real IP detection in the Access logs by relying on the ``NUM_PROXIES`` config
  var (#643)
* Fixesd styles broken by bootstrap css (#1122)

**Documentation**

* Fixed 1.5.0 release date in the changelog
* Updated the FFPC assessment to version 0.2.3
* Renamed the "product steering group" to "core" group (=kerngroep)
* Updated assessment content w/r to CI location and git tag PGP signing
* Update Standard for Public Code assessment w/r to version control
* Rewrote the Kubernetes deployment documentation (#854)
* Explicitly documented the Open Zaak service dependencies (with supported version ranges)
* Documented advice to flush the caches after update to 1.6 (#1120)
* Fixed broken URL/markup in docs

**Project maintenance**

* Upgraded a number of dependencies to be compatible with Django 3.2 (#1098)
* Upgraded most dependencies to their latest available versions (#1098)
* Improved test suite to not rely on real network calls (related to #644)
* Removed some unused dev-tooling
* Enabled the newer Docker buildkit on CI
* Handled the KIC -> KC component rename
* Removed Kubernetes cluster infrastructure code/playbooks/manifests - this is not the
  scope of Open Zaak (#854)
* Updated CI/test dependencies (#1098)
* Fixed Docker Hub and docs badges

.. warning::

   Manual intervention(s) required!

   **Admin panel brute-force protection**

   Due to the ugprade of a number of dependencies, there is a new environment variable
   ``NUM_PROXIES`` which defaults to ``1`` which covers a typical scenario of deploying
   Open Zaak behind a single nginx reverse proxy. However, on Kubernetes there is
   typically an nginx reverse proxy for file serving AND an ingress operating as reverse
   proxy as well, requiring this configuration variable to be set to ``2``. Other
   deployment layouts/network topologies may also require tweaks.

   Failing to specify the correct number may result in:

   * login failures/brute-force attempts locking out your entire organization because one
     of the reverse proxies is now IP-banned - this happens if the number is too low.
   * brute-force protection may not be operational because the brute-forcer can spoof
     their IP address, this happens if the number is too high.

   Please review the documentation for more information about this configuration
   parameter.

   **Flush the caches**

   Because of the Django 2.2 -> 3.2 upgrade in the dependencies, it's likely the
   implementation details of the caches have an effect making old cached data
   incompatible with the new Django version.

   Therefore we recommend flushing the caches and let them rebuild automatically.

   On the redis containers, you can do this by getting a shell in the container and
   run the command:

   .. code-block:: bash

       redis-cli flushall


1.5.0 (2021-11-25)
------------------

**New features**

* Drop privileges in container to not run as root user (#869). **See the warning below for
  possible manual intervention!**
* Added generic OpenID Connect integration (#1002)
* Implemented ``JWT_LEEWAY`` configuration option to account for clock drift (#796)
* Enabled database connection re-use, configurable via ``DB_CONN_MAX_AGE``
* Implemented configuration option to enable query logging for debugging purposes
* Added a number of useful links to the dashboard menu. Most notably, this includes
  the link to sign up for early notices to plan around security releases in advance (#830).

**Bugfixes**

* Bumped dependencies to newer versions (old versions were known to have vulnerabilities)
* Performance improvements in Documenten API when using CMIS-adapter (#974, #985)
* Fixed process forking in container to run as PID 1 (ec51077c19d4aaef4262464fc7db19cdf9d4a82c)
* Fixed incorrect validation error code in Documents API
* Fixed missing remote ZaakInformatieObject/BesluitInformatieObject validation on
  ObjectInformatieObject delete operation
* Fixed ``identificatie`` validation in the admin interface (#890)
* Fixed broken zaak document link in admin interface (#911)
* Fixed broken built-in documentation (notifications sent by component, #980)
* Fixed autorisaties admin breaking when a lot of authorizations applied for an application (#860)
* Fixed geldigheid-overlap detection in API/admin for zaaktypen, informatieobjecttypen
  and besluittypen (#994)
* Fixed incorrect notifications being sent when a new zaaktype version is created (#1026)
* Fixed crash because of missing validation on unique-together (zaak, status.datumGezet)
  fields (#960)
* Fixed performance regression for API clients with "large" numbers of authorizations (#1057)
* Fixed a crash when the JWT ``user_id`` claim is ``null`` (#936)

**CI/CD - Deployment tooling - infrastructure**

* Renamed various codebase aspects from Travis to generic "CI" after moving to Github Actions
* Replaced Alfresco CI tooling with prebuild extension image (#931)
* Cleanup up codebase structure (#939)
* Improved Github action to detect changed files and optimized CI to only run the
  necessary parts
* Added CI check for fresh deploys with ``CMIS_ENABLED=1`` (#972)
* Various improvements to make tests more deterministic/isolated

**Documentation**

* Added missing authors to the authors list
* Fixed broken GCloud link
* Documented ``UWSGI_HTTP_TIMEOUT`` environment variable
* Documented need to synchronized clocks (#796)

**Removed features**

* Removed NLX inway configuration integration (#949, #1061)
* Removed some deployment stuff not directly related to Open Zaak (NLX, ingress)

.. warning::

   Manual intervention required!

   Open Zaak 1.5.0+ corrected an oversight where the container was running as root. This
   is no longer the case, the image from 1.5.0 and newer drops to an unprivileged user
   with User ID 1000 and Group ID 1000.

   The actions you need to take are documented explicitly in the 1.5
   :ref:`upgrade notes <installation_reference_1_5_upgrade>`. Please read these
   before attempting the upgrade - we have documented them for the various platforms
   and deployment strategies.

1.4.0 (2021-04-30)
------------------

**New features**

* Updated ADFS-integration support, now Azure AD is properly supported
* Allow selection of internal zaaktypen for related zaaktypen with user friendly
  picker (#910)
* Removed the need to register internal services as external services when using
  CMIS adapter (#938)
* More CMIS-adapter optimization

    * caching of WSDLs
    * use connection pooling for CMIS requests (#956)

* Added support for initial superuser creation via environment variables (#952)

**Bugfixes**

* Updated to Zaken API 1.0.3 specification, see the upstream `1.0.3 changelog`_.

    * ``rol_list`` operation querystring parameter fixed, from
      ``betrokkeneIdentificatie__vestiging__identificatie`` to
      ``betrokkeneIdentificatie__organisatorischeeenheid__identificatie``

* Fixed missing metadata in CMIS-adapter interface (#925)
* Improved test isolation, reducing Heisenbugs
* Improved display of catalogi without explicit name so that they're clickable in the
  admin (#891)
* Fixed broken zaaktype export for published zaaktypen (#964)

**Deployment tooling / infrastructure**

* Added configuration parameter to opt-in to use ``X-Forwarded-Host`` headers to
  determine the canonical domain of a request to Open Zaak. This is particularly useful
  when using Istio sidecars for example. (#916)
* Improved dependency management script
* Added CI check to detect improper version bumping
* Bumped version of Django Debug Toolbar to fix an SQL injection. Safe in production, as
  this dependency is not included in the published Docker images.
* Fixed deleting a Zaak with related documents with CMIS-adapter enabled (#951)

**Documentation**

* Documented advice to service providers to sign up to the OpenZaak Release Early Notice
  List and mailing list (#915)
* Updated maturity document (FFPC, #681)
* Improved post-install configuration documentation (#947)
* Documented RabbitMQ's need for minimum of 256MB RAM

**External dependency cleanup**

* Dropped nlx-url-rewriter, see manual intervention below
* Dropped drf-flex-fields, it was not used
* Upgraded Django, djangorestframework, djangorestframework-camel-case, drf-yasg & other
  related packages (#935)
* Replaced django-better-admin-arrayfield fork with upstream again
* Replaced deprecated node-sass (and libsass) with dart-sass (#962)
* Bumped a number of dependencies to their latest release to get security fixes. None
  of the vulnerabilities appeared to impact Open Zaak, but better safe than sorry.

.. warning::

   Manual intervention required

   If you're upgrading from an *older* version than 1.2.0 of Open Zaak and using NLX,
   you need to update to 1.3.5 first, and then update to the 1.4.x series.

   In 1.2.0, the configuration of external API's was reworked, migrating from the
   nlx-url-rewriter package to zgw-consumers. In 1.4.0, the nlx-url-rewriter package
   is dropped and no longer present.

.. _1.0.3 changelog: https://vng-realisatie.github.io/gemma-zaken/standaard/zaken/release_notes.html

1.3.5 (2021-03-25)
------------------

1.3.5 is another release focused on bugfixes, performance and quality of life.

**Bugfixes**

* Bumped ``cryptography`` and ``httplib2`` versions, which had some vulnerabilities
  (#856, #858, #859)
* Fixed an issue where documents were considered external when the CMIS-adapter is
  enabled (#820)
* Various fixes focused on improving the CMIS-adapter performance (#900, #881, #895)
* Bumped a number of dependencies to stable versions
* Dropped DB constraint preventing versioning of informatieobjecttypen to work as
  intended (#863)
* Fixed a crash when creating zaaktypen because of too-optimistic input validation (#850)
* Fixed a crash when using invalid query parameters when filtering the list of zaaktypen/
  informatieobjecttypen/besluittypen and related objects (#870)
* Mutations in the catalogi admin environment now send notifications similarly to how
  the same operations in the API would do (#805)
* Fixed filtering ``ZaakInformatieObjecten`` with CMIS enabled (#820)
* Fixed a crash when updating ``Zaaktype.gerelateerdeZaken`` (#851)
* Fixed incorrect and unexpected Autorisaties API behaviour for applications that are
  not "ready yet"

    * applications must have either ``heeftAlleAutorisaties`` set or have ``autorisaties``
      related to them (cfr. the standard)
    * applications not satisfying this requirement are not visible in the API (for read,
      write or delete)
    * applications not satisfying this requirement are flagged in the admin interface and
      can be filtered
    * when (zaak)typen are deleted, they're related autorisaties are too. If this leads
      to an application without autorisaties, the application is also deleted as it is
      no longer valid

* Fixed serving files for download when using CMIS-adapter and dealing with ``BytesIO``
  streams in general (#902)

**Deployment tooling / infrastructure**

* Uses new version of deployment tooling with podman support (alternative to Docker
  runtime)
* Fixed and improved configuration of the Notifications service in the
  ``setup_configuration`` management command. Generated credentials are now written
  to ``stdout`` and need to be used to configure Open Notificaties (or alternatives).
* Bumped to newer versions of Django and Jinja2, including bug- and security fixes
  (#906, #907)

**Documentation**

* Link to the mailing list added to the security documentation
* On the Github issue template you're now asked to specify which Open Zaak version
  you're using
* Updated Standard for Public Code checklist w/r to security procedures (#864)
* Documented the project dependencies with versions < 1.0 (#681)
* Updated the feature request template on Github
* Documented which security-related headers are set by the application and which on
  webserver level.
* Updated Standard for Public Code checklist w/r to using Open Standards (#679)

**New features**

* Added support for self-signed certificates, especially where Open Zaak consumes
  services hosted with self-signed (root) certificates. See the documentation on
  readthedocs for full details and how to use this. (#809)

**Cleanup**

* Removed unused and undocumented newrelic application performance monitoring integration
* Updated to pip-tools 6 to pin/freeze dependency trees

1.3.4 (2021-02-04)
------------------

A regular bugfix release.

**Bugfixes**

* Fixed incorrect protocol used in notification payloads (#802)
* Improved test suite determinism (#813, #798)
* Fixed deleting documents when CMIS is enabled (#822)
* Fixed Open Zaak compatibility with an external Documenten API

    * Fixed error logging interpolation (#817)
    * Fixed transaction management (#819)
    * Fixed some django-loose-fk bugs
    * Fixed deleting the remote ObjectInformatieObject on cascading zaak-destroy
      operations
    * Fixed ``Besluit.zaak`` nullable behaviour - now an empty string is returned
      correctly

* CMIS adapter fixes

    * Implemented Documenten API URL shortening for use with select CMIS DMSs
    * Fixed an oversight where ``Gebruiksrechten`` were not updated in the CMIS
      repository

* Removed notifications for ZIO (partial) update & destroy - the standard only
  prescribes ``create`` notifications.
* Fixed running the test suite with the ``--keepdb`` option
* Bumped a number of (frontend) dependencies following Github security notices
* Throw a command error when testing the notifications sending before correctly
  configuring the Notifications API (#667)
* Fixed Open-Zaak not accepting ``application/problem+json`` response media type in
  content negotation (#577)
* Fixed leaving "producten en diensten" blank in Zaaktype admin (#806)
* Increased the ``DATA_UPLOAD_MAX_NUMBER_FIELDS`` Django setting (#807)
* Fixed zaaktype/informatieobjecttype/besluittype publish action API documentation (#578)
* Fixed the handling of the ``SUBPATH`` environment variable (#741)

**Deployment tooling / infrastructure**

* Bumped to version 0.11.1 of the deployment tooling, which added support for:

    - flexibility in certificate configuration
    - enabled http2 in load balancer
    - improved support for additional environment variables
    - Red Hat and CentOS

* Fixed pushing the ``latest`` docker image tag to Docker Hub for builds on the master
  branch
* Open Zaak now provides Helm_ charts_ to deploy Open Zaak & Open Notificaties on
  Haven_ compliant clusters (thanks to @bartjkdp)

**Documentation**

* Fixed CI badges in READMEs
* Fixed example recipe for client application developers (#815)
* Documented the security issue process (#831)
* Added Contezza as service provider
* Removed (outdated) documentation duplication in README (#717)
* Removed ``raven test`` Sentry test command from documentation - we no longer use
  Raven but have switched to ``sentry_sdk`` instead (#721)
* Documented the need to register notification channels (#666)
* Improved & updated the API schema documentation
* Link to run-time behaviour documentation for each API component (#753)

**New features**

* Added bulk publishing options to the admin for zaaktype, informatieobjecttype and
  besluittype (#838)

.. _Helm: https://helm.sh/
.. _charts: https://github.com/maykinmedia/charts
.. _Haven: https://haven.commonground.nl/

1.3.3 (2020-12-17)
------------------

Security and bugfix release

.. warning:: this release includes a security fix for `CVE-2020-26251`_, where Open Zaak
   had a possible vulnerable CORS configuration. It is advised to update as soon as
   possible. The severity is considered low, since we haven't been able to actually
   exploit this due to mitigating additional security configuration in other aspects.

.. _CVE-2020-26251: https://github.com/open-zaak/open-zaak/security/advisories/GHSA-chhr-gxrg-64x7

The bugfixes are mostly CMIS-adapter related.

**Bugfixes**

* The Cross-Origin Resource Sharing configuration is now safe by default - no CORS is
  allowed. Environment configuration options are made available to make CORS possible
  to varying degrees, which are all opt-in. This fixes CVE-2020-26251.
* Fixed duplicate ``ObjectInformatieObject`` instances being created with CMIS enabled
  (#778)
* Fixed stale CMIS queryset cache preventing correct chained filtering (#782)
* Fixed some links being opened in new window/tab without ``norel`` or ``noreferrer``
  set in the ``rel`` attribute
* Fixed multiple ``EnkelvoudigInformatieobject`` instances having the same
  ``bronorganisatie`` and ``identificatie`` (#768). If you're not using the CMIS-adapter,
  see the manual intervention required below.
* Fixed a bug retrieving ``ObjectInformatieObject`` collection in the Documenten API
  when CMIS is enabled. This may also have affected the ``Gebruiksrechten`` resource. (#791)

**Documentation**

* Improved documentation for CMIS services configuration
* Fixed a typo in the Governance document
* Documented environment variable to disable TLS certificate validation. This should
  never be used in production, instead the certificate setup should be fixed.

**Other changes**

* Enabled CMIS-adapter logging in DEBUG mode
* Migrated CI from Travis CI to Github Actions
* Explicitly test PostgreSQL versions 10, 11 and 12 (#716)
* Optimized CI build to re-use Docker image artifacts from previous jobs
* Replaced postman.io mocks subscription with nginx container (#790)
* Avoid some unnecessary queries when CMIS is enabled
* Implemented a (likely) fix to non-deterministic behaviour in the test suite (#798)

.. warning::

    Manual intervention required.

    There is a chance that documents have been created in the Documents API with
    duplicate ``(bronorganisatie, identificatie)`` combinations.

    We've provided a management command to check and fix these occurrences.

    Run ``python src/manage.py detect_duplicate_eio --help`` in an Open Zaak container
    to get the command line options. By default, the command is interactive:

    .. tabs::

      .. group-tab:: single-server

        .. code-block:: bash

            $ docker exec openzaak-0 src/manage.py detect_duplicate_eio
            Checking 30 records ...
            Found no duplicate records.

      .. group-tab:: Kubernetes

        .. code-block:: bash

            $ kubectl get pods
            NAME                        READY   STATUS    RESTARTS   AGE
            cache-79455b996-jxk9r       1/1     Running   0          2d9h
            nginx-8579d9dfbd-gdtbf      1/1     Running   0          2d9h
            nginx-8579d9dfbd-wz6wn      1/1     Running   0          2d9h
            openzaak-7b696c8fd5-hchbq   1/1     Running   0          2d9h
            openzaak-7b696c8fd5-kz2pb   1/1     Running   0          2d9h

            $ kubectl exec openzaak-7b696c8fd5-hchbq -- src/manage.py detect_duplicate_eio
            Checking 30 records ...
            Found no duplicate records.


1.3.2 (2020-11-09)
------------------

Open Zaak 1.3.2 fixes a number of issues discovered in 1.3.1. Note that there are two
manual interventions listed below these patch notes. Please read them before updating.

**Changes**

* Added messages in the admin if the selectielijst configuration is invalid (#698)
* Applied a unique constraint on user e-mail address (if provided) (#589) - see manual
  intervention warning below.
* Upgraded to a newer version of ``zgw-consumers``, dropping the extra configuration
  field for services (#710)
* Implemented the upstream API bugfix, adding some zaken list query filters
  (https://github.com/VNG-Realisatie/gemma-zaken/issues/1686, #732)
* Added Github's code-scanning to detect vulnerable code patterns
* Updated frontend dependencies to secure versions
* Updated backend and deployment dependencies to secure versions (notably
  ``cryptography``) (#755, #756)
* [CMIS-adapter] Changed ``EnkelvoudigInformatieobject.identificatie`` generation. CMIS
  query does not (always) support ``LIKE`` queries, nor does it support aggregation
  queries (#762)

**Bugfixes**

* Fixed #711 -- changed ``Rol.omschrijving`` max_length from 20 -> 100
* Fixed input validation of binary document content (when the client forgets to base64
  encode it) (#608)
* Fixed primary keys being localized in admin URLs (#587)
* Fixed a crash when trying to download non-existant informatieobjecten (#584)
* Corrected validation of ``Eigenschap.lengte``. API and admin are now consistent, and
  decimals are now correctly interpreted (comma instead of dot) (#685)
* Fixed the ``register_kanaal`` management command auth-issue (#738)
* Fixed a bug where deleted zaaktypen had dangling ``Autorisatie`` records (#713) - see
  manual intervention warning below.
* Updated to `CMIS adapter 1.1.1`_ to fix some bugs (#760)

**Documentation**

* Update ``Governance.md`` after a number of steering group meetings
* Clarified that Ansible Galaxy roles and collections need to be installed separately
* Added a (technical) roadmap draft
* Drafted code style/code architecture principles
* Fixed a mix-up between authorizations/authentications API (#722)
* Docker image badge now points to Docker Hub
* Removed mention of Klantinteractie-API's - it's unclear what's being done with these
  API's
* Started documentation entries for developers of client/consumer applications

.. warning::

  Manual intervention required.

  E-mail addresses are used for logging in to the admin environment, which had no
  unique constraint. This is corrected in a database migration, which will crash if
  there are users with duplicate e-mail addresses. You should fix the duplicate
  addresses **BEFORE** updating.

.. warning::

    Manual intervention required.

    Some cleanup is required because of a synchronization bug. You need to run
    the following ``sync_autorisaties`` management command.

    .. tabs::

      .. group-tab:: single-server

        .. code-block:: bash

            docker exec openzaak-0 src/manage.py sync_autorisaties

      .. group-tab:: Kubernetes

        .. code-block:: bash

            $ kubectl get pods
            NAME                        READY   STATUS    RESTARTS   AGE
            cache-79455b996-jxk9r       1/1     Running   0          2d9h
            nginx-8579d9dfbd-gdtbf      1/1     Running   0          2d9h
            nginx-8579d9dfbd-wz6wn      1/1     Running   0          2d9h
            openzaak-7b696c8fd5-hchbq   1/1     Running   0          2d9h
            openzaak-7b696c8fd5-kz2pb   1/1     Running   0          2d9h

            $ kubectl exec openzaak-7b696c8fd5-hchbq -- src/manage.py sync_autorisaties

.. _CMIS adapter 1.1.1: https://github.com/open-zaak/cmis-adapter/blob/master/CHANGELOG.rst

1.3.1 (2020-08-31)
------------------

**Changes**

* Updated CMIS-adapter to 1.1 featuring support CMIS 1.0 Webservice binding and
  various new configuration options.
* Added support for configurable Selectielijst years to retrieve specific years
  from the Selectielijst API (#689)
* Prevent error monitoring from logging special personal data (#696)

**Bugfixes**

* Accept comma separated in ``EigenschapSpecificatie.waardenverzameling`` (#686)

**Documentation**

* Added SPDX license headers and check.
* Added Docker storage hint to make sure users run the Docker containers on
  volumes with enough disk space.

1.3.0 (2020-07-29)
------------------

Version 1.3.0 of Open Zaak introduces some new features, quality of life changes and
fixes bugs discovered in 1.2.0.

There is no 1.2.1 bugfix release. Upgrading from 1.2.0 to 1.3.0 requires no manual
intervention.

**What's new?**

* Added *experimental* support for CMIS backends for the Documenten API, as an
  alternative to Open Zaak database + filesystem. See the documentation for more details.
* Added a feature flag to allow unpublished ``*Typen`` to be used. This should only be
  used in Proof-of-concept environments, as it violates the VNG standard.
* Added a number of CLI commands for initial Open Zaak setup following installation. See
  the documentation for more details.
* Implemented extra ``zaak_list`` filters, added in 1.0.2 of the Zaken API standard

    - ``maxVertrouwelijkheidaanduiding``
    - ``betrokkene``
    - ``betrokkeneType``
    - ``omschrijvingGeneriek``
    - ``natuurlijk persoon BSN``
    - ``medewerker identificatie``

**Bugfixes and general QOL changes**

* Positioned the Foundation for Public Code and checked Open Zaak against their
  standard/guidelines
* The documentation now includes a Public Code checklist
* Added Code of Conduct
* Added Governance documentation
* Fixed running tests with ``--keepdb`` option
* Fixed the admin form for ``Zaaktype-Informatieobjecttype`` relation
* Fixed importing a ``Zaaktype-Informatieobjecttype`` with a ``Statustype`` relation
* Improved documentation for deploying on Kubernetes
* Added English version of README
* Fixed configuration form for external services when the NLX directory has not been
  configured (yet)
* Fixed ``BesluitType`` create in the admin (#594)
* Added and documented performance-profiling tooling for Open Zaak developers
* Fixed performance regression in ``zaak_list`` endpoint operation :zap:
* Fixed a crash on malformed UUIDs in endpoint URLs that expect a valid UUID 4 pattern
* Added the environment configuration reference to the published documentation
* Refactored notifications/selectielijst configuration to use the external services
  configuration
* Fixed ``EigenschapSpecificatie.waardenverzameling`` default value (empty list) (#611)
* Fixed missing validation on (zaaktype, eigenschapnaam) uniqueness
* Added Slack invite link
* Relaxed Resultaat.afleidingswijze validation in the admin too (see also ``6e38b865c``)
* Improved "Contributing" section

1.2.0 (2020-04-20)
------------------

New feature release and a set of bugfixes included.

**Features**

* Update admin layout version
* #507 -- use the original filename when downloading a document from the admin
* Reworked configuration of external APIs
* Added option to specify your NLX outway location and network
* Added the ability to enable/disable APIs offered by Open Zaak
* Added the option to configure external APIs, optionally selecting services from the
  NLX network.
* Added support for custom OAS urls. **Note** that you need to add them manually
  in ``zgw_consumers.Service`` for existing APIs (you can do it in the admin).

**Bugfixes**

* Bumped a number of libraries to their latest security releases
* #511 -- fix saving of resultaattype if bewaartermijn is null
* #495 -- use correct page titles for api schemas per component
* #318 -- Fixed (BesluitType)Admin M2M relations so that they show content from the same
  catalogus only
* Fixed Document inhoud base64 validation
* Enabled pre-filling the informatieobjecttype in zaaktype-informatieobjecttype admin
* #532 -- fixed issue with ``Resultaattype.omschrijving_generiek`` not updating
* #551 -- ensure client credentials are deleted when an ``Applicatie`` is deleted in
  in the admin
* #543 -- fix error when trying to create a document in the admin
* Fixed creating a Zaaktype with partial ``referentieProces`` gegevensgroep
* #553 -- made Eigenschap.specificatie required in admin
* #557 -- fix handling of ``brondatumArchiefProcedure: null``
* #558 -- fixed ``ZaakBesluit`` ``DELETE`` calls
* #556 -- fixed admin crash for resultaattype when the related zaaktype does not have
  a selectielijst procestype set
* #559 -- fixed deploying Open Zaak on a subpath (as opposed to on its own (sub)domain)
* #554 -- fixed admin crash when related informatieobjecttypen/besluiten are not
  available for a given zaak.
* #562 -- fixed nested ``Eigenschap.specificatie`` being ignored

**Documentation**

* Documentation minimal version of required development tooling
* #299 -- Fixed notification documentation generation
* Updated PR template
* #534 -- updated documentation links in the API specs

1.1.1 (2020-03-13)
------------------

Bugfix release w/r to deployment and ADFS

* Added option to disable group sync in ADFS login. If the ADFS provider
  does not provide the group claim, this would otherwise reset the user
  groups you carefully configured.
* Updated single-server deployment to make sure the web-server can read
  and serve uploaded files through the Documenten API.

1.1.0 (2020-03-11)
------------------

New feature release. Note that this is **not** yet an implementation of the 1.1.x API
specs!

* Included playbooks for NLX deployment
* Added communication channels to the docs (i.e. - how to find/contact us!)
* Added ADFS support (i.e. you can now log in to the admin with ADFS)
* Fixed some deployment tooling

1.0.4 (2020-03-05)
------------------

Improved support for integration with other APIs, most notably BAG/BRT APIs from the
kadaster (see https://www.pdok.nl). This increases the usability of ZaakObject relations.

* Added api-test.nl badge - proves that Open Zaak is compliant with the
  *API's voor zaakgericht werken* standard
* Added small documentation improvements
* Updated notification setup instructions
* Added support for API authentication with a simple *API key* (such as BAG or BRT)
* Added support for URL transformation so that data-fetching is forced over NLX

1.0.3 (2020-02-25)
------------------

Fixed infrastructure on single-server where Open Zaak and Open
Notificaties run on the same machine.

1.0.2 (2020-02-19)
------------------

Bugfixes and usability improvements

* Improve selectielijst-resultaten display in ResultaatType admin (#480)
* Improved production description
* Fixed file permissions for installation on single-server (#481)

1.0.1 (2020-02-17)
------------------

Bugfixes from initial release

* Added version information to Docker image
* Added better admin validation in various places [prevent crashes]
* Updated some documentation
* Fixed Besluiten API spec defects
* Fixed rendering the admin detail pages for read-only resources
* Fixed the cache for resultaattypeomschrijvinggeneriek
* Updated to latest Django security release
* Improved help-text for read-only fields
* Fixed CI

1.0.0 (2020-02-06)
------------------

🎉 First release of Open Zaak.

Features:

* Zaken API implementation
* Documenten API implementation
* Catalogi API implementation
* Besluiten API implementation
* Autorisaties API implementation
* Support for external APIs
* Admin interface to manage Catalogi
* Admin interface to manage Applicaties and Autorisaties
* Admin interface to view data created via the APIs
* NLX ready (can be used with NLX)
* Documentation on https://open-zaak.readthedocs.io/
* Deployable on Kubernetes, single server and as VMware appliance
* Automated test suite
* Automated deployment
