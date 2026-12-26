# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import mimetypes
import os
import secrets
from pathlib import Path

import pytest
import requests
import responses

from fossology import Fossology
from fossology.enums import ReportFormat
from fossology.exceptions import AuthorizationError, FossologyApiError
from fossology.obj import Upload
from fossology.report import Report


@pytest.fixture(params=["v1", "v2"])
def report_client(request: pytest.FixtureRequest, foss_server: str):
    client = Report()
    client.api = f"{foss_server}/api/{request.param}"
    client.version = request.param
    with requests.Session() as session:
        client.session = session
        yield client


@pytest.fixture()
def sample_upload(fake_hash: dict) -> Upload:
    return Upload(
        folderid=1,
        foldername="Software Repository",
        id=7,
        description="Sample upload",
        uploadname="sample.tar.gz",
        uploaddate="2026-12-27",
        hash=fake_hash,
    )


@responses.activate
@pytest.mark.parametrize(
    ("report_format", "expected_format"),
    [(None, "readmeoss"), (ReportFormat.SPDX3JSON, "spdx3json")],
)
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_generate_report_request(
    report_client: Report,
    sample_upload: Upload,
    report_format: ReportFormat | None,
    expected_format: str,
    group: str | None,
):
    expected_params = {
        "uploadId": str(sample_upload.id),
        "reportFormat": expected_format,
    }
    if group:
        expected_params["groupName"] = group

    if report_client.version == "v2":
        match = [responses.matchers.query_param_matcher(expected_params)]
    else:
        match = [
            responses.matchers.header_matcher(expected_params),
            responses.matchers.query_param_matcher({}),
        ]
    responses.add(
        responses.GET,
        f"{report_client.api}/report",
        status=201,
        json={"code": 201, "message": f"{report_client.api}/report/42"},
        match=match,
    )

    report_id = report_client.generate_report(
        sample_upload, report_format=report_format, group=group
    )

    assert report_id == 42
    assert len(responses.calls) == 1
    if report_client.version == "v2":
        for header_name in ("uploadId", "reportFormat", "groupName"):
            assert header_name not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_import_report_request(
    report_client: Report,
    sample_upload: Upload,
    tmp_path: Path,
    group: str | None,
):
    expected_params = {
        "upload": str(sample_upload.id),
        "reportFormat": "spdxrdf",
        "addConcludedAsDecisions": "false",
    }
    match = []
    if report_client.version == "v2":
        if group:
            expected_params["groupName"] = group
        match.append(responses.matchers.query_param_matcher(expected_params))
    else:
        match.append(responses.matchers.query_param_matcher(expected_params))
        if group:
            match.append(responses.matchers.header_matcher({"groupName": group}))

    responses.add(
        responses.POST,
        f"{report_client.api}/report/import",
        status=201,
        json={"code": 201, "message": "99"},
        match=match,
    )

    report_file = tmp_path / "dummy.rdf"
    report_file.write_bytes(b"<rdf></rdf>")
    job_id = report_client.import_report(
        sample_upload, str(report_file), group=group
    )

    assert job_id == 99
    assert len(responses.calls) == 1
    if report_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_download_report_request(report_client: Report, group: str | None):
    report_id = 42
    if report_client.version == "v2":
        expected_params = {"groupName": group} if group else {}
        match = [responses.matchers.query_param_matcher(expected_params)]
    else:
        match = [responses.matchers.query_param_matcher({})]
        if group:
            match.append(responses.matchers.header_matcher({"groupName": group}))

    responses.add(
        responses.GET,
        f"{report_client.api}/report/{report_id}",
        status=200,
        body=b"report-bytes",
        headers={"Content-Disposition": 'attachment; filename="report.json"'},
        match=match,
    )

    content, name = report_client.download_report(report_id, group=group)

    assert content == b"report-bytes"
    assert name == "report.json"
    assert len(responses.calls) == 1
    if report_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize(
    ("status", "exc_cls"),
    [(403, AuthorizationError), (500, FossologyApiError)],
)
def test_report_client_http_errors(
    report_client: Report,
    sample_upload: Upload,
    tmp_path: Path,
    status: int,
    exc_cls: type[Exception],
):
    responses.add(responses.GET, f"{report_client.api}/report", status=status)
    responses.add(responses.GET, f"{report_client.api}/report/42", status=status)
    responses.add(responses.POST, f"{report_client.api}/report/import", status=status)

    with pytest.raises(exc_cls):
        report_client.generate_report(sample_upload)
    with pytest.raises(exc_cls):
        report_client.download_report(42)

    report_file = tmp_path / "dummy.rdf"
    report_file.write_bytes(b"<rdf></rdf>")
    with pytest.raises(exc_cls):
        report_client.import_report(sample_upload, str(report_file))


@pytest.mark.parametrize(
    ("client_fixture", "upload_fixture"),
    [("foss", "upload"), ("foss_v2", "upload_v2")],
)
def test_report_nogroup(
    request: pytest.FixtureRequest, client_fixture: str, upload_fixture: str
):
    client = request.getfixturevalue(client_fixture)
    target_upload = request.getfixturevalue(upload_fixture)
    with pytest.raises(AuthorizationError) as excinfo:
        client.generate_report(
            target_upload, report_format=ReportFormat.SPDX3JSON, group="test"
        )
    assert f"Report generation for upload {target_upload.id} not authorized" in str(
        excinfo.value
    )


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_download_report_nogroup(
    request: pytest.FixtureRequest, client_fixture: str
):
    client = request.getfixturevalue(client_fixture)
    report_id = secrets.randbelow(1000)
    with pytest.raises(AuthorizationError) as excinfo:
        client.download_report(report_id, group="test")
    assert f"Download of report {report_id} not authorized" in str(excinfo.value)


@pytest.mark.parametrize(
    ("client_fixture", "upload_fixture"),
    [("foss", "upload"), ("foss_v2", "upload_v2")],
)
def test_generate_report(
    request: pytest.FixtureRequest, client_fixture: str, upload_fixture: str
):
    client = request.getfixturevalue(client_fixture)
    target_upload = request.getfixturevalue(upload_fixture)
    report_id = client.generate_report(
        target_upload, report_format=ReportFormat.SPDX3JSON
    )
    assert report_id

    # Plain text
    report, report_name = client.download_report(report_id)
    report_path = Path.cwd() / "tests/files"
    with open(report_path / report_name, "wb") as report_file:
        report_file.write(report)

    filetype = mimetypes.guess_type(report_path / report_name)
    report_stat = os.stat(report_path / report_name)
    assert report_stat.st_size > 0
    assert filetype[0] in ("application/rdf+xml", "application/xml", "application/json")
    Path(report_path / report_name).unlink()


def test_import_report(foss: Fossology, upload: Upload, tmp_path: Path):
    # `ReportFormat.SPDX3JSON` generates SPDX 3.x in JSON, which is the same on-wire
    # format the import endpoint's default "spdx3json" accepts. Round-trip the
    # report file: generate → download → import.
    report_id = foss.generate_report(upload, report_format=ReportFormat.SPDX3JSON)
    report_content, report_name = foss.download_report(report_id)
    report_file = tmp_path / report_name
    report_file.write_bytes(report_content)

    job_id = foss.import_report(upload, str(report_file))
    assert isinstance(job_id, int)
    assert job_id > 0


@responses.activate
def test_import_report_nogroup(
    foss_server: str, foss: Fossology, upload: Upload, tmp_path: Path
):
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/report/import",
        status=403,
    )
    report_file = tmp_path / "dummy.rdf"
    report_file.write_bytes(b"<rdf></rdf>")
    with pytest.raises(AuthorizationError) as excinfo:
        foss.import_report(upload, str(report_file), group="test")
    assert (
        f"Report import for upload {upload.uploadname} (id={upload.id}) "
        f"is not authorized"
    ) in str(excinfo.value)


@responses.activate
def test_import_report_error(
    foss_server: str, foss: Fossology, upload: Upload, tmp_path: Path
):
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/report/import",
        status=500,
    )
    report_file = tmp_path / "dummy.rdf"
    report_file.write_bytes(b"<rdf></rdf>")
    with pytest.raises(FossologyApiError) as excinfo:
        foss.import_report(upload, str(report_file))
    assert (
        f"Report import for upload {upload.uploadname} (id={upload.id}) failed"
    ) in str(excinfo.value)


@responses.activate
def test_generate_report_unparseable_message(
    foss_server: str, foss: Fossology, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report",
        status=201,
        json={"code": 201, "message": "Report has been queued."},
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.generate_report(upload)
    assert "report ID could not be parsed" in str(excinfo.value)


@responses.activate
def test_generate_report_malformed_response_body(
    foss_server: str, foss: Fossology, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report",
        status=201,
        body="<html>Internal Server Error</html>",
        content_type="text/html",
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.generate_report(upload)
    assert "response could not be parsed" in str(excinfo.value)


@responses.activate
def test_generate_report_missing_message_key(
    foss_server: str, foss: Fossology, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report",
        status=201,
        json={"code": 201, "type": "INFO"},
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.generate_report(upload)
    assert "response could not be parsed" in str(excinfo.value)


@responses.activate
def test_generate_report_non_string_message(
    foss_server: str, foss: Fossology, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report",
        status=201,
        json={"code": 201, "message": 42},
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.generate_report(upload)
    assert "response could not be parsed" in str(excinfo.value)


@responses.activate
def test_generate_report_returns_int(
    foss_server: str, foss: Fossology, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report",
        status=201,
        json={
            "code": 201,
            "message": (
                "Report will be generated in the back ground, "
                "report id is 42"
            ),
        },
    )
    report_id = foss.generate_report(upload)
    assert report_id == 42
    assert isinstance(report_id, int)


@responses.activate
def test_report_error(foss_server: str, foss: Fossology, upload: Upload):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report",
        status=503,
        headers={"Retry-After": "1"},
    )
    responses.add(responses.GET, f"{foss_server}/api/v1/report", status=404)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.generate_report(upload)
    assert f"Report generation for upload {upload.uploadname} failed" in str(
        excinfo.value
    )


@responses.activate
def test_download_report_error(foss_server: str, foss: Fossology):
    report_id = secrets.randbelow(1000)
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report/{report_id}",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.download_report(report_id)
    assert f"Download of report {report_id} failed" in str(excinfo.value)


@responses.activate
def test_download_report_filename_without_quotes(foss_server: str, foss: Fossology):
    report_id = 1
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report/{report_id}",
        status=200,
        headers={"Content-Disposition": "attachment; filename=Report_FileName.docx"},
    )
    _, report_name = foss.download_report(report_id)
    assert report_name == "Report_FileName.docx"


@responses.activate
def test_download_report_filename_with_quotes(foss_server: str, foss: Fossology):
    report_id = 1
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report/{report_id}",
        status=200,
        headers={"Content-Disposition": 'attachment; filename="Report_FileName.docx"'},
    )
    _, report_name = foss.download_report(report_id)
    assert report_name == "Report_FileName.docx"


@responses.activate
def test_download_report_filename_with_single_quotes(foss_server: str, foss: Fossology):
    report_id = 1
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report/{report_id}",
        status=200,
        headers={"Content-Disposition": "attachment; filename='Report_FileName.docx'"},
    )
    _, report_name = foss.download_report(report_id)
    assert report_name == "Report_FileName.docx"


@responses.activate
def test_download_report_filename_with_extended_parameter(
    foss_server: str, foss: Fossology
):
    report_id = "1"
    filename = "CLIXML_cifs-utils_2%3A6.14-1ubuntu0.3-ubuntu-combined.tar.bz2.xml"
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/report/{report_id}",
        status=200,
        headers={
            "Content-Disposition": (
                f"attachment; filename={filename}; filename*=UTF-8''{filename}"
            )
        },
    )
    _, report_name = foss.download_report(report_id)
    assert report_name == filename
