# SPDX-License-Identifier: EUPL-1.2
# Copyright (C) 2019 - 2020 Dimpact
"""
Als burger wil ik alle meldingen kunnen inzien in mijn omgeving, binnen mijn
gemeente zodat ik weet wat er speelt of dat een melding al gedaan is.

ref: https://github.com/VNG-Realisatie/gemma-zaken/issues/42
"""

from datetime import date

from django.contrib.gis.geos import Point
from django.test import override_settings, tag

import requests_mock
from rest_framework import status
from rest_framework.test import APITestCase
from vng_api_common.tests import TypeCheckMixin, get_validation_errors, reverse

from openzaak.components.catalogi.tests.factories import ZaakTypeFactory
from openzaak.tests.utils import JWTAuthMixin

from .constants import POLYGON_AMSTERDAM_CENTRUM
from .factories import StatusFactory, ZaakFactory
from .utils import ZAAK_READ_KWARGS, ZAAK_WRITE_KWARGS as POST_KWARGS, get_operation_url


@override_settings(ALLOWED_HOSTS=["testserver", "openzaak.nl"])
class US42TestCase(JWTAuthMixin, TypeCheckMixin, APITestCase):
    heeft_alle_autorisaties = True

    def test_anoniem_binnen_ams_centrum_district(self):
        """
        Test dat zaken binnen een bepaald gebied kunnen opgevraagd worden.
        """
        # in district
        zaak = ZaakFactory.create(zaakgeometrie=Point(4.887990, 52.377595))  # LONG LAT
        # outside of district
        ZaakFactory.create(zaakgeometrie=Point(4.905650, 52.357621))
        # no geo set
        ZaakFactory.create()

        url = get_operation_url("zaak__zoek")

        response = self.client.post(
            url,
            {
                "zaakgeometrie": {
                    "within": {
                        "type": "Polygon",
                        "coordinates": [POLYGON_AMSTERDAM_CENTRUM],
                    }
                }
            },
            **POST_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response_data = response.json()["results"]
        self.assertEqual(len(response_data), 1)
        detail_url = get_operation_url("zaak_read", uuid=zaak.uuid)
        self.assertEqual(response_data[0]["url"], f"http://testserver{detail_url}")

    def test_filter_ook_zaaktype(self):
        zaaktype1 = ZaakTypeFactory.create()
        zaaktype2 = ZaakTypeFactory.create()
        zaaktype1_url = reverse(zaaktype1)

        # both in district
        ZaakFactory.create(zaakgeometrie=Point(4.887990, 52.377595), zaaktype=zaaktype1)
        ZaakFactory.create(zaakgeometrie=Point(4.887990, 52.377595), zaaktype=zaaktype2)

        url = get_operation_url("zaak__zoek")

        response = self.client.post(
            url,
            {
                "zaakgeometrie": {
                    "within": {
                        "type": "Polygon",
                        "coordinates": [POLYGON_AMSTERDAM_CENTRUM],
                    }
                },
                "zaaktype": f"http://openzaak.nl{zaaktype1_url}",
            },
            **POST_KWARGS,
            HTTP_HOST="openzaak.nl",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response_data = response.json()["results"]
        self.assertEqual(len(response_data), 1)


class ZaakZoekTests(JWTAuthMixin, TypeCheckMixin, APITestCase):
    heeft_alle_autorisaties = True

    def test_zoek_uuid_in(self):
        zaak1, zaak2, zaak3 = ZaakFactory.create_batch(3)
        url = get_operation_url("zaak__zoek")
        data = {"uuid__in": [zaak1.uuid, zaak2.uuid]}

        response = self.client.post(url, data, **POST_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver{reverse(zaak1)}")
        self.assertEqual(data[1]["url"], f"http://testserver{reverse(zaak2)}")

    def test_zoek_without_params(self):
        url = get_operation_url("zaak__zoek")

        response = self.client.post(url, {}, **POST_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        error = get_validation_errors(response, "nonFieldErrors")
        self.assertEqual(error["code"], "empty_search_body")

    @tag("gh-2675")
    def test_zoek_without_params_with_expand_returns_error(self):
        response = self.client.post(
            get_operation_url("zaak__zoek"),
            {},
            query_params={"expand": "zaaktype"},
            **POST_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = get_validation_errors(response, "nonFieldErrors")
        self.assertEqual(error["code"], "empty_search_body")

    @tag("gh-2675")
    def test_zoek_expand_query_param(self):
        zaak = ZaakFactory.create()
        url = get_operation_url("zaak__zoek")

        for expand, expected in (
            ("zaaktype", {"zaaktype"}),  # expanded
            ("'zaaktype'", set()),  # not expanded
            ("['zaaktype']", set()),  # not expanded
        ):
            with self.subTest(expand=expand):
                response = self.client.post(
                    url,
                    {"uuid__in": [zaak.uuid]},
                    query_params={"expand": expand},
                    **POST_KWARGS,
                )

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                (result,) = response.json()["results"]
                self.assertEqual(set(result.get("_expand", {})), expected)

    @tag("gh-2675")
    def test_zoek_expand_in_body_is_expanded(self):
        hoofdzaak = ZaakFactory.create()
        deelzaak = ZaakFactory.create(hoofdzaak=hoofdzaak)

        response = self.client.post(
            get_operation_url("zaak__zoek"),
            {"uuid__in": [hoofdzaak.uuid], "expand": ["deelzaken"]},
            **POST_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (result,) = response.json()["results"]

        detail_response = self.client.get(reverse(deelzaak), **ZAAK_READ_KWARGS)
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        expected_deelzaak = detail_response.json()
        expected_deelzaak.pop("_expand")
        self.assertEqual(result["_expand"]["deelzaken"], [expected_deelzaak])

    @tag("gh-2675")
    def test_zoek_expand_combined_in_query_params_and_body_is_expanded(self):
        hoofdzaak = ZaakFactory.create()
        ZaakFactory.create(hoofdzaak=hoofdzaak)

        response = self.client.post(
            get_operation_url("zaak__zoek"),
            {"uuid__in": [hoofdzaak.uuid], "expand": ["deelzaken"]},
            query_params={"expand": "zaaktype"},
            **POST_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (result,) = response.json()["results"]
        self.assertEqual(set(result["_expand"]), {"zaaktype", "deelzaken"})

    @tag("gh-2675")
    def test_zoek_rejects_invalid_expand_parameters(self):
        url = get_operation_url("zaak__zoek")
        # Expand in body should be a list[str], should not accept str
        # Expand in query params should be a str, should not accept list
        combinations = (
            ("deelzaken", {}, "expand", "not_a_list"),
            ("deelzaken", {"expand": "zaaktype"}, "expand", "not_a_list"),
            ("deelzaken", {"expand": "deelzaken"}, "expand", "not_a_list"),
            ({"deelzaken": True}, {}, "expand", "not_a_list"),
            (None, {"expand": "deelzaken"}, "expand", "null"),
            ([None], {}, "expand.0", "null"),
            ([["deelzaken"]], {}, "expand.0", "invalid"),
        )
        for expand, query_params, field, code in combinations:
            with self.subTest(expand=expand, query_params=query_params):
                response = self.client.post(
                    url, {"expand": expand}, query_params=query_params, **POST_KWARGS
                )

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                error = get_validation_errors(response, field)
                assert error is not None, response.json()
                self.assertEqual(error["code"], code)

    @tag("gh-2675")
    def test_zoek_multiple_comma_separated_expands(self):
        hoofdzaak = ZaakFactory.create()
        ZaakFactory.create(hoofdzaak=hoofdzaak)

        response = self.client.post(
            get_operation_url("zaak__zoek"),
            {"uuid__in": [hoofdzaak.uuid]},
            query_params={"expand": "zaaktype,deelzaken"},
            **POST_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (result,) = response.json()["results"]
        self.assertEqual(set(result["_expand"]), {"zaaktype", "deelzaken"})

    @tag("gh-2675")
    def test_zoek_nested_expand(self):
        zaak = ZaakFactory.create()
        status_factory = StatusFactory.create(
            zaak=zaak, statustype__zaaktype=zaak.zaaktype
        )

        response = self.client.post(
            get_operation_url("zaak__zoek"),
            {"uuid__in": [zaak.uuid]},
            query_params={"expand": "status,status.statustype"},
            **POST_KWARGS,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        (result,) = response.json()["results"]
        expanded_data = result["_expand"]["status"]

        # Get status data with expanded statustype
        status_data = self.client.get(
            reverse(status_factory),
            query_params={"expand": "statustype"},
            **ZAAK_READ_KWARGS,
        )
        self.assertEqual(status_data.status_code, status.HTTP_200_OK)
        expected_status = status_data.json()
        self.assertEqual(expanded_data, expected_status)

    @tag("gh-1198")
    def test_zoek_ordering(self):
        url = get_operation_url("zaak__zoek")
        zaak1 = ZaakFactory.create(startdatum=date(2022, 9, 1))
        zaak2 = ZaakFactory.create(startdatum=date(2021, 11, 14))
        body = {
            "uuid__in": [zaak1.uuid, zaak2.uuid],
            "ordering": "-startdatum",
        }

        response = self.client.post(url, body, **POST_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = response.json()["results"]
        self.assertEqual(results[0]["identificatie"], zaak1.identificatie)
        self.assertEqual(results[1]["identificatie"], zaak2.identificatie)

    @tag("gh-1198")
    def test_zoek_filter_backend_fields(self):
        url = get_operation_url("zaak__zoek")
        ZaakFactory.create(startdatum=date(2022, 9, 1))
        zaak2 = ZaakFactory.create(startdatum=date(2022, 9, 1))
        body = {"identificatie": zaak2.identificatie}

        response = self.client.post(url, body, **POST_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["identificatie"], zaak2.identificatie)

    @override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
    def test_zoek_zaaktype_in_local(self):
        zaak1, zaak2, zaak3 = ZaakFactory.create_batch(3)
        url = get_operation_url("zaak__zoek")
        data = {
            "zaaktype__in": [
                f"http://testserver.com{reverse(zaak1.zaaktype)}",
                f"http://testserver.com{reverse(zaak2.zaaktype)}",
            ]
        }

        response = self.client.post(
            url,
            data,
            **POST_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver.com{reverse(zaak1)}")
        self.assertEqual(data[1]["url"], f"http://testserver.com{reverse(zaak2)}")

    @override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
    def test_zoek_supports_vng_query_params(self):
        """VNG spec defines page and expand as query_param
        https://vng-realisatie.github.io/gemma-zaken/standaard/zaken/redoc-1.7.0.html#tag/zaken/operation/zaak__zoek
        """
        zaak1, zaak2, zaak3 = ZaakFactory.create_batch(3)
        StatusFactory.create(zaak=zaak3)
        url = get_operation_url("zaak__zoek")
        data = {
            "zaaktype__in": [
                f"http://testserver.com{reverse(zaak1.zaaktype)}",
                f"http://testserver.com{reverse(zaak2.zaaktype)}",
                f"http://testserver.com{reverse(zaak3.zaaktype)}",
            ],
            # VNG body spec says expand :: str, not list[str] but also Deprecated
            # so this tests what we implemented, not what the standard says
            "expand": ["status"],
            # ensure pages are deterministic
            "ordering": "identificatie",
        }

        response = self.client.post(
            url,
            data,
            follow=True,
            **POST_KWARGS,
            HTTP_HOST="testserver.com",
            query_params={
                "expand": "zaaktype",
                "pageSize": 2,  # not VNG
                "page": 2,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["url"], f"http://testserver.com{reverse(zaak3)}")
        self.assertIn("zaaktype", data[0]["_expand"])
        self.assertIn("status", data[0]["_expand"])
        self.assertEqual(
            data[0]["_expand"]["zaaktype"]["identificatie"],
            zaak3.zaaktype.identificatie,
        )

    @tag("external-urls")
    @override_settings(ALLOWED_HOSTS=["testserver"])
    @requests_mock.Mocker()
    def test_zoek_zaaktype_in_external(self, m):
        external_zaaktype1 = "https://externe.catalogus.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        external_zaaktype2 = "https://externe.catalogus.nl/api/v1/zaaktypen/d530aa07-3e4e-42ff-9be8-3247b3a6e7e3"
        zaak1 = ZaakFactory.create(zaaktype=external_zaaktype1)
        zaak2 = ZaakFactory.create(zaaktype=external_zaaktype2)
        ZaakFactory.create()

        url = get_operation_url("zaak__zoek")
        data = {"zaaktype__in": [external_zaaktype1, external_zaaktype2]}
        m.get(external_zaaktype1, json={"url": external_zaaktype1})
        m.get(external_zaaktype2, json={"url": external_zaaktype2})

        response = self.client.post(url, data, **POST_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver{reverse(zaak1)}")
        self.assertEqual(data[1]["url"], f"http://testserver{reverse(zaak2)}")

    @tag("external-urls")
    @requests_mock.Mocker()
    @override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
    def test_zoek_zaaktype_in_local_and_external(self, m):
        local_zaaktype1 = ZaakTypeFactory.create()
        local_zaaktype_url1 = f"http://testserver.com{reverse(local_zaaktype1)}"
        external_zaaktype1 = "https://externe.catalogus.nl/api/v1/zaaktypen/d530aa07-3e4e-42ff-9be8-3247b3a6e7e3"
        local_zaaktype2 = ZaakTypeFactory.create()
        external_zaaktype2 = "https://externe.catalogus.nl/api/v1/zaaktypen/9d4eaab6-aa71-462c-a062-9fa90a1443ec"
        # should be include in results
        zaak1 = ZaakFactory.create(zaaktype=local_zaaktype1)
        zaak2 = ZaakFactory.create(zaaktype=external_zaaktype1)
        # should be excluded from results
        ZaakFactory.create(zaaktype=local_zaaktype2)
        ZaakFactory.create(zaaktype=external_zaaktype2)
        ZaakFactory.create()

        url = get_operation_url("zaak__zoek")
        data = {"zaaktype__in": [local_zaaktype_url1, external_zaaktype1]}
        m.get(external_zaaktype1, json={"url": external_zaaktype1})
        m.get(external_zaaktype2, json={"url": external_zaaktype2})

        response = self.client.post(
            url, data, **POST_KWARGS, HTTP_HOST="testserver.com"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver.com{reverse(zaak1)}")
        self.assertEqual(data[1]["url"], f"http://testserver.com{reverse(zaak2)}")

    @override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
    def test_zoek_zaaktype_not_in_local(self):
        zaak1, zaak2, zaak3 = ZaakFactory.create_batch(3)
        external_zaaktype1 = "https://externe.catalogus.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        external_zaak = ZaakFactory.create(zaaktype=external_zaaktype1)
        url = get_operation_url("zaak__zoek")
        data = {
            "zaaktype__not_in": [
                f"http://testserver.com{reverse(zaak1.zaaktype)}",
                f"http://testserver.com{reverse(zaak2.zaaktype)}",
            ]
        }

        response = self.client.post(
            url,
            data,
            **POST_KWARGS,
            HTTP_HOST="testserver.com",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver.com{reverse(zaak3)}")
        self.assertEqual(
            data[1]["url"], f"http://testserver.com{reverse(external_zaak)}"
        )

    @tag("external-urls")
    @override_settings(ALLOWED_HOSTS=["testserver"])
    @requests_mock.Mocker()
    def test_zoek_zaaktype_not_in_external(self, m):
        external_zaaktype1 = "https://externe.catalogus.nl/api/v1/zaaktypen/b71f72ef-198d-44d8-af64-ae1932df830a"
        external_zaaktype2 = "https://externe.catalogus.nl/api/v1/zaaktypen/d530aa07-3e4e-42ff-9be8-3247b3a6e7e3"
        external_zaaktype3 = "https://externe.catalogus.nl/api/v1/zaaktypen/3e00dfa6-c2a8-4f67-a46c-d61c570d7c7c"

        # should be excluded from results
        ZaakFactory.create(zaaktype=external_zaaktype1)
        ZaakFactory.create(zaaktype=external_zaaktype2)

        # should be included in results
        zaak3 = ZaakFactory.create(zaaktype=external_zaaktype3)
        zaak4 = ZaakFactory.create()

        url = get_operation_url("zaak__zoek")
        data = {"zaaktype__not_in": [external_zaaktype1, external_zaaktype2]}
        m.get(external_zaaktype1, json={"url": external_zaaktype1})
        m.get(external_zaaktype2, json={"url": external_zaaktype2})

        response = self.client.post(url, data, **POST_KWARGS)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver{reverse(zaak3)}")
        self.assertEqual(data[1]["url"], f"http://testserver{reverse(zaak4)}")

    @tag("external-urls")
    @requests_mock.Mocker()
    @override_settings(ALLOWED_HOSTS=["testserver", "testserver.com"])
    def test_zoek_zaaktype_not_in_local_and_external(self, m):
        local_zaaktype1 = ZaakTypeFactory.create()
        local_zaaktype_url1 = f"http://testserver.com{reverse(local_zaaktype1)}"
        external_zaaktype1 = "https://externe.catalogus.nl/api/v1/zaaktypen/d530aa07-3e4e-42ff-9be8-3247b3a6e7e3"
        local_zaaktype2 = ZaakTypeFactory.create()
        local_zaaktype_url2 = f"http://testserver.com{reverse(local_zaaktype2)}"
        external_zaaktype2 = "https://externe.catalogus.nl/api/v1/zaaktypen/ede5066b-cea0-4e0e-ad19-fabcd32358f3"

        # should be excluded from results
        ZaakFactory.create(zaaktype=local_zaaktype1)
        ZaakFactory.create(zaaktype=external_zaaktype1)
        ZaakFactory.create(zaaktype=local_zaaktype2)

        # should be included in results
        zaak4 = ZaakFactory.create(zaaktype=external_zaaktype2)
        zaak5 = ZaakFactory.create()

        url = get_operation_url("zaak__zoek")
        data = {
            "zaaktype__not_in": [
                local_zaaktype_url1,
                external_zaaktype1,
                local_zaaktype_url2,
            ]
        }
        m.get(external_zaaktype1, json={"url": external_zaaktype1})
        m.get(external_zaaktype2, json={"url": external_zaaktype2})

        response = self.client.post(
            url, data, **POST_KWARGS, HTTP_HOST="testserver.com"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()["results"]
        data = sorted(data, key=lambda zaak: zaak["identificatie"])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["url"], f"http://testserver.com{reverse(zaak4)}")
        self.assertEqual(data[1]["url"], f"http://testserver.com{reverse(zaak5)}")
