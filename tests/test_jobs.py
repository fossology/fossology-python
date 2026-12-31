# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import secrets
from typing import Dict
from unittest.mock import Mock

import pytest
import requests
import responses

from fossology import Fossology
from fossology.enums import JobStatus
from fossology.exceptions import AuthorizationError, FossologyApiError
from fossology.jobs import Jobs
from fossology.obj import Folder, Upload


def test_unpack_jobs(foss: Fossology, upload: Upload):
    jobs, _ = foss.list_jobs(upload=upload)
    assert len(jobs) == 3


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_nogroup_jobs(
    request: pytest.FixtureRequest,
    client_fixture: str,
    upload: Upload,
    foss_schedule_agents: Dict,
):
    client = request.getfixturevalue(client_fixture)
    # Create jobs for unknown group
    with pytest.raises(AuthorizationError) as excinfo:
        client.schedule_jobs(
            client.rootFolder, upload, foss_schedule_agents, group="test"
        )
    assert "Scheduling job not authorized" in str(excinfo.value)


def test_schedule_jobs(
    foss: Fossology, upload_with_jobs: Upload, foss_schedule_agents: Dict
):
    job = foss.schedule_jobs(foss.rootFolder, upload_with_jobs, foss_schedule_agents)
    assert job.name == upload_with_jobs.uploadname

    jobs, _ = foss.list_jobs(upload=upload_with_jobs)
    assert len(jobs) == 4

    job = foss.detail_job(jobs[1].id, wait=True, timeout=30)
    assert job.status == JobStatus.COMPLETED.value
    assert (
        f"Job '{job.name}' ({job.id}) queued on {job.queueDate} (Status: {job.status} ETA: {job.eta})"
        in str(job)
    )

    # Use pagination
    jobs, _ = foss.list_jobs(upload=upload_with_jobs, page_size=1, page=2)
    assert len(jobs) == 1
    assert jobs[0].id == job.id


def test_detail_job_wait_completed(
    foss: Fossology, upload_with_jobs: Upload, monkeypatch: pytest.MonkeyPatch
):
    mocked_logger = Mock()
    monkeypatch.setattr("fossology.jobs.logger", mocked_logger)
    jobs, _ = foss.list_jobs(upload=upload_with_jobs)
    job = foss.detail_job(jobs[0].id, wait=10)
    assert job.status == "Completed"
    mocked_logger.debug.assert_called_once_with((f"Job {job.id} has completed"))


def test_jobs_history(
    foss: Fossology, upload_with_jobs: Upload, foss_schedule_agents: Dict
):
    job = foss.schedule_jobs(foss.rootFolder, upload_with_jobs, foss_schedule_agents)
    assert job.name == upload_with_jobs.uploadname

    jobs = foss.jobs_history(upload=upload_with_jobs)
    assert len(jobs) == 5
    assert jobs[0].jobQueue[0].jobQueueType in ["nomos", "reuser"]
    assert jobs[1].jobQueue[0].jobQueueType in ["nomos", "reuser"]
    assert jobs[2].jobQueue[0].jobQueueType == "monkbulk"
    assert jobs[3].jobQueue[0].jobQueueType == "nomos"
    assert jobs[4].jobQueue[0].jobQueueType == "ununpack"


@responses.activate
def test_schedule_job_error(foss_server: str, foss: Fossology, upload: Upload):
    responses.add(responses.POST, f"{foss_server}/api/v1/jobs", status=404)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.schedule_jobs(foss.rootFolder, upload, {})
    assert f"Scheduling jobs for upload {upload.uploadname} failed" in str(
        excinfo.value
    )


@responses.activate
def test_list_jobs_error(foss_server: str, foss: Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/jobs", status=404)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.list_jobs()
    assert "Unable to retrieve the list of jobs from page 1" in str(excinfo.value)


@responses.activate
def test_list_all_jobs_access_denied(foss_server: str, foss: Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/jobs/all", status=403)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.list_jobs(all=True)
    assert "Access denied to /jobs/all endpoint" in str(excinfo.value)


@responses.activate
def test_detail_job_error(foss_server: str, foss: Fossology):
    job_id = secrets.randbelow(1000)
    responses.add(responses.GET, f"{foss_server}/api/v1/jobs/{job_id}", status=404)
    responses.add(responses.GET, f"{foss_server}/api/v1/jobs/{job_id}", status=404)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.detail_job(job_id, wait=True)
    assert f"Error while getting details for job {job_id}" in str(excinfo.value)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.detail_job(job_id)
    assert f"Error while getting details for job {job_id}" in str(excinfo.value)


@responses.activate
def test_jobs_history_error(foss_server: str, foss: Fossology, fake_hash: str):
    upload = Upload(
        secrets.randbelow(1000),
        "test",
        secrets.randbelow(1000),
        "Test upload",
        "Test name",
        "24.01.25",
        hash=fake_hash,
    )
    responses.add(responses.GET, f"{foss_server}/api/v1/jobs/history", status=403)
    responses.add(responses.GET, f"{foss_server}/api/v1/jobs/history", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.jobs_history(upload)
    assert f"Upload {upload.id} is not accessible or does not exists" in str(
        excinfo.value
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.jobs_history(upload)
    assert f"Error while getting jobs history for upload {upload.id}" in str(
        excinfo.value
    )


def test_paginated_list_jobs(foss: Fossology, upload_with_jobs: Upload):
    jobs, total_pages = foss.list_jobs(
        upload=upload_with_jobs, page_size=1, all_pages=True
    )
    assert len(jobs) == 5
    assert total_pages == 5

    jobs, total_pages = foss.list_jobs(upload=upload_with_jobs, page_size=1, page=1)
    assert len(jobs) == 1
    assert total_pages == 5

    jobs, total_pages = foss.list_jobs(upload=upload_with_jobs, page_size=1, page=2)
    assert len(jobs) == 1
    assert total_pages == 5

    jobs, total_pages = foss.list_jobs(upload=upload_with_jobs, page_size=2, page=1)
    assert len(jobs) == 2
    assert total_pages == 3


@pytest.fixture(params=["v1", "v2"])
def jobs_client(request: pytest.FixtureRequest, foss_server: str):
    client = Jobs()
    client.api = f"{foss_server}/api/{request.param}"  # type: ignore
    client.version = request.param  # type: ignore
    with requests.Session() as session:
        client.session = session  # type: ignore
        yield client


@responses.activate
def test_list_jobs_pagination_request(jobs_client: Jobs):
    version = jobs_client.version  # type: ignore
    for page in ("1", "2"):
        if version == "v2":
            match = [
                responses.matchers.query_param_matcher({"limit": "5", "page": page})
            ]
        else:
            match = [
                responses.matchers.header_matcher({"limit": "5", "page": page}),
                responses.matchers.query_param_matcher({}),
            ]
        responses.add(
            responses.GET,
            f"{jobs_client.api}/jobs",  # type: ignore
            json=[],
            headers={"X-Total-Pages": "2"},
            match=match,
        )

    _, total_pages = jobs_client.list_jobs(page_size=5, all_pages=True)

    assert total_pages == 2
    assert len(responses.calls) == 2
    if version == "v2":
        for c in responses.calls:
            assert "limit" not in c.request.headers
            assert "page" not in c.request.headers


@responses.activate
@pytest.mark.parametrize("group", [None, "Research & QA"])
def test_schedule_jobs_request(jobs_client: Jobs, fake_hash: dict, group: str | None):
    version = jobs_client.version  # type: ignore
    folder = Folder(1, "Software Repository", "Root folder", None)
    upload = Upload(
        folderid=folder.id,
        foldername=folder.name,
        id=42,
        description="Sample upload",
        uploadname="sample.tar.gz",
        uploaddate="2026-12-31",
        hash=fake_hash,
    )
    spec = {"analysis": {"nomos": True}}

    expected_params = {"folderId": str(folder.id), "uploadId": str(upload.id)}
    if group:
        expected_params["groupName"] = group

    if version == "v2":
        match = [
            responses.matchers.query_param_matcher(expected_params),
            responses.matchers.header_matcher({"Content-Type": "application/json"}),
            responses.matchers.json_params_matcher(spec),
        ]
    else:
        match = [
            responses.matchers.header_matcher(
                {**expected_params, "Content-Type": "application/json"}
            ),
            responses.matchers.query_param_matcher({}),
            responses.matchers.json_params_matcher(spec),
        ]

    responses.add(
        responses.POST,
        f"{jobs_client.api}/jobs",  # type: ignore
        status=201,
        json={"code": 201, "message": 99},
        match=match,
    )
    responses.add(
        responses.GET,
        f"{jobs_client.api}/jobs/99",  # type: ignore
        status=200,
        json={
            "id": 99,
            "name": upload.uploadname,
            "queueDate": "2026-12-31 12:00:00",
            "uploadId": upload.id,
            "userId": 2,
            "groupId": 2,
            "eta": 0,
            "status": "Completed",
        },
    )

    job = jobs_client.schedule_jobs(folder, upload, spec, group=group)

    assert job.id == 99
    assert len(responses.calls) == 2
    if version == "v2":
        for header_name in ("folderId", "uploadId", "groupName"):
            assert header_name not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize(
    ("status", "exc_cls"),
    [(403, AuthorizationError), (500, FossologyApiError)],
)
def test_schedule_jobs_http_errors(
    jobs_client: Jobs, fake_hash: dict, status: int, exc_cls: type[Exception]
):
    folder = Folder(1, "Software Repository", "Root folder", None)
    upload = Upload(
        folderid=folder.id,
        foldername=folder.name,
        id=42,
        description="Sample upload",
        uploadname="sample.tar.gz",
        uploaddate="2026-12-31",
        hash=fake_hash,
    )
    responses.add(
        responses.POST,
        f"{jobs_client.api}/jobs",  # type: ignore
        status=status,
    )

    with pytest.raises(exc_cls):
        jobs_client.schedule_jobs(folder, upload, {"analysis": {"nomos": True}})
