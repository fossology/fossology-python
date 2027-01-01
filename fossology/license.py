# mypy: disable-error-code="attr-defined"
# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import json
import logging
from json.decoder import JSONDecodeError
from typing import Tuple
from urllib.parse import quote

import requests

from fossology.enums import LicenseType
from fossology.exceptions import FossologyApiError
from fossology.obj import License

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)


def check_empty_response(response) -> bool:
    try:
        message = response.json().get("message")
        if message and message == "Can not exceed total pages: 0":
            return True
    except JSONDecodeError:
        # No JSON response available
        pass
    return False


class LicenseEndpoint:
    """Class dedicated to all "license" related endpoints"""

    api: str
    session: "requests.Session"
    version: str
    

    def list_licenses(
        self,
        active: bool = False,
        kind: LicenseType = LicenseType.ALL,
        page_size: int = 100,
        page: int = 1,
        all_pages: bool = False,
    ) -> Tuple[list[License], int]:
        """Get all license from the DB

        API Endpoint: GET /license

        :param active: list only active licenses (default: False)
        :param kind: list only licenses from type LicenseType  (default: LicenseType.ALL)
        :param page_size: the maximum number of results per page (default: 100)
        :param page: the number of pages to be retrieved (default: 1)
        :param all_pages: get all licenses (default: False)
        :type active: bool
        :type kind: LicenseType
        :type page_size: int
        :type page: int
        :type all_pages: boolean
        :return: a list of licenses
        :rtype: List[License]
        :raises FossologyApiError: if the REST call failed
        """
        license_list = list()
        # API v2 reads limit, page and active from the query string, v1 from headers
        params: dict[str, str] = {"kind": kind.value}
        headers: dict[str, str] = {}
        paging = params if self.version == "v2" else headers
        paging["limit"] = str(page_size)
        if active:
            paging["active"] = json.dumps(True)
        if all_pages:
            # will be reset after the total number of pages has been retrieved from the API
            x_total_pages = 2
        else:
            x_total_pages = page
        while page <= x_total_pages:
            paging["page"] = str(page)
            response = self.session.get(
                f"{self.api}/license", params=params, headers=headers
            )
            if response.status_code == 200:
                for license in response.json():
                    license_list.append(License.from_json(license))
                x_total_pages = int(response.headers.get("X-TOTAL-PAGES", 0))
                if not all_pages or x_total_pages == 0:
                    logger.info(
                        f"Retrieved page {page} of license, {x_total_pages} pages are in total available"
                    )
                    return license_list, x_total_pages
                page += 1
            else:
                if check_empty_response(response):
                    return license_list, 0
                description = (
                    f"Unable to retrieve the list of licenses from page {page}"
                )
                raise FossologyApiError(description, response)
        logger.info(f"Retrieved all {x_total_pages} pages of licenses")
        return license_list, x_total_pages

    def detail_license(
        self, shortname: str, group: int | None = None
    ) -> License:
        """Get a license from the DB

        API Endpoint: GET /license/{shortname}

        :param shortname: Short name of the license
        :param group: the group this license belongs to (default: None)
        :type name: str
        :type group: int
        :return: the license data
        :rtype: License
        :raises FossologyApiError: if the REST call failed
        """
        headers: dict[str, str] = {}
        params: dict[str, str] = {}
        if group:
            if self.version == "v2":
                params["groupName"] = str(group)
            else:
                headers["groupName"] = str(group)
        response = self.session.get(
            f"{self.api}/license/{quote(shortname)}", headers=headers, params=params
        )
        if response.status_code == 200:
            return License.from_json(response.json())
        elif response.status_code == 404:
            description = f"License {shortname} not found"
            raise FossologyApiError(description, response)
        else:
            description = f"Error while getting license {shortname}"
            raise FossologyApiError(description, response)

    def add_license(self, license: License, merge_request: bool = False):
        """Add a new license to the DB

        API Endpoint: POST /license

        License data are added to the request body, here is an example:

        >>> new_license = License(
        ...     "GPL-1.0",
        ...     "GNU General Public License 1.0",
        ...     "Text of the license...",
        ...     "http://www.gnu.org/licenses/gpl-1.0.txt",
        ...     "red",
        ...     "false"
        ... )
        >>> foss.add_license(new_license, merge_request=True) # doctest: +SKIP

        :param license: the license data
        :param merge_request: open a merge request for the license candidate? (default: False)
        :type license: License
        :type merge_request: bool
        :raises FossologyApiError: if the REST call failed
        """
        headers = {"Content-Type": "application/json"}
        license_data = license.to_dict()
        if merge_request:
            license_data["mergeRequest"] = json.dumps(True)
        response = self.session.post(
            f"{self.api}/license", headers=headers, data=json.dumps(license_data)
        )
        if response.status_code == 201:
            logger.info(f"License {license.shortName} has been added to the DB")
        elif response.status_code == 409:
            logger.info(f"License {license.shortName} already exists")
        else:
            description = f"Error while adding new license {license.shortName}"
            raise FossologyApiError(description, response)

    def import_licenses_csv(
        self,
        csv_file: str,
        delimiter: str = ",",
        enclosure: str = '"',
    ) -> str:
        """Import licenses from a CSV file.

        API Endpoint: POST /license/import-csv

        :param csv_file: local path to the CSV file containing license data
        :param delimiter: field delimiter used in the CSV file (default: ",")
        :param enclosure: field enclosure character used in the CSV file (default: '"')
        :type csv_file: str
        :type delimiter: str
        :type enclosure: str
        :return: the API response message (multi-line summary of inserted /
            already-existing / skipped rows)
        :rtype: str
        :raises FossologyApiError: if the REST call failed
        """
        data = {"delimiter": delimiter, "enclosure": enclosure}
        with open(csv_file, "rb") as fp:
            response = self.session.post(
                f"{self.api}/license/import-csv",
                data=data,
                files={"file_input": fp},
            )

        if response.status_code == 200:
            message = response.json()["message"]
            logger.info(f"License CSV {csv_file} imported: {message}")
            return message

        description = f"Unable to import licenses from {csv_file}"
        raise FossologyApiError(description, response)

    def export_licenses_csv(self, license_id: int = 0) -> str:
        """Export licenses as CSV.

        API Endpoint: GET /license/export-csv

        :param license_id: id of the license to export, 0 to export all (default: 0)
        :type license_id: int
        :return: the exported licenses as CSV text
        :rtype: str
        :raises FossologyApiError: if the REST call failed
        """
        response = self.session.get(
            f"{self.api}/license/export-csv", params={"id": license_id}
        )

        if response.status_code == 200:
            logger.info(f"Exported licenses as CSV (id={license_id})")
            # Use utf-8-sig encoding to automatically strip UTF-8 BOM if present
            csv_text = response.content.decode('utf-8-sig')
            return csv_text

        description = f"Unable to export licenses as CSV (id={license_id})"
        raise FossologyApiError(description, response)

    def update_license(
        self,
        shortname: str,
        fullname: str | None = None,
        text: str | None = None,
        url: str | None = None,
        risk: int | None = None,
    ):
        """Update a license

        Only the given fields are changed. Pass an empty string to clear a field.

        API Endpoint: PATCH /license/{shortname}

        :param shortName: the short name of the license to be updated
        :param fullName: the new fullName of the license (optional)
        :param text: the new text of the license (optional)
        :param url: the new url of the license (optional)
        :param risk: the new risk of the license (optional)
        :type shortName: str
        :type fullName: str
        :type text: str
        :type url: str
        :type risk: int
        :raises FossologyApiError: if the REST call failed
        """
        headers = {"Content-Type": "application/json"}
        license_data = {
            "fullName": fullname,
            "text": text,
            "url": url,
            "risk": str(risk) if risk is not None else None,
        }
        license_data = {k: v for k, v in license_data.items() if v is not None}
        response = self.session.patch(
            f"{self.api}/license/{quote(shortname)}",
            data=json.dumps(license_data),
            headers=headers,
        )
        if response.status_code == 200:
            logger.info(f"License {shortname} has been updated")
        else:
            description = f"Unable to update license {shortname}"
            raise FossologyApiError(description, response)
