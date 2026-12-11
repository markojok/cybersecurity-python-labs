"""Tests for validation and Variant 5 analysis."""

from __future__ import annotations

import math
from copy import deepcopy

import pytest

from labs.lab04.analysis import build_report, extract_record

CVE_ID = "CVE-2099-10001"
VARIANT = 5
REPORT_KEYS = {
    "cve_id",
    "variant",
    "description",
    "vuln_status",
    "cvss_version",
    "score",
    "score_source",
    "vector",
    "rule",
    "observed",
    "decision",
}
RULE = {"threshold": 7.0, "field": "confidentialityImpact", "expected": "HIGH"}


def make_payload() -> dict:
    return {
        "vulnerabilities": [
            {
                "cve": {
                    "id": CVE_ID,
                    "vulnStatus": "Analyzed",
                    "descriptions": [
                        {"lang": "fr", "value": "Texte"},
                        {"lang": "en", "value": ""},
                        {"lang": "en", "value": "First English description."},
                        {"lang": "en", "value": "Second English description."},
                    ],
                    "metrics": {
                        "cvssMetricV30": [],
                        "cvssMetricV31": [
                            {
                                "source": "nvd@nist.gov",
                                "type": "Primary",
                                "cvssData": {
                                    "version": "3.1",
                                    "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
                                    "attackVector": "NETWORK",
                                    "baseScore": 9.8,
                                    "confidentialityImpact": "HIGH",
                                    "integrityImpact": "HIGH",
                                    "availabilityImpact": "HIGH",
                                },
                            }
                        ],
                    },
                }
            }
        ]
    }


def extract_from_payload(payload: dict):
    return extract_record(payload, CVE_ID)


def report_from_payload(payload: dict, variant: int = VARIANT) -> dict:
    return build_report(extract_from_payload(payload), CVE_ID, variant)


def test_variant_five_full_report_review_and_rule() -> None:
    result = report_from_payload(make_payload())

    assert result == {
        "cve_id": CVE_ID,
        "variant": 5,
        "description": "First English description.",
        "vuln_status": "Analyzed",
        "cvss_version": "3.1",
        "score": 9.8,
        "score_source": "nvd@nist.gov",
        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "rule": RULE,
        "observed": "HIGH",
        "decision": "review",
    }
    assert set(result) == REPORT_KEYS


@pytest.mark.parametrize(
    "score, expected_decision",
    [(0, "other"), (6.9, "other"), (7.0, "review"), (7.1, "review"), (10, "review")],
)
def test_score_below_at_and_above_threshold(score, expected_decision) -> None:
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"][
        "baseScore"
    ] = score

    assert report_from_payload(payload)["decision"] == expected_decision


def test_nonmatching_confidentiality_at_high_score_is_other() -> None:
    payload = make_payload()
    cvss_data = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0][
        "cvssData"
    ]
    cvss_data["baseScore"] = 9.9
    cvss_data["confidentialityImpact"] = "LOW"

    result = report_from_payload(payload)
    assert result["observed"] == "LOW"
    assert result["score"] == 9.9
    assert result["decision"] == "other"


def test_not_found_report_has_all_required_keys_and_keeps_metadata() -> None:
    result = build_report(None, CVE_ID, VARIANT)

    assert result == {
        "cve_id": CVE_ID,
        "variant": VARIANT,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": RULE,
        "observed": None,
        "decision": "not_found",
    }


def test_extract_record_empty_vulnerabilities_returns_none() -> None:
    assert extract_record({"vulnerabilities": []}, CVE_ID) is None


def test_rejected_keeps_status_and_description_and_ignores_bad_metrics() -> None:
    payload = make_payload()
    cve = payload["vulnerabilities"][0]["cve"]
    cve["vulnStatus"] = "Rejected"
    cve["metrics"] = {"cvssMetricV31": None, "other": object()}

    result = report_from_payload(payload)
    assert result["decision"] == "rejected"
    assert result["vuln_status"] == "Rejected"
    assert result["description"] == "First English description."
    assert result["score"] is None
    assert result["observed"] is None
    assert result["cvss_version"] is None


def test_missing_status_is_insufficient_and_ignores_bad_metrics() -> None:
    payload = make_payload()
    cve = payload["vulnerabilities"][0]["cve"]
    del cve["vulnStatus"]
    cve["metrics"] = None

    result = report_from_payload(payload)
    assert result["decision"] == "insufficient_data"
    assert result["vuln_status"] is None
    assert result["description"] == "First English description."
    assert result["score"] is None


def test_present_null_metrics_is_error() -> None:
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"] = None
    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_absent_metrics_and_absent_v31_and_empty_v31_are_insufficient() -> None:
    for mutation in ("metrics", "cvssMetricV31", "empty"):
        payload = make_payload()
        cve = payload["vulnerabilities"][0]["cve"]
        if mutation == "metrics":
            del cve["metrics"]
        elif mutation == "cvssMetricV31":
            cve["metrics"] = {}
        else:
            cve["metrics"]["cvssMetricV31"] = []
        assert report_from_payload(payload)["decision"] == "insufficient_data"


@pytest.mark.parametrize(
    "value",
    [None, "1", True, {}, 1, -1, 11, NaN := float("nan"), float("inf"), float("-inf")],
)
def test_present_null_wrong_type_or_invalid_value_of_required_field_is_error(
    value,
) -> None:
    payload = make_payload()
    cvss_data = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0][
        "cvssData"
    ]
    cvss_data["confidentialityImpact"] = value

    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_absent_required_field_is_insufficient_but_selected_score_is_retained() -> None:
    payload = make_payload()
    cvss_data = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0][
        "cvssData"
    ]
    del cvss_data["confidentialityImpact"]

    result = report_from_payload(payload)
    assert result["decision"] == "insufficient_data"
    assert result["observed"] is None
    assert result["score"] == 9.8
    assert result["score_source"] == "nvd@nist.gov"
    assert result["cvss_version"] == "3.1"
    assert result["vector"].startswith("CVSS:3.1/")


@pytest.mark.parametrize(
    "score",
    [
        None,
        "9.8",
        True,
        False,
        -0.1,
        10.1,
        NaN if (NaN := float("nan")) else 0,
        float("inf"),
        float("-inf"),
        10**1000,
    ],
)
def test_invalid_base_score_is_error_not_insufficient_or_zero(score) -> None:
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"][
        "baseScore"
    ] = score

    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_absent_base_score_is_error() -> None:
    payload = make_payload()
    cvss_data = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0][
        "cvssData"
    ]
    del cvss_data["baseScore"]
    with pytest.raises(ValueError):
        report_from_payload(payload)


@pytest.mark.parametrize("value", [None, "", " ", 3.1, "3.0", "3.2"])
def test_present_invalid_cvss_version_is_error(value) -> None:
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"][
        "version"
    ] = value
    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_absent_optional_report_fields_are_null() -> None:
    payload = make_payload()
    metric = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]
    del metric["source"]
    del metric["cvssData"]["version"]
    del metric["cvssData"]["vectorString"]

    result = report_from_payload(payload)
    assert result["cvss_version"] is None
    assert result["score_source"] is None
    assert result["vector"] is None


@pytest.mark.parametrize("key", ["source", "vectorString"])
@pytest.mark.parametrize("value", [None, "", "   ", 123, []])
def test_present_invalid_optional_nonempty_fields_are_error(key, value) -> None:
    payload = make_payload()
    if key == "source":
        payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0][key] = value
    else:
        payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"][
            key
        ] = value
    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_primary_has_priority_over_previous_secondary_and_first_is_fallback() -> None:
    payload = make_payload()
    metrics = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"]
    original_primary = metrics[0]
    original_primary["type"] = "Secondary"
    original_primary["source"] = "secondary@example.invalid"
    original_primary["cvssData"]["baseScore"] = 10
    primary = deepcopy(original_primary)
    primary["type"] = "Primary"
    primary["source"] = "primary@example.invalid"
    primary["cvssData"]["baseScore"] = 7.0
    metrics.append(primary)

    result = report_from_payload(payload)
    assert result["score_source"] == "primary@example.invalid"
    assert result["score"] == 7.0

    for metric in metrics:
        metric["type"] = "Secondary"
    result = report_from_payload(payload)
    assert result["score_source"] == "secondary@example.invalid"


def test_non_selected_metric_inner_fields_are_ignored_but_items_must_be_objects() -> (
    None
):
    payload = make_payload()
    metrics = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"]
    secondary = {"type": "Secondary", "cvssData": None, "source": None}
    metrics.insert(0, secondary)
    assert (
        report_from_payload(payload)["decision"] == "review"
    )  # Primary remains selected

    payload = make_payload()
    metrics = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"]
    metrics.insert(0, None)
    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_invalid_metric_container_and_selected_data_are_errors() -> None:
    bad_values = [None, {}, "x", [1], [{}]]
    for value in bad_values:
        payload = make_payload()
        payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"] = value
        with pytest.raises(ValueError):
            report_from_payload(payload)

    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"] = (
        None
    )
    with pytest.raises(ValueError):
        report_from_payload(payload)


@pytest.mark.parametrize("value", [None, "", 3, []])
def test_present_invalid_vuln_status_is_error(value) -> None:
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["vulnStatus"] = value
    with pytest.raises(ValueError):
        report_from_payload(payload)


def test_descriptions_structure_and_optional_absence() -> None:
    payload = make_payload()
    cve = payload["vulnerabilities"][0]["cve"]
    del cve["descriptions"]
    assert report_from_payload(payload)["description"] is None

    for value in (
        None,
        {},
        [None],
        [{"lang": "en"}],
        [{"lang": 1, "value": "x"}],
        [{"lang": "en", "value": None}],
    ):
        payload = make_payload()
        payload["vulnerabilities"][0]["cve"]["descriptions"] = value
        with pytest.raises(ValueError):
            report_from_payload(payload)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"vulnerabilities": None},
        {"vulnerabilities": {}},
        {"vulnerabilities": [None]},
        {"vulnerabilities": [{}, {}]},
        {"vulnerabilities": [{}, []]},
    ],
)
def test_invalid_response_structure(payload) -> None:
    with pytest.raises(ValueError):
        extract_record(payload, CVE_ID)


def test_inner_cve_id_and_requested_id_validation() -> None:
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["id"] = "CVE-2099-10002"
    with pytest.raises(ValueError):
        extract_record(payload, CVE_ID)

    payload = make_payload()
    del payload["vulnerabilities"][0]["cve"]["id"]
    with pytest.raises(ValueError):
        extract_record(payload, CVE_ID)

    payload = make_payload()
    with pytest.raises(ValueError):
        extract_record(payload, "cve-2099-10001")

    payload = make_payload()
    del payload["vulnerabilities"][0]["cve"]
    with pytest.raises(ValueError):
        extract_record(payload, CVE_ID)


@pytest.mark.parametrize("variant", [0, 16, -1, 1.0, "1", None, True, False])
def test_invalid_variant_is_rejected(variant) -> None:
    with pytest.raises(ValueError):
        build_report(None, CVE_ID, variant)


@pytest.mark.parametrize("variant", [1, 5, 15])
def test_valid_variant_range(variant) -> None:
    result = build_report(None, CVE_ID, variant)
    assert result["variant"] == variant
    assert result["rule"]


def test_payload_is_not_modified() -> None:
    payload = make_payload()
    original = deepcopy(payload)
    extract_record(payload, CVE_ID)
    assert payload == original


def test_internal_cvss_data_is_copied_not_returned_by_reference() -> None:
    payload = make_payload()
    record = extract_from_payload(payload)
    assert record is not None
    source_cvss = payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0][
        "cvssData"
    ]
    record["cvss_data"]["baseScore"] = 1
    assert source_cvss["baseScore"] == 9.8


def test_finite_check_is_not_replaced_with_zero() -> None:
    assert math.isnan(float("nan"))
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"][0]["cvssData"][
        "baseScore"
    ] = float("nan")
    with pytest.raises(ValueError):
        report_from_payload(payload)
