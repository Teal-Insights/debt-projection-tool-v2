# Independent Council Plan Review — WEO October 2026 Refresh (Plan Revision 2)

- **Reviewer Identity & Independence Disclosure:** Reviewed by a fresh **Google Gemini** reviewer instance using only the technical packet provided. Because the plan author is **Codex GPT-6.1-sol** (OpenAI family), **no same-model family agreement caveat applies**. No tools or private systems were accessed.
- **Overall Verdict:** **PASS WITH CONDITIONS**

---

## Executive Assessment

Plan Revision 2 is well-structured, properly scopes the April-to-October 2026 IMF WEO refresh, correctly identifies the full precision requirement for derived implied effective real interest rates ($r_t$) to eliminate the 3-decimal rounding drift (0.001714 pp max drift in Japan 2029), and establishes strong provenance and two-stage publication gates.

However, several concrete technical ambiguities and edge-case gaps exist between the data extraction rules (Steps 1–3), the full-fleet Reset identity gate (Validation C), and the provenance/UI surfaces (Steps 1, 4–5). Resolving the mandatory conditions below prior to implementation is required to guarantee a deterministic build and prevent false-positive validation failures or UI regressions.

---

## Numbered Concrete Findings (Ordered by Severity)

### Finding 1 [HIGH — Mandatory]: Interaction Between the `[-20, +50]` Outlier Rule on $r_t$, Dropdown Selectability, and the Full-Fleet Reset Identity Gate
- **Domain:** (1) Macroeconomic/Data Interpretation & Preserved Debt Identity; (2) Missing Data
- **Issue:** Step 3 states:
  1. *"Preserve available historical and baseline entries; partial required series stay null and cannot enter dropdown."*
  2. *"Preserve existing scalar and yearly outlier rule [-20,+50] with null and ledger."*
  3. Validation C requires: *"For EVERY selectable economy, run actual TypeScript engine at Reset over all six years and require max |scenario-WEO| <1e-9."*
  
  If an economy has complete published WEO series (`GGXWDG_NGDP`, `NGDP_RPCH`, `GGXONLB_NGDP`) for 2025–2031, **but** one or more derived yearly $r_t$ values (2026–2031) or the scalar $r$ falls outside `[-20, +50]` and is therefore nulled (e.g., due to a sovereign restructuring, conflict shock, hyperinflation/valuation jump, or GDP rebasing such as `caf`), two failure modes arise unless explicitly specified:
  - If the economy **remains selectable** in the dropdown while having a `null` in `r_t` (with the engine either falling back to scalar $r$ or halting), it will **violate Validation C** (`max |scenario - WEO| < 1e-9` across all 6 years).
  - If a `null` in any derived $r_t$ (2026–2031) or scalar $r$ **disqualifies** the economy from entering the selectable dropdown, that rule must be explicitly stated as part of the selectability predicate and logged in the exclusion ledger.
- **Required Fix:** Explicitly define the selectability predicate: an economy is selectable if and only if it has a valid 2025 debt anchor (`d_2025 > 0`), complete non-null published `d_t`, `g_t`, `pb_t` for 2026–2031, **and** complete non-null derived `r_t` for all six projection years 2026–2031 (plus non-null scalar $r$) after applying the $d_{t-1} \le 0$, $1 + g_t/100 \le 0$, and `[-20, +50]` outlier rules.

---

### Finding 2 [HIGH — Mandatory]: Scalar $r$ Precision, Computation Order, and Role vs. Yearly $r_t$
- **Domain:** (1) Macroeconomic/Data Interpretation & Preserved Debt Identity
- **Issue:** Step 3 specifies generating derived $r$ at full precision to restore the Reset identity, and preserving the *"existing scalar and yearly outlier rule [-20,+50] with null and ledger."* However, it does not specify:
  1. Whether **scalar $r$** is computed from the **unrounded** full-precision yearly $r_t$ array or rounded values, and whether scalar $r$ itself is stored at full floating-point precision.
  2. Whether scalar $r$ is computed **after** yearly `[-20, +50]` outlier nulling (over remaining valid years, or requiring all 6 years non-null) and then subjected to `[-20, +50]`.
  3. Confirmation that the TypeScript projection engine at Reset uses the **yearly $r_t$ array** (while scalar $r$ serves as the summary/slider reference, with slider delta $\Delta r$ applied additively to each yearly $r_t$ or per existing engine semantics).
- **Required Fix:** Specify the exact order of operations and precision for both `r_t` (array of 6) and scalar `r` in Step 3, and verify against the April 2026 baseline in Validation A.

---

### Finding 3 [MEDIUM — Mandatory]: Equivalence Proof on April 2026 Baseline Before Switching to October 2026
- **Domain:** (2) Reproducibility, Provenance, Mappings, Missing Data
- **Issue:** Step 2 introduces a new reproducible Python extractor CLI (`openpyxl`), and Step 3 simultaneously changes derived $r$ from 3-decimal rounding to full IEEE 754 float precision. Validation A states *"Inspect April source vs accepted outputs and document any mismatch before using parser for new data; no silent cleanup."* Without a dedicated legacy-rounding test mode during Validation A, any subtle behavioral difference in the new parser (e.g., float cell vs. string cell parsing, `Estimates Start After` edge cases, scalar $r$ aggregation, or country ordering) could be masked by the precision change.
- **Required Fix:** In Validation A, run the new Python extractor against the frozen April 2026 workbook (`data/weo_latest.xlsx`) in both **legacy 3-decimal mode** (to verify exact structural and numerical parity with archived April `src/data/countries.json` and `data/weo-latest-base.json`, isolating any pre-existing April discrepancies) and **full-precision mode** (to verify that Japan 2029 and all other April economies collapse from `0.001713935071 pp` max drift to `< 1e-9` at Reset).

---

### Finding 4 [MEDIUM — Mandatory]: Naming & Provenance Hazard Between `data/weo_latest.xlsx` (April) and `data/weo-latest-base.json` (October)
- **Domain:** (2) Reproducibility & Provenance
- **Issue:** Step 1 states: *"Freeze new workbook and provenance manifest in data/weo/2026-10/. Preserve all prior raw bytes (data/weo_latest.xlsx is April) and archive accepted April src/data/countries.json and data/weo-latest-base.json before replacing current generated extracts."* Leaving `data/weo_latest.xlsx` as April 2026 while updating `data/weo-latest-base.json` to October 2026 creates an ambiguous repository state where two files named `weo_latest` / `weo-latest` represent different WEO vintages (April vs. October).
- **Required Fix:** Preserve `data/weo_latest.xlsx` byte-for-byte if existing provenance tests require that path, **and** archive a copy (or manifest entry) under `data/weo/2026-04/` alongside the archived April JSON extracts. Explicitly document in `data/weo/2026-10/manifest.json` and `README.md` that `data/weo_latest.xlsx` is a preserved legacy April 2026 artifact, and wire the `package.json` extraction script to pass `data/weo/2026-10/WEOOct2026all.xlsx` (and its expected SHA-256 `2aa4f70a05931197b41ed7e0202dc56eee8d816858ac14521e4f8f5dbc38696c`) explicitly via CLI flags.

---

### Finding 5 [MEDIUM — Mandatory]: Guarding Non-Positive Debt Anchors ($d_{t-1} \le 0$) and Extreme Contraction ($1 + g_t/100 \le 0$) plus `-0.0` Canonicalization
- **Domain:** (1) Macroeconomic Identity; (2) Reproducibility & Missing Data
- **Issue:**
  1. Step 3 states *"with zero debt denominator -> null"*. While gross debt (`GGXWDG_NGDP`) is theoretically non-negative, guarding only `d_(t-1) == 0` instead of `d_(t-1) <= 0` or `1 + g_t/100 <= 0` risks sign inversions if anomalous source values occur. Also, if $d_t = 0$ for any $t \in [2026..2030]$, $r_{t+1}$ has a zero denominator and becomes `null`.
  2. In Python IEEE 754 arithmetic, operations such as `0.0 * -1.0` or signed zeros in Excel cells can produce `-0.0`, which serializes as `-0.0` in JSON unless normalized (`0.0 if x == 0.0 else x`).
  3. Step 2 states *"Record latest actual year per country and series, including zero meaning all estimated"*. In WEO `.xlsx` files, `Estimates Start After` can be blank/`None`, `0`, or an integer year (and occasionally exceeds 2025 or precedes 2022). The mapping from blank/`None` vs. `0` in `Estimates Start After` must be explicitly specified.
- **Required Fix:**
  - Guard `d_(t-1) <= 0` (and `1 + g_t/100 <= 0`) -> `null` when computing $r_t$.
  - Canonicalize `-0.0` to `0.0` before JSON serialization and pin JSON formatting (`indent=2`, `ensure_ascii=False`, trailing `\n`, deterministic key and country ordering) plus Python version constraints so Validation B's byte-identical two-build requirement holds across environments.
  - Specify exact handling of blank/`None` vs. `0` in `Estimates Start After` and define how series-level latest actual years roll up to any country-level boundary indicator used by the UI.

---

### Finding 6 [MEDIUM — Mandatory]: Complete Inventory of Hardcoded Vintage/Count Surfaces & External Report Links
- **Domain:** (3) App Regressions and Publication Safeguards
- **Issue:**
  1. The packet notes that the official IMF October 2026 WEO report page is still cached as *"Coming Soon"*. Step 4 updates `App/Footer/Methodology` copy and links to October 2026. If the UI previously linked to an issue-specific April 2026 report page alongside the dataset/workbook URL, switching that link blindly to an unverified October report URL risks a broken/404 link or "Coming Soon" dead end.
  2. Static HTML metadata in `index.html` (`<title>`, `<meta name="description">`, OpenGraph/Twitter tags) frequently contains hardcoded vintage ("April 2026") or economy count ("170 economies") strings not connected to the TypeScript metadata module mentioned in Step 4.
  3. If any country previously selectable in April 2026 drops out of the selectable set in October 2026, bookmarked URLs (e.g., `?country=...`) or persisted state referencing that ISO must gracefully fall back to the default country without throwing a runtime error.
- **Required Fix:**
  - Audit and update `index.html` metadata/SEO tags in Step 4 alongside `App`, `Footer`, `Methodology`, `package.json`, and `README.md`.
  - Ensure all user-facing links in `App/Footer/Methodology` resolve cleanly (linking to the live IMF WEO dataset portal `https://data.imf.org/en/datasets/IMF.RES:WEO`, the direct frozen October 2026 `.xlsx` URL, and verified DataMapper URLs).
  - Add a browser/unit check in Validation D confirming graceful fallback when an excluded/non-selectable country code is requested, and verify that FX-share lookups and tests key off immutable lowercase ISO codes (`nru`, `caf`, `kos`) rather than display names (`"Naoero"` vs. `"Nauru"`).

---

### Finding 7 [LOW — Optional Improvement]: Schema Documentation of the Five Per-Year Arrays and Historical Window
- **Domain:** (2) Reproducibility & Mappings
- **Issue:** Step 3 states *"Keep baseline year 2026, displayed pre-2026 path 2022-2025, and projection horizon 2026-2031... Keep all five per-year arrays length six."* While clear to authors familiar with the codebase, explicitly listing the exact JSON property names and year spans of the 5 length-6 projection arrays (`2026–2031`) versus the 4-year pre-2026 historical window (`2022–2025`) and the `2025` anchor field in the plan prevents any schema ambiguity during implementation and review.

---

### Finding 8 [LOW — Optional Improvement]: Public Website Tool Card Repository Hygiene
- **Domain:** (3) Publication Safeguards
- **Issue:** Step 5 prepares a minimal text-only vintage/count correction on the public website tool card and holds publication until approval.
- **Improvement:** Explicitly record the target repository/branch/file path and base commit SHA for the website card change in the final Council review packet (Validation E) to confirm zero unrelated working-tree diffs are bundled when deployed after live app verification.

---

## Summary Table: Mandatory Corrections vs. Optional Improvements

| ID | Classification | Severity | Short Description |
| :--- | :--- | :--- | :--- |
| **F1** | **Mandatory Correction** | HIGH | Define exact dropdown selectability rules when derived yearly $r_t$ or scalar $r$ is `null` (outlier `[-20, +50]` or $d_{t-1} \le 0$) so Validation C (`< 1e-9` across all selectable economies) is mathematically consistent. |
| **F2** | **Mandatory Correction** | HIGH | Specify scalar $r$ precision (unrounded float), computation order (from unrounded yearly $r_t$ after outlier checks), and engine role vs. yearly $r_t$. |
| **F3** | **Mandatory Correction** | MEDIUM | In Validation A, run the new extractor against frozen April 2026 bytes in both 3-decimal legacy mode (proving parser parity with accepted April outputs) and full-precision mode (proving Japan 2029 drift resolution) before running October 2026. |
| **F4** | **Mandatory Correction** | MEDIUM | Archive April 2026 extracts and provenance in `data/weo/2026-04/`; document `data/weo_latest.xlsx` as a preserved legacy April file and pass `data/weo/2026-10/WEOOct2026all.xlsx` + SHA-256 explicitly in build scripts. |
| **F5** | **Mandatory Correction** | MEDIUM | Guard $d_{t-1} \le 0$ and $1 + g_t/100 \le 0 \to \text{null}$; canonicalize `-0.0` to `0.0`; specify `Estimates Start After` blank vs. `0` handling; pin Python version and JSON serialization format. |
| **F6** | **Mandatory Correction** | MEDIUM | Include `index.html` meta/title tags in the vintage/count audit; verify all Footer/Methodology URLs resolve live; test graceful fallback for any dropped/unselectable country ISO codes and renamed countries (`nru` / `"Naoero"`). |
| **F7** | **Optional Improvement** | LOW | Enumerate exact JSON field names and year index ranges for the 5 length-6 arrays (`2026–2031`), the `2022–2025` window, and the `2025` debt anchor. |
| **F8** | **Optional Improvement** | LOW | Record exact repo/branch/commit SHA for the held website card diff in Validation E. |

---

## Exact Plan Revision (Drop-In Delta for Plan Revision 3)

Apply the following exact revisions to **Implementation Steps 1–5** and **Validation Steps A–D**:

1. **Step 1 (Archival & Provenance Clarity):**
   > Freeze the October 2026 workbook (`WEOOct2026all.xlsx`, 5,480,592 bytes, SHA-256 `2aa4f70a05931197b41ed7e0202dc56eee8d816858ac14521e4f8f5dbc38696c`) and provenance manifest in `data/weo/2026-10/`. Preserve `data/weo_latest.xlsx` byte-for-byte as a documented legacy April 2026 artifact, and archive accepted April `src/data/countries.json`, `data/weo-latest-base.json`, prior caveats, and an April provenance manifest in `data/weo/2026-04/` before replacing generated extracts. Wire build scripts to pass the explicit `data/weo/2026-10/WEOOct2026all.xlsx` path and SHA-256 to the extractor CLI.

2. **Step 2 (Deterministic Parsing & Missing/Actual Metadata):**
   > Document and pin the Python version and `openpyxl` dependency. Normalize `-0.0` to `0.0` and enforce deterministic JSON serialization (`indent=2`, `ensure_ascii=False`, trailing `\n`, stable country and key ordering). Explicitly enumerate allowed missing value tokens (`None`, `""`, whitespace, `"n/a"`, `"N/A"`, `"--"`) mapped to `null`; reject any other string or non-finite value. For `Estimates Start After`, record the per-series integer year (`0` or blank/missing mapped explicitly per existing schema convention without inventing a shared cutoff) and define the exact rule used to display country-level latest actual metadata in the UI.

3. **Step 3 (Selectability, Outlier Filtering, and Full-Precision $r_t$ / Scalar $r$):**
   > Compute yearly implied effective real interest rates at full IEEE 754 double precision:
   > $$r_t = \left(\frac{(d_t + pb_t)(1 + g_t/100)}{d_{t-1}} - 1\right) \times 100$$
   > for $t \in [2026..2031]$, guarding $d_{t-1} \le 0$ or $1 + g_t/100 \le 0$ or missing inputs (`d_t`, `d_{t-1}`, `pb_t`, `g_t`) as `null`. Apply the `[-20, +50]` outlier filter to each yearly $r_t$ (setting out-of-range values to `null` and recording the reason in the exclusion/outlier ledger). Compute scalar $r$ at full precision from the valid unrounded yearly $r_t$ values according to the established aggregation rule, and apply the `[-20, +50]` outlier filter to scalar $r$. An economy enters the selectable dropdown if and only if it has a valid 2025 debt anchor (`d_2025 > 0`), complete non-null published series (`d_t`, `g_t`, `pb_t`) for all 6 projection years `2026–2031`, and complete non-null derived `r_t` across all 6 projection years `2026–2031` (plus non-null scalar `r`) after outlier filtering.

4. **Step 4 & Step 5 (UI/Metadata Surfaces, Links, and Website Card):**
   > Audit and update `App`, `Footer`, `Methodology`, `index.html` (`<title>`, meta description, OpenGraph tags), `package.json`, and `README.md`/source docs so vintage labels and economy counts stay synchronized with the imported dataset. Ensure all external links in `App/Footer/Methodology` point to live, resolvable targets (the IMF WEO dataset portal, the direct frozen October 2026 `.xlsx` URL, and DataMapper series URLs, avoiding any "Coming Soon" dead link). Record the exact target repository, file path, and base commit SHA for the separate minimal website tool card text update.

5. **Validation A & D (Legacy Equivalence Mode & Fallback Checks):**
   > - **Validation A:** Verify the new Python extractor against the frozen April 2026 workbook (`data/weo_latest.xlsx`) in both (i) a 3-decimal rounded compatibility check against archived April `src/data/countries.json` and `data/weo-latest-base.json` (confirming zero unintended parser diffs, or documenting any pre-existing April artifact anomalies) and (ii) full-precision mode (confirming Japan 2029 Reset drift drops from `0.001713935071 pp` to `< 1e-9`).
   > - **Validation D:** In addition to representative countries, verify that ISO-keyed joins (including FX-share lookups and tests) remain intact under country renames (`nru`: `"Naoero"`), and verify graceful UI fallback if a non-selectable or invalid ISO code is passed via state/URL.
