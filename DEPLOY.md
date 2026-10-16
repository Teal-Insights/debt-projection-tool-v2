# Deploy v2 to GitHub Pages

The public app is [Debt Projection Tool](https://teal-insights.github.io/debt-projection-tool-v2/). The existing `.github/workflows/deploy.yml` deploys every push to `main` using native GitHub Pages, with no `gh-pages` branch.

A push to any public branch or creation of a pull request publishes repository content. Keep the reviewed candidate local until publication approval. Approval for the public app does not automatically authorize the separate website deployment from its private source repository.

## Prepare and review locally

1. Freeze the official full workbook and its retrieval/provenance record under a vintage-specific path. Preserve earlier raw sources, accepted extracts and verification fixtures.
2. Reproduce the extract using the explicit source path and SHA-256. `npm run build:weo` reproduces the current October 2026 vintage; see `README.md` for the full command.
3. Keep active source metadata, extracted values, app copy and coverage in agreement. The app reads vintage, source URL and counts from the imported data.
4. Run data checks, every-country engine Reset checks, existing application tests, the production build and browser smoke checks. Preserve the validation evidence.
5. Complete independent Council plan and final-diff reviews. Bind review receipts to the actual base, candidate revision and review-packet hashes, and address findings before publication.

## Check and approve before any public push or PR

1. Re-download the official source and require the same SHA-256 as the frozen workbook. If it differs, stop and report before publishing.
2. Verify that the remote `main` still matches the reviewed base and that the candidate still matches the reviewed revision. If either moved, integrate the changes and repeat affected checks and Council review.
3. Obtain the required user approval for the exact reviewed public-app candidate and, separately, any linked website-card candidate. No branch push, PR creation or `main` update precedes these source, revision and approval gates.

## Publish and verify after approval

1. Publish only the authorized reviewed revision. A branch push or PR publishes source; merging or pushing to `main` starts the GitHub Pages deployment.
2. Monitor the Pages workflow to completion. Open the deployed URL and verify the actual live vintage and selectable-country count, representative country selection, chart baseline, slider edits, Reset restoration, methodology and source links.
3. Check that assets load without 404s and that the browser console has no errors. Do not report the candidate as live until the deployed app has been verified.
4. After the app is verified, publish the separately authorized website-card correction through that repository's deployment rules and verify its link and text. Record the app and website publication outcomes separately.

## Existing workflow and asset paths

The workflow checks out the repository, sets up Node.js 20, installs dependencies with `npm install --legacy-peer-deps`, runs `npm run build`, uploads `dist/` and deploys the artifact using GitHub Pages. `npm run build` runs TypeScript followed by Vite.

The workflow leaves `VITE_BASE_PATH` unset. `vite.config.ts` defaults to `./`, so the same relative assets work beneath the GitHub Pages project prefix, a preview root or a custom domain. Preserve that behavior and check the served path after deployment.

GitHub Pages must use **Settings → Pages → Source: GitHub Actions**. Branch protection can require a PR and passing checks before a `main` merge. This supplements the publication approval gate; it does not replace it.

## Preserved sources and rollback

The October refresh preserves `data/weo_latest.xlsx` as the legacy April workbook. Accepted April extracts and verification fixtures remain in `data/weo/2026-04/`. The active frozen October workbook is `data/weo/2026-10/WEOOct2026all.xlsx`.

Roll back by reverting the refresh revision and rebuilding from the preserved prior source and extract, following the same publication gates. The linked website-card correction has its own deployment and rollback. Retain the source records and review evidence when reverting.

## Troubleshooting

- Dependency installation: the existing Vite/plugin peer ranges require `--legacy-peer-deps`. Keep the workflow's Node version and install behavior aligned with the reviewed build.
- Missing assets: inspect the served URL and relative paths before changing `VITE_BASE_PATH`.
- Pages configuration: use GitHub Actions as the Pages source and check the workflow's deployment result.
