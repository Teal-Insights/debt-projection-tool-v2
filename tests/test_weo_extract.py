"""Extraction contracts: adversarial XLSX fixtures and frozen-source regression."""
from __future__ import annotations
import io
import importlib.util
import json
import math
from pathlib import Path
import tempfile
import types
import unittest

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("extract_weo", ROOT / "scripts/extract-weo.py")
extract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extract)


class ValueAndIdentityTests(unittest.TestCase):
    def test_missing_is_distinct_from_observed_zero_and_unexpected_tokens_fail(self):
        for value in (None, "", "n/a", "N/A"):
            self.assertIsNone(extract.observation(value))
        self.assertEqual(extract.observation(0), 0)
        self.assertEqual(extract.observation(-0.0), 0.0)
        self.assertNotIn(b"-0.0", extract.json_bytes({"zero": -0.0}))
        for value in (True, False, "0", "  ", "--", "1,000", "NaN", math.nan, math.inf):
            with self.subTest(value=value), self.assertRaises(extract.SourceError):
                extract.observation(value)

    def test_guard_is_inclusive_on_unrounded_rate_and_never_clamps(self):
        for debt in (80, 150):
            self.assertEqual(extract.derived_rate(100, debt, 0, 0)["status"], "valid")
        for debt in (79.99999, 150.00001):
            result = extract.derived_rate(100, debt, 0, 0, "legacy")
            self.assertEqual(result["status"], "out_of_range")
            self.assertIsNone(result["value"])
        self.assertIsNone(extract.derived_rate(0, 90, 2, 1)["value"])
        self.assertEqual(extract.derived_rate(-1, 90, 2, 1)["status"], "nonpositive_previous_debt")
        self.assertEqual(extract.derived_rate(100, 90, -100, 1)["status"], "nonpositive_growth_factor")
        self.assertEqual(extract.derived_rate(100, None, 2, 1)["missing_inputs"], ["debt"])

    def test_primary_surplus_subtracts_debt_and_scalar_is_first_year(self):
        result = extract.derived_rate(100, 90, 0, 10)
        self.assertEqual(result["value"], 0)
        self.assertEqual(100 * (1 + result["value"] / 100) - 10, 90)
        deficit = extract.derived_rate(100, 110, 0, -10)
        self.assertEqual(deficit["value"], 0)

    def test_latest_actual_zero_and_fiscal_year_are_not_synthesized(self):
        for value in (None, 0, 2024, "FY2025/26"):
            self.assertEqual(extract.raw_actual(value, "test"), value)
        with self.assertRaises(extract.SourceError):
            extract.raw_actual(True, "test")


class WorkbookContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.xlsx"
        self.schema = json.loads((ROOT / "data/weo/schema.json").read_text())
        self.schema["country_ids"] = ["KOS", "USA"]
        self.schema["indicator_ids"] = sorted(extract.INDICATORS)
        contract = self.schema["vintages"]["2026-10"]
        contract["sheet_names"] = ["October 2026 WEO", "Countries", "Country Groups"]
        self.book = openpyxl.Workbook()
        title = self.book.active
        title.title = "October 2026 WEO"
        title["B8"] = "October 2026"
        import datetime
        title["I3"] = datetime.datetime(2026, 10, 12)
        self.sheet = self.book.create_sheet("Countries")
        self.book.create_sheet("Country Groups").append(["Aggregate must not enter output"])
        self.headers = self.schema["countries_headers"]
        self.sheet.append(self.headers)
        for code in self.schema["country_ids"]:
            for indicator in self.schema["indicator_ids"]:
                row = {"DATASET": contract["dataset"], "COUNTRY.ID": code,
                       "COUNTRY": "Kosovo" if code == "KOS" else "United States",
                       "INDICATOR.ID": indicator, "INDICATOR": self.schema["required_indicators"][indicator],
                       "SERIES_CODE": f"{code}.{indicator}.A", "FREQUENCY": "Annual",
                       "SCALE": "Units", "UNIT": "Percent", "PUBLICATION_DATE": contract["publication_date"],
                       "UPDATE_DATE": contract["update_date"], "LATEST_ACTUAL_ANNUAL_DATA": "FY2025/26"}
                for year in range(1980, 2032):
                    row[year] = 100 if indicator == "GGXWDG_NGDP" else 2 if indicator == "NGDP_RPCH" else 1
                self.sheet.append([row.get(header) for header in self.headers])

    def parse(self):
        self.book.save(self.path)
        contract = self.schema["vintages"]["2026-10"]
        contract["sha256"] = extract.sha256(self.path)
        contract["bytes"] = self.path.stat().st_size
        return extract.read_source(self.path, contract["sha256"], "2026-10", self.schema)

    def column(self, field):
        return self.headers.index(field) + 1

    def test_country_sheet_only_and_latest_actual_preserved(self):
        source, meta = self.parse()
        self.assertEqual(set(source), {"kos", "usa"})
        self.assertEqual(source["kos"]["GGXWDG_NGDP"]["LATEST_ACTUAL_ANNUAL_DATA"], "FY2025/26")
        country, rates = extract.make_country("kos", source["kos"], "full")
        self.assertTrue(extract.selectable(country))
        self.assertTrue(all(len(country["yearlyDefaults"][key]) == 6 for key in extract.SLIDERS))
        self.assertEqual(country["defaults"]["realInterestRate"], rates[0]["value"])
        self.assertEqual(meta["country_count"], 2)
        # This raw terminal debt identity implies r=0, but the unchanged engine
        # floors debt to zero. It must be excluded before reaching that engine.
        series = source["kos"]
        series["GGXWDG_NGDP"][2031] = -1
        series["NGDP_RPCH"][2031] = 0
        series["GGXONLB_NGDP"][2031] = 101
        self.assertEqual((((-1 + 101) * 1 / 100) - 1) * 100, 0)
        negative, rates = extract.make_country("kos", series, "full")
        self.assertEqual(rates[-1]["status"], "negative_published_debt")
        self.assertIsNone(rates[-1]["value"])
        self.assertFalse(extract.selectable(negative))
        negative["yearlyDefaults"]["realInterestRate"][-1] = 0
        self.assertFalse(extract.selectable(negative))
        # Terminal observed zero is valid; a negative earlier historical value
        # independently fails selection even with complete projection inputs.
        series["GGXWDG_NGDP"][2031] = 0
        series["GGXONLB_NGDP"][2031] = 100
        zero, _ = extract.make_country("kos", series, "full")
        self.assertTrue(extract.selectable(zero))
        zero["historical"][0]["debtPct"] = -1
        self.assertFalse(extract.selectable(zero))
        self.assertTrue(extract.legacy_ui_selectable(zero))

    def test_hash_title_header_types_units_duplicates_and_roster_are_strict(self):
        mutations = [
            lambda: setattr(self.book.worksheets[0]["B8"], "value", "April 2026"),
            lambda: setattr(self.book.worksheets[0]["I3"], "value", None),
            lambda: setattr(self.sheet.cell(1, self.column(2026)), "value", "2026"),
            lambda: setattr(self.sheet.cell(2, self.column("UNIT")), "value", "Percent of GDP"),
            lambda: self.sheet.append([cell.value for cell in self.sheet[2]]),
            lambda: self.sheet.delete_rows(2),
            lambda: setattr(self.sheet.cell(2, self.column("COUNTRY.ID")), "value", "G001"),
            lambda: setattr(self.sheet.cell(2, self.column(2026)), "value", "0"),
        ]
        snapshot = io.BytesIO()
        self.book.save(snapshot)
        template = snapshot.getvalue()
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                self.book = openpyxl.load_workbook(io.BytesIO(template))
                self.sheet = self.book["Countries"]
                mutate()
                with self.assertRaises(extract.SourceError):
                    self.parse()
        self.book = openpyxl.load_workbook(io.BytesIO(template))
        self.sheet = self.book["Countries"]
        self.parse()
        with self.assertRaisesRegex(extract.SourceError, "CLI hash"):
            extract.read_source(self.path, "0" * 64, "2026-10", self.schema)
        self.path.write_bytes(self.path.read_bytes() + b"changed")
        with self.assertRaisesRegex(extract.SourceError, "SHA256 mismatch"):
            extract.read_source(self.path, self.schema["vintages"]["2026-10"]["sha256"], "2026-10", self.schema)

    def test_absent_series_allows_missing_unit_metadata_but_observed_zero_does_not(self):
        # Row 2 is KOS GGXONLB_NGDP due sorted indicator IDs.
        for year in range(1980, 2032):
            self.sheet.cell(2, self.column(year)).value = None
        for key in ("UNIT", "SCALE"):
            self.sheet.cell(2, self.column(key)).value = None
        source, _ = self.parse()
        country, _ = extract.make_country("kos", source["kos"], "full")
        self.assertFalse(extract.selectable(country))
        self.assertIsNone(country["yearlyDefaults"]["primaryBalance"][0])
        self.sheet.cell(2, self.column(2026)).value = 0
        with self.assertRaisesRegex(extract.SourceError, "Unit/scale"):
            self.parse()


class FrozenSourceTests(unittest.TestCase):
    def test_october_coverage_raw_fixtures_and_exact_reset_identity(self):
        schema = json.loads((ROOT / "data/weo/schema.json").read_text())
        contract = schema["vintages"]["2026-10"]
        source, _ = extract.read_source(ROOT / contract["frozen_path"], contract["sha256"], "2026-10", schema)
        countries = [extract.make_country(iso, series, "full")[0] for iso, series in source.items()]
        active = [country for country in countries if extract.selectable(country)]
        self.assertEqual(len(source), 197)
        self.assertEqual(sum(country is not None for country in countries), 191)
        self.assertEqual(len(active), 169)
        self.assertEqual(source["nru"]["GGXWDG_NGDP"]["COUNTRY"], "Naoero, Republic of")
        self.assertIn("kos", source)
        self.assertIn("srb", source)
        self.assertNotIn("xkx", source)
        for iso, anchor, g, pb, debt in [("usa",124.377,2.328,-4.924,126.79),
            ("gbr",102.056,1.27,-1.148,101.975),("bra",93.329,2.182,-0.339,97.01)]:
            self.assertEqual(source[iso]["GGXWDG_NGDP"][2025], anchor)
            self.assertEqual(source[iso]["NGDP_RPCH"][2026], g)
            self.assertEqual(source[iso]["GGXONLB_NGDP"][2026], pb)
            self.assertEqual(source[iso]["GGXWDG_NGDP"][2026], debt)
        for country in active:
            debt = country["startingDebtPct"]
            yd = country["yearlyDefaults"]
            for index, published in enumerate(country["baselineProjection"]):
                debt = debt * (1 + yd["realInterestRate"][index] / 100) / (1 + yd["realGdpGrowth"][index] / 100) - yd["primaryBalance"][index]
                self.assertLess(abs(debt - published["debtPct"]), 1e-9)
        albania, _ = extract.make_country("alb", source["alb"], "full")
        self.assertEqual(albania["yearlyDefaults"]["primaryBalance"], [.25,None,None,None,None,None])
        self.assertFalse(extract.selectable(albania))
        self.assertEqual(source["jpn"]["GGXWDG_NGDP"]["LATEST_ACTUAL_ANNUAL_DATA"], 2024)

    def test_april_legacy_parity_and_byte_reproducibility(self):
        schema = json.loads((ROOT / "data/weo/schema.json").read_text())
        apr = schema["vintages"]["2026-04"]
        source, _ = extract.read_source(ROOT / "data/weo_latest.xlsx", apr["sha256"], "2026-04", schema)
        generated = [extract.make_country(iso, series, "legacy")[0] for iso, series in source.items()]
        reference = json.loads((ROOT / "data/weo/2026-04/countries.json").read_text())
        result = extract.legacy_verification([country for country in generated if country is not None], reference)
        self.assertEqual(result["comparison_count"], 1842)
        self.assertFalse(result["failures"])
        with tempfile.TemporaryDirectory() as temp:
            base_args = dict(source=ROOT / "data/weo/2026-10/WEOOct2026all.xlsx",
                expected_sha256=schema["vintages"]["2026-10"]["sha256"], vintage="2026-10",
                schema=ROOT / "data/weo/schema.json", previous=ROOT / "data/weo/2026-04/countries.json",
                previous_source=ROOT / "data/weo_latest.xlsx", fx_share=ROOT / "src/data/fx-share.json",
                precision="full", legacy_reference=None)
            outputs = []
            for name in ("one", "two"):
                directory = Path(temp) / name
                paths = extract.generate(types.SimpleNamespace(**base_args, output_dir=directory))
                outputs.append({str(path.relative_to(directory)): path.read_bytes() for path in paths})
            self.assertEqual(outputs[0], outputs[1])
            ledger = json.loads(outputs[0]["data/weo/2026-10/coverage-ledger.json"])
            self.assertEqual(ledger["summary"]["selectable_country_count"], 169)
            self.assertTrue(ledger["summary"]["previous_membership_matches_archived_ui_filter"])
            self.assertEqual(ledger["summary"]["previous_selectable_iso"],
                             ledger["summary"]["previous_archived_ui_selectable_iso"])
            self.assertIn("same unchanged FX dataset snapshot", ledger["_meta"]["fx_comparison_basis"])
            self.assertEqual(ledger["summary"]["nonpositive_denominator_or_growth_guard_count"], 0)
            self.assertEqual(ledger["summary"]["added_selectable_iso"], ["bol","lka","smr","zmb"])
            self.assertEqual(ledger["summary"]["removed_selectable_iso"], ["alb","kwt","sdn","sen","ssd"])


if __name__ == "__main__":
    unittest.main()
