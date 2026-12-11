"""Validation and variant analysis for synthetic/NVD CVE records."""

from __future__ import annotations

import math
import re
from typing import Any, Optional

CVE_REGEX = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")
MIN_VARIANT = 1
MAX_VARIANT = 15

IMPACT_VALUES = ("NONE", "LOW", "HIGH")

# (field, expected value, threshold); one learning rule per variant.
_VARIANT_SPECS = (
    ("attackVector", "NETWORK", 7.0),  # 1
    ("attackComplexity", "LOW", 8.0),  # 2
    ("privilegesRequired", "NONE", 7.0),  # 3
    ("userInteraction", "NONE", 8.0),  # 4
    ("confidentialityImpact", "HIGH", 7.0),  # 5
    ("integrityImpact", "HIGH", 7.0),  # 6
    ("availabilityImpact", "HIGH", 7.0),  # 7
    ("scope", "CHANGED", 9.0),  # 8
    ("attackVector", "LOCAL", 5.0),  # 9
    ("privilegesRequired", "LOW", 6.0),  # 10
    ("userInteraction", "REQUIRED", 6.0),  # 11
    ("confidentialityImpact", "LOW", 6.0),  # 12
    ("integrityImpact", "LOW", 6.0),  # 13
    ("availabilityImpact", "LOW", 6.0),  # 14
    ("attackComplexity", "HIGH", 8.0),  # 15
)

RULES = {
    number: {"threshold": threshold, "field": field, "expected": expected}
    for number, (field, expected, threshold) in enumerate(_VARIANT_SPECS, start=1)
}

FIELD_VALUES = {
    "attackVector": ("NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"),
    "attackComplexity": ("LOW", "HIGH"),
    "privilegesRequired": ("NONE", "LOW", "HIGH"),
    "userInteraction": ("NONE", "REQUIRED"),
    "scope": ("UNCHANGED", "CHANGED"),
    "confidentialityImpact": IMPACT_VALUES,
    "integrityImpact": IMPACT_VALUES,
    "availabilityImpact": IMPACT_VALUES,
}

# Internal record format returned by extract_record:
# {
#   "description": Optional[str],   # first non-empty English description
#   "vuln_status": Optional[str],   # NVD vulnStatus, absent means None
#   "cvss_data": Optional[dict],    # shallow copy of selected CVSS v3.1 data
#   "score_source": Optional[str],  # source on the selected metric
# }
# cvss_data contains validated baseScore and optional version/vectorString fields.
# The source metric itself is not modified. cvss_data is None when no metric was selected.


def _empty_report(cve_id: str, variant: int, rule: dict[str, Any]) -> dict[str, Any]:
    return {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": dict(rule),
        "observed": None,
        "decision": "not_found",
    }


def _fail(message: str) -> None:
    raise ValueError(message)


def _optional_nonempty_string(
    mapping: dict[str, Any], key: str, name: str
) -> Optional[str]:
    if key not in mapping:
        return None
    value = mapping[key]
    if not isinstance(value, str) or not value.strip():
        _fail(f"{name} must be a non-empty string when present")
    return value


def _validate_score(value: Any, name: str = "cvssData.baseScore") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(f"{name} must be a number, not bool or another type")
    if isinstance(value, float) and not math.isfinite(value):
        _fail(f"{name} must be finite")
    if not 0.0 <= value <= 10.0:
        _fail(f"{name} must be between 0 and 10")
    return value


def _extract_description(cve: dict[str, Any]) -> Optional[str]:
    if "descriptions" not in cve:
        return None
    descriptions = cve["descriptions"]
    if not isinstance(descriptions, list):
        _fail("descriptions must be a list when present")

    for index, item in enumerate(descriptions):
        if not isinstance(item, dict):
            _fail(f"descriptions[{index}] must be an object")
        if "lang" not in item or not isinstance(item["lang"], str):
            _fail(f"descriptions[{index}].lang must be a string")
        if "value" not in item or not isinstance(item["value"], str):
            _fail(f"descriptions[{index}].value must be a string")

    for item in descriptions:
        if item["lang"] == "en" and item["value"].strip():
            return item["value"]
    return None


def _empty_metric_record(
    description: Optional[str], vuln_status: Optional[str]
) -> dict[str, Any]:
    return {
        "description": description,
        "vuln_status": vuln_status,
        "cvss_data": None,
        "score_source": None,
    }


def extract_record(payload: Any, cve_id: str) -> Optional[dict[str, Any]]:
    """Validate an NVD response and return its selected CVSS v3.1 record, if any.

    Returns None only when vulnerabilities is empty. Raises ValueError for malformed
    data. The input payload is neither modified nor returned by reference.
    """
    if not isinstance(cve_id, str) or CVE_REGEX.fullmatch(cve_id) is None:
        _fail("cve_id must match CVE-[0-9]{4}-[0-9]{4,}")
    if not isinstance(payload, dict):
        _fail("NVD response must be a JSON object")
    if "vulnerabilities" not in payload:
        _fail("vulnerabilities is required")
    vulnerabilities = payload["vulnerabilities"]
    if not isinstance(vulnerabilities, list):
        _fail("vulnerabilities must be a list")
    if len(vulnerabilities) > 1:
        _fail("vulnerabilities must contain at most one element")
    if not vulnerabilities:
        return None

    vulnerability = vulnerabilities[0]
    if not isinstance(vulnerability, dict):
        _fail("vulnerabilities[0] must be an object")
    cve = vulnerability.get("cve")
    if not isinstance(cve, dict):
        _fail("vulnerabilities[0].cve must be an object")
    if "id" not in cve or cve["id"] != cve_id:
        _fail("cve.id must match the requested CVE identifier")

    vuln_status = _optional_nonempty_string(cve, "vulnStatus", "vulnStatus")
    description = _extract_description(cve)
    result = _empty_metric_record(description, vuln_status)

    # These states intentionally bypass all metric checks.
    if vuln_status == "Rejected" or vuln_status is None:
        return result

    if "metrics" not in cve:
        return result
    metrics = cve["metrics"]
    if not isinstance(metrics, dict):
        _fail("metrics must be an object when present")

    if "cvssMetricV31" not in metrics:
        return result
    metric_v31 = metrics["cvssMetricV31"]
    if not isinstance(metric_v31, list):
        _fail("metrics.cvssMetricV31 must be a list when present")
    if not metric_v31:
        return result

    for index, metric in enumerate(metric_v31):
        if not isinstance(metric, dict):
            _fail(f"metrics.cvssMetricV31[{index}] must be an object")

    selected = next(
        (metric for metric in metric_v31 if metric.get("type") == "Primary"),
        metric_v31[0],
    )

    cvss_data = selected.get("cvssData")
    if not isinstance(cvss_data, dict):
        _fail("selected metric cvssData must be an object")
    if "baseScore" not in cvss_data:
        _fail("selected metric cvssData.baseScore is required")
    _validate_score(cvss_data["baseScore"])  # validation only; no CVSS recalculation

    version = _optional_nonempty_string(cvss_data, "version", "cvssData.version")
    if version is not None and version != "3.1":
        _fail("cvssData.version must equal '3.1' when present")
    _optional_nonempty_string(cvss_data, "vectorString", "cvssData.vectorString")
    source = _optional_nonempty_string(selected, "source", "selected metric source")

    result["cvss_data"] = dict(cvss_data)
    result["score_source"] = source
    return result


def build_report(
    record: Optional[dict[str, Any]], cve_id: str, variant: int
) -> dict[str, Any]:
    """Apply this variant's rule to an extracted record and return the report format."""
    if isinstance(variant, bool) or not isinstance(variant, int):
        _fail("variant must be an integer, not bool")
    if not MIN_VARIANT <= variant <= MAX_VARIANT:
        _fail(f"variant must be between {MIN_VARIANT} and {MAX_VARIANT}")
    if not isinstance(cve_id, str) or CVE_REGEX.fullmatch(cve_id) is None:
        _fail("cve_id must match CVE-[0-9]{4}-[0-9]{4,}")

    rule = RULES[variant]
    report_rule = dict(rule)
    if record is None:
        return _empty_report(cve_id, variant, report_rule)

    if not isinstance(record, dict):
        _fail("record must be an object or None")
    description = record.get("description")
    if description is not None and (
        not isinstance(description, str) or not description.strip()
    ):
        _fail("record.description must be a non-empty string or None")
    vuln_status = record.get("vuln_status")
    if vuln_status is not None and (
        not isinstance(vuln_status, str) or not vuln_status.strip()
    ):
        _fail("record.vuln_status must be a non-empty string or None")

    report = _empty_report(cve_id, variant, report_rule)
    report["description"] = description
    report["vuln_status"] = vuln_status

    if vuln_status == "Rejected":
        report["decision"] = "rejected"
        return report
    if vuln_status is None:
        report["decision"] = "insufficient_data"
        return report

    cvss_data = record.get("cvss_data")
    if cvss_data is None:
        report["decision"] = "insufficient_data"
        return report
    if not isinstance(cvss_data, dict):
        _fail("record.cvss_data must be an object or None")

    if "baseScore" not in cvss_data:
        _fail("record.cvss_data.baseScore is required")
    score = _validate_score(cvss_data["baseScore"], "record.cvss_data.baseScore")
    version = _optional_nonempty_string(cvss_data, "version", "cvssData.version")
    if version is not None and version != "3.1":
        _fail("cvssData.version must equal '3.1' when present")
    vector = _optional_nonempty_string(
        cvss_data, "vectorString", "cvssData.vectorString"
    )

    score_source = record.get("score_source")
    if score_source is not None and (
        not isinstance(score_source, str) or not score_source.strip()
    ):
        _fail("record.score_source must be a non-empty string or None")

    report.update(
        {
            "cvss_version": version,
            "score": score,
            "score_source": score_source,
            "vector": vector,
        }
    )

    field = report_rule["field"]
    if field not in cvss_data:
        report["decision"] = "insufficient_data"
        return report

    observed = cvss_data[field]
    allowed_values = FIELD_VALUES[field]
    if not isinstance(observed, str) or observed not in allowed_values:
        _fail(f"cvssData.{field} has invalid value or type")

    report["observed"] = observed
    if score >= report_rule["threshold"] and observed == report_rule["expected"]:
        report["decision"] = "review"
    else:
        report["decision"] = "other"
    return report
