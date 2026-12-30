# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import secrets
import time

import pytest
import requests
import responses

from fossology import Fossology
from fossology.exceptions import AuthorizationError, FossologyApiError
from fossology.folders import Folders
from fossology.obj import Folder


@pytest.fixture(params=["v1", "v2"])
def folder_client(request: pytest.FixtureRequest, foss_server: str):
    client = Folders()
    client.api = f"{foss_server}/api/{request.param}"
    client.version = request.param
    client.folders = []
    with requests.Session() as session:
        client.session = session
        yield client


def verify_folder_options(client: Folders, options: dict):
    """Options are sent as headers in API v1 and as query parameters in API v2"""
    request = responses.calls[0].request
    if client.version == "v2":
        assert request.params == options
        assert not set(options) & set(request.headers)
    else:
        assert request.params == {}
        assert options.items() <= dict(request.headers).items()


@responses.activate
def test_create_folder_request(folder_client: Folders):
    parent = Folder(1, "Root", "", None)
    folder = {"id": 5, "name": "Research & QA", "description": "R+D", "parent": 1}
    responses.add(
        responses.POST,
        f"{folder_client.api}/folders",
        status=201,
        json={"message": folder["id"]},
    )
    responses.add(responses.GET, f"{folder_client.api}/folders/5", json=folder)

    created = folder_client.create_folder(
        parent, folder["name"], folder["description"], group="fossy"
    )

    assert created.id == folder["id"]
    verify_folder_options(
        folder_client,
        {
            "parentFolder": "1",
            "folderName": "Research & QA",
            "folderDescription": "R+D",
            "groupName": "fossy",
        },
    )


@responses.activate
def test_update_folder_request(folder_client: Folders):
    folder = {"id": 5, "name": "New name", "description": "New desc", "parent": 1}
    responses.add(responses.PATCH, f"{folder_client.api}/folders/5", status=200)
    responses.add(responses.GET, f"{folder_client.api}/folders/5", json=folder)

    folder_client.update_folder(
        Folder(5, "Old name", "", 1), name="New name", description="New desc"
    )

    verify_folder_options(
        folder_client, {"name": "New name", "description": "New desc"}
    )


@responses.activate
@pytest.mark.parametrize("action", ["copy", "move"])
def test_put_folder_request(folder_client: Folders, action: str):
    folder = {"id": 5, "name": "Folder", "description": "", "parent": 2}
    responses.add(responses.PUT, f"{folder_client.api}/folders/5", status=202)
    responses.add(responses.GET, f"{folder_client.api}/folders", json=[folder])

    getattr(folder_client, f"{action}_folder")(
        Folder(5, "Folder", "", 1), Folder(2, "Parent", "", 1)
    )

    verify_folder_options(folder_client, {"parent": "2", "action": action})


@responses.activate
def test_list_folders_error(foss_server: str, foss: Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/folders", status=404)
    responses.add(responses.GET, f"{foss_server}/api/v2/folders", status=404)

    with pytest.raises(FossologyApiError) as excinfo:
        foss.list_folders()
    assert f"Unable to get a list of folders for {foss.user.name}" in str(excinfo.value)


def test_create_folder_without_description(foss: Fossology):
    name = "FossPythonTestNoDesc"
    test_folder = foss.create_folder(foss.rootFolder, name)
    assert test_folder.name == name
    # an unset description must not be stored as the literal string "None"
    assert test_folder.description == ""

    # Cleanup
    foss.delete_folder(test_folder)


def test_create_folder_nogroup(foss: Fossology):
    name = "FossPythonTest"
    desc = "Created via the Fossology Python API"
    with pytest.raises(AuthorizationError) as excinfo:
        foss.create_folder(foss.rootFolder, name, description=desc, group="test")
    assert "Folder creation in folder 1 not authorized" in str(excinfo.value)


def test_create_folder(foss: Fossology):
    name = "FossPythonTest"
    desc = "Created via the Fossology Python API"
    test_folder = foss.create_folder(foss.rootFolder, name, description=desc)
    assert test_folder.name == name
    assert test_folder.description == desc

    # Recreate folder to test API response 200
    test_folder = foss.create_folder(foss.rootFolder, name, description=desc)
    assert test_folder.name == name

    # Cleanup
    foss.delete_folder(test_folder)


def test_create_folder_same_name_different_case(foss: Fossology):
    name = "FossTest"
    desc = "Created via the Fossology Python API"
    test_folder = foss.create_folder(foss.rootFolder, name, description=desc)
    assert test_folder.name == name
    assert test_folder.description == desc

    # Recreate folder with a different name to test API response 200
    same_folder = foss.create_folder(foss.rootFolder, "fOSStEST", description=desc)
    assert test_folder == same_folder

    # Cleanup
    foss.delete_folder(test_folder)


def test_create_folder_no_parent(foss: Fossology):
    parent = Folder(secrets.randbelow(1000), "Parent", "", 0)
    with pytest.raises(AuthorizationError) as excinfo:
        foss.create_folder(parent, "FossFolderNoParent")
    assert f"Folder creation in folder {parent.id} not authorized" in str(excinfo.value)


@responses.activate
def test_create_folder_returns_200_but_folder_does_not_exists(
    foss_server: str, foss: Fossology
):
    responses.add(responses.POST, f"{foss_server}/api/v1/folders", status=200)
    responses.add(responses.POST, f"{foss_server}/api/v2/folders", status=200)

    responses.add(responses.GET, f"{foss_server}/api/v1/folders", status=404)
    responses.add(responses.GET, f"{foss_server}/api/v2/folders", status=404)

    with pytest.raises(FossologyApiError) as excinfo:
        foss.create_folder(foss.rootFolder, "NoFolder")
    assert (
        f"Folder 'NoFolder' exists but was not found under the folder {foss.rootFolder.name} ({foss.rootFolder.id})"
        in str(excinfo.value)
    )


@responses.activate
def test_create_folder_error(foss_server: str, foss: Fossology):
    parent = Folder(secrets.randbelow(1000), "NonFolder", "", foss.rootFolder)
    responses.add(responses.POST, f"{foss_server}/api/v1/folders", status=404)
    responses.add(responses.POST, f"{foss_server}/api/v2/folders", status=404)

    with pytest.raises(FossologyApiError) as excinfo:
        foss.create_folder(parent, "TestFolderNoParent")
    assert "Unable to create folder TestFolderNoParent" in str(excinfo.value)


def test_update_folder(foss: Fossology):
    name = "FossPythonFolderUpdate"
    desc = "Created via the Fossology Python API"
    update_folder = foss.create_folder(foss.rootFolder, name, desc)

    name = "NewFolderName"
    desc = "Updated via the Fossology Python API"
    update_folder = foss.update_folder(update_folder, name=name, description=desc)
    assert update_folder.name == name
    assert update_folder.description == desc

    # Cleanup
    foss.delete_folder(update_folder)


def test_create_update_and_move_folder_v2(foss_v2: Fossology):
    parent = foss_v2.create_folder(
        foss_v2.rootFolder, "FossPythonParentV2", "Parent folder"
    )
    try:
        folder = foss_v2.create_folder(
            foss_v2.rootFolder, "FossPythonFolderV2", "Created via API v2"
        )
        folder = foss_v2.update_folder(
            folder, name="NewFolderNameV2", description="Updated via API v2"
        )
        assert folder.name == "NewFolderNameV2"
        assert folder.description == "Updated via API v2"

        folder = foss_v2.move_folder(folder, parent)
        assert folder.parent == parent.id
    finally:
        # Cleanup
        foss_v2.delete_folder(parent)


@responses.activate
def test_update_folder_error(foss_server: str, foss: Fossology):
    folder = Folder(secrets.randbelow(1000), "Folder", "", foss.rootFolder)
    responses.add(
        responses.PATCH, f"{foss_server}/api/v1/folders/{folder.id}", status=404
    )
    responses.add(
    responses.PATCH, f"{foss_server}/api/v2/folders/{folder.id}", status=404
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.update_folder(folder)
    assert f"Unable to update folder {folder.id}" in str(excinfo.value)


def test_move_folder(foss: Fossology):
    move_folder = foss.create_folder(
        foss.rootFolder, "MoveFolderTest", "Test move() and copy() functions"
    )
    test_folder = foss.create_folder(
        foss.rootFolder, "TestFolder", "Folder to be moved and copied via API"
    )
    test_folder = foss.move_folder(test_folder, move_folder)
    assert test_folder.parent == move_folder.id

    # Cleanup
    foss.delete_folder(move_folder)


def test_copy_folder(foss: Fossology):
    copy_folder = foss.create_folder(
        foss.rootFolder, "CopyFolderTest", "Test move() and copy() functions"
    )
    test_folder = foss.create_folder(
        foss.rootFolder, "TestFolder", "Folder to be moved and copied via API"
    )
    folder_copy = foss.copy_folder(test_folder, copy_folder)
    folder_list = foss.list_folders()
    folder_copy = [
        folder
        for folder in folder_list
        if folder.parent == foss.rootFolder.id and folder.name == "TestFolder"
    ]
    assert folder_copy

    # Cleanup
    foss.delete_folder(copy_folder)
    foss.delete_folder(folder_copy[0])


@responses.activate
def test_put_folder_error(foss_server: str, foss: Fossology):
    folder = Folder(secrets.randbelow(1000), "Folder", "", foss.rootFolder)
    responses.add(
        responses.PUT, f"{foss_server}/api/v1/folders/{folder.id}", status=404
    )
    responses.add(
    responses.PUT, f"{foss_server}/api/v2/folders/{folder.id}", status=404
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.move_folder(folder, foss.rootFolder)
    assert f"Unable to move folder {folder.name} to {foss.rootFolder.name}" in str(
        excinfo.value
    )


def test_delete_folder(foss: Fossology):
    folder = foss.create_folder(
        foss.rootFolder, "ToBeDeleted", "Test folder deletion via API"
    )
    foss.delete_folder(folder)
    time.sleep(3)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.detail_folder(folder)
    assert f"Error while getting details for folder ToBeDeleted ({folder.id})" in str(
        excinfo.value
    )


@responses.activate
def test_delete_folder_error(foss_server: str, foss: Fossology):
    folder = Folder(secrets.randbelow(1000), "Folder", "", foss.rootFolder)
    responses.add(
        responses.DELETE, f"{foss_server}/api/v1/folders/{folder.id}", status=404
    )
    responses.add(
    responses.DELETE, f"{foss_server}/api/v2/folders/{folder.id}", status=404
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.delete_folder(folder)
    assert f"Unable to delete folder {folder.id}" in str(excinfo.value)
