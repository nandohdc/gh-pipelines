# Integration Canary Consumers

This document tracks the real **Canary consumer repositories** used by
`.github/workflows/integration-smoke.yml`. A Canary consumer repository is an
opted-in Workflow consumer used for monitoring; it is not a different product
or execution mode.

Sonar is deprecated across the environment. Existing `v1` workflows remain available while consumers migrate; the compatibility details below are not onboarding guidance.

## Current Canaries

| Canary consumer repository | Language | Why this canary |
| --- | --- | --- |
| `nandohdc/financial-events-ingestion-api` | Go | Active backend workload with strict CI requirements (lint, contract checks, integration tests, supply-chain checks). |

Selection criteria used:

- Repository is active (recent commits, maintained workload).
- Repository behavior is representative for its ecosystem.
- Repository owner is the same maintainer of `gh-pipelines`, making it a safe early-warning canary.

## Multi-module Go Workflow Consumer Contract

A Workflow consumer with independent Go modules can use a Caller workflow with
one `ci-go.yml` Workflow invocation per module. Each invocation must pass its
module toolchain, `go.sum` cache path, compatible golangci-lint major, and
unique unit and integration coverage artifact names. When SonarQube needs the
aggregate unit coverage report, a `sonar-scan.yml` Workflow invocation passes
the unique artifact prefix through `coverage-artifact-pattern` and merges the
downloaded profiles in `pre-scan-command`. This preserves isolation until the
one aggregation step owned by the Workflow consumer. The deprecated Sonar integration is no longer required by integration smoke.

Go coverage remains unit-only by default. A Workflow consumer may opt into combined
coverage with `coverage-tags` and `coverage-instrument-packages`; report that
artifact as combined rather than unit-only. The separate integration job and
its artifact remain available.

## Smoke Implementation (Current)

Integration smoke is a parse-and-lint drift probe against each Canary consumer
repository. It does not execute a consumer pipeline. `integration-smoke.yml`:

1. Clone the selected Canary consumer repository at `main`.
2. Parse workflow YAML via `scripts/canary_probe.py` (`PyYAML`) to verify active `nandohdc/gh-pipelines/...` `uses:` invocations at job and step level (ignoring commented lines and unrelated string values) and rewrite only active references to `@main`.
3. Run `actionlint` on the rewritten workflow set.
4. On failure, open a `drift` issue in `gh-pipelines` with idempotent title-based deduplication.

Active deprecated Sonar workflow invocations (`ci-with-sonar-*.yml`, `sonar-scan.yml`) are still detected and rewritten accurately, though missing Sonar workflows do not fail the deprecation-era canary unless opt-in `--enforce-sonar` is passed (in which case `.github/SONAR_EXEMPT` waives enforcement). Both scheduled and manual probes run on GitHub-hosted `ubuntu-latest`; the deprecated manual `runner-label` input is ignored.

> [!NOTE]
> Static parse-and-lint and presence checks verify Caller workflow YAML syntax and active `gh-pipelines` references; they do **not** establish remote workflow input compatibility (`workflow_call` input/output schema or runtime behavior), which is caught by executed candidate smoke.

`@main` is a validation reference used only by integration smoke. It is not a
production onboarding reference for Canary consumer repositories or other
Workflow consumers.

The active Canary consumer repository is private, so the workflow requires
`INTEGRATION_PAT` with read access to it.

## Sonar Bundle Secret Model

Workflow consumers using `ci-with-sonar-*` should only store:

- `DOPPLER_TOKEN` (read-only service token scoped to Doppler project `sonar`, config `prd`)

The bundles always fetch `SONAR_TOKEN` from Doppler and resolve the scanner URL from non-secret input/variable values before falling back to Doppler `SONAR_SCANNER_HOST_URL` or legacy Doppler `SONAR_HOST_URL`. Secret URL values are masked in logs and exported only for the active workflow run.

Legacy non-secret variables for existing local-kind Workflow consumers (passed to reusable workflows as `runner-label`, `sonar-scanner-host-url`, and `sonar-public-base-url` inputs):

| Variable | Recommended value | Purpose |
| --- | --- | --- |
| `RUNNER_LABEL` | ARC runner scale-set label for the Workflow consumer, for example `arc-runners-<service>` | Places scan and quality-gate work on runners that can reach the in-cluster Service |
| `SONAR_SCANNER_HOST_URL` | `http://sonarqube.sonarqube.svc.cluster.local:9000` | Private scanner server URL used by both SonarSource scan and quality-gate actions |
| `SONAR_PUBLIC_BASE_URL` | Stable public HTTPS SonarQube hostname | Browser UI/base URL for generated links; not used by scanner traffic |

`SONAR_HOST_URL` remains a legacy scanner URL fallback for older Workflow consumers. Do not set it to a public UI hostname unless that hostname is the selected scanner endpoint; existing local-kind Workflow consumers can use `SONAR_SCANNER_HOST_URL`.

## Local ARC Availability Behavior

When the local Mac/kind/ARC runtime is offline, GitHub has no matching self-hosted runner for `RUNNER_LABEL`; jobs queue, stay queued, or remain pending until the runner returns. When a matching runner is available but SonarQube is unreachable, starting, or unhealthy, the preflight fails before SonarSource actions run and the SonarQube quality gate cannot report green without contacting SonarQube.

Use `pull_request` rather than `pull_request_target` in Workflow consumer examples. Untrusted fork pull requests do not receive `DOPPLER_TOKEN` or Sonar secrets, and the bundle workflows refuse before Doppler access.

Do not configure custom tunnel/auth headers in Caller workflows; direct scanner reachability from the selected runner is the supported contract.

## Retiring Sonar Checks

Do not add new Sonar required checks. For each existing Consumer repository, verify its remaining required tests and security checks before coordinating removal of its obsolete Sonar context. Preserve all unrelated branch protections. Shared Sonar service and credential retirement requires a separate consumer inventory and plan.

## Add Or Rotate Canary Consumer Repositories

1. Pick a candidate Workflow consumer repository and confirm it is active and representative.
2. Confirm the owner agrees to Canary consumer participation.
3. Add (or replace) the Canary consumer repository entry in the matrix inside `.github/workflows/integration-smoke.yml`.
4. Add (or replace) the corresponding row in this document.
5. Run `integration-smoke` manually (`workflow_dispatch`) with `consumer=<new-consumer-key>` and confirm it completes.
6. Keep the old canary for at least one green nightly cycle before removing it, unless an urgent rotation is needed.

## Secret Rotation

- Secret name: `INTEGRATION_PAT`.
- Minimum scope: repository read access to canary repos.
- Rotation cadence: at least every 90 days or immediately after a token exposure event.
- For Workflow consumer Sonar integration, rotate each repository `DOPPLER_TOKEN` at least every 90 days.

## Synthetic Consumer & Candidate Smoke

The locked Python workflow is exercised on the existing hosted synthetic consumer
with its committed `tests/fixtures/python-uv/uv.lock`. The staged workflow is
copied from the candidate and runs alongside the existing pip fixture. Candidate
promotion requires the exact `smoke-ci-python-uv / locked lint and test` job to
complete successfully. A missing, skipped or differently named job cannot satisfy
that check. This hosted fixture does not qualify a consumer's ARC runner.

Release automation and the maintainer CLI export smoke inputs from the nominated
Git commit before staging the public synthetic consumer. Untracked files,
uncommitted edits, and local virtual environments stay in the maintainer checkout.

Unlike `Integration smoke` (which only lints downstream Canary Caller workflows without executing them), **Candidate smoke** executes candidate reusable workflows and affected composite actions on GitHub-hosted `ubuntu-latest` runners inside the dedicated non-production **Synthetic consumer repository** (`nandohdc/gh-pipelines-hosted-acceptance`).

### Execution & Dispatch Contract

`scripts/candidate_smoke.py` provides the execution and result-verification interface:

1. **Candidate isolation without moving production tags**: Before calling `.github/workflows/candidate-smoke.yml`, `scripts/candidate_smoke.py` creates an ephemeral `smoke/candidate-<sha12>-<request_id>` branch in `nandohdc/gh-pipelines-hosted-acceptance` containing:
   - Fixtures under `tests/fixtures/{go,node,python,terraform,helm}`.
   - Candidate composite actions copied from `actions/*`, with each composite action instrumented to record `<action>=<candidate_sha>` into `${RUNNER_TEMP}/gh-pipelines-candidate-actions.log`.
   - Candidate reusable workflows (`candidate-ci-{go,node,python,terraform}.yml`) whose nested `actions/*` references are rewritten to `nandohdc/gh-pipelines-hosted-acceptance/actions/<name>@<smoke_branch>` so nested composite changes under test are exercised rather than production `@v1`/`@v2` tags.
   - `.github/workflows/candidate-smoke.yml` (`workflow_dispatch` inputs: `candidate_sha`, `request_id`), exercising `candidate-ci-go.yml`, `candidate-ci-node.yml`, `candidate-ci-python.yml`, `candidate-ci-terraform.yml`, direct cross-repository `ci-go.yml@<candidate_sha>`, direct calls to `setup-go`, `setup-node`, `setup-python`, `setup-terraform`, `setup-helm`, and `docker-meta`, and a final `candidate-smoke-result / ${{ inputs.candidate_sha }}` job recording runner metadata and failing closed on any incomplete or non-passing upstream job.
2. **Ephemeral branch cleanup**: The temporary `smoke/candidate-*` branch is deleted in a `finally` guard on both passing and failing runs.
3. **Candidate-correlated result verification**: `verify_candidate_smoke_run` / `find_verified_candidate_smoke_run` requires `status == "completed"`, `conclusion == "success"`, all core `smoke-*` jobs green, and a passing `candidate-smoke-result / <candidate_sha>` job matching the exact requested `candidate_sha`. Runs for another SHA are rejected with `wrong_candidate_sha`.
4. **Negative verification scenarios**: `scripts/candidate_smoke.py run --scenario ...` supports `ordinary`, `nonexistent-input` (verifying Caller workflow input errors fail closed), and `action-regression` (verifying nested/direct `actions/setup-go` failures fail closed).

### Scoped Credentials & Provisioning Handoff

- Preferred repository secret: `CANDIDATE_SMOKE_TOKEN` (fine-grained PAT scoped strictly to `nandohdc/gh-pipelines-hosted-acceptance` with `Contents: Read and write` and `Actions: Read and write`, zero access to production consumer repositories or production clusters). Falls back to `INTEGRATION_PAT` if configured with write/dispatch scope on `nandohdc/gh-pipelines-hosted-acceptance`.
- Local maintainer verification can pass `--allow-gh-token` when authenticated via `gh auth login`.
- If `CANDIDATE_SMOKE_TOKEN` / `INTEGRATION_PAT` is missing or lacks permission in CI, `scripts/candidate_smoke.py` exits non-zero with `status=unprovisioned` instead of reporting a passing smoke run.
- Do **not** store production cloud, registry, or Sonar credentials in `nandohdc/gh-pipelines-hosted-acceptance`.

### Extension Contract for Downstream Gates (`#186`–`#188`)

- **Candidate promotion** (`#186`, implemented in `scripts/release.py` via `verify_promotion_gate` and `.github/workflows/release.yml`): requires all 15 exact-`head_sha` `github-actions` required checks (`lint.yml`, `security-self-scan.yml`, `test-callers.yml`, excluding `release.yml` itself) plus `find_verified_candidate_smoke_run` / `run_candidate_smoke` keyed strictly on the exact `candidate_sha` before publishing tags or moving floating major tags, and supports `workflow_dispatch` retry recovery.
- Guarded Helm policy rehearsals (`#187`–`#188`) reuse `nandohdc/gh-pipelines-hosted-acceptance` and its non-production fixture tree / `workflow_dispatch` contract rather than adding production clusters.
