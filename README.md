# Debt Projection Tool, Version 2

A SovTech tool, built by Teal Insights and commissioned by NatureFinance.

A React app using the fixed **IMF WEO October 2026** full database. It retains the FT 2014 debt-dynamics identity, traceable defaults and deterministic scenarios. The source has 197 economies, the extract retains 191 with a 2025 debt anchor, and the six-year selector offers **169 economies** with complete required inputs and debt paths.

The modeling windows remain unchanged: the pre-2026 WEO path covers 2022–2025, and the scenario and published baseline cover 2026–2031. Pre-2026 values may be actuals, estimates or projections. Their status varies by country and series; raw `LATEST_ACTUAL_ANNUAL_DATA` metadata is retained in `data/weo/2026-10/coverage-ledger.json` under each `countries` entry: match its lowercase `iso`, then read `latest_actual_raw[indicator]`, including fiscal-year strings and 0 for an entirely estimated series.

Source country names are preserved. The only April-to-October source-name change is Nauru to Naoero (`NRU`), which remains unavailable because required inputs are missing. The UI sorts eligible economies alphabetically by display name while the frozen extract remains sorted by ISO code.

## Run and verify

```bash
npm install --legacy-peer-deps
npm run dev
npm run test -- --run
npm run build
npm run preview
```

The deployed app is [Debt Projection Tool](https://teal-insights.github.io/debt-projection-tool-v2/). A push or merge to `main` automatically deploys GitHub Pages. Every public branch push or pull request also publishes repository content; follow the approval rules before publishing a prepared candidate. See [DEPLOY.md](DEPLOY.md).

## Source and reproducibility

The [official IMF full database](https://data.imf.org/en/datasets/IMF.RES:WEO) links the [frozen October 2026 workbook](https://data.imf.org/-/media/iData/External-Storage/Documents/0FA3DC49A04D446E9D69DBEB29979E1C/en/WEOOct2026all.xlsx). It was retrieved on 16 October 2026. The workbook is 5,480,592 bytes and its SHA-256 is:

```text
2aa4f70a05931197b41ed7e0202dc56eee8d816858ac14521e4f8f5dbc38696c
```

The frozen bytes and source record live in `data/weo/2026-10/`. The original `data/weo_latest.xlsx` path deliberately retains the **April 2026** workbook. The untouched accepted April app extract, base extract and caveats are archived under `data/weo/2026-04/`; they are verification fixtures, not the active dataset. `src/data/countries.json` and `data/weo-latest-base.json` are the active generated October extracts.

The extractor enforces Python **3.12.14** and pinned `openpyxl==3.1.5`. From the repository root, install the dependency in a local environment and reproduce the active artifacts:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install openpyxl==3.1.5
.venv/bin/python scripts/extract-weo.py \
  --source data/weo/2026-10/WEOOct2026all.xlsx \
  --expected-sha256 2aa4f70a05931197b41ed7e0202dc56eee8d816858ac14521e4f8f5dbc38696c \
  --vintage 2026-10 \
  --output-dir . \
  --previous data/weo/2026-04/countries.json \
  --fx-share src/data/fx-share.json
```

`npm run build:weo` runs the same command using `python3`; activate the environment first. To check reproducibility without replacing active files, run the extractor into two empty output directories and compare the generated files byte for byte. Parsing reads only the `Countries` sheet, checks the exact header schema, identities, units and source SHA, preserves explicit missing cells as null, and rejects unexpected tokens or nonfinite values. The generated coverage/revision ledger explains excluded countries, renames, changed inputs and FX-share joins. No source rows are manually patched.

## Inputs and Reset

All input rates are in percent: `2.5` means 2.5%. Debt and the primary balance are percentages of GDP. A positive primary balance is a surplus and subtracts from debt.

- `historical`, `startingDebtPct` and `baselineProjection` use published `GGXWDG_NGDP`.
- Growth uses published `NGDP_RPCH`; the primary balance uses published `GGXONLB_NGDP`.
- For each projection year, the effective real rate is derived as `r_pct = (((debt_t + primaryBalance_t) * (1 + growth_t/100) / debt_(t-1)) - 1) * 100`. It is an algebraic reconciliation residual that may absorb inflation, valuation, stock-flow adjustments and omitted effects. It is not an observed borrowing cost.
- A zero or missing prior debt value cannot identify this rate. Missing required inputs or rates outside the inclusive [-20%, +50%] guard remain null and make the country unavailable in the selector. Nonfinite values, negative historical or projected gross debt, and invalid growth denominators are also excluded. Every debt value used as a rate denominator must be positive; a zero at the final 2031 endpoint is allowed.
- Real exchange-rate appreciation begins at an explicit 0% calculation assumption.
- Foreign-currency shares use the unchanged, adjudicated DSA adapter. An observed zero, missing source coverage, a tagged 0% calculation fallback and a user-defined path remain distinct.

The blue baseline is WEO's published debt path. Reset uses year-varying defaults, including full-precision derived rates, so the actual engine reproduces that baseline within 1e-9 percentage points for every selectable economy. This agreement holds by construction; it does not independently validate WEO forecasts. An edit changes the scenario while preserving its Reset provenance. Display rounding never reenters calculations. No uncertainty or stress bands are estimated.

A separate precision repair preceded the October refresh: April derived rates had been rounded to three decimals, producing maximum Reset drift of 0.001713935071 percentage points. Recomputing only those rates at full precision preserved every source observation, null and eligibility decision, and reduced the maximum drift below 1e-9. The archived accepted April fixtures retain their original bytes.

Independent published-source spot checks for the October workbook:

| Economy | Debt 2025 | Growth 2026 | Primary balance 2026 | Debt 2026 |
| --- | ---: | ---: | ---: | ---: |
| United States | 124.377 | 2.328 | -4.924 | 126.790 |
| United Kingdom | 102.056 | 1.270 | -1.148 | 101.975 |
| Brazil | 93.329 | 2.182 | -0.339 | 97.010 |

## Data and application contracts

`src/countryData.ts` owns strict six-year eligibility, the DSA transform, lookup fallback and fresh Reset arrays. App initialization, country changes and Reset all use this production path. Vintage, source URL and coverage displayed in the app come from the active imported data. Slider source links deliberately open **latest** IMF DataMapper series; the methodology links the **exact frozen** workbook separately.

`tests/countryData.test.tsx` exercises every selectable economy through the production loader, FX adapter and actual TypeScript engine. It checks exact year boundaries, scalar/yearly agreement, finite outputs, Reset restoration, the independently audited 169-country roster and independent USA/GBR/BRA source anchors. Existing source-transparency and FX-share tests retain the published/derived/assumed/missing-coverage distinctions.

`src/data/fx-share.json` is generated by `npm run build:fx-share` from `data/fx-share/proposed-corrected-dataset.csv`. The build script locks the adjudicated 167-country input hash. This refresh does not change that dataset or adapter. Source details and the per-country debt perimeter continue to travel with every reviewed value.

See `docs/weo-2026-10/` for the source audit, Council review records and validation evidence. The linked website card is public; its source repository is private, and its deployment is separate from the public app.
