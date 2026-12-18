"""Offline tests for the Laboratory Work 5 parsing and analysis pipeline."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import labs.lab05.main as main_module
from labs.lab05.analysis import (
    GROUP_SUMMARY_COLUMNS,
    PRIMARY_COLUMNS,
    REJECTED_COLUMNS,
    ComputationError,
    build_group_summary,
    build_summary_dict,
    clean_raw,
    correlate_pairs,
    correlation_summary,
    get_variant_config,
    numpy_summary,
)
from labs.lab05.main import OUTPUT_FILES, main
from labs.lab05.parsing import PageStructureError, parse_page

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
VARIANT_DIR = REPOSITORY_ROOT / "labs" / "lab05" / "data" / "variant_05"


def make_raw(rows: list[dict]) -> pd.DataFrame:
    defaults = {
        "source_file": "page_1.html",
        "card_index": 1,
        "record_id": "R-1",
        "observed_at": "2026-10-19",
        "group": "group-1",
        "x": "1",
        "y": "2",
    }
    records = []
    for index, row in enumerate(rows, start=1):
        merged = dict(defaults)
        merged["card_index"] = index
        merged.update(row)
        records.append(merged)
    return pd.DataFrame(records, columns=list(PRIMARY_COLUMNS))


def page_with_cards(cards: list[str]) -> str:
    body = "\n".join(cards)
    return (
        "<!doctype html><html><body>"
        '<aside><span class="y">999999</span></aside>'
        f'<main id="measurements">{body}</main>'
        "</body></html>"
    )


def card(
    record_id: str,
    x: str,
    y: str,
    group: str = "group-1",
    observed_at: str = "2026-10-19",
) -> str:
    return (
        f'<article class="measurement" data-id="{record_id}">'
        f'<time datetime="{observed_at}">Date: {observed_at}</time>'
        f'<span class="group"> {group} </span>'
        f'<span class="x"> {x} </span>'
        f'<span class="y"> {y} </span>'
        "</article>"
    )


def write_pages(directory: Path, page_1: str, page_2: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "page_1.html").write_text(page_1, encoding="utf-8")
    (directory / "page_2.html").write_text(page_2, encoding="utf-8")


# --- Parsing ---------------------------------------------------------------


def test_parse_page_keeps_card_inside_container_and_skips_outside() -> None:
    html = (
        "<html><body>"
        '<aside><article class="measurement" data-id="OUT">'
        '<span class="x">9</span><span class="y">9</span></article></aside>'
        '<main id="measurements">'
        '<article class="measurement featured" data-id="IN-1">'
        "<h2>Observation <span>1</span></h2>"
        '<time datetime="2026-10-19">Date: 2026-10-19</time>'
        '<span class="group"> group-2 </span>'
        '<span class="x"> 12,5 </span>'
        '<span class="y"> 50,00 </span>'
        "</article>"
        "</main></body></html>"
    )
    records = parse_page(html, "page_1.html")
    assert records == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "IN-1",
            "observed_at": "2026-10-19",
            "group": "group-2",
            "x": "12,5",
            "y": "50,00",
        }
    ]


def test_parse_page_uses_empty_strings_for_missing_fields() -> None:
    html = '<main id="measurements"><article class="measurement"></article></main>'
    records = parse_page(html, "page_2.html")
    assert records[0]["record_id"] == ""
    assert records[0]["observed_at"] == ""
    assert records[0]["group"] == ""
    assert records[0]["x"] == ""
    assert records[0]["y"] == ""
    assert records[0]["card_index"] == 1
    assert records[0]["source_file"] == "page_2.html"


def test_parse_page_numbers_cards_from_one() -> None:
    html = page_with_cards(
        [card("A", "1", "2"), card("B", "3", "4"), card("C", "5", "6")]
    )
    records = parse_page(html, "page_1.html")
    assert [item["card_index"] for item in records] == [1, 2, 3]
    assert [item["record_id"] for item in records] == ["A", "B", "C"]


def test_parse_page_rejects_missing_container() -> None:
    with pytest.raises(PageStructureError, match="main#measurements"):
        parse_page("<html><body><main></main></body></html>", "page_1.html")


def test_parse_page_rejects_container_without_cards() -> None:
    with pytest.raises(PageStructureError, match="article.measurement"):
        parse_page('<main id="measurements"></main>', "page_1.html")


def test_parse_page_ignores_card_outside_container_only() -> None:
    html = (
        '<html><body><article class="measurement" data-id="OUT">'
        '<span class="x">1</span><span class="y">2</span></article>'
        '<main id="measurements"></main></body></html>'
    )
    with pytest.raises(PageStructureError):
        parse_page(html, "page_1.html")


# --- Cleaning --------------------------------------------------------------


def test_clean_converts_decimal_comma_and_dot() -> None:
    raw = make_raw(
        [
            {"x": " 12,5 ", "y": " 3.75 "},
            {"record_id": "R-2", "x": "0", "y": "0"},
        ]
    )
    clean, rejected, quality = clean_raw(raw)
    assert len(clean) == 2
    assert rejected.empty
    assert list(rejected.columns) == list(REJECTED_COLUMNS)
    assert clean.loc[0, "x"] == pytest.approx(12.5)
    assert clean.loc[0, "y"] == pytest.approx(3.75)
    assert clean.loc[1, "x"] == pytest.approx(0.0)
    assert clean.loc[1, "y"] == pytest.approx(0.0)
    assert pd.api.types.is_float_dtype(clean["x"])
    assert pd.api.types.is_float_dtype(clean["y"])
    assert pd.api.types.is_datetime64_any_dtype(clean["observed_at"])
    assert quality == {
        "raw_count": 2,
        "rejected_count": 0,
        "duplicate_count": 0,
        "clean_count": 2,
        "missing_y_count": 0,
    }


@pytest.mark.parametrize("y_value", ["", "   ", "—", " — ", None])
def test_clean_keeps_allowed_missing_y(y_value) -> None:
    clean, rejected, quality = clean_raw(make_raw([{"y": y_value}]))
    assert len(clean) == 1
    assert pd.isna(clean.loc[0, "y"])
    assert rejected.empty
    assert quality["clean_count"] == 1
    assert quality["missing_y_count"] == 1


@pytest.mark.parametrize(
    "row",
    [
        {"record_id": ""},
        {"record_id": "   "},
        {"observed_at": "2026-02-30"},
        {"observed_at": "2026-2-3"},
        {"observed_at": "19-10-2026"},
        {"observed_at": ""},
        {"group": "group-5"},
        {"group": ""},
        {"x": "-1"},
        {"x": "abc"},
        {"x": ""},
        {"x": "NaN"},
        {"x": "inf"},
        {"y": "abc"},
        {"y": "помилка"},
        {"y": "-2,5"},
        {"y": "NaN"},
        {"y": "Infinity"},
    ],
)
def test_clean_rejects_invalid_row_with_reason(row: dict) -> None:
    clean, rejected, quality = clean_raw(make_raw([row]))
    assert clean.empty
    assert len(rejected) == 1
    assert rejected.loc[0, "reason"]
    assert quality["raw_count"] == 1
    assert quality["rejected_count"] == 1
    assert quality["clean_count"] == 0
    assert quality["duplicate_count"] == 0


def test_clean_rejected_row_preserves_primary_fields() -> None:
    raw = make_raw(
        [
            {
                "source_file": "page_2.html",
                "card_index": 19,
                "record_id": "V05-039",
                "observed_at": "2026-10-21",
                "group": "group-3",
                "x": " -1 ",
                "y": " 97,50 ",
            }
        ]
    )
    _, rejected, _ = clean_raw(raw)
    row = rejected.iloc[0]
    assert row["source_file"] == "page_2.html"
    assert row["card_index"] == 19
    assert row["record_id"] == "V05-039"
    assert row["x"] == " -1 "
    assert row["y"] == " 97,50 "
    assert row["reason"] == "invalid_x"


def test_clean_removes_duplicate_ids_keeping_first_valid_appearance() -> None:
    raw = make_raw(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "V-1",
                "x": "1",
                "y": "10",
            },
            {
                "source_file": "page_2.html",
                "card_index": 5,
                "record_id": "V-1",
                "x": "2",
                "y": "20",
            },
            {
                "source_file": "page_2.html",
                "card_index": 6,
                "record_id": "V-2",
                "x": "3",
                "y": "30",
            },
        ]
    )
    clean, rejected, quality = clean_raw(raw)
    assert rejected.empty
    assert list(clean["record_id"]) == ["V-1", "V-2"]
    assert clean.loc[0, "source_file"] == "page_1.html"
    assert clean.loc[0, "card_index"] == 1
    assert clean.loc[0, "x"] == pytest.approx(1.0)
    assert quality["duplicate_count"] == 1
    assert quality["clean_count"] == 2


def test_clean_duplicate_count_only_among_valid_rows() -> None:
    raw = make_raw(
        [
            {"record_id": "V-1", "x": "-1"},
            {"record_id": "V-1", "x": "2"},
            {"record_id": "V-1", "x": "3"},
        ]
    )
    clean, rejected, quality = clean_raw(raw)
    assert list(clean["record_id"]) == ["V-1"]
    assert clean.loc[0, "x"] == pytest.approx(2.0)
    assert len(rejected) == 1
    assert quality["rejected_count"] == 1
    assert quality["duplicate_count"] == 1
    assert quality["clean_count"] == 1


def test_clean_rejects_negative_and_non_finite_numbers() -> None:
    raw = make_raw(
        [
            {"record_id": "A", "x": "1", "y": "-0.1"},
            {"record_id": "B", "x": "nan", "y": "1"},
            {"record_id": "C", "x": "1", "y": "1e3"},
            {"record_id": "D", "x": "1_000", "y": "1"},
        ]
    )
    clean, rejected, quality = clean_raw(raw)
    assert clean.empty
    assert len(rejected) == 4
    assert quality["rejected_count"] == 4


def test_clean_rejects_missing_required_columns() -> None:
    with pytest.raises(ValueError, match="обов'язкових стовпців"):
        clean_raw(pd.DataFrame([{"record_id": "A"}]))


def test_clean_empty_raw_returns_typed_empty_frames() -> None:
    raw = pd.DataFrame(columns=list(PRIMARY_COLUMNS))
    clean, rejected, quality = clean_raw(raw)
    assert clean.empty
    assert rejected.empty
    assert list(rejected.columns) == list(REJECTED_COLUMNS)
    assert quality == {
        "raw_count": 0,
        "rejected_count": 0,
        "duplicate_count": 0,
        "clean_count": 0,
        "missing_y_count": 0,
    }


# --- Grouping and NumPy ----------------------------------------------------


def control_example_clean() -> pd.DataFrame:
    raw = make_raw(
        [
            {"record_id": "A", "x": "1", "y": "10"},
            {"record_id": "B", "x": "2", "y": "—"},
            {"record_id": "C", "x": "3", "y": "30"},
        ]
    )
    clean, _, _ = clean_raw(raw)
    return clean


def test_control_example_group_summary_with_threshold_30() -> None:
    clean = control_example_clean()
    summary = build_group_summary(clean, 30)
    assert list(summary.columns) == list(GROUP_SUMMARY_COLUMNS)
    assert len(summary) == 1
    row = summary.iloc[0]
    assert row["group"] == "group-1"
    assert row["rows"] == 3
    assert row["known_y"] == 2
    assert row["missing_y"] == 1
    assert row["mean_y"] == pytest.approx(20.0)
    assert row["median_y"] == pytest.approx(20.0)
    assert row["above_count"] == 1


def test_control_example_numpy_and_correlation() -> None:
    clean = control_example_clean()
    assert numpy_summary(clean) == {
        "mean_y": pytest.approx(20.0),
        "std_y": pytest.approx(10.0),
    }
    correlations = correlation_summary(clean)
    expected = {"pairs": 2, "r": None, "status": "insufficient_data"}
    assert correlations["overall"] == expected
    assert correlations["by_group"]["group-1"] == expected


def test_threshold_is_inclusive_and_skips_missing_y() -> None:
    raw = make_raw(
        [
            {"record_id": "A", "x": "1", "y": "30"},
            {"record_id": "B", "x": "2", "y": "29,9"},
            {"record_id": "C", "x": "3", "y": "30.0"},
            {"record_id": "D", "x": "4", "y": "—"},
        ]
    )
    clean, _, _ = clean_raw(raw)
    summary = build_group_summary(clean, 30)
    assert summary.loc[0, "above_count"] == 2
    assert summary.loc[0, "missing_y"] == 1


def test_group_summary_sorted_and_empty_y_group_has_empty_mean_and_zero_above() -> None:
    raw = make_raw(
        [
            {"record_id": "A", "group": "group-2", "x": "1", "y": "10"},
            {"record_id": "B", "group": "group-1", "x": "2", "y": "—"},
            {"record_id": "C", "group": "group-1", "x": "3", "y": " "},
        ]
    )
    clean, _, _ = clean_raw(raw)
    summary = build_group_summary(clean, 5)
    assert list(summary["group"]) == ["group-1", "group-2"]
    group_1 = summary.iloc[0]
    assert group_1["rows"] == 2
    assert group_1["known_y"] == 0
    assert group_1["missing_y"] == 2
    assert pd.isna(group_1["mean_y"])
    assert pd.isna(group_1["median_y"])
    assert group_1["above_count"] == 0
    assert summary.iloc[1]["above_count"] == 1


def test_all_y_missing_gives_null_numpy_and_insufficient_correlation() -> None:
    raw = make_raw(
        [
            {"record_id": "A", "x": "1", "y": "—"},
            {"record_id": "B", "x": "2", "y": ""},
            {"record_id": "C", "x": "3", "y": "—"},
        ]
    )
    clean, _, quality = clean_raw(raw)
    assert quality["missing_y_count"] == 3
    assert numpy_summary(clean) == {"mean_y": None, "std_y": None}
    correlations = correlation_summary(clean)
    expected = {"pairs": 0, "r": None, "status": "insufficient_data"}
    assert correlations["overall"] == expected
    assert correlations["by_group"]["group-1"] == expected
    summary = build_summary_dict(5, 50, quality, numpy_summary(clean), correlations)
    assert summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    assert summary["correlation"]["overall"]["r"] is None


def test_numpy_summary_rejects_non_finite_values() -> None:
    frame = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [1.0, np.inf, 3.0]})
    with pytest.raises(ComputationError):
        numpy_summary(frame)


def test_build_group_summary_rejects_non_finite_threshold() -> None:
    clean = control_example_clean()
    for threshold in (float("nan"), float("inf"), True, "30"):
        with pytest.raises(ValueError):
            build_group_summary(clean, threshold)


# --- Correlation -----------------------------------------------------------


def test_correlation_perfect_negative_is_minus_one() -> None:
    frame = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [3.0, 2.0, 1.0]})
    result = correlate_pairs(frame)
    assert result["pairs"] == 3
    assert result["status"] == "ok"
    assert result["r"] == pytest.approx(-1.0)


def test_correlation_constant_x_is_constant_input() -> None:
    frame = pd.DataFrame({"x": [5.0, 5.0, 5.0], "y": [1.0, 2.0, 3.0]})
    assert correlate_pairs(frame) == {
        "pairs": 3,
        "r": None,
        "status": "constant_input",
    }


def test_correlation_constant_y_is_constant_input() -> None:
    frame = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [4.0, 4.0, 4.0]})
    assert correlate_pairs(frame)["status"] == "constant_input"


def test_correlation_checks_pair_count_before_constant_input() -> None:
    frame = pd.DataFrame({"x": [5.0, 5.0], "y": [1.0, 2.0]})
    assert correlate_pairs(frame) == {
        "pairs": 2,
        "r": None,
        "status": "insufficient_data",
    }


def test_correlation_uses_only_complete_pairs() -> None:
    frame = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0], "y": [3.0, np.nan, 1.0, np.nan]})
    result = correlate_pairs(frame)
    assert result["pairs"] == 2
    assert result["status"] == "insufficient_data"


def test_correlation_rejects_non_finite_values() -> None:
    frame = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [1.0, np.inf, 3.0]})
    with pytest.raises(ComputationError):
        correlate_pairs(frame)


def test_correlation_summary_overall_and_by_group() -> None:
    raw = make_raw(
        [
            {"record_id": "A", "group": "group-2", "x": "1", "y": "1"},
            {"record_id": "B", "group": "group-2", "x": "2", "y": "2"},
            {"record_id": "C", "group": "group-2", "x": "3", "y": "3"},
            {"record_id": "D", "group": "group-1", "x": "1", "y": "5"},
            {"record_id": "E", "group": "group-1", "x": "1", "y": "6"},
            {"record_id": "F", "group": "group-1", "x": "1", "y": "7"},
        ]
    )
    clean, _, _ = clean_raw(raw)
    correlations = correlation_summary(clean)
    assert correlations["overall"]["status"] == "ok"
    assert correlations["overall"]["pairs"] == 6
    assert correlations["by_group"]["group-1"]["status"] == "constant_input"
    assert correlations["by_group"]["group-2"]["status"] == "ok"
    assert correlations["by_group"]["group-2"]["r"] == pytest.approx(1.0)


# --- Variant configuration -------------------------------------------------


def test_variant_five_configuration() -> None:
    config = get_variant_config(5)
    assert config["threshold"] == 50
    assert "досвід" in config["x_label"]
    assert "зарплата" in config["y_label"]


@pytest.mark.parametrize("variant", [0, 16, -1, True, False, "5", None, 1, 4, 15])
def test_invalid_or_unsupported_variant_is_rejected(variant) -> None:
    with pytest.raises(ValueError):
        get_variant_config(variant)


# --- Full dataset and CLI --------------------------------------------------


def test_full_variant_dataset_outputs_and_control_counts(tmp_path: Path) -> None:
    output_dir = tmp_path / "run_01"
    assert (
        main(
            [
                "--input-dir",
                str(VARIANT_DIR),
                "--output-dir",
                str(output_dir),
            ]
        )
        == 0
    )
    assert sorted(path.name for path in output_dir.iterdir()) == sorted(OUTPUT_FILES)

    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 5
    assert summary["threshold"] == 50
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["numpy_summary"]["mean_y"] == pytest.approx(41.25)
    assert summary["numpy_summary"]["std_y"] == pytest.approx(23.082731640774234)
    assert summary["correlation"]["overall"]["pairs"] == 32
    assert summary["correlation"]["overall"]["status"] == "ok"
    assert summary["correlation"]["overall"]["r"] == pytest.approx(0.7846322092911232)
    assert summary["correlation"]["by_group"]["group-4"] == {
        "pairs": 8,
        "r": None,
        "status": "constant_input",
    }
    assert summary["correlation"]["by_group"]["group-1"]["status"] == "ok"
    assert summary["correlation"]["by_group"]["group-2"]["status"] == "ok"
    assert summary["correlation"]["by_group"]["group-3"]["status"] == "ok"

    groups = pd.read_csv(output_dir / "group_summary.csv")
    assert list(groups.columns) == list(GROUP_SUMMARY_COLUMNS)
    assert list(groups["group"]) == ["group-1", "group-2", "group-3", "group-4"]
    assert list(groups["rows"]) == [9, 9, 8, 8]
    assert list(groups["known_y"]) == [8, 8, 8, 8]
    assert list(groups["missing_y"]) == [1, 1, 0, 0]
    assert list(groups["above_count"]) == [3, 3, 3, 4]
    expected_stats = [37.5, 40.0, 42.5, 45.0]
    for actual, expected in zip(groups["mean_y"], expected_stats):
        assert actual == pytest.approx(expected)
    for actual, expected in zip(groups["median_y"], expected_stats):
        assert actual == pytest.approx(expected)

    rejected = pd.read_csv(
        output_dir / "rejected.csv", dtype=str, keep_default_na=False
    )
    assert list(rejected.columns) == list(REJECTED_COLUMNS)
    assert len(rejected) == 4
    assert list(rejected["record_id"]) == ["", "V05-038", "V05-039", "V05-040"]
    assert list(rejected["reason"]) == [
        "invalid_record_id",
        "invalid_observed_at",
        "invalid_x",
        "invalid_y",
    ]
    assert rejected.loc[2, "x"] == "-1"
    assert rejected.loc[3, "y"] == "помилка"

    clean = pd.read_csv(output_dir / "clean.csv", dtype=str, keep_default_na=False)
    assert len(clean) == 34
    assert list(clean.columns) == list(PRIMARY_COLUMNS)
    assert "V05-038" not in set(clean["record_id"])
    assert "999999" not in set(clean["y"])
    first = clean[clean["record_id"] == "V05-001"].iloc[0]
    assert first["source_file"] == "page_1.html"
    assert first["card_index"] == "1"
    assert len(clean[clean["record_id"] == "V05-001"]) == 1
    assert clean.loc[clean["record_id"] == "V05-033", "y"].iloc[0] == ""
    assert clean.loc[clean["record_id"] == "V05-034", "y"].iloc[0] == ""
    assert all(
        re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in clean["observed_at"]
    )


def test_cli_creates_missing_output_parent_directory(tmp_path: Path) -> None:
    output_dir = tmp_path / "nested" / "run"
    assert (
        main(
            [
                "--input-dir",
                str(VARIANT_DIR),
                "--output-dir",
                str(output_dir),
            ]
        )
        == 0
    )
    assert (output_dir / "summary.json").is_file()


def test_cli_accepts_existing_empty_output_directory(tmp_path: Path) -> None:
    output_dir = tmp_path / "empty"
    output_dir.mkdir()
    assert (
        main(
            [
                "--input-dir",
                str(VARIANT_DIR),
                "--output-dir",
                str(output_dir),
            ]
        )
        == 0
    )
    assert (output_dir / "clean.csv").is_file()


def test_cli_refuses_non_empty_output_directory_without_overwrite(
    tmp_path: Path, capsys
) -> None:
    output_dir = tmp_path / "occupied"
    output_dir.mkdir()
    marker = output_dir / "existing.txt"
    marker.write_text("keep me", encoding="utf-8")
    return_code = main(
        ["--input-dir", str(VARIANT_DIR), "--output-dir", str(output_dir)]
    )
    captured = capsys.readouterr()
    assert return_code == 1
    assert captured.out == ""
    assert "непорожній" in captured.err
    assert marker.read_text(encoding="utf-8") == "keep me"
    assert sorted(path.name for path in output_dir.iterdir()) == ["existing.txt"]


def test_cli_output_path_that_is_file_returns_error(tmp_path: Path, capsys) -> None:
    target = tmp_path / "file.txt"
    target.write_text("x", encoding="utf-8")
    assert main(["--input-dir", str(VARIANT_DIR), "--output-dir", str(target)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "не є каталогом" in captured.err


def test_cli_missing_input_file_reports_path_and_writes_nothing(
    tmp_path: Path, capsys
) -> None:
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "page_1.html").write_text(
        page_with_cards([card("A", "1", "2")]), encoding="utf-8"
    )
    output_dir = tmp_path / "out"
    return_code = main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])
    captured = capsys.readouterr()
    assert return_code == 1
    assert "page_2.html" in captured.err
    assert "Traceback" not in captured.err
    assert not output_dir.exists()


def test_cli_invalid_utf8_reports_path_and_writes_nothing(
    tmp_path: Path, capsys
) -> None:
    input_dir = tmp_path / "input"
    write_pages(
        input_dir,
        page_with_cards([card("A", "1", "2")]),
        page_with_cards([card("B", "2", "3")]),
    )
    (input_dir / "page_2.html").write_bytes(b"\xff\xfe\x00broken")
    output_dir = tmp_path / "out"
    return_code = main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])
    captured = capsys.readouterr()
    assert return_code == 1
    assert "UTF-8" in captured.err
    assert "page_2.html" in captured.err
    assert not output_dir.exists()


def test_cli_bad_structure_reports_error_and_writes_nothing(
    tmp_path: Path, capsys
) -> None:
    input_dir = tmp_path / "input"
    write_pages(
        input_dir,
        "<html><body><p>no measurements</p></body></html>",
        page_with_cards([card("B", "2", "3")]),
    )
    output_dir = tmp_path / "out"
    return_code = main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])
    captured = capsys.readouterr()
    assert return_code == 1
    assert "main#measurements" in captured.err
    assert "Traceback" not in captured.err
    assert not output_dir.exists()


def test_cli_no_clean_rows_is_error_and_writes_nothing(tmp_path: Path, capsys) -> None:
    input_dir = tmp_path / "input"
    write_pages(
        input_dir,
        page_with_cards([card("A", "-1", "2")]),
        page_with_cards([card("B", "2", "abc")]),
    )
    output_dir = tmp_path / "out"
    return_code = main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])
    captured = capsys.readouterr()
    assert return_code == 1
    assert "придатних рядків" in captured.err
    assert captured.out == ""
    assert not output_dir.exists()


def test_cli_all_y_missing_is_success_with_null_statistics(
    tmp_path: Path, capsys
) -> None:
    input_dir = tmp_path / "input"
    write_pages(
        input_dir,
        page_with_cards(
            [
                card("A", "1", "—"),
                card("B", "2", ""),
                card("C", "3", "—"),
            ]
        ),
        page_with_cards([card("D", "4", "—")]),
    )
    output_dir = tmp_path / "out"
    return_code = main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])
    captured = capsys.readouterr()
    assert return_code == 0
    assert "Успішно" in captured.out
    assert captured.err == ""
    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["quality"]["clean_count"] == 4
    assert summary["quality"]["missing_y_count"] == 4
    assert summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    assert summary["correlation"]["overall"] == {
        "pairs": 0,
        "r": None,
        "status": "insufficient_data",
    }
    assert summary["correlation"]["by_group"]["group-1"]["status"] == (
        "insufficient_data"
    )
    groups = pd.read_csv(output_dir / "group_summary.csv")
    assert pd.isna(groups.loc[0, "mean_y"])
    assert pd.isna(groups.loc[0, "median_y"])
    assert groups.loc[0, "above_count"] == 0


def test_cli_computation_error_writes_nothing(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    output_dir = tmp_path / "out"
    monkeypatch.setattr(
        main_module,
        "numpy_summary",
        lambda _clean: (_ for _ in ()).throw(ComputationError("Нескінченне значення")),
    )
    return_code = main(
        ["--input-dir", str(VARIANT_DIR), "--output-dir", str(output_dir)]
    )
    captured = capsys.readouterr()
    assert return_code == 1
    assert captured.out == ""
    assert "Нескінченне значення" in captured.err
    assert not output_dir.exists()


def test_cli_success_message_only_after_all_files_are_written(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    output_dir = tmp_path / "out"
    original_write = main_module._write_outputs

    def failing_write(directory: Path, outputs: dict[str, str]) -> None:
        original_write(directory, outputs)
        raise main_module.OutputError("Не вдалося записати файл; результат неповний.")

    monkeypatch.setattr(main_module, "_write_outputs", failing_write)
    return_code = main(
        ["--input-dir", str(VARIANT_DIR), "--output-dir", str(output_dir)]
    )
    captured = capsys.readouterr()
    assert return_code == 1
    assert captured.out == ""
    assert "неповний" in captured.err


def test_cli_argument_errors_exit_with_code_two(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--input-dir", str(VARIANT_DIR)])
    assert exc_info.value.code == 2


def test_cli_unsupported_variant_exits_with_code_two(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(main_module, "VARIANT_NUMBER", 4)
    return_code = main(
        [
            "--input-dir",
            str(VARIANT_DIR),
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    captured = capsys.readouterr()
    assert return_code == 2
    assert captured.out == ""
    assert "Варіант 4" in captured.err
    assert not (tmp_path / "out").exists()
