# Copyright 2021 Siemens AG
# SPDX-License-Identifier: MIT

from unittest.mock import Mock

import pytest
import responses

from fossology import Fossology
from fossology.exceptions import FossologyApiError


def test_get_info(foss: Fossology):
    assert foss.info.name == "FOSSology API"
    assert foss.info.license.name == "GPL-2.0-only"
    assert foss.info.version


@responses.activate
def test_info_v2_does_not_return_200(foss_server: str, foss_v2: Fossology):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v2/info",
        status=400,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss_v2.get_info()
    assert "Error while getting API info" in str(excinfo.value)


@responses.activate
def test_info_does_not_return_200(foss_server: str, foss: Fossology):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/info",
        status=400,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_info()
    assert "Error while getting API info" in str(excinfo.value)


def test_get_health(foss: Fossology):
    assert foss.health.status == "OK"
    assert foss.health.scheduler.status == "OK"
    assert foss.health.db.status == "OK"


@responses.activate
def test_health_does_not_return_200(foss_server: str, foss: Fossology):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v1/health",
        status=503,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss.get_health()
    assert "Error while getting health info" in str(excinfo.value)


@responses.activate
def test_health_v2_does_not_return_200(foss_server: str, foss_v2: Fossology):
    responses.add(
        responses.GET,
        f"{foss_server}/api/v2/health",
        status=503,
    )
    with pytest.raises(FossologyApiError) as excinfo:
        foss_v2.get_health()
    assert "Error while getting health info" in str(excinfo.value)


def test_get_info_v2(foss_server: str):
    foss = Fossology.__new__(Fossology)
    foss.api = f"{foss_server}/api/v2"

    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "name": "FOSSology API",
        "description": "Automate your fossology instance using REST API",
        "version": "1.6.2",
        "security": [],
        "contact": {"email": "fossology@fossology.org"},
        "license": {
            "name": "GPL-2.0-only",
            "url": "https://github.com/fossology/fossology/blob/master/LICENSE",
        },
        "fossology": {
            "version": "4.7.1",
            "branchName": "master",
            "commitHash": "abc123",
            "commitDate": "2026-01-01",
            "buildDate": "2026-01-02",
        },
    }

    foss.session = Mock()
    foss.session.get.return_value = response

    info = foss.get_info()

    assert info.name == "FOSSology API"
    assert info.license.name == "GPL-2.0-only"
    assert info.fossology.version == "4.7.1"

    foss.session.get.assert_called_once_with(f"{foss_server}/api/v2/info")


def test_get_health_v2(foss_server: str):
    foss = Fossology.__new__(Fossology)
    foss.api = f"{foss_server}/api/v2"

    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "status": "OK",
        "scheduler": {"status": "OK"},
        "db": {"status": "OK"},
    }

    foss.session = Mock()
    foss.session.get.return_value = response

    health = foss.get_health()

    assert health.status == "OK"
    assert health.scheduler.status == "OK"
    assert health.db.status == "OK"

    foss.session.get.assert_called_once_with(f"{foss_server}/api/v2/health")
