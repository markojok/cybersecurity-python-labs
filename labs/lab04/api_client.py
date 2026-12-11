"""HTTP client for the NVD CVE API 2.0."""

from __future__ import annotations

import os

import requests

NVD_API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
REQUEST_TIMEOUT = (3.05, 10)


def build_headers() -> dict:
    """Return request headers, including a trimmed API key when configured."""
    headers = {"Accept": "application/json"}
    api_key = os.getenv("NVD_API_KEY")
    if api_key is not None and api_key.strip():
        headers["apiKey"] = api_key.strip()
    return headers


def fetch_response(cve_id: str) -> object:
    """Fetch one CVE record by its exact identifier and return the NVD JSON object."""
    response = requests.get(
        NVD_API_URL,
        params={"cveId": cve_id},
        headers=build_headers(),
        timeout=REQUEST_TIMEOUT,
        allow_redirects=False,
    )
    response.raise_for_status()

    if response.status_code != 200:
        raise requests.HTTPError(
            f"Unexpected HTTP status: {response.status_code}", response=response
        )

    try:
        return response.json()
    except requests.exceptions.JSONDecodeError:
        raise ValueError("NVD API returned invalid JSON") from None
    except ValueError:
        # Some Requests versions expose invalid JSON as a plain ValueError.
        raise ValueError("NVD API returned invalid JSON") from None
