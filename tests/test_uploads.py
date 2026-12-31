# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import mimetypes
import os
import secrets
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
import requests
import responses

from fossology import Fossology
from fossology.enums import AccessLevel, ClearingStatus
from fossology.exceptions import AuthorizationError, FossologyApiError
from fossology.obj import Folder, Upload
from fossology.uploads import Uploads


def test_upload_assignee_fields_are_not_wrapped_in_tuples():
    upload = Upload(
        folderid=1,
        foldername="root",
        id=42,
        description="",
        uploadname="example.tar.gz",
        uploaddate="2024-01-01",
        assignee="alice",
        assigneeDate="2024-01-02",
        closingDate="2024-01-03",
        hash={"sha1": "", "md5": "", "sha256": "", "size": 0},
    )
    assert upload.assignee == "alice"
    assert upload.assigneeDate == "2024-01-02"
    assert upload.closeDate == "2024-01-03"

    unassigned = Upload(
        folderid=1,
        foldername="root",
        id=43,
        description="",
        uploadname="example.tar.gz",
        uploaddate="2024-01-01",
        hash={"sha1": "", "md5": "", "sha256": "", "size": 0},
    )
    assert unassigned.assignee is None
    assert not unassigned.assignee
    assert unassigned.assigneeDate is None
    assert not unassigned.assigneeDate
    assert unassigned.closeDate is None
    assert not unassigned.closeDate


def test_upload_sha1(upload: Upload):
    assert upload.uploadname == "base-files_10.3-debian10-test.tar.bz2"
    assert upload.hash.sha1 == "7A36310AB05CD8401A1CC16B934D998ED491EB12"
    assert str(upload) == (
        f"Upload '{upload.uploadname}' ({upload.id}, {upload.hash.size}B, {upload.hash.sha1}) "
        f"in folder {upload.foldername} ({upload.folderid})"
    )
    assert str(upload.hash) == (
        f"File SHA1: {upload.hash.sha1} MD5 {upload.hash.md5} "
        f"SH256 {upload.hash.sha256} Size {upload.hash.size}B"
    )


def test_upload(upload: Upload):
    assert upload.uploadname == "base-files_10.3-debian10-test.tar.bz2"
    assert upload.hash.sha1 == "7A36310AB05CD8401A1CC16B934D998ED491EB12"
    assert str(upload) == (
        f"Upload '{upload.uploadname}' ({upload.id}, {upload.hash.size}B, {upload.hash.sha1}) "
        f"in folder {upload.foldername} ({upload.folderid})"
    )
    assert str(upload.hash) == (
        f"File SHA1: {upload.hash.sha1} MD5 {upload.hash.md5} "
        f"SH256 {upload.hash.sha256} Size {upload.hash.size}B"
    )


def test_upload_for_group(foss: Fossology, test_file_path: str):
    foss.create_group("upload_access")
    groups = foss.list_groups()
    group_access = [group for group in groups if group.name == "upload_access"][0]
    upload = foss.upload_file(
        foss.rootFolder,
        file=test_file_path,
        description="Test upload via fossology-python lib",
        access_level=AccessLevel.PUBLIC,
        group="upload_access",
        wait_time=5,
    )
    if upload:
        assert upload.uploadname == "base-files_10.3-debian10-test.tar.bz2"
    uploads = foss.list_uploads(group="upload_access")
    assert uploads[0][0].uploadname == "base-files_10.3-debian10-test.tar.bz2"
    foss.delete_upload(upload)
    foss.delete_group(group_access.id)


@pytest.mark.xfail
def test_upload_for_group_v2(foss_v2: Fossology, test_file_path: str):
    foss_v2.create_group("upload_access")
    groups = foss_v2.list_groups()
    group_access = [group for group in groups if group.name == "upload_access"][0]
    upload = foss_v2.upload_file(
        foss_v2.rootFolder,
        file=test_file_path,
        description="Test upload via fossology-python lib",
        access_level=AccessLevel.PUBLIC,
        group="upload_access",
        wait_time=5,
    )
    if upload:
        assert upload.uploadname == "base-files_10.3-debian10-test.tar.bz2"
    uploads = foss_v2.list_uploads(group="upload_access")
    assert uploads[0][0].uploadname == "base-files_10.3-debian10-test.tar.bz2"
    foss_v2.delete_upload(upload)
    foss_v2.delete_group(group_access.id)


@pytest.mark.xfail
def test_upload_v2(upload_v2: Upload):
    assert upload_v2.uploadname == "base-files_10.3-debian10-test.tar.bz2"
    assert upload_v2.hash.sha1 == "D4D663FC2877084362FB2297337BE05684869B00"
    assert str(upload_v2) == (
        f"Upload '{upload_v2.uploadname}' ({upload_v2.id}, {upload_v2.hash.size}B, {upload_v2.hash.sha1}) "
        f"in folder {upload_v2.foldername} ({upload_v2.folderid})"
    )
    assert str(upload_v2.hash) == (
        f"File SHA1: {upload_v2.hash.sha1} MD5 {upload_v2.hash.md5} "
        f"SH256 {upload_v2.hash.sha256} Size {upload_v2.hash.size}B"
    )


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_get_upload_unauthorized(
    request: pytest.FixtureRequest, client_fixture: str, upload: Upload
):
    client = request.getfixturevalue(client_fixture)
    with pytest.raises(AuthorizationError) as excinfo:
        client.detail_upload(
            upload.id,
            group="test",
        )
    assert f"Getting details for upload {upload.id} is not authorized" in str(
        excinfo.value
    )


@responses.activate
def test_get_upload_error(foss: Fossology, foss_server: str):
    upload_id = 100
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload_id}",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.detail_upload(upload_id)
    assert f"Error while getting details for upload {upload_id}" in str(excinfo.value)


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_upload_nogroup(
    request: pytest.FixtureRequest,
    client_fixture: str,
    upload_folder: Folder,
    test_file_path: str,
):
    client = request.getfixturevalue(client_fixture)
    with pytest.raises(AuthorizationError) as excinfo:
        client.upload_file(
            upload_folder,
            file=test_file_path,
            description="Test upload from github repository via python lib",
            group="test",
        )
    assert (
        "Upload Test upload from github repository via python lib is not authorized"
        in str(excinfo.value)
    )


def test_list_upload_unknown_group(foss: Fossology):
    with pytest.raises(AuthorizationError) as excinfo:
        foss.list_uploads(group="test")
    assert "Retrieving list of uploads is not authorized" in str(excinfo.value)


def test_get_uploads(
    foss: Fossology, upload: Upload, upload_folder: Folder, test_file_path: str
):
    name = "UploadSubfolderTest"
    desc = "Created via the Fossology Python API"
    upload_subfolder = foss.create_folder(upload_folder, name, description=desc)
    foss.upload_file(
        upload_subfolder,
        file=test_file_path,
        description="Test upload in subdirectory",
        wait_time=5,
    )
    assert len(foss.list_uploads()[0]) == 3
    assert len(foss.list_uploads(folder=foss.rootFolder)[0]) == 3
    assert len(foss.list_uploads(folder=foss.rootFolder, recursive=False)[0]) == 2
    assert len(foss.list_uploads(folder=upload_subfolder)[0]) == 1
    foss.delete_folder(upload_subfolder)


def test_filter_uploads(foss: Fossology, upload: Upload):
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert len(foss.list_uploads(assignee="-me-")[0]) == 0
    assert len(foss.list_uploads(assignee="-unassigned-")[0]) >= 1
    assert len(foss.list_uploads(name="Non-existing upload")[0]) == 0
    assert len(foss.list_uploads(name="Test upload")[0]) >= 1
    assert len(foss.list_uploads(status=ClearingStatus.CLOSED)[0]) == 0
    assert len(foss.list_uploads(status=ClearingStatus.OPEN)[0]) >= 1
    assert len(foss.list_uploads(since=tomorrow)[0]) == 0
    assert len(foss.list_uploads(since=today)[0]) >= 1


def test_empty_upload(foss: Fossology):
    empty_upload = foss.upload_file(
        foss.rootFolder,
        description="Test empty upload",
        access_level=AccessLevel.PUBLIC,
    )
    assert not empty_upload


@responses.activate
def test_upload_error(foss: Fossology, foss_server: str, test_file_path: str):
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/uploads",
        status=500,
    )
    description = "Test upload API error"
    with pytest.raises(FossologyApiError) as excinfo:
        foss.upload_file(
            foss.rootFolder,
            file=test_file_path,
            description=description,
        )
    assert f"Upload {description} could not be performed" in str(excinfo.value)


def test_move_upload(foss: Fossology, upload: Upload, move_folder: Folder):
    foss.move_upload(upload, move_folder, "move")
    moved_upload = foss.detail_upload(upload.id)
    assert moved_upload.folderid == move_folder.id


def test_copy_upload(foss: Fossology, upload: Upload):
    copy_upload_folder = foss.create_folder(foss.rootFolder, "CopyUploadFolder")
    foss.move_upload(upload, copy_upload_folder, "copy")
    copied_upload = foss.detail_upload(upload.id)
    assert copied_upload
    # Upload should be visible twice but it isn't
    # Bug or Feature?
    foss.delete_folder(copy_upload_folder)


def test_move_upload_to_non_existing_folder(foss: Fossology, upload: Upload):
    non_folder = Folder(secrets.randbelow(1000), "Non folder", "", foss.rootFolder)
    with pytest.raises(AuthorizationError):
        foss.move_upload(upload, non_folder, "move")


@responses.activate
def test_move_upload_error(foss: Fossology, foss_server: str, upload: Upload):
    folder = Folder(secrets.randbelow(1000), "Folder", "", foss.rootFolder)
    responses.add(
        responses.PUT,
        f"{foss_server}/api/v1/uploads/{upload.id}",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.move_upload(upload, folder, "move")


def test_update_upload(foss: Fossology, upload: Upload):
    foss.update_upload(upload, ClearingStatus.INPROGRESS, "I am taking over", foss.user)
    summary = foss.upload_summary(upload)
    assert summary.clearingStatus == "InProgress"
    assert summary.additional_info["assignee"] == foss.user.id


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_update_upload_with_unknown_group_raises_error(
    request: pytest.FixtureRequest, client_fixture: str, upload: Upload
):
    client = request.getfixturevalue(client_fixture)
    with pytest.raises(AuthorizationError) as excinfo:
        client.update_upload(upload, group="test")
    assert f"Updating upload {upload.id} is not authorized" in str(excinfo.value)


@responses.activate
def test_update_upload_error(foss: Fossology, foss_server: str, upload: Upload):
    responses.add(
        responses.PATCH,
        f"{foss_server}/api/v1/uploads/{upload.id}",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.update_upload(upload)


def test_upload_summary(foss: Fossology, upload: Upload):
    summary = foss.upload_summary(upload)
    assert summary.clearingStatus == "InProgress"
    assert not summary.mainLicense
    assert str(summary) == (
        f"Clearing status for '{summary.uploadName}' is '{summary.clearingStatus}',"
        f" main license = {summary.mainLicense}"
    )


@responses.activate
def test_upload_summary_500_error(foss: Fossology, foss_server: str, upload: Upload):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/summary",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.upload_summary(upload)


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_upload_summary_with_unknown_group_raises_authorization_error(
    request: pytest.FixtureRequest, client_fixture: str, upload: Upload
):
    client = request.getfixturevalue(client_fixture)
    with pytest.raises(AuthorizationError) as excinfo:
        client.upload_summary(upload, group="test")
    assert f"Getting summary of upload {upload.id} is not authorized" in str(
        excinfo.value
    )


def test_clearing_progress(foss: Fossology, upload: Upload):
    progress = foss.clearing_progress(upload)
    assert progress.totalFilesCleared is not None
    assert progress.totalFilesOfInterest is not None
    assert "files cleared" in str(progress)


@responses.activate
def test_clearing_progress_not_found(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/clearing-progress",
        status=404,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.clearing_progress(upload)
    assert f"Upload {upload.id} not found" in str(excinfo.value)


@responses.activate
def test_clearing_progress_unauthorized(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/clearing-progress",
        status=403,
    )
    with pytest.raises(AuthorizationError) as excinfo:
        foss.clearing_progress(upload)
    assert f"Getting clearing progress for upload {upload.id} is not authorized" in str(
        excinfo.value
    )


@responses.activate
def test_clearing_progress_500_error(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/clearing-progress",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.clearing_progress(upload)


def test_license_histogram(foss: Fossology, upload_with_jobs: Upload):
    histogram = foss.license_histogram(upload_with_jobs)
    assert isinstance(histogram, list)


@responses.activate
def test_license_histogram_payload(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/licenses/histogram",
        status=200,
        json=[{"id": 357, "name": "MIT", "scannerCount": 2, "concludedCount": 1}],
    )
    histogram = foss.license_histogram(upload, agent_id=3)
    assert len(histogram) == 1
    assert histogram[0].name == "MIT"
    assert histogram[0].scannerCount == 2
    assert "agentId=3" in responses.calls[0].request.url


@responses.activate
def test_license_histogram_unauthorized(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/licenses/histogram",
        status=403,
    )
    with pytest.raises(AuthorizationError) as excinfo:
        foss.license_histogram(upload)
    assert f"Getting license histogram for upload {upload.id} is not authorized" in str(
        excinfo.value
    )


@responses.activate
def test_license_histogram_500_error(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/licenses/histogram",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.license_histogram(upload)


def test_upload_agents(foss: Fossology, upload_with_jobs: Upload):
    agents = foss.upload_agents(upload_with_jobs)
    assert isinstance(agents, list)


@responses.activate
def test_upload_agents_payload(foss: Fossology, foss_server: str, upload: Upload):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/agents",
        status=200,
        json=[
            {
                "uploadId": upload.id,
                "agentName": "nomos",
                "currentAgentId": 20,
                "currentAgentRev": "4.1.0",
                "isAgentRunning": False,
                "successfulAgents": [
                    {"agent_id": 20, "agent_rev": "4.1.0", "agent_name": "nomos"}
                ],
            }
        ],
    )
    agents = foss.upload_agents(upload)
    assert len(agents) == 1
    assert agents[0].agentName == "nomos"
    assert agents[0].uploadId == upload.id
    assert str(agents[0]) == f"Agent nomos on upload {upload.id}"


@responses.activate
def test_upload_agents_unauthorized(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/agents",
        status=403,
    )
    with pytest.raises(AuthorizationError) as excinfo:
        foss.upload_agents(upload)
    assert f"Getting agents for upload {upload.id} is not authorized" in str(
        excinfo.value
    )


@responses.activate
def test_upload_agents_500_error(foss: Fossology, foss_server: str, upload: Upload):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/agents",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.upload_agents(upload)


def test_upload_agents_revision(foss: Fossology, upload_with_jobs: Upload):
    revisions = foss.upload_agents_revision(upload_with_jobs)
    assert isinstance(revisions, list)


@responses.activate
def test_upload_agents_revision_payload(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/agents/revision",
        status=200,
        json=[{"id": 68, "name": "monk", "revision": "4.1.0.283-rc1"}],
    )
    revisions = foss.upload_agents_revision(upload)
    assert len(revisions) == 1
    assert revisions[0].name == "monk"
    assert revisions[0].revision == "4.1.0.283-rc1"
    assert str(revisions[0]) == "Agent monk (68) revision 4.1.0.283-rc1"


@responses.activate
def test_upload_agents_revision_unauthorized(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/agents/revision",
        status=403,
    )
    with pytest.raises(AuthorizationError) as excinfo:
        foss.upload_agents_revision(upload)
    assert f"Getting agent revisions for upload {upload.id} is not authorized" in str(
        excinfo.value
    )


@responses.activate
def test_upload_agents_revision_500_error(
    foss: Fossology, foss_server: str, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/agents/revision",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.upload_agents_revision(upload)

def test_delete_if_unknown_upload_raises_error(foss: Fossology, fake_hash: dict):
    upload = Upload(
        foss.rootFolder,
        "Root Folder",
        secrets.randbelow(1000),
        "",
        "Non Upload",
        "2020-05-05",
        hash=fake_hash,
    )
    with pytest.raises(FossologyApiError):
        foss.delete_upload(upload)


@responses.activate
def test_delete_upload_unauthorized(foss_server: str, foss: Fossology, upload: Upload):
    responses.add(
        responses.DELETE,
        f"{foss_server}/api/v1/uploads/{upload.id}",
        status=403,
    )
    with pytest.raises(AuthorizationError) as excinfo:
        foss.delete_upload(upload)
    assert f"Not authorized to delete upload {upload.id}" in str(excinfo.value)


@responses.activate
def test_delete_upload_error(foss_server: str, foss: Fossology, upload: Upload):
    responses.add(
        responses.DELETE,
        f"{foss_server}/api/v1/uploads/{upload.id}",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.delete_upload(upload)
    assert f"Unable to delete upload {upload.id}" in str(excinfo.value)


def test_paginated_list_uploads(foss: Fossology, upload: Upload, test_file_path: str):
    # Add a second upload
    second_upload = foss.upload_file(
        foss.rootFolder,
        file=test_file_path,
        description="Test second upload via fossology-python lib",
        access_level=AccessLevel.PUBLIC,
        wait_time=5,
    )
    time.sleep(3)
    uploads, _ = foss.list_uploads(page_size=1, page=1)
    assert len(uploads) == 1

    uploads, _ = foss.list_uploads(page_size=1, page=2)
    assert len(uploads) == 1

    uploads, _ = foss.list_uploads(page_size=2, page=1)
    assert len(uploads) == 2

    uploads, _ = foss.list_uploads(page_size=1, all_pages=True)
    num_known_uploads = 0
    for up in uploads:
        if up.description in (
            "Test upload via fossology-python lib",
            "Test second upload via fossology-python lib",
        ):
            num_known_uploads += 1
    assert num_known_uploads >= 2

    foss.delete_upload(second_upload)


@responses.activate
def test_list_uploads_500_error(foss: Fossology, foss_server: str, upload: Upload):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads",
        status=500,
    )
    with pytest.raises(FossologyApiError):
        foss.list_uploads()


def test_download_upload(foss: Fossology, upload: Upload):
    upload_content, upload_filename = foss.download_upload(upload)
    download_path = Path.cwd()
    with open(download_path / upload_filename, "wb") as upload_file:
        upload_file.write(upload_content)

    filetype = mimetypes.guess_type(download_path / upload_filename)
    upload_stat = os.stat(download_path / upload_filename)
    assert upload_stat.st_size > 0
    assert filetype == ("application/x-tar", "bzip2")
    Path(download_path / upload_filename).unlink()


@responses.activate
def test_download_upload_authorization_error(
    foss_server: str, foss: Fossology, upload: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/download",
        status=403,
    )
    with pytest.raises(AuthorizationError) as excinfo:
        foss.download_upload(upload)
    assert f"Not authorized to download upload {upload.id}" in str(excinfo.value)


@responses.activate
def test_download_upload_error(foss_server: str, foss: Fossology, upload: Upload):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/download",
        status=401,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.download_upload(upload)
    assert f"Unable to download upload {upload.id}" in str(excinfo.value)


@pytest.fixture(params=["v1", "v2"])
def uploads_client(request: pytest.FixtureRequest, foss_server: str):
    client = Uploads()
    client.api = f"{foss_server}/api/{request.param}"
    client.version = request.param
    with requests.Session() as session:
        client.session = session
        yield client


@pytest.fixture()
def sample_folder() -> Folder:
    return Folder(id=1, name="Software Repository", description="", parent=None)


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


def _upload_payload(upload_id: int = 7) -> dict:
    return {
        "folderId": 1,
        "folderName": "Software Repository",
        "id": upload_id,
        "description": "Sample upload",
        "uploadName": "sample.tar.gz",
        "uploadDate": "2026-12-27",
        "hash": {
            "sha1": "0" * 40,
            "md5": "0" * 32,
            "sha256": "0" * 64,
            "size": 123,
        },
    }


def _group_match(version: str, group: str | None) -> list:
    if version == "v2":
        return [
            responses.matchers.query_param_matcher(
                {"groupName": group} if group else {}
            )
        ]
    match = [responses.matchers.query_param_matcher({})]
    if group:
        match.append(responses.matchers.header_matcher({"groupName": group}))
    return match


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_detail_upload_request(uploads_client: Uploads, group: str | None):
    upload_id = 7
    responses.add(
        responses.GET,
        f"{uploads_client.api}/uploads/{upload_id}",
        status=200,
        json=_upload_payload(upload_id),
        match=_group_match(uploads_client.version, group),
    )

    upload = uploads_client.detail_upload(upload_id, group=group)

    assert upload.id == upload_id
    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_upload_file_multipart_request(
    uploads_client: Uploads,
    sample_folder: Folder,
    tmp_path: Path,
    group: str | None,
):
    dummy_file = tmp_path / "pkg.tar.gz"
    dummy_file.write_bytes(b"payload")

    post_match = _group_match(uploads_client.version, group)
    if uploads_client.version != "v2":
        post_match.append(responses.matchers.header_matcher({"uploadType": "file"}))

    responses.add(
        responses.POST,
        f"{uploads_client.api}/uploads",
        status=201,
        json={"code": 201, "message": 7},
        match=post_match,
    )
    responses.add(
        responses.GET,
        f"{uploads_client.api}/uploads/7",
        status=200,
        json=_upload_payload(7),
        match=_group_match(uploads_client.version, group),
    )

    upload = uploads_client.upload_file(
        sample_folder, file=str(dummy_file), group=group
    )

    assert upload.id == 7
    assert len(responses.calls) == 2
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers
        assert "uploadType" not in responses.calls[0].request.headers
        assert "groupName" not in responses.calls[1].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_upload_file_vcs_request(
    uploads_client: Uploads,
    sample_folder: Folder,
    group: str | None,
):
    vcs = {"vcsType": "git", "vcsUrl": "https://example.com/repo.git", "vcsName": "r"}
    post_match = _group_match(uploads_client.version, group)
    if uploads_client.version != "v2":
        post_match.append(responses.matchers.header_matcher({"uploadType": "vcs"}))

    responses.add(
        responses.POST,
        f"{uploads_client.api}/uploads",
        status=201,
        json={"code": 201, "message": 7},
        match=post_match,
    )
    responses.add(
        responses.GET,
        f"{uploads_client.api}/uploads/7",
        status=200,
        json=_upload_payload(7),
        match=_group_match(uploads_client.version, group),
    )

    upload = uploads_client.upload_file(sample_folder, vcs=vcs, group=group)

    assert upload.id == 7
    assert len(responses.calls) == 2
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers
        assert "uploadType" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_upload_summary_request(
    uploads_client: Uploads, sample_upload: Upload, group: str | None
):
    responses.add(
        responses.GET,
        f"{uploads_client.api}/uploads/{sample_upload.id}/summary",
        status=200,
        json={
            "id": sample_upload.id,
            "uploadName": sample_upload.uploadname,
            "mainLicense": None,
            "uniqueLicenses": 0,
            "totalLicenses": 0,
            "uniqueConcludedLicenses": 0,
            "totalConcludedLicenses": 0,
            "filesToBeCleared": 0,
            "filesCleared": 0,
            "clearingStatus": "Open",
            "copyrightCount": 0,
        },
        match=_group_match(uploads_client.version, group),
    )

    summary = uploads_client.upload_summary(sample_upload, group=group)

    assert summary.id == sample_upload.id
    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_upload_licenses_request(
    uploads_client: Uploads, sample_upload: Upload, group: str | None
):
    expected_params = {
        "containers": "False",
        "license": "True",
        "copyright": "False",
        "agent": "nomos",
    }
    match = []
    if uploads_client.version == "v2":
        if group:
            expected_params["groupName"] = group
        match.append(responses.matchers.query_param_matcher(expected_params))
    else:
        match.append(responses.matchers.query_param_matcher(expected_params))
        if group:
            match.append(responses.matchers.header_matcher({"groupName": group}))

    responses.add(
        responses.GET,
        f"{uploads_client.api}/uploads/{sample_upload.id}/licenses",
        status=200,
        json=[],
        match=match,
    )

    result = uploads_client.upload_licenses(sample_upload, group=group)

    assert result == []
    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_delete_upload_request(
    uploads_client: Uploads, sample_upload: Upload, group: str | None
):
    responses.add(
        responses.DELETE,
        f"{uploads_client.api}/uploads/{sample_upload.id}",
        status=202,
        match=_group_match(uploads_client.version, group),
    )

    uploads_client.delete_upload(sample_upload, group=group)

    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_list_uploads_request(uploads_client: Uploads, group: str | None):
    if uploads_client.version == "v2":
        expected_params = {"limit": "25", "page": "2"}
        if group:
            expected_params["groupName"] = group
        match = [responses.matchers.query_param_matcher(expected_params)]
    else:
        expected_headers = {"limit": "25", "page": "2"}
        if group:
            expected_headers["groupName"] = group
        match = [
            responses.matchers.query_param_matcher({}),
            responses.matchers.header_matcher(expected_headers),
        ]

    responses.add(
        responses.GET,
        f"{uploads_client.api}/uploads",
        status=200,
        json=[],
        headers={"X-TOTAL-PAGES": "2"},
        match=match,
    )

    uploads, total_pages = uploads_client.list_uploads(
        group=group, page_size=25, page=2
    )

    assert uploads == []
    assert total_pages == 2
    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        for hdr in ("limit", "page", "groupName"):
            assert hdr not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_update_upload_request(
    uploads_client: Uploads, sample_upload: Upload, group: str | None
):
    expected_params = {"status": ClearingStatus.INPROGRESS.value}
    match = []
    if uploads_client.version == "v2":
        if group:
            expected_params["groupName"] = group
        match.append(responses.matchers.query_param_matcher(expected_params))
    else:
        match.append(responses.matchers.query_param_matcher(expected_params))
        if group:
            match.append(responses.matchers.header_matcher({"groupName": group}))

    responses.add(
        responses.PATCH,
        f"{uploads_client.api}/uploads/{sample_upload.id}",
        status=202,
        match=match,
    )

    uploads_client.update_upload(
        sample_upload, status=ClearingStatus.INPROGRESS, group=group
    )

    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        assert "groupName" not in responses.calls[0].request.headers


@responses.activate
def test_move_upload_request(
    uploads_client: Uploads, sample_upload: Upload, sample_folder: Folder
):
    expected = {"folderId": str(sample_folder.id), "action": "move"}
    if uploads_client.version == "v2":
        match = [responses.matchers.query_param_matcher(expected)]
    else:
        match = [
            responses.matchers.query_param_matcher({}),
            responses.matchers.header_matcher(expected),
        ]

    responses.add(
        responses.PUT,
        f"{uploads_client.api}/uploads/{sample_upload.id}",
        status=202,
        match=match,
    )

    uploads_client.move_upload(sample_upload, sample_folder, "move")

    assert len(responses.calls) == 1
    if uploads_client.version == "v2":
        for hdr in ("folderId", "action"):
            assert hdr not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize(
    ("status", "exc_cls"),
    [(403, AuthorizationError), (500, FossologyApiError)],
)
def test_uploads_client_http_errors(
    uploads_client: Uploads,
    sample_upload: Upload,
    sample_folder: Folder,
    tmp_path: Path,
    status: int,
    exc_cls: type[Exception],
):
    responses.add(responses.GET, f"{uploads_client.api}/uploads/7", status=status)
    responses.add(responses.POST, f"{uploads_client.api}/uploads", status=status)
    responses.add(
        responses.GET, f"{uploads_client.api}/uploads/7/summary", status=status
    )
    responses.add(
        responses.GET, f"{uploads_client.api}/uploads/7/licenses", status=status
    )
    responses.add(responses.DELETE, f"{uploads_client.api}/uploads/7", status=status)
    responses.add(responses.GET, f"{uploads_client.api}/uploads", status=status)
    responses.add(responses.PATCH, f"{uploads_client.api}/uploads/7", status=status)
    responses.add(responses.PUT, f"{uploads_client.api}/uploads/7", status=status)

    dummy_file = tmp_path / "pkg.tar.gz"
    dummy_file.write_bytes(b"payload")

    with pytest.raises(exc_cls):
        uploads_client.detail_upload(7)
    with pytest.raises(exc_cls):
        uploads_client.upload_file(sample_folder, file=str(dummy_file))
    with pytest.raises(exc_cls):
        uploads_client.upload_summary(sample_upload)
    with pytest.raises(exc_cls):
        uploads_client.upload_licenses(sample_upload)
    with pytest.raises(exc_cls):
        uploads_client.delete_upload(sample_upload)
    with pytest.raises(exc_cls):
        uploads_client.list_uploads()
    with pytest.raises(exc_cls):
        uploads_client.update_upload(sample_upload)
    with pytest.raises(exc_cls):
        uploads_client.move_upload(sample_upload, sample_folder, "move")
