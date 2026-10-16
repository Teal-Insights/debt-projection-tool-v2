**PASS WITH CONDITIONS — plan revision 2.** The refresh is well bounded, and the proposed rate formula correctly inverts
\(d_t=d_{t-1}(1+r_t/100)/(1+g_t/100)-pb_t\).
Preserving frozen inputs, testing every selectable economy through the actual engine, and requiring approval before publication are strong safeguards.

This is a review of the supplied packet only. No tools or private systems were accessed; source authenticity, repository behavior, and reported audit results remain unverified.

1. **High — mandatory: define selectable-country eligibility completely.**  
   **Revise §3 and Validation C.** “Partial required series” does not explicitly cover missing *derived* rates, rates rejected by the existing outlier rule, or scalar fields used by Reset. A country can have complete source observations but an unusable derived rate.

   Add an explicit eligibility predicate covering the 2025 anchor, required 2026–2031 observations, every denominator needed for those transitions, scalar initialization fields, and all six usable annual rates after existing guards. Distinguish missing source data, zero denominators, and outlier exclusions in the ledger. Verify that dropdown membership exactly matches this predicate. Preserve excluded observations in the extract or audit artifact.

2. **High — mandatory: describe the implied rate as a reconciliation residual.**  
   **Revise §3 and Methodology copy under §4.** Combining debt/GDP, real GDP growth, and primary balance/GDP produces an algebraically consistent implied rate. It does not independently identify an observed borrowing cost. Inflation, valuation changes, stock-flow adjustments, and other differences between these series can be absorbed into it.

   Add a concise explanation of that interpretation and the primary-surplus sign convention. State that Reset reproduces the published WEO debt path by construction; it is not independent validation of an economic forecast. Preserve the established equation and behavior.

3. **High — mandatory: extend the identity test across the complete production data path.**  
   **Revise Validation C–D.** Testing the actual TypeScript engine is necessary, but can still miss rounding or mismapping in serialization, application adapters, initial state, or Reset state construction.

   Require the exhaustive test to load the committed generated JSON through the production adapter and Reset initialization path. Assert finite outputs and compare each projected year against the corresponding published debt observation, using 2025 as the first transition’s anchor. Check initial-load behavior separately if it follows a different initialization path. Specify that display rounding never feeds back into calculation. Retain the three-decimal regression fixture and the documented Japan 2029 discrepancy as evidence of the precision repair.

4. **Medium — mandatory: separate deterministic artifacts from retrieval and build records.**  
   **Revise §1–2 and Validation B.** Two byte-identical builds need a defined comparison set. Retrieval timestamps, local paths, runtime timestamps, and platform-dependent formatting can otherwise make this requirement ambiguous.

   Name the generated files subject to byte equality. Specify stable ordering, encoding, newline policy, numeric serialization, and null representation. Keep the original retrieval record immutable; place variable execution details outside deterministic outputs. Record the extractor revision, Python version, and pinned dependency environment. Run the two builds into clean output directories.

5. **Medium — mandatory: make country and estimation-status reconciliation auditable.**  
   **Revise §2–3 and Validation B.** Unchanged lowercase source codes are a sensible preservation rule, but do not establish compatibility with existing app mappings or the unchanged FX dataset.

   Require a per-code reconciliation showing source name, prior name, selectable status, exclusion reason, and mapping/fallback outcome. Explicitly verify KOS/SRB and NRU without inferred aliases or geographic substitution. Treat 197 as an expected count to reconcile, not a quota to force.

   Preserve per-series latest-actual metadata, including its missing and zero states. Describe later years as IMF estimates/projections unless the source supports a finer distinction. Do not present retained historical values as uniformly observed.

6. **Medium — mandatory: define revision identity and publication sequencing precisely.**  
   **Revise Validation E and Publication/rollback.** “Git diff revision SHA” is ambiguous: a diff alone does not identify the complete reviewed tree.

   Give reviewers the base commit, candidate commit/tree, and a hash of the review packet or diff. Tie validation evidence to that exact candidate. Before any authorized push, check whether the target branch has moved and review/retest the resulting integrated candidate as needed. Identify the website card’s separate candidate and ensure approval covers its publication. Publish the card only after the deployed app’s vintage and selectable count have been verified. Include the card in rollback instructions if it has already changed.

7. **Low — optional: make revision summaries more diagnostic.**  
   **Improve Validation B.** Separate source revisions, membership changes, country-name changes, and the precision repair. For Central African Republic, show the relevant debt, growth, and primary-balance changes without attributing every difference to rebasing unless the source establishes that explanation.

No blocking conceptual flaw is apparent in revision 2. Findings 1–6 should be incorporated before acceptance of the implementation; this verdict does not authorize publication.

**Independence caveat:** This is a Codex/GPT-family review of a Codex-authored plan. Exact same-model identity is not established, but agreement should not be counted as independent cross-vendor corroboration.
