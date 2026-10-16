# Council Plan Review: Public Debt Projection Tool, WEO October 2026 refresh

**Plan reviewed:** revision 2 (technical review edition), base `abfb168`
**Reviewer:** Claude (Anthropic), Opus 5.5, fresh seat, no tools used, no systems accessed.
**Same-model caveat:** Not applicable. The author is Codex GPT-6.1-sol and I am a different vendor and model family. My agreement is independent of the author's model.
**Evidence limitation:** I could not verify anything in the packet. That includes the SHA, URLs, header and sheet structure, the ISO codes, the 0.0017 pp drift figure, and the economy counts. My findings assume the packet's facts are accurate.

## Verdict: **PASS WITH CONDITIONS**

The plan is sound in its economics, provenance and gating. No finding requires a redesign. Two internal inconsistencies (H1, H2) and one publication-path ambiguity (H3) must be resolved in the plan text before implementation starts.

---

## Findings

### High severity (mandatory before implementation)

**H1. The outlier rule conflicts with the Reset identity gate.**
- Step 3 nulls a yearly r outside [-20, +50] and records it in the ledger.
- Validation C requires max |scenario − WEO| < 1e-9 for every selectable economy across all six years.
- If an economy with one nulled r year stays selectable, the engine cannot reproduce WEO debt in that year. If the engine chains debt from its own previous value, the error also carries into every later year.
- The plan does not say whether a nulled r makes an economy non-selectable, the way partial required series do in step 3.

**Correction:** State one rule. Either:
- (a) any nulled yearly r makes the economy non-selectable, with a ledger reason; or
- (b) such economies stay selectable, the engine's existing null-r behavior is documented, and the Reset gate lists them as named, justified exemptions.

Whichever is chosen, Validation C must test it explicitly. The same clarity is needed for the "existing scalar" r: say how it is computed, whether it averages full-precision yearly values, and how it treats nulls.

**H2. Separate the precision repair from the vintage change, and check whether it flips outlier status.**
Switching from 3-decimal to full-precision r is justified, since the equation, guard, signs and inputs are unchanged. Doing it in the same commit as the October swap, though, makes the two effects impossible to tell apart in the diff and in review.

Rounding also interacts with the guard. A value such as 49.9996 or 20.0004 may land on a different side of a bound depending on:
- whether the guard was previously applied before or after rounding; and
- whether the bounds are inclusive or exclusive.

**Correction:**
1. Commit the precision repair alone, regenerated from the April source.
2. Prove that April source fields reproduce the accepted April outputs exactly, and that only derived r changes.
3. Report the maximum change in r and the April Reset drift before and after the repair.
4. List every economy and year whose outlier status changes, expected to be none.
5. State whether the bounds are inclusive or exclusive in code and docs.

Only then apply the October vintage.

**H3. Every public push is a publication, not only a merge to main.**
The repository is public, so pushing a feature branch or opening a PR also publishes unreleased content. "Additional approval before any public push" is the right rule, but the plan should state plainly:
- the candidate stays local until approval;
- no push of any branch happens before approval; and
- merging to main is the deployment step, because Pages deploys from main automatically.

The packets for the external Council seats should also stay technical-only, as this one is.

### Medium severity (mandatory corrections, can be resolved during implementation)

**M1. The sheet structure is contradictory.**
The packet says the workbook sheet title is "October 2026 WEO", but step 2 says "Only Countries sheet". If the workbook has a single sheet holding both countries and aggregates, there is no Countries sheet.

**Correction:**
- Record the exact sheet names observed in both the April and October files.
- Define the rule that excludes aggregates, for example a group-code column, or ISO codes outside the country set.
- Add a test showing that zero aggregate rows reach the output.

**M2. Verify the Kosovo code and the joins that depend on ISO codes.**
Legacy WEO files used `UVK` for Kosovo. The new portal may use `KOS` or `XKX`. Using the workbook code unchanged is correct, but the following must be checked:
- whether the code differs from the key in the accepted April `countries.json` (this matters for URL or app state); and
- whether it matches the key in the hash-locked FX share dataset.

**Correction:** Add a join-coverage report comparing WEO keys to FX dataset keys, April and October side by side. List every economy that falls back to the missing-FX path. Treat any new fallback as a reported discrepancy. Silently dropping FX share data for a code change is the most likely invisible regression.

**M3. Confirm release status and source stability before publication.**
Several facts point to a file that may not yet be the final release:
- the report page still shows "Coming Soon";
- the file was modified 2026-10-09; and
- the IMF has sometimes revised posted databases.

**Correction:**
1. Re-download the file immediately before publication and require the same SHA. If it differs, stop and report.
2. Record the release date once the official page goes live, or state in the app copy that the data was "retrieved 2026-10-16 from [URL]" rather than giving a publication date.
3. Keep the dataset landing page as a stable citation alongside the media URL, which may not be stable.

**M4. Derive the source-transparency tests from data, not hand-edited literals.**
Replacing the test vintage expectations is acceptable only if the new values come from the provenance manifest and generated metadata. Otherwise the tests just repeat whatever was written in the copy. Also add a test that fails if the displayed count of selectable economies differs from the dropdown length.

**M5. Specify the token grammar and cell types.**
Enumerate the accepted missing-value tokens, such as `n/a`, `--` and empty cells. Also specify how the parser handles:
- numeric strings, including thousands separators and leading or trailing whitespace; and
- `openpyxl` cell types.

Year headers may be stored as integers or strings, so require both the type and the value 2022–2031. Units must match the exact strings observed in both vintages, documented in the extractor. Do not use a fuzzy match on "Percent".

**M6. Take latest-actual metadata only from the source.**
Use the workbook's "Estimates Start After" column, or the portal's equivalent, as the only source. Never infer it from the data. Document what the value 0 means in this source before relying on the reading "all estimated".

**M7. Handle removed or renamed economies gracefully in the app.**
An economy that was selectable in April may be excluded in October. Any bookmarked or URL- or state-restored selection of it must fall back cleanly to the default, with no blank chart. Add one browser check for this in Validation D.

### Low severity / optional improvements

**L1. Clarify the meaning of r.**
Because g is real growth, r is the implied effective real rate. It is a residual that absorbs the deflator, stock-flow adjustments, valuation and FX effects. If the Methodology page does not already say this, a one-line clarification is worth adding. This is optional and the equation itself is unchanged.

**L2. Strengthen reproducibility.**
Beyond two identical builds on one machine:
- pin the Python version;
- serialize floats as Python shortest round-trip `repr`;
- sort countries by ISO;
- sort JSON keys;
- use LF newlines; and
- keep any build-time timestamps out of generated outputs.

Optionally, run one rebuild in a clean environment such as CI or a fresh venv.

**L3. Keep "Nauru" findable.**
Add a search alias so users can still find Naoero by its old name. Flag the Central African Republic rebasing in the caveats with the 2025 debt ratio before and after.

**L4. Add a materiality threshold to the revision summary.**
For example, list every economy whose 2025 debt anchor changed by more than 5 pp of GDP, or whose 2031 baseline changed by more than 10 pp. This makes the summary reviewable.

**L5. Confirm redistribution terms.**
Check the IMF terms for redistributing raw workbooks. The April workbook in the repo already sets a precedent, so this is low risk.

**L6. Cover the website card in the rollback plan.**
Revert the website card text along with the app. Allow for Pages and CDN caching delay when verifying both the live state and any rollback.

**L7. Test tiny denominators, not just zero.**
Low-debt economies such as Brunei or Macao produce extreme r even when debt is nonzero. Confirm that the zero-denominator test is paired with a near-zero test that the outlier guard catches.

---

## Summary of dispositions

**Mandatory (plan text must change before implementation):** H1, H2, H3.

**Mandatory (must be done and evidenced during implementation):** M1–M7.

**Optional:** L1–L7.

Once H1–H3 are written into revision 3, the plan does not need another full Council round before implementation. The final-revision review in step E remains required.
