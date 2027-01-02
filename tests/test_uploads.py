# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import mimetypes
import os
import secrets
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
import responses

from fossology import Fossology
from fossology.enums import AccessLevel, ClearingStatus
from fossology.exceptions import AuthorizationError, FossologyApiError
from fossology.obj import Folder, Upload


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


def test_get_upload_unauthorized(foss: Fossology, upload: Upload):
    with pytest.raises(AuthorizationError) as excinfo:
        foss.detail_upload(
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


def test_upload_nogroup(foss: Fossology, upload_folder: Folder, test_file_path: str):
    with pytest.raises(AuthorizationError) as excinfo:
        foss.upload_file(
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


def test_update_upload_with_unknown_group_raises_error(foss: Fossology, upload: Upload):
    with pytest.raises(AuthorizationError) as excinfo:
        foss.update_upload(upload, group="test")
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


def test_upload_summary_with_unknown_group_raises_authorization_error(
    foss: Fossology, upload: Upload
):
    with pytest.raises(AuthorizationError) as excinfo:
        foss.upload_summary(upload, group="test")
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


@responses.activate
def test_download_upload_filename_with_extended_parameter(
    foss_server: str, foss: Fossology, upload: Upload
):
    filename = "CLIXML_cifs-utils_2%3A6.14-1ubuntu0.3-ubuntu-combined.tar.bz2.xml"
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload.id}/download",
        body=b"upload-bytes",
        headers={
            "Content-Disposition": (
                f"attachment; filename={filename}; filename*=UTF-8''{filename}"
            )
        },
    )
    content, upload_name = foss.download_upload(upload)
    assert content == b"upload-bytes"
    assert upload_name == filename
