# Copyright 2019 Siemens AG
# SPDX-License-Identifier: MIT

import secrets
from unittest.mock import Mock, call

import pytest
import requests
import responses

import fossology
from fossology.enums import MemberPerm
from fossology.exceptions import FossologyApiError
from fossology.groups import Groups
from fossology.obj import Group, User


# Helper functions
def get_group(foss: fossology.Fossology, name: str) -> Group | None:
    for group in foss.list_groups():
        if group.name == name:
            return group
    return None


def verify_user_group_membership(
    foss: fossology.Fossology, group_id: int, user_id: int
) -> bool:
    for member in foss.list_group_members(group_id):
        if member.user.id == user_id:
            assert member.group_perm == MemberPerm.ADVISOR.value
            return True
    return False


# Test functions
@pytest.fixture(params=["v1", "v2"])
def group_client(request: pytest.FixtureRequest, foss_server: str):
    client = Groups()
    client.api = f"{foss_server}/api/{request.param}"
    client.version = request.param
    with requests.Session() as session:
        client.session = session
        yield client


@responses.activate
@pytest.mark.parametrize("name", ["ExampleGroup", "Research & QA + 2027"])
def test_create_group_request(group_client: Groups, name: str):
    if group_client.version == "v2":
        status = 201
        match = [responses.matchers.query_param_matcher({"name": name})]
    else:
        status = 200
        match = [
            responses.matchers.header_matcher({"name": name}),
            responses.matchers.query_param_matcher({}),
        ]
    responses.add(
        responses.POST, f"{group_client.api}/groups", status=status, match=match
    )

    group_client.create_group(name)

    assert len(responses.calls) == 1
    if group_client.version == "v2":
        assert "name" not in responses.calls[0].request.headers


@responses.activate
@pytest.mark.parametrize("status", [400, 500])
def test_create_group_http_error(group_client: Groups, status: int):
    name = "ExampleGroup"
    responses.add(responses.POST, f"{group_client.api}/groups", status=status)

    with pytest.raises(FossologyApiError) as excinfo:
        group_client.create_group(name)

    assert (
        f"Group {name} already exists, failed to create group or no group name provided"
        in str(excinfo.value)
    )


@responses.activate
def test_list_groups_error(foss_server: str, foss: fossology.Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/groups", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.list_groups()
    assert f"Unable to get a list of groups for {foss.user.name}" in str(excinfo.value)


@responses.activate
def test_list_group_members_error(foss_server: str, foss: fossology.Fossology):
    responses.add(responses.GET, f"{foss_server}/api/v1/groups/42/members", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.list_group_members(42)
    assert "Unable to get a list of members for group 42" in str(excinfo.value)


@responses.activate
def test_delete_group_member_validation_error(
    foss_server: str, foss: fossology.Fossology
):
    responses.add(
        responses.DELETE, f"{foss_server}/api/v1/groups/42/user/42", status=400
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.delete_group_member(42, 42)
    assert "Validation error while removing member 42 from group 42." in str(
        excinfo.value
    )


@responses.activate
def test_delete_group_member_error(foss_server: str, foss: fossology.Fossology):
    responses.add(
        responses.DELETE, f"{foss_server}/api/v1/groups/42/user/42", status=500
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.delete_group_member(42, 42)
    assert "An error occurred while deleting user 42 from group 42" in str(
        excinfo.value
    )


@responses.activate
def test_delete_group_error(foss_server: str, foss: fossology.Fossology):
    group_id = secrets.randbelow(10)
    responses.add(
        responses.DELETE, f"{foss_server}/api/v1/groups/{group_id}", status=500
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.delete_group(group_id)
    assert f"Group {group_id} could not be deleted" in str(excinfo.value)


@responses.activate
def test_create_group_error(foss_server: str, foss: fossology.Fossology):
    name = secrets.token_urlsafe(8)
    responses.add(responses.POST, f"{foss_server}/api/v1/groups", status=500)
    with pytest.raises(FossologyApiError) as excinfo:
        foss.create_group(name)
    assert (
        f"Group {name} already exists, failed to create group or no group name provided"
        in str(excinfo.value)
    )


@responses.activate
def test_add_group_member_error(foss_server: str, foss: fossology.Fossology):
    group_id = secrets.randbelow(10)
    user_id = secrets.randbelow(10)
    responses.add(
        responses.POST,
        f"{foss_server}/api/v1/groups/{group_id}/user/{user_id}",
        status=500,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.add_group_member(group_id, user_id, MemberPerm.USER)
    assert (
        f"An error occurred while adding user {user_id} to group {group_id}"
        in str(excinfo.value)
    )


@pytest.mark.parametrize("client_fixture", ["foss", "foss_v2"])
def test_create_group(
    foss: fossology.Fossology, request: pytest.FixtureRequest, client_fixture: str
):
    client = request.getfixturevalue(client_fixture)
    name = secrets.token_urlsafe(8)
    try:
        client.create_group(name)
        group = get_group(foss, name)
        assert group

        # Recreate group to test API response 400
        with pytest.raises(FossologyApiError) as excinfo:
            client.create_group(name)
        assert (
            f"Group {name} already exists, failed to create group or no group name provided"
            in str(excinfo.value)
        )
    finally:
        # Use v1 for cleanup; v2 group deletion is a separate endpoint change.
        group = get_group(foss, name)
        if group is not None:
            foss.delete_group(group.id)


def test_list_deletable_groups(foss_server: str, foss: fossology.Fossology):
    name = secrets.token_urlsafe(8)
    foss.create_group(name)
    group = get_group(foss, name)
    assert group
    deletable_groups = foss.list_groups(deletable=True)
    assert deletable_groups
    for group in deletable_groups:
        foss.delete_group(group.id)


def test_list_group_members(foss: fossology.Fossology, created_foss_user: User):
    name = secrets.token_urlsafe(8)
    foss.create_group(name)
    group = get_group(foss, name)
    assert group is not None, f"Group {name} was not created successfully."

    foss.add_group_member(group.id, created_foss_user.id, MemberPerm.ADVISOR)
    assert verify_user_group_membership(foss, group.id, created_foss_user.id)
    # Cleanup
    foss.delete_group(group.id)

def test_add_group_member_if_user_does_not_exists_raises_fossology_api_error(
    foss: fossology.Fossology,
):
    name = secrets.token_urlsafe(8)
    foss.create_group(name)
    group = get_group(foss, name)
    assert group is not None, f"Group {name} was not created successfully."

    with pytest.raises(FossologyApiError) as excinfo:
        foss.add_group_member(group.id, 42, MemberPerm.ADVISOR)
    assert f"An error occurred while adding user 42 to group {group.id}" in str(
        excinfo.value
    )
    # Cleanup
    foss.delete_group(group.id)

def test_add_group_member_if_member_already_exists_returns_400(
    foss: fossology.Fossology, created_foss_user: User, monkeypatch: pytest.MonkeyPatch
):
    mocked_logger = Mock()
    monkeypatch.setattr("fossology.groups.logger", mocked_logger)
    name = secrets.token_urlsafe(8)
    foss.create_group(name)
    group = get_group(foss, name)
    assert group is not None, f"Group {name} was not created successfully."

    foss.add_group_member(group.id, created_foss_user.id, MemberPerm.ADVISOR)
    assert verify_user_group_membership(foss, group.id, created_foss_user.id)
    assert (
        call(f"User {created_foss_user.id} has been added to group {group.id}.")
        in mocked_logger.info.mock_calls
    )
    foss.add_group_member(group.id, created_foss_user.id, MemberPerm.ADVISOR)
    assert (
        call(f"User {created_foss_user.id} is already a member of group {group.id}.")
        in mocked_logger.info.mock_calls
    )
    # Cleanup
    foss.delete_group(group.id)


def test_delete_group_member(foss: fossology.Fossology, created_foss_user: User):
    name = secrets.token_urlsafe(8)
    foss.create_group(name)
    group = get_group(foss, name)
    assert group is not None, f"Group {name} was not created successfully."

    foss.add_group_member(group.id, created_foss_user.id, MemberPerm.ADVISOR)
    assert verify_user_group_membership(foss, group.id, created_foss_user.id)
    foss.delete_group_member(group.id, created_foss_user.id)
    assert not verify_user_group_membership(foss, group.id, created_foss_user.id)
    # Cleanup
    foss.delete_group(group.id)

def test_delete_group_member_if_group_does_not_exists_raises_fossology_api_error(
    foss: fossology.Fossology, created_foss_user: User
):
    with pytest.raises(FossologyApiError) as excinfo:
        foss.delete_group_member(42, created_foss_user.id)
    assert f"Member {created_foss_user.id} or group 42 not found." in str(excinfo.value)


@responses.activate
def test_change_group_member_permission_validation_error(
    foss_server: str, foss: fossology.Fossology
):
    responses.add(
        responses.PUT, f"{foss_server}/api/v1/groups/42/user/42", status=400
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.change_group_member_permission(42, 42, MemberPerm.ADMIN)
    assert "Validation error while changing permission of user 42 in group 42." in str(
        excinfo.value
    )


@responses.activate
def test_change_group_member_permission_not_authorized(
    foss_server: str, foss: fossology.Fossology
):
    responses.add(
        responses.PUT, f"{foss_server}/api/v1/groups/42/user/42", status=403
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.change_group_member_permission(42, 42, MemberPerm.ADMIN)
    assert "Not authorized to change permission of user 42 in group 42." in str(
        excinfo.value
    )


@responses.activate
def test_change_group_member_permission_not_found(
    foss_server: str, foss: fossology.Fossology
):
    responses.add(
        responses.PUT, f"{foss_server}/api/v1/groups/42/user/42", status=404
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.change_group_member_permission(42, 42, MemberPerm.ADMIN)
    assert "User 42 or group 42 not found." in str(excinfo.value)



@responses.activate
def test_change_group_member_permission_server_error(
    foss_server: str, foss: fossology.Fossology
):
    responses.add(
        responses.PUT, f"{foss_server}/api/v1/groups/42/user/42", status=500
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.change_group_member_permission(42, 42, MemberPerm.ADMIN)
    assert "An error occurred while changing permission of user 42 in group 42" in str(
        excinfo.value
    )


def test_change_group_member_permission(
    foss: fossology.Fossology,
    created_foss_user: User,
    monkeypatch: pytest.MonkeyPatch,
):
    mocked_logger = Mock()
    monkeypatch.setattr("fossology.groups.logger", mocked_logger)
    name = secrets.token_urlsafe(8)
    foss.create_group(name)
    group = get_group(foss, name)
    assert group is not None, f"Group {name} was not created successfully."

    foss.add_group_member(group.id, created_foss_user.id, MemberPerm.USER)

    # Change permission from USER to ADMIN
    foss.change_group_member_permission(group.id, created_foss_user.id, MemberPerm.ADMIN)
    assert (
        call(
            f"Permission of user {created_foss_user.id} in group {group.id} has been updated to ADMIN."
        )
        in mocked_logger.info.mock_calls
    )

    # Verify the new permission is reflected
    members = foss.list_group_members(group.id)
    for member in members:
        if member.user.id == created_foss_user.id:
            assert member.group_perm == MemberPerm.ADMIN.value

    # Cleanup
    foss.delete_group(group.id)



def test_list_groups_v2(foss_server: str):
    foss = fossology.Fossology.__new__(fossology.Fossology)
    foss.api = f"{foss_server}/api/v2"

    response = Mock()
    response.status_code = 200
    response.json.return_value = [{"id": 7, "name": "test_group"}]

    foss.session = Mock()
    foss.session.get.return_value = response

    groups = foss.list_groups()

    assert len(groups) == 1
    assert groups[0].id == 7
    assert groups[0].name == "test_group"

    foss.session.get.assert_called_once_with(f"{foss_server}/api/v2/groups")



def test_list_group_members_v2(foss_server: str):
    foss = fossology.Fossology.__new__(fossology.Fossology)
    foss.api = f"{foss_server}/api/v2"

    response = Mock()
    response.status_code = 200
    response.json.return_value = [
        {
            "user": {
                "id": 10,
                "name": "test_user",
                "description": "Test user",
            },
            "group_perm": MemberPerm.USER.value,
        }
    ]

    foss.session = Mock()
    foss.session.get.return_value = response

    members = foss.list_group_members(7)

    assert len(members) == 1
    assert members[0].user.id == 10
    assert members[0].user.name == "test_user"
    assert members[0].group_perm == MemberPerm.USER.value

    foss.session.get.assert_called_once_with(f"{foss_server}/api/v2/groups/7/members")
