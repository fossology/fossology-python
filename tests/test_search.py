# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import secrets

import pytest
import requests
import responses

from fossology import Fossology
from fossology.enums import SearchTypes
from fossology.exceptions import AuthorizationError, FossologyApiError
from fossology.obj import Upload
from fossology.search import Search


@pytest.fixture(params=["v1", "v2"])
def search_client(request: pytest.FixtureRequest, foss_server: str):
    client = Search()
    client.api = f"{foss_server}/api/{request.param}"
    client.version = request.param
    with requests.Session() as session:
        client.session = session
        yield client


@pytest.fixture(params=["foss", "foss_v2"])
def foss_client(request: pytest.FixtureRequest):
    return request.getfixturevalue(request.param)


def verify_options(client: Search, call: responses.Call, options: dict):
    """Options are sent as headers in API v1 and as query parameters in API v2"""
    if client.version == "v2":
        assert call.request.params == options
        assert not set(options) & set(call.request.headers)
    else:
        assert call.request.params == {}
        assert options.items() <= dict(call.request.headers).items()


@responses.activate
def test_search_request(search_client: Search):
    responses.add(
        responses.GET,
        f"{search_client.api}/search",
        json=[],
        headers={"X-TOTAL-PAGES": "2"},
    )

    search_client.search(
        searchType=SearchTypes.DIRECTORY,
        filename="GPL%",
        license="BSD & MIT",
        group="fossy",
        page_size=10,
        all_pages=True,
    )

    assert len(responses.calls) == 2
    for page, call in enumerate(responses.calls, start=1):
        verify_options(
            search_client,
            call,
            {
                "searchType": "directory",
                "filename": "GPL%",
                "license": "BSD & MIT",
                "groupName": "fossy",
                "limit": "10",
                "page": str(page),
            },
        )


@responses.activate
def test_filesearch_request(search_client: Search):
    responses.add(responses.POST, f"{search_client.api}/filesearch", json=[])

    search_client.filesearch(filelist=[{"sha1": "FAKE"}], group="fossy")

    assert len(responses.calls) == 1
    verify_options(search_client, responses.calls[0], {"groupName": "fossy"})


def test_search_nogroup(foss: Fossology):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.search(searchType=SearchTypes.ALLFILES, filename="GPL%", group="test")
    assert "Unable to get a result with the given search criteria" in str(excinfo.value)


def test_search(foss_client: Fossology, upload: Upload):
    search_result, _ = foss_client.search(
        searchType=SearchTypes.ALLFILES, filename="GPL%"
    )
    assert search_result


def test_search_nothing_found(foss: Fossology, upload: Upload):
    search_result, _ = foss.search(
        searchType=SearchTypes.ALLFILES,
        filename="test%",
        tag="test",
        filesizemin="0",
        filesizemax="1024",
        license="Artistic",
        copyright="Debian",
    )
    assert search_result == []


def test_search_directory(foss: Fossology, upload: Upload):
    search_result, _ = foss.search(
        searchType=SearchTypes.DIRECTORY,
        filename="share",
    )
    assert not search_result


def test_search_upload(foss_client: Fossology, upload: Upload):
    search_result, _ = foss_client.search(
        searchType=SearchTypes.ALLFILES,
        upload=upload,
        filename="share",
    )
    assert search_result


def test_search_upload_does_not_exist(foss: Fossology):
    hash = {"sha1": "", "md5": "", "sha256": "", "size": ""}
    fake_upload = Upload(
        secrets.randbelow(1000),
        "fake_folder",
        secrets.randbelow(1000),
        "",
        "fake_upload",
        "2020-12-30",
        hash=hash,
    )
    search_result, _ = foss.search(
        searchType=SearchTypes.ALLFILES,
        upload=fake_upload,
        filename="share",
    )
    assert not search_result


@responses.activate
def test_search_error(foss_server: str, foss: Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/search", status=404)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.search()
    assert "Unable to get a result with the given search criteria" in str(excinfo.value)


def test_filesearch(foss: Fossology, upload: Upload):
    filelist = [
        {"md5": "F921793D03CC6D63EC4B15E9BE8FD3F8"},
        {"sha1": upload.hash.sha1},
    ]
    search_result = foss.filesearch(filelist=filelist)
    assert len(search_result) == 2
    assert (
        f"File with SHA1 {upload.hash.sha1} doesn't have any concluded license yet"
        in str(search_result[1])
    )

    filelist = [{"sha1": "FAKE"}]
    result = foss.filesearch(filelist=filelist)
    assert result == "Unable to get a result with the given filesearch criteria"
    assert foss.filesearch() == []


def test_filesearch_nogroup(foss_client: Fossology):
    with pytest.raises(AuthorizationError) as excinfo:
        foss_client.filesearch(filelist=[], group="test")
    assert "Not authorized to get a result with the given filesearch criteria" in str(
        excinfo.value
    )


@responses.activate
def test_filesearch_error(foss_server: str, foss: Fossology):
    responses.add(responses.POST, f"{foss_server}/api/v1/filesearch", status=404)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.filesearch()
    assert "Unable to get a result with the given filesearch criteria" in str(
        excinfo.value
    )
