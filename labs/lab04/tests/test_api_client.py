"""Tests for request construction and safe error propagation in api_client."""

from __future__ import annotations

from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client

CVE_ID = "CVE-2099-10001"
NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"


def test_build_headers_without_api_key() -> None:
    assert api_client.build_headers() == {"Accept": "application/json"}


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_blank_api_key_is_omitted(monkeypatch, value) -> None:
    monkeypatch.setenv("NVD_API_KEY", value)
    assert api_client.build_headers() == {"Accept": "application/json"}


def test_api_key_is_trimmed_and_read_at_call_time(monkeypatch) -> None:
    assert "apiKey" not in api_client.build_headers()
    monkeypatch.setenv("NVD_API_KEY", "  invented-secret-key  ")
    assert api_client.build_headers() == {
        "Accept": "application/json",
        "apiKey": "invented-secret-key",
    }
    monkeypatch.setenv("NVD_API_KEY", "another-invented-key")
    assert api_client.build_headers()["apiKey"] == "another-invented-key"


def _success_response(payload=None):
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.headers = {"Content-Type": "application/json; charset=utf-8"}
    response.json.return_value = {} if payload is None else payload
    return response


def test_fetch_uses_expected_request(monkeypatch) -> None:
    payload = {"startIndex": 0, "totalResults": 0, "vulnerabilities": []}
    response = _success_response(payload)
    fake_get = Mock(return_value=response)
    monkeypatch.setattr(api_client.requests, "get", fake_get)

    assert api_client.fetch_response(CVE_ID) == payload
    fake_get.assert_called_once_with(
        NVD_URL,
        params={"cveId": CVE_ID},
        headers={"Accept": "application/json"},
        timeout=(3.05, 10),
        allow_redirects=False,
    )
    response.raise_for_status.assert_called_once_with()
    response.json.assert_called_once_with()


def test_fetch_sends_invented_api_key_without_putting_it_in_url(monkeypatch) -> None:
    monkeypatch.setenv("NVD_API_KEY", "  invented-key  ")
    response = _success_response({"vulnerabilities": []})
    fake_get = Mock(return_value=response)
    monkeypatch.setattr(api_client.requests, "get", fake_get)

    api_client.fetch_response(CVE_ID)

    kwargs = fake_get.call_args.kwargs
    assert kwargs["headers"] == {"Accept": "application/json", "apiKey": "invented-key"}
    assert kwargs["params"] == {"cveId": CVE_ID}
    assert "invented-key" not in fake_get.call_args.args[0]


def test_invalid_json_raises_safe_value_error(monkeypatch) -> None:
    response = _success_response()
    response.json.side_effect = requests.exceptions.JSONDecodeError(
        "Invalid JSON", "{", 1
    )
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(ValueError, match="invalid JSON") as exc_info:
        api_client.fetch_response(CVE_ID)
    assert "Invalid JSON" not in str(exc_info.value) or "invalid JSON" in str(
        exc_info.value
    )


def test_plain_value_error_from_json_is_reported_as_invalid_json(monkeypatch) -> None:
    response = _success_response()
    response.json.side_effect = ValueError("raw body would be sensitive")
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(ValueError, match="invalid JSON") as exc_info:
        api_client.fetch_response(CVE_ID)
    assert "raw body would be sensitive" not in str(exc_info.value)


def test_http_error_is_not_converted_to_not_found(monkeypatch) -> None:
    response = _success_response()
    response.status_code = 500
    response.raise_for_status.side_effect = requests.HTTPError(response=response)
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(requests.HTTPError):
        api_client.fetch_response(CVE_ID)


def test_http_404_is_not_converted_to_empty_vulnerabilities(monkeypatch) -> None:
    response = _success_response()
    response.status_code = 404
    response.raise_for_status.side_effect = requests.HTTPError(response=response)
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(requests.HTTPError):
        api_client.fetch_response(CVE_ID)


def test_unexpected_status_raises_http_error_when_raise_for_status_does_not(
    monkeypatch,
) -> None:
    response = _success_response()
    response.status_code = 302
    monkeypatch.setattr(api_client.requests, "get", Mock(return_value=response))

    with pytest.raises(requests.HTTPError):
        api_client.fetch_response(CVE_ID)
    response.json.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        requests.exceptions.Timeout("raw timeout detail"),
        requests.exceptions.ConnectionError("raw connection detail"),
        requests.exceptions.RequestException("raw request detail"),
    ],
)
def test_network_errors_propagate_for_cli_to_sanitize(monkeypatch, error) -> None:
    monkeypatch.setattr(api_client.requests, "get", Mock(side_effect=error))
    with pytest.raises(requests.RequestException):
        api_client.fetch_response(CVE_ID)
