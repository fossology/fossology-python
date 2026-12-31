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
from fossology.obj import Job, JobDownload, JobQueue, Upload
from tests.conftest import jobs_lookup


def test_unpack_jobs(foss: Fossology, upload: Upload):
    jobs, _ = foss.list_jobs(upload=upload)
    assert len(jobs) == 3


def test_list_and_detail_jobs_v2(foss_v2: Fossology, upload_v2: Upload):
    jobs, total_pages = foss_v2.list_jobs(upload=upload_v2)
    assert len(jobs) >= 1
    assert total_pages >= 1
    job = jobs[0]
    assert int(job.uploadId) == upload_v2.id
    assert job.userId is None
    assert job.groupId is None
    assert job.userName == foss_v2.user.name
    assert job.groupName
    assert job.status == JobStatus.COMPLETED.value
    assert len(job.jobQueue) >= 1
    assert isinstance(job.jobQueue[0], JobQueue)

    detailed = foss_v2.detail_job(job.id)
    assert detailed.id == job.id
    assert detailed.userName == foss_v2.user.name
    assert detailed.groupName == job.groupName
    assert detailed.status == JobStatus.COMPLETED.value
    assert len(detailed.jobQueue) >= 1
    assert isinstance(detailed.jobQueue[0], JobQueue)


def test_nogroup_jobs(foss: Fossology, upload: Upload, foss_schedule_agents: Dict):
    # Create jobs for unknown group
    with pytest.raises(AuthorizationError) as excinfo:
        foss.schedule_jobs(foss.rootFolder, upload, foss_schedule_agents, group="test")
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


def _sample_job_queue_entry(
    *, status: str = "Completed", download: dict | None = None
) -> dict:
    return {
        "jobQueueId": 101,
        "jobQueueType": "ununpack",
        "startTime": "2026-12-31 09:00:00+00",
        "endTime": "2026-12-31 09:00:05+00" if status == "Completed" else None,
        "status": status,
        "itemsProcessed": 12,
        "log": None,
        "dependencies": [],
        "itemsPerSec": 2.4,
        "canDoActions": False,
        "isInProgress": status != "Completed",
        "isReady": status == "Completed",
        "download": download,
    }


def _sample_job_payload(
    version: str,
    *,
    job_id: int = 42,
    upload_id: int = 7,
    status: str = "Completed",
    download: dict | None = None,
) -> dict:
    base = {
        "id": job_id,
        "name": "sample.tar.gz",
        "queueDate": "2026-12-31 09:00:00+00",
        "uploadId": upload_id,
        "eta": 0 if status == "Completed" else 15,
        "status": status,
    }
    if version == "v2":
        return {
            **base,
            "userName": "fossy",
            "groupName": "fossy",
            "jobQueue": [
                _sample_job_queue_entry(status=status, download=download)
            ],
        }
    return {**base, "userId": 3, "groupId": 3}


def test_job_from_json_v1_and_v2():
    job_v1 = Job.from_json(_sample_job_payload("v1"))
    assert job_v1.id == 42
    assert job_v1.userId == 3
    assert job_v1.groupId == 3
    assert job_v1.userName is None
    assert job_v1.groupName is None
    assert job_v1.jobQueue == []
    assert job_v1.additional_info == {}
    assert "Job 'sample.tar.gz' (42)" in str(job_v1)

    download = {
        "text": "Report",
        "link": "http://fossology/repo/api/v2/report/5",
    }
    job_v2 = Job.from_json(_sample_job_payload("v2", download=download))
    assert job_v2.id == 42
    assert job_v2.userId is None
    assert job_v2.groupId is None
    assert job_v2.userName == "fossy"
    assert job_v2.groupName == "fossy"
    assert len(job_v2.jobQueue) == 1
    assert isinstance(job_v2.jobQueue[0], JobQueue)
    assert isinstance(job_v2.jobQueue[0].download, JobDownload)
    assert job_v2.jobQueue[0].download.text == "Report"
    assert job_v2.additional_info == {}
    assert "Job 'sample.tar.gz' (42)" in str(job_v2)

    # Positional v1 arguments and pre-built JobQueue objects remain supported
    positional = Job(1, "pkg.tar.gz", "2026-12-31", 7, 3, 4, 0, "Completed")
    assert positional.userId == 3
    assert positional.groupId == 4
    assert positional.jobQueue == []

    pre_built_queue = JobQueue.from_json(_sample_job_queue_entry())
    with_queue_obj = Job(
        id=2,
        name="pkg.tar.gz",
        queueDate="2026-12-31",
        uploadId=7,
        userName="fossy",
        groupName="fossy",
        eta=0,
        status="Completed",
        jobQueue=[pre_built_queue],
    )
    assert with_queue_obj.jobQueue == [pre_built_queue]


@responses.activate
def test_list_and_detail_job_payloads(jobs_client: Jobs, fake_hash: dict):
    version = jobs_client.version  # type: ignore
    sample_upload = Upload(
        folderid=1,
        foldername="Software Repository",
        id=7,
        description="Sample upload",
        uploadname="sample.tar.gz",
        uploaddate="2026-12-31",
        hash=fake_hash,
    )
    list_match = (
        [
            responses.matchers.query_param_matcher(
                {"limit": "100", "page": "1", "upload": "7"}
            )
        ]
        if version == "v2"
        else [
            responses.matchers.query_param_matcher({"upload": "7"}),
            responses.matchers.header_matcher({"limit": "100", "page": "1"}),
        ]
    )
    responses.add(
        responses.GET,
        f"{jobs_client.api}/jobs",  # type: ignore
        json=[_sample_job_payload(version, job_id=42, upload_id=7)],
        headers={"X-Total-Pages": "1"},
        match=list_match,
    )
    responses.add(
        responses.GET,
        f"{jobs_client.api}/jobs/42",  # type: ignore
        json=_sample_job_payload(version, job_id=42, upload_id=7, status="Processing"),
    )
    responses.add(
        responses.GET,
        f"{jobs_client.api}/jobs/42",  # type: ignore
        json=_sample_job_payload(version, job_id=42, upload_id=7, status="Completed"),
    )

    jobs, total_pages = jobs_client.list_jobs(upload=sample_upload)
    assert total_pages == 1
    assert len(jobs) == 1
    assert jobs[0].id == 42
    if version == "v2":
        assert jobs[0].userName == "fossy"
        assert jobs[0].groupName == "fossy"
        assert len(jobs[0].jobQueue) == 1
        assert isinstance(jobs[0].jobQueue[0], JobQueue)
    else:
        assert jobs[0].userId == 3
        assert jobs[0].groupId == 3

    detailed = jobs_client.detail_job(42, wait=True, timeout=0)
    assert detailed.status == JobStatus.COMPLETED.value
    if version == "v2":
        assert detailed.userName == "fossy"
        assert len(detailed.jobQueue) == 1


@responses.activate
def test_jobs_lookup_polls_until_completed(
    jobs_client: Jobs, fake_hash: dict, monkeypatch: pytest.MonkeyPatch
):
    version = jobs_client.version  # type: ignore
    monkeypatch.setattr("tests.conftest.time.sleep", lambda _: None)
    sample_upload = Upload(
        folderid=1,
        foldername="Software Repository",
        id=7,
        description="Sample upload",
        uploadname="sample.tar.gz",
        uploaddate="2026-12-31",
        hash=fake_hash,
    )
    responses.add(
        responses.GET,
        f"{jobs_client.api}/jobs",  # type: ignore
        json=[
            _sample_job_payload(version, job_id=42, upload_id=7, status="Processing"),
            _sample_job_payload(version, job_id=43, upload_id=7, status="Failed"),
        ],
        headers={"X-Total-Pages": "1"},
    )
    responses.add(
        responses.GET,
        f"{jobs_client.api}/jobs/42",  # type: ignore
        json=_sample_job_payload(version, job_id=42, upload_id=7, status="Completed"),
    )

    jobs_lookup(jobs_client, sample_upload)  # type: ignore
    assert len(responses.calls) == 2
    assert responses.calls[1].request.url.endswith("/jobs/42")
