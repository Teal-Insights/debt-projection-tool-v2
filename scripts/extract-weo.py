#!/usr/bin/env python3
"""Strict, deterministic full-WEO extractor. Python 3.12.14; openpyxl 3.1.5.

The source workbook, fingerprint, vintage and frozen schema are independent gates.
`--precision legacy --legacy-reference ...` verifies accepted April fields and
preserves its documented missing-yearlyDefaults shape for a compatibility run.
Normal generation always emits all five six-year arrays, with explicit nulls.
"""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
from typing import Any

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = tuple(range(2022, 2026))
PROJECTION = tuple(range(2026, 2032))
INDICATORS = ("GGXWDG_NGDP", "NGDP_RPCH", "GGXONLB_NGDP")
SLIDERS = ("realGdpGrowth", "realInterestRate", "primaryBalance", "realFxAppreciation", "fcuShare")

class SourceError(ValueError):
    """The source or a verification contract changed; do not guess or patch it."""

def require(condition: bool, message: str) -> None:
    if not condition:
        raise SourceError(message)

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical(value: Any) -> Any:
    if isinstance(value, float):
        require(math.isfinite(value), "Nonfinite output")
        return 0.0 if value == 0 else value
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [canonical(item) for item in value]
    return value

def json_bytes(value: Any) -> bytes:
    return (json.dumps(canonical(value), indent=2, ensure_ascii=False,
                       sort_keys=True, allow_nan=False) + "\n").encode("utf-8")

def observation(value: Any, context: str = "cell") -> int | float | None:
    # Deliberately do not parse numeric strings, separators, formulas or booleans.
    if value is None or value in ("", "n/a", "N/A"):
        return None
    require(type(value) in (int, float), f"Unexpected observation {value!r}: {context}")
    require(math.isfinite(value), f"Nonfinite observation: {context}")
    return 0.0 if isinstance(value, float) and value == 0 else value

def raw_actual(value: Any, context: str) -> Any:
    # 0 is distinct from missing, and fiscal-year strings remain unchanged.
    require(value is None or type(value) in (int, str),
            f"Unexpected LATEST_ACTUAL_ANNUAL_DATA {value!r}: {context}")
    return value

def derived_rate(previous_debt: Any, debt: Any, growth: Any, balance: Any,
                 precision: str = "full") -> dict[str, Any]:
    values = {"previous_debt": previous_debt, "debt": debt,
              "growth": growth, "primary_balance": balance}
    missing = [key for key, value in values.items() if value is None]
    raw = None
    if missing:
        status = "missing_input"
    elif previous_debt <= 0:
        status = "nonpositive_previous_debt"
    elif debt < 0:
        status = "negative_published_debt"
    elif growth <= -100:
        status = "nonpositive_growth_factor"
    else:
        raw = (((debt + balance) * (1 + growth / 100) / previous_debt) - 1) * 100
        require(math.isfinite(raw), "Nonfinite derived rate")
        status = "valid" if -20 <= raw <= 50 else "out_of_range"
    value = raw if status == "valid" else None
    if value is not None and precision == "legacy":
        value = round(value, 3)
    return {"status": status, "missing_inputs": missing,
            "raw_rate": raw, "value": value}

def same_headers(actual: list[Any], expected: list[Any]) -> bool:
    return len(actual) == len(expected) and all(
        type(a) is type(e) and a == e for a, e in zip(actual, expected))

def read_source(path: Path, expected_sha: str, vintage: str,
                schema: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    require(vintage in schema["vintages"], f"Unrecognized vintage {vintage}")
    contract = schema["vintages"][vintage]
    require(expected_sha == contract["sha256"], "CLI hash differs from frozen vintage contract")
    require(sha256(path) == expected_sha, "Source SHA256 mismatch")
    require(path.stat().st_size == contract["bytes"], "Source byte count mismatch")
    # data_only=False exposes formulas for rejection rather than silently taking a cache.
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        require(workbook.sheetnames == contract["sheet_names"], "Workbook sheet schema drift")
        title_sheet = workbook[contract["title_sheet"]]
        require(title_sheet["B8"].value == contract["title"], "Workbook title/vintage mismatch")
        title_date = title_sheet["I3"].value
        require(isinstance(title_date, datetime), "Missing or invalid workbook title-date cell I3")
        require(title_date.isoformat() == contract["title_date"], "Title-date drift")
        sheet = workbook["Countries"]
        iterator = sheet.iter_rows(values_only=True)
        headers = list(next(iterator))
        require(same_headers(headers, schema["countries_headers"]), "Countries header/type schema drift")
        rows: dict[tuple[str, str], dict[str, Any]] = {}
        for number, raw in enumerate(iterator, 2):
            require(any(value is not None for value in raw), f"Unexpected blank row {number}")
            row = dict(zip(headers, raw))
            code, indicator = row["COUNTRY.ID"], row["INDICATOR.ID"]
            require(type(code) is str and code in schema["country_ids"], f"Country identity drift: {code!r}")
            require(indicator in schema["indicator_ids"], f"Indicator identity drift: {indicator!r}")
            key = (code, indicator)
            require(key not in rows, f"Duplicate country/indicator: {key}")
            require(row["DATASET"] == contract["dataset"], f"Dataset drift: {key}")
            require(row["PUBLICATION_DATE"] == contract["publication_date"], f"Publication drift: {key}")
            require(row["UPDATE_DATE"] == contract["update_date"], f"Update-date drift: {key}")
            require(row["SERIES_CODE"] == f"{code}.{indicator}.A", f"Series-code drift: {key}")
            require(row["FREQUENCY"] == "Annual", f"Frequency drift: {key}")
            require(type(row["COUNTRY"]) is str and bool(row["COUNTRY"]), f"Missing country name: {key}")
            if indicator in INDICATORS:
                require(row["INDICATOR"] == schema["required_indicators"][indicator], f"Indicator meaning drift: {key}")
                for year in range(1980, 2032):
                    row[year] = observation(row[year], f"{code}/{indicator}/{year}")
                populated = any(row[year] is not None for year in range(1980, 2032))
                units = (row["SCALE"], row["UNIT"])
                require(units == ("Units", "Percent") if populated else units in
                        (("Units", "Percent"), (None, None), ("", "")), f"Unit/scale drift: {key}: {units}")
                row["LATEST_ACTUAL_ANNUAL_DATA"] = raw_actual(row["LATEST_ACTUAL_ANNUAL_DATA"], str(key))
            rows[key] = row
        require(len(rows) == len(schema["country_ids"]) * len(schema["indicator_ids"]), "Incomplete source roster")
        require(set(rows) == {(code, indicator) for code in schema["country_ids"]
                                 for indicator in schema["indicator_ids"]}, "Incomplete source country/indicator cross product")
        countries = {}
        for code in schema["country_ids"]:
            selected = {indicator: rows[code, indicator] for indicator in INDICATORS}
            require(len({row["COUNTRY"] for row in selected.values()}) == 1, f"Country name inconsistent: {code}")
            countries[code.lower()] = selected
        source_meta = {key: contract[key] for key in ("sha256", "bytes", "title", "title_sheet",
                       "title_date", "publication_date", "update_date", "dataset")}
        source_meta.update({"sheet_names": workbook.sheetnames, "country_count": len(countries),
                            "source_row_count": len(rows), "countries_headers": headers})
        return countries, source_meta
    finally:
        workbook.close()

def make_country(iso: str, series: dict[str, Any], precision: str) -> tuple[dict[str, Any] | None, list[Any]]:
    debt, growth, balance = (series[indicator] for indicator in INDICATORS)
    rates = [dict(year=year, **derived_rate(debt[year - 1], debt[year], growth[year],
                                           balance[year], precision)) for year in PROJECTION]
    if debt[2025] is None:
        return None, rates
    yearly = {"realGdpGrowth": [growth[year] for year in PROJECTION],
              "realInterestRate": [rate["value"] for rate in rates],
              "primaryBalance": [balance[year] for year in PROJECTION],
              "realFxAppreciation": [0] * 6, "fcuShare": [0] * 6}
    country = {"iso": iso, "name": debt["COUNTRY"], "baselineYear": 2026,
               "startingDebtPct": debt[2025],
               "historical": [{"year": year, "debtPct": debt[year]} for year in HISTORICAL
                              if debt[year] is not None],
               "defaults": {key: value[0] for key, value in yearly.items()},
               "baselineProjection": [{"year": year, "debtPct": debt[year]} for year in PROJECTION
                                      if debt[year] is not None], "yearlyDefaults": yearly}
    if rates[0]["status"] == "out_of_range":
        country["_caveats"] = [f"r computed as {rates[0]['raw_rate']:.2f}% (outlier; set to null)"]
    return country, rates

def selectable(country: dict[str, Any] | None) -> bool:
    if country is None or country["startingDebtPct"] <= 0:
        return False
    finite = lambda value: type(value) in (int, float) and math.isfinite(value)
    return (all(finite(value) for value in country["defaults"].values()) and
            [item["year"] for item in country["historical"]] == list(HISTORICAL) and
            all(finite(item["debtPct"]) and item["debtPct"] >= 0 for item in country["historical"]) and
            [item["year"] for item in country["baselineProjection"]] == list(PROJECTION) and
            all(finite(item["debtPct"]) and item["debtPct"] >= 0 for item in country["baselineProjection"]) and
            all(len(country["yearlyDefaults"][key]) == 6 and
                all(finite(value) for value in country["yearlyDefaults"][key]) for key in SLIDERS))

def legacy_ui_selectable(country: dict[str, Any]) -> bool:
    """Reproduce the archived April App.tsx filter, independently of new rules."""
    yearly = country.get("yearlyDefaults")
    baseline = country.get("baselineProjection", [])
    if not isinstance(yearly, dict) or not isinstance(baseline, list) or len(baseline) < 6:
        return False
    return all(isinstance(yearly.get(key), list) and len(yearly[key]) == 6 and
               all(value is not None for value in yearly[key]) for key in SLIDERS)


def legacy_verification(countries: list[Any], reference: dict[str, Any]) -> dict[str, Any]:
    actual = {country["iso"]: country for country in countries}
    expected = {country["iso"]: country for country in reference["countries"]}
    require(set(actual) == set(expected), "Legacy anchor-country membership differs")
    checks = []
    omissions = []
    for iso, accepted in expected.items():
        generated = actual[iso]
        for field in ("name", "startingDebtPct", "historical", "baselineProjection"):
            checks.append((iso, field, generated[field] == accepted[field]))
        for key in ("realGdpGrowth", "primaryBalance", "realInterestRate"):
            checks.append((iso, f"defaults.{key}", generated["defaults"][key] == accepted["defaults"][key]))
        if "yearlyDefaults" in accepted:
            for key in ("realGdpGrowth", "primaryBalance", "realInterestRate"):
                checks.append((iso, f"yearlyDefaults.{key}", generated["yearlyDefaults"][key] == accepted["yearlyDefaults"][key]))
            require(generated["yearlyDefaults"] == accepted["yearlyDefaults"], f"Legacy assumption arrays differ: {iso}")
        else:
            omissions.append(iso)
        require(generated["defaults"] == accepted["defaults"], f"Legacy scalar fields differ: {iso}")
        projected = {key: generated[key] for key in accepted}
        require(projected == accepted, f"Legacy structural/numeric parity failed: {iso}")
    failures = [{"iso": iso, "field": field} for iso, field, passed in checks if not passed]
    require(not failures, f"Legacy parity failed: {failures}")
    return {"comparison_count": len(checks), "passed": len(checks), "failures": failures,
            "accepted_country_count": len(expected), "accepted_yearly_defaults_omitted": sorted(omissions),
            "shape_policy": "Legacy mode preserves accepted omission of yearlyDefaults only; source values still independently recomputed."}

def fx_outcome(iso: str, fx: dict[str, Any]) -> dict[str, Any]:
    row = fx["countries"].get(iso)
    observed = row is not None and row.get("valuePct") is not None
    return {"kind": "observed" if observed else "missing_source_coverage",
            "source_value_pct": row["valuePct"] if observed else None,
            "calculation_default_pct": row["valuePct"] if observed else 0}

def generate(args: argparse.Namespace) -> list[Path]:
    schema = json.loads(args.schema.read_text())
    require(platform.python_version() == schema["python_version"], "Use pinned Python " + schema["python_version"])
    require(openpyxl.__version__ == schema["openpyxl_version"], "Use pinned openpyxl " + schema["openpyxl_version"])
    source, source_meta = read_source(args.source, args.expected_sha256, args.vintage, schema)
    contract = schema["vintages"][args.vintage]
    previous = json.loads(args.previous.read_text()) if args.previous else {"countries": []}
    prior = {country["iso"]: country for country in previous["countries"]}
    prior_source = {}
    if args.previous_source:
        previous_contract = schema["vintages"]["2026-04"]
        prior_source, _ = read_source(args.previous_source, previous_contract["sha256"], "2026-04", schema)
    fx = json.loads(args.fx_share.read_text()) if args.fx_share else {"countries": {}}
    countries, ledger = [], []
    for iso in sorted(source):
        series = source[iso]
        country, rates = make_country(iso, series, args.precision)
        if country is not None:
            countries.append(country)
        previous_country = prior.get(iso)
        previous_eligible = False
        if previous_country is not None:
            # The accepted April omission shape is part of its actual UI coverage.
            previous_eligible = "yearlyDefaults" in previous_country and selectable(previous_country)
        missing = [{"indicator": indicator, "year": year} for indicator in INDICATORS
                   for year in HISTORICAL + PROJECTION if series[indicator][year] is None]
        changes = []
        if iso in prior_source:
            for indicator in INDICATORS:
                for year in HISTORICAL + PROJECTION:
                    before, after = prior_source[iso][indicator][year], series[indicator][year]
                    if before != after:
                        changes.append({"indicator": indicator, "year": year, "previous": before,
                                        "current": after, "delta_percentage_points": after - before
                                        if before is not None and after is not None else None})
        reasons = []
        if country is None:
            reasons.append("missing_2025_debt_anchor")
        else:
            if country["startingDebtPct"] <= 0:
                reasons.append("nonpositive_2025_debt_anchor")
            if len(country["historical"]) != 4:
                reasons.append("incomplete_historical_debt")
            if any(item["debtPct"] < 0 for item in country["historical"]):
                reasons.append("negative_historical_debt")
            if len(country["baselineProjection"]) != 6:
                reasons.append("incomplete_published_debt_projection")
        if any(item["status"] != "valid" for item in rates):
            reasons.extend(sorted({item["status"] for item in rates if item["status"] != "valid"}))
        ledger.append({"iso": iso, "source_code": iso.upper(), "name": series[INDICATORS[0]]["COUNTRY"],
                       "previous_name": prior_source.get(iso, {}).get(INDICATORS[0], {}).get("COUNTRY"),
                       "anchor_eligible": country is not None, "selectable": selectable(country),
                       "previous_selectable": previous_eligible, "exclusion_reasons": reasons,
                       "missing_source_cells": missing, "derived_rates": rates,
                       "latest_actual_raw": {indicator: series[indicator]["LATEST_ACTUAL_ANNUAL_DATA"] for indicator in INDICATORS},
                       "previous_latest_actual_raw": {indicator: prior_source[iso][indicator]["LATEST_ACTUAL_ANNUAL_DATA"] for indicator in INDICATORS} if iso in prior_source else None,
                       "reporting_year_raw": {indicator: series[indicator]["START_END_MONTHS_OF_REPORTING_YEAR"] for indicator in INDICATORS},
                       "source_changes": changes,
                       "fx_join": {"current": fx_outcome(iso, fx), "previous": fx_outcome(iso, fx) if previous_country else None}})
    previous_recomputed = {row["iso"] for row in ledger if row["previous_selectable"]}
    previous_archived_ui = {iso for iso, country in prior.items() if legacy_ui_selectable(country)}
    require(previous_recomputed == previous_archived_ui,
            "Previous selection membership differs from archived April production filter: "
            f"new-only={sorted(previous_recomputed - previous_archived_ui)}, "
            f"archived-only={sorted(previous_archived_ui - previous_recomputed)}")
    compatibility = None
    if args.legacy_reference:
        require(args.precision == "legacy" and args.vintage == "2026-04", "Legacy reference requires April legacy mode")
        reference = json.loads(args.legacy_reference.read_text())
        compatibility = legacy_verification(countries, reference)
        computed = {country["iso"]: country for country in countries}
        # Retain accepted shape and order only in this explicitly requested verification mode.
        countries = [{key: computed[old["iso"]][key] for key in old} for old in reference["countries"]]
    eligible_count = sum(row["selectable"] for row in ledger)
    meta = {"source_vintage": "IMF WEO " + contract["title"], "extracted_from": contract["source_url"],
            "extracted_date": contract["retrieved_at"][:10], "retrieved_at": contract["retrieved_at"],
            "source_sha256": contract["sha256"], "source_publication_date": contract["publication_date"],
            "source_update_date": contract["update_date"], "country_count": len(countries),
            "source_country_count": len(source), "selectable_country_count": eligible_count,
            "baseline_year": 2026, "historical_window": list(HISTORICAL), "projection_years": list(PROJECTION),
            "horizon_years": 6, "derived_rate_precision": args.precision,
            "generated_by": "scripts/extract-weo.py", "indicators_used": {"debt_to_gdp": INDICATORS[0],
            "real_gdp_growth": INDICATORS[1], "primary_balance": INDICATORS[2]},
            "indicators": {"realInterestRate": "Algebraic reconciliation residual at full precision; inclusive [-20,+50] guard before serialization; scalar is the first-year value.",
            "realFxAppreciation": "Explicit 0 assumption; not supplied by WEO.", "fcuShare": "Placeholder 0; runtime adapter supplies DSA observation or tagged missing-coverage fallback."},
            "notes": ["The 2022–2025 and 2026–2031 chart sections are modeling windows; latest actual metadata varies by country and indicator.",
                      "Derived real rate reconciles the debt identity and may absorb stock-flow, valuation and inflation effects; it is not observed borrowing cost.",
                      "Missing source cells stay null. Any missing or guarded yearly input excludes a country from selection."]}
    payload = {"_meta": meta, "countries": countries}
    summary = {"source_country_count": len(source), "anchor_country_count": len(countries),
               "selectable_country_count": eligible_count,
               "selectable_iso": [row["iso"] for row in ledger if row["selectable"]],
               "previous_selectable_country_count": len(previous_recomputed),
               "previous_selectable_iso": sorted(previous_recomputed),
               "previous_archived_ui_selectable_iso": sorted(previous_archived_ui),
               "previous_membership_matches_archived_ui_filter": previous_recomputed == previous_archived_ui,
               "added_selectable_iso": [row["iso"] for row in ledger if row["selectable"] and not row["previous_selectable"]],
               "removed_selectable_iso": [row["iso"] for row in ledger if row["previous_selectable"] and not row["selectable"]],
               "nonpositive_denominator_or_growth_guard_count": sum(item["status"] in ("nonpositive_previous_debt", "nonpositive_growth_factor") for row in ledger for item in row["derived_rates"]),
               "new_fx_fallback_selectable_iso": [row["iso"] for row in ledger if row["selectable"] and not row["previous_selectable"] and row["fx_join"]["current"]["kind"] == "missing_source_coverage"]}
    vintage_dir = Path("data/weo") / args.vintage
    outputs = {Path("src/data/countries.json"): json_bytes(payload),
               Path("data/weo-latest-base.json"): json_bytes(payload),
               vintage_dir / "coverage-ledger.json": json_bytes({"_meta": {"vintage": args.vintage,
                   "source_sha256": contract["sha256"], "precision": args.precision,
                   "fx_dataset_sha256": sha256(args.fx_share) if args.fx_share else None,
                   "fx_comparison_basis": "Current and previous selection outcomes use the same unchanged FX dataset snapshot identified by fx_dataset_sha256; previous is not an independent historical FX series."},
                   "summary": summary, "countries": ledger})}
    caveats = [f"IMF WEO {contract['title']}; source SHA256 {contract['sha256']}",
               f"{len(source)} source economies; {len(countries)} have a 2025 debt anchor; {eligible_count} selectable for 2026–2031.",
               "Pre-2026 values include estimates; raw latest-actual metadata is retained per series in coverage-ledger.json.",
               "Derived r is a reconciliation residual, not an observed rate; inclusive [-20,+50] guard precedes serialization.",
               "Legacy data/weo_latest.xlsx remains the April 2026 workbook; the current frozen source is explicitly vintage-named."]
    for row in ledger:
        if row["previous_name"] and row["name"] != row["previous_name"]:
            caveats.append(f"RENAMED {row['source_code']}: {row['previous_name']} -> {row['name']}")
        if not row["selectable"]:
            caveats.append(f"EXCLUDED {row['source_code']} ({row['name']}): {', '.join(row['exclusion_reasons'])}")
    outputs[Path("data/weo-extract-caveats.txt")] = ("\n".join(caveats) + "\n").encode("utf-8")
    if compatibility is not None:
        outputs[vintage_dir / "legacy-verification.json"] = json_bytes(compatibility)
    manifest = {"vintage": args.vintage, "source": {**source_meta, "source_url": contract["source_url"],
                "dataset_portal": "https://data.imf.org/en/datasets/IMF.RES:WEO", "retrieved_at": contract["retrieved_at"],
                "frozen_workbook": contract["frozen_path"], "http_headers": contract.get("http_headers")},
                "legacy_source_note": "data/weo_latest.xlsx is preserved April 2026, not the current October source.",
                "generator": {"path": "scripts/extract-weo.py", "sha256": sha256(Path(__file__)),
                "python_version": platform.python_version(), "openpyxl_version": openpyxl.__version__,
                "precision": args.precision, "schema_sha256": sha256(args.schema)},
                "inputs": {"previous_countries_sha256": sha256(args.previous) if args.previous else None,
                "previous_source_sha256": sha256(args.previous_source) if args.previous_source else None,
                "fx_dataset_sha256": sha256(args.fx_share) if args.fx_share else None},
                "coverage": summary, "generated_files_sha256": {str(path): hashlib.sha256(data).hexdigest() for path, data in outputs.items()}}
    outputs[vintage_dir / "manifest.json"] = json_bytes(manifest)
    written = []
    for relative, data in outputs.items():
        destination = args.output_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        written.append(destination)
    return written

def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--expected-sha256", required=True)
    cli.add_argument("--vintage", required=True, choices=("2026-04", "2026-10"))
    cli.add_argument("--output-dir", type=Path, required=True)
    cli.add_argument("--schema", type=Path, default=ROOT / "data/weo/schema.json")
    cli.add_argument("--previous", type=Path, default=ROOT / "data/weo/2026-04/countries.json")
    cli.add_argument("--previous-source", type=Path, default=ROOT / "data/weo_latest.xlsx")
    cli.add_argument("--fx-share", type=Path, default=ROOT / "src/data/fx-share.json")
    cli.add_argument("--precision", choices=("full", "legacy"), default="full")
    cli.add_argument("--legacy-reference", type=Path)
    return cli

if __name__ == "__main__":
    try:
        args = parser().parse_args()
        for file in generate(args):
            print(file)
    except (SourceError, OSError, KeyError, TypeError, ValueError) as error:
        print(f"WEO extraction stopped: {error}", file=sys.stderr)
        sys.exit(1)
