# Copyright 2023 Siemens AG
# SPDX-License-Identifier: MIT

from unittest.mock import Mock

import pytest
import requests
import responses

from fossology import Fossology
from fossology.enums import CopyrightStatus, PrevNextSelection
from fossology.exceptions import FossologyApiError
from fossology.items import Items
from fossology.obj import FileInfo, Upload


def test_item_info(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    info: FileInfo = foss.item_info(upload_with_jobs, files[0].uploadTreeId)
    assert info.meta_info


@pytest.mark.xfail
def test_item_info_v2(foss_v2: Fossology, upload_with_jobs: Upload):
    # FIXME: Currently, the v2 API does not return meta_info for item_info but
    # Unable to get a result with the given search criteria: At least one parameter,
    # containing a value is required (400)
    files, _ = foss_v2.search(license="BSD")
    info: FileInfo = foss_v2.item_info(upload_with_jobs, files[0].uploadTreeId)
    assert info.meta_info


def test_item_info_with_unknown_item_raises_api_error(
    foss: Fossology, upload_with_jobs: Upload
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.item_info(upload_with_jobs, 1)
    assert f"Upload {upload_with_jobs.id} or item 1 not found" in str(excinfo.value)


@responses.activate
def test_item_info_500_error(
    foss: Fossology, foss_server: str, upload_with_jobs: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload_with_jobs.id}/item/1/info",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.item_info(upload_with_jobs, 1)
    assert (
        f"API error while getting info for item 1 from upload {upload_with_jobs.uploadname}"
        in excinfo.value.message
    )


def test_item_copyrights(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    num_copyrights = foss.item_copyrights(
        upload_with_jobs, files[0].uploadTreeId, CopyrightStatus.ACTIVE
    )
    assert num_copyrights == "0"


def test_item_copyrights_with_unknown_item_raises_api_error(
    foss: Fossology, upload_with_jobs: Upload
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.item_copyrights(upload_with_jobs, 1, CopyrightStatus.ACTIVE)
    assert f"Upload {upload_with_jobs.id} or item 1 not found" in str(excinfo.value)


@responses.activate
def test_item_copyrights_500_error(
    foss: Fossology, foss_server: str, upload_with_jobs: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload_with_jobs.id}/item/1/totalcopyrights",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.item_copyrights(upload_with_jobs, 1, CopyrightStatus.ACTIVE)
    assert (
        f"API error while getting total copyrights for item 1 from upload {upload_with_jobs.uploadname}"
        in excinfo.value.message
    )


def test_upload_get_clearing_history(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    history = foss.get_clearing_history(upload_with_jobs, files[0].uploadTreeId)
    assert not history


def test_upload_get_clearing_history_with_unknown_item_raises_api_error(
    foss: Fossology, upload_with_jobs: Upload
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_clearing_history(upload_with_jobs, 1)
    assert f"Upload {upload_with_jobs.id} or item 1 not found" in str(excinfo.value)


@responses.activate
def test_upload_get_clearing_history_500_error(
    foss: Fossology, foss_server: str, upload_with_jobs: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload_with_jobs.id}/item/1/clearing-history",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_clearing_history(upload_with_jobs, 1)
    assert (
        f"API error while getting clearing history for item 1 from upload {upload_with_jobs.uploadname}."
        in excinfo.value.message
    )


def test_upload_get_bulk_history(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    history = foss.get_bulk_history(upload_with_jobs, files[0].uploadTreeId)
    assert not history


def test_upload_get_bulk_history_with_unknown_item_raises_api_error(
    foss: Fossology, upload_with_jobs: Upload
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_bulk_history(upload_with_jobs, 1)
    assert f"Upload {upload_with_jobs.id} or item 1 not found" in str(excinfo.value)


@responses.activate
def test_upload_get_bulk_history_500_error(
    foss: Fossology, foss_server: str, upload_with_jobs: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload_with_jobs.id}/item/1/clearing-history",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_clearing_history(upload_with_jobs, 1)
    assert (
        f"API error while getting clearing history for item 1 from upload {upload_with_jobs.uploadname}."
        in excinfo.value.message
    )


def test_upload_schedule_bulk_scan(
    foss: Fossology, upload_with_jobs: Upload, foss_bulk_scan_spec: dict
):
    files, _ = foss.search(license="BSD")
    history = foss.get_bulk_history(upload_with_jobs, files[0].uploadTreeId)
    assert not history
    foss.schedule_bulk_scan(
        upload_with_jobs, files[0].uploadTreeId, foss_bulk_scan_spec
    )
    history = foss.get_bulk_history(upload_with_jobs, files[0].uploadTreeId)
    assert history[0].addedLicenses == ["MIT"]


def test_schedule_bulk_scan_with_unknown_item_raises_api_error(
    foss: Fossology, upload_with_jobs: Upload, foss_bulk_scan_spec: dict
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.schedule_bulk_scan(upload_with_jobs, 1, foss_bulk_scan_spec)
    assert f"Upload {upload_with_jobs.id} or item 1 not found" in str(excinfo.value)


@responses.activate
def test_schedule_bulk_scan_500_error(
    foss: Fossology,
    foss_server: str,
    upload_with_jobs: Upload,
    foss_bulk_scan_spec: dict,
):
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/uploads/{upload_with_jobs.id}/item/1/bulk-scan",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.schedule_bulk_scan(upload_with_jobs, 1, foss_bulk_scan_spec)
    assert (
        f"API error while scheduling bulk scan for item 1 from upload {upload_with_jobs.uploadname}."
        in excinfo.value.message
    )


def test_upload_get_prev_next(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    prev_next = foss.get_prev_next(upload_with_jobs, files[0].uploadTreeId)
    assert prev_next


def test_upload_get_prev_next_with_licenses(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    prev_next = foss.get_prev_next(
        upload_with_jobs,
        files[0].uploadTreeId,
        PrevNextSelection.WITHLICENSES.value,  # type: ignore
    )
    assert prev_next


def test_upload_get_prev_next_no_clearing(foss: Fossology, upload_with_jobs: Upload):
    files, _ = foss.search(license="BSD")
    prev_next = foss.get_prev_next(
        upload_with_jobs,
        files[0].uploadTreeId,
        PrevNextSelection.NOCLEARING.value,  # type: ignore
    )
    assert prev_next


@pytest.fixture
def items_client(foss_server: str):
    client = Items()
    client.api = f"{foss_server}/api/v1"  # type: ignore
    with requests.Session() as session:
        client.session = session  # type: ignore
        yield client


@responses.activate
@pytest.mark.parametrize(
    "selection", [PrevNextSelection.WITHLICENSES, PrevNextSelection.NOCLEARING]
)
def test_upload_get_prev_next_sends_selection_value(
    items_client: Items, selection: PrevNextSelection
):
    upload = Mock(id=1, uploadname="upload")
    responses.add(
        responses.GET,
        f"{items_client.api}/uploads/1/item/2/prev-next",  # type: ignore
        json={"prevItemId": 1, "nextItemId": 3},
        match=[responses.matchers.query_param_matcher({"selection": selection.value})],
    )
    prev_next = items_client.get_prev_next(upload, 2, selection)
    assert prev_next.prevItemId == 1
    assert prev_next.nextItemId == 3


def test_upload_get_prev_next_with_unknown_item_raises_api_error(
    foss: Fossology, upload_with_jobs: Upload
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_prev_next(upload_with_jobs, 1)
    assert f"Upload {upload_with_jobs.id} or item 1 not found" in str(excinfo.value)


@responses.activate
def test_upload_get_prev_next_500_error(
    foss: Fossology, foss_server: str, upload_with_jobs: Upload
):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/uploads/{upload_with_jobs.id}/item/1/prev-next",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_prev_next(upload_with_jobs, 1)
    assert (
        f"API error while getting prev-next items for 1 from upload {upload_with_jobs.uploadname}."
        in excinfo.value.message
    )
