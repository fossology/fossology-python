# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import csv
import io
import secrets
from unittest.mock import MagicMock

import pytest
import requests
import responses

import fossology
from fossology.enums import LicenseType, ObligationClass
from fossology.exceptions import FossologyApiError
from fossology.license import LicenseEndpoint
from fossology.obj import License, Obligation


@pytest.fixture()
def test_license():
    shortname = "License-1.0"
    fullname = "Open source license 1.0"
    text = "This is the text for license 1.0"
    url = "https://licenses.org/license1.txt"
    risk = 2
    return License(shortname, fullname, text, url, risk, False)


@pytest.fixture()
def test_another_license():
    shortname = "License-2.0"
    fullname = "Open source license 2.0"
    text = "This is the text for license 2.0"
    url = "https://licenses.org/license2.txt"
    risk = 3
    return License(shortname, fullname, text, url, risk, False)


def test_import_licenses_csv(foss: fossology.Fossology, tmp_path):
    csv_path = tmp_path / "licenses.csv"
    csv_path.write_text(
        "shortname,fullname,text,parent,report,url,risk,group,notes\n"
        "CsvImportTestLic,Csv Import Test Lic,License text body,,white,"
        "http://example.com/csv,5,,\n"
    )
    message = foss.import_licenses_csv(str(csv_path))
    # Server returns multi-line summary; either freshly inserted or already
    # present from a prior run — both are valid outcomes for an idempotent import.
    assert "CsvImportTestLic" in message
    assert "Read csv: 1 licenses" in message


@responses.activate
def test_import_licenses_csv_error(
    foss_server: str, foss: fossology.Fossology, tmp_path
):
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/license/import-csv",
        status=400,
    )
    csv_path = tmp_path / "bad.csv"
    csv_path.write_text("not really a csv\n")
    with pytest.raises(FossologyApiError) as excinfo:
        foss.import_licenses_csv(str(csv_path))
    assert f"Unable to import licenses from {csv_path}" in str(excinfo.value)


@responses.activate
def test_import_licenses_csv_request_payload(
    foss_server: str, foss: fossology.Fossology, tmp_path
):
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/license/import-csv",
        status=200,
        json={"code": 200, "message": "head okay\nRead csv: 1 licenses", "type": "INFO"},
    )
    csv_path = tmp_path / "lic.csv"
    csv_path.write_text("shortname,fullname\nFoo,Foo License\n")

    message = foss.import_licenses_csv(str(csv_path), delimiter=";", enclosure="'")

    assert "Read csv: 1 licenses" in message
    assert len(responses.calls) == 1
    body = responses.calls[0].request.body.decode("utf-8", errors="ignore")
    assert 'name="file_input"' in body
    assert 'name="delimiter"' in body and "\r\n\r\n;\r\n" in body
    assert 'name="enclosure"' in body and "\r\n\r\n'\r\n" in body
    assert "shortname,fullname\nFoo,Foo License" in body


def test_export_import_licenses_csv_roundtrip(foss: fossology.Fossology, tmp_path):
    # Export the full license set, then re-import it. The export format matches
    # the import format, and re-importing existing licenses is idempotent.
    exported = foss.export_licenses_csv()
    assert isinstance(exported, str)
    assert exported
    csv_path = tmp_path / "exported.csv"
    csv_path.write_text(exported)
    message = foss.import_licenses_csv(str(csv_path))
    assert "already exists in DB" in message


@responses.activate
def test_export_licenses_csv_error(foss_server: str, foss: fossology.Fossology):
    responses.add(
        responses.GET, f"{foss_server}/api/v1/license/export-csv", status=403
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.export_licenses_csv()
    assert "Unable to export licenses as CSV (id=0)" in str(excinfo.value)


def test_export_single_license_by_id(foss: fossology.Fossology):
    # Export a single license using the "id" parameter and verify the CSV
    # contains exactly that one license (header row + one data row).
    licenses, _ = foss.list_licenses()
    target = licenses[0]
    assert target.id is not None
    exported = foss.export_licenses_csv(target.id)
    rows = list(csv.reader(io.StringIO(exported)))
    assert len(rows) == 2
    assert target.shortName in exported


def test_export_all_licenses_returns_more_than_one(foss: fossology.Fossology):
    # Exporting without an id returns every license, i.e. strictly more than
    # the single-license export above.
    licenses, _ = foss.list_licenses()
    target = licenses[0]
    assert target.id is not None
    single_rows = list(
        csv.reader(io.StringIO(foss.export_licenses_csv(target.id)))
    )
    all_rows = list(csv.reader(io.StringIO(foss.export_licenses_csv())))
    assert len(single_rows) - 1 == 1
    assert len(all_rows) - 1 > 1


@responses.activate
def test_detail_license_error(foss_server: str, foss: fossology.Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/license/Blah", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.detail_license("Blah")
    assert "Error while getting license Blah" in str(excinfo.value)


def test_detail_license_not_found(foss: fossology.Fossology):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.detail_license("Unknown")
    assert "License Unknown not found" in str(excinfo.value)


@responses.activate
def test_list_licenses_error(foss_server: str, foss: fossology.Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/license", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.list_licenses()
    assert "Unable to retrieve the list of licenses from page 1" in str(excinfo.value)


def test_get_all_licenses(foss: fossology.Fossology):
    licenses, num_pages = foss.list_licenses(active=True, all_pages=True)
    assert licenses
    assert num_pages


def test_get_all_licenses_first_page(foss: fossology.Fossology):
    licenses, num_pages = foss.list_licenses()
    assert len(licenses) == 100
    assert num_pages


def test_get_all_candidate_licenses(foss: fossology.Fossology):
    licenses, num_pages = foss.list_licenses(kind=LicenseType.CANDIDATE)
    assert not licenses
    assert not num_pages


@responses.activate
def test_add_license_error(
    foss_server: str, foss: fossology.Fossology, test_license: License
):
    responses.add(responses.POST, f"{foss_server}/api/v1/license", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.add_license(test_license)
    assert f"Error while adding new license {test_license.shortName}" in str(
        excinfo.value
    )


@responses.activate
def test_add_license_already_exists(
    foss_server: str,
    foss: fossology.Fossology,
    monkeypatch,
    test_license: License,
):
    mocked_logger = MagicMock()
    monkeypatch.setattr("fossology.license.logger", mocked_logger)
    responses.add(responses.POST, f"{foss_server}/api/v1/license", status=409)
    foss.add_license(test_license)
    mocked_logger.info.assert_called_once()


def test_add_license_and_get_by_shortname(
    foss: fossology.Fossology, test_license: License, monkeypatch
):
    mocked_logger = MagicMock()
    monkeypatch.setattr("fossology.license.logger", mocked_logger)
    foss.add_license(test_license)
    license_found = foss.detail_license(test_license.shortName)
    assert license_found.shortName == "License-1.0"
    expected_license_repr = (
        f"License {license_found.fullName} - {license_found.shortName} "
    )
    expected_license_repr += (
        f"({license_found.id}) with risk level {license_found.risk}"
    )
    assert str(license_found) == expected_license_repr

    foss.add_license(test_license, merge_request=True)
    mocked_logger.info.assert_called_with(
        f"License {test_license.shortName} already exists"
    )


@responses.activate
def test_patch_license_error(
    foss_server: str, foss: fossology.Fossology, test_license: License
):
    responses.add(
        responses.PATCH, f"{foss_server}/api/v1/license/License-1.0", status=500
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.update_license(test_license.shortName)
    assert f"Unable to update license {test_license.shortName}" in str(excinfo.value)


def test_patch_license_and_get_by_shortname(
    foss: fossology.Fossology, test_another_license: License
):
    foss.add_license(test_another_license)
    foss.update_license(
        test_another_license.shortName, fullname="Inner Source license 2.0", risk=1
    )
    license_found = foss.detail_license(test_another_license.shortName)
    assert license_found.shortName == "License-2.0"
    assert license_found.fullName == "Inner Source license 2.0"
    assert license_found.risk == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"fullname": "New name"},
        {"text": "New text"},
        {"url": "https://licenses.org/new.txt"},
        {"risk": 5},
        {"text": ""},
    ],
)
def test_patch_license_keeps_fields_not_given(foss: fossology.Fossology, changes: dict):
    shortname = f"License-{secrets.token_hex(4)}"
    expected = {
        "fullname": "Original name",
        "text": f"Original text of {shortname}",  # license texts must be unique
        "url": "https://licenses.org/original.txt",
        "risk": 3,
    }
    foss.add_license(License(shortname, *expected.values(), False))
    foss.update_license(shortname, **changes)
    found = foss.detail_license(shortname)
    assert {
        "fullname": found.fullName,
        "text": found.text,
        "url": found.url,
        "risk": found.risk,
    } == {**expected, **changes}


def test_patch_license_without_fields_changes_nothing(foss: fossology.Fossology):
    shortname = f"License-{secrets.token_hex(4)}"
    foss.add_license(
        License(shortname, "Name", f"Text of {shortname}", "https://l.org", 3, False)
    )
    before = foss.detail_license(shortname)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.update_license(shortname)
    assert f"Unable to update license {shortname}" in str(excinfo.value)
    after = foss.detail_license(shortname)
    assert after.to_json() == before.to_json()


def test_license_to_json(test_license: License):
    json_license = test_license.to_json()
    assert isinstance(json_license, str)


def test_obligation_object():
    obligation = Obligation(
        1,
        "do not modify",
        "Obligation",
        "do not modify files licensed under this license",
        ObligationClass.YELLOW.value,
        "",
    )
    expected_obligation_repr = (
        "Obligation do not modify, Obligation (1) is classified yellow"
    )
    assert str(obligation) == expected_obligation_repr


@pytest.fixture(params=["v1", "v2"])
def license_client(request: pytest.FixtureRequest, foss_server: str):
    client = LicenseEndpoint()
    client.api = f"{foss_server}/api/{request.param}"
    client.version = request.param
    with requests.Session() as session:
        client.session = session
        yield client


@responses.activate
def test_list_licenses_pagination_request(license_client: LicenseEndpoint):
    version = license_client.version
    for page in ("1", "2"):
        if version == "v2":
            match = [
                responses.matchers.query_param_matcher(
                    {"kind": "main", "limit": "5", "page": page, "active": "true"}
                )
            ]
        else:
            match = [
                responses.matchers.header_matcher(
                    {"limit": "5", "page": page, "active": "true"}
                ),
                responses.matchers.query_param_matcher({"kind": "main"}),
            ]
        responses.add(
            responses.GET,
            f"{license_client.api}/license",
            json=[],
            headers={"X-Total-Pages": "2"},
            match=match,
        )

    _, total_pages = license_client.list_licenses(
        active=True, kind=LicenseType.MAIN, page_size=5, all_pages=True
    )

    assert total_pages == 2
    assert len(responses.calls) == 2
    if version == "v2":
        for c in responses.calls:
            assert "limit" not in c.request.headers
            assert "page" not in c.request.headers
            assert "active" not in c.request.headers


@responses.activate
def test_detail_license_group_request(license_client: LicenseEndpoint):
    group = 7
    group_parameter = {"groupName": str(group)}
    if license_client.version == "v2":
        match = [responses.matchers.query_param_matcher(group_parameter)]
    else:
        match = [responses.matchers.header_matcher(group_parameter)]

    responses.add(
        responses.GET,
        f"{license_client.api}/license/License-1.0",
        json={
            "shortName": "License-1.0",
            "fullName": "Open source license 1.0",
            "text": "License text",
            "url": "https://licenses.org/license1.txt",
            "risk": 2,
            "isCandidate": False,
        },
        match=match,
    )

    license = license_client.detail_license("License-1.0", group=group)

    assert license.shortName == "License-1.0"
