"""CLI, local-input, output, error, and variant tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

import labs.lab04.main as main_module
from labs.lab04.main import load_response, main

CVE_ID = "CVE-2099-10001"


def make_payload(description: str = "Synthetic vulnerability.") -> dict:
    return {
        "vulnerabilities": [
            {
                "cve": {
                    "id": CVE_ID,
                    "vulnStatus": "Analyzed",
                    "descriptions": [{"lang": "en", "value": description}],
                    "metrics": {
                        "cvssMetricV31": [
                            {
                                "source": "nvd@nist.gov",
                                "type": "Primary",
                                "cvssData": {
                                    "version": "3.1",
                                    "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
                                    "baseScore": 9.8,
                                    "confidentialityImpact": "HIGH",
                                    "integrityImpact": "HIGH",
                                    "availabilityImpact": "HIGH",
                                },
                            }
                        ]
                    },
                }
            }
        ]
    }


@pytest.fixture
def variant_five(monkeypatch):
    monkeypatch.setattr(main_module, "VARIANT_NUMBER", 5)


def test_local_input_outputs_one_json_object_and_does_not_use_network(
    tmp_path: Path, capsys, variant_five, monkeypatch
) -> None:
    source = tmp_path / "response.json"
    source.write_text(json.dumps(make_payload("Уразливість")), encoding="utf-8")
    forbidden_network = Mock(side_effect=AssertionError("network must not be called"))
    monkeypatch.setattr(main_module.api_client, "fetch_response", forbidden_network)

    return_code = main(["--cve", CVE_ID, "--input", str(source)])
    captured = capsys.readouterr()

    assert return_code == 0
    assert captured.err == ""
    assert captured.out.endswith("\n")
    assert len(captured.out.strip().splitlines()) == 1
    report = json.loads(captured.out)
    assert report["cve_id"] == CVE_ID
    assert report["variant"] == 5
    assert report["description"] == "Уразливість"
    assert report["rule"] == {
        "threshold": 7.0,
        "field": "confidentialityImpact",
        "expected": "HIGH",
    }
    assert report["observed"] == "HIGH"
    assert report["score"] == 9.8
    assert report["decision"] == "review"
    assert "Уразливість" in captured.out
    forbidden_network.assert_not_called()


def test_repository_synthetic_sample_works_offline_for_variant_five(
    capsys, variant_five, monkeypatch
) -> None:
    repository_root = Path(__file__).resolve().parents[3]
    source = repository_root / "labs" / "lab04" / "data" / "nvd_sample.json"
    monkeypatch.setattr(
        main_module.api_client,
        "fetch_response",
        Mock(side_effect=AssertionError("network must not be called")),
    )

    assert main(["--cve", "CVE-2099-10001", "--input", str(source)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["decision"] == "review"  # confidentialityImpact=HIGH and score=9.8


def test_not_found_is_success_with_all_null_data(
    tmp_path: Path, capsys, variant_five
) -> None:
    source = tmp_path / "empty.json"
    source.write_text(json.dumps({"vulnerabilities": []}), encoding="utf-8")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["decision"] == "not_found"
    assert report["cve_id"] == CVE_ID
    assert report["variant"] == 5
    for key in (
        "description",
        "vuln_status",
        "cvss_version",
        "score",
        "score_source",
        "vector",
        "observed",
    ):
        assert report[key] is None


def test_rejected_is_success_with_saved_description(
    tmp_path: Path, capsys, variant_five
) -> None:
    payload = make_payload("Rejected synthetic description")
    cve = payload["vulnerabilities"][0]["cve"]
    cve["vulnStatus"] = "Rejected"
    cve["metrics"] = None
    source = tmp_path / "rejected.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["decision"] == "rejected"
    assert report["description"] == "Rejected synthetic description"
    assert report["score"] is None


def test_insufficient_data_is_success(tmp_path: Path, capsys, variant_five) -> None:
    payload = make_payload()
    del payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"][
        "confidentialityImpact"
    ]
    source = tmp_path / "insufficient.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "insufficient_data"


def test_network_mode_calls_fetch_response_once_with_cve(
    capsys, variant_five, monkeypatch
) -> None:
    fake_fetch = Mock(return_value={"vulnerabilities": []})
    monkeypatch.setattr(main_module.api_client, "fetch_response", fake_fetch)

    assert main(["--cve", CVE_ID]) == 0
    fake_fetch.assert_called_once_with(CVE_ID)
    assert json.loads(capsys.readouterr().out)["decision"] == "not_found"


@pytest.mark.parametrize("variant", [1, 5, 15])
def test_valid_variant_values(variant, monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setattr(main_module, "VARIANT_NUMBER", variant)
    source = tmp_path / "empty.json"
    source.write_text('{"vulnerabilities": []}', encoding="utf-8")
    assert main(["--cve", CVE_ID, "--input", str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["variant"] == variant


@pytest.mark.parametrize("variant", [0, 16, -1, 1.0, "5", None, True, False])
def test_invalid_variant_returns_2_before_any_network_or_file_read(
    variant, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(main_module, "VARIANT_NUMBER", variant)
    forbidden_network = Mock(side_effect=AssertionError("network must not be called"))
    monkeypatch.setattr(main_module.api_client, "fetch_response", forbidden_network)

    assert main(["--cve", CVE_ID]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err
    forbidden_network.assert_not_called()


@pytest.mark.parametrize(
    "cve",
    [
        "",
        "CVE-2021-4422a",
        "CVE-2021-442",
        "cve-2021-44228",
        "CVE-21-44228",
        "CVE-2021-123",
        "CVE-2021-44228-extra",
        "CVE-2021-44228\n",
        "CVE-2021-44228 ".strip() + "\n",
        None,
    ],
)
def test_invalid_cve_is_argument_error(cve, capsys, variant_five) -> None:
    argv = ["--cve", cve if isinstance(cve, str) else ""]
    with pytest.raises(SystemExit) as exc_info:
        main(argv + ["--input", "must-not-be-read.json"])
    assert exc_info.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err


@pytest.mark.parametrize(
    "cve",
    [
        "CVE-2021-44228",
        "CVE-0000-0000",
        "CVE-9999-9999",
        "CVE-2021-1234",
        "CVE-2021-123456",
        "CVE-2099-10001",
    ],
)
def test_cve_regex_full_match_does_not_check_year_or_minimum_digits_beyond_pattern(
    cve, tmp_path: Path, capsys, variant_five
) -> None:
    source = tmp_path / "empty.json"
    source.write_text('{"vulnerabilities": []}', encoding="utf-8")
    assert main(["--cve", cve, "--input", str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["cve_id"] == cve


def test_missing_required_cve_is_argparse_error(capsys, variant_five) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--input", "x.json"])
    assert exc_info.value.code == 2
    assert capsys.readouterr().out == ""


def test_invalid_local_json(tmp_path: Path, capsys, variant_five) -> None:
    source = tmp_path / "bad.json"
    source.write_text("{not-json", encoding="utf-8")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "JSON" in captured.err


def test_invalid_local_json_shape(tmp_path: Path, capsys, variant_five) -> None:
    source = tmp_path / "bad-shape.json"
    source.write_text('{"vulnerabilities": null}', encoding="utf-8")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err


def test_invalid_utf8(tmp_path: Path, capsys, variant_five) -> None:
    source = tmp_path / "bad-utf8.json"
    source.write_bytes(b"\xff\xfe")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "UTF-8" in captured.err


def test_missing_file(tmp_path: Path, capsys, variant_five) -> None:
    assert main(["--cve", CVE_ID, "--input", str(tmp_path / "absent.json")]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err


def test_load_response_reads_utf8(tmp_path: Path) -> None:
    source = tmp_path / "input.json"
    source.write_text('{"description": "Уразливість"}', encoding="utf-8")
    assert load_response(source) == {"description": "Уразливість"}


def _raise(error):
    raise error


@pytest.mark.parametrize(
    "error, expected_message",
    [
        (requests.exceptions.Timeout("raw timeout"), "Таймаут"),
        (requests.exceptions.ConnectTimeout("raw timeout"), "Таймаут"),
        (requests.exceptions.ConnectionError("raw connection"), "з’єднання"),
        (
            requests.exceptions.RequestException("raw request"),
            "Помилка мережевого запиту",
        ),
    ],
)
def test_network_errors_are_sanitized(
    error, expected_message, capsys, variant_five, monkeypatch
) -> None:
    monkeypatch.setattr(
        main_module.api_client, "fetch_response", Mock(side_effect=error)
    )

    assert main(["--cve", CVE_ID]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert expected_message in captured.err
    assert "raw" not in captured.err


def test_http_error_prints_only_status(capsys, variant_five, monkeypatch) -> None:
    response = Mock(
        status_code=500, text="raw response body", headers={"apiKey": "secret"}
    )
    error = requests.HTTPError("raw exception text", response=response)
    monkeypatch.setattr(
        main_module.api_client, "fetch_response", Mock(side_effect=error)
    )

    assert main(["--cve", CVE_ID]) == 1
    captured = capsys.readouterr()
    assert "500" in captured.err
    assert "raw" not in captured.err
    assert "secret" not in captured.err
    assert "apiKey" not in captured.err


def test_requests_invalid_json_is_sanitized(capsys, variant_five, monkeypatch) -> None:
    error = requests.exceptions.JSONDecodeError("Invalid JSON", "raw body", 0)
    monkeypatch.setattr(
        main_module.api_client, "fetch_response", Mock(side_effect=error)
    )

    assert main(["--cve", CVE_ID]) == 1
    captured = capsys.readouterr()
    assert "некоректний JSON" in captured.err
    assert "raw body" not in captured.err


def test_no_uncaught_exception_or_traceback_for_local_malformed_structure(
    tmp_path: Path, capsys, variant_five
) -> None:
    source = tmp_path / "bad-structure.json"
    source.write_text(json.dumps({"vulnerabilities": [{}]}), encoding="utf-8")

    assert main(["--cve", CVE_ID, "--input", str(source)]) == 1
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert captured.err
