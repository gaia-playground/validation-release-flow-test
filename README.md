# validation-release-flow-test

A sandbox for rehearsing the validation procedure in
[`docs/validation-procedure.md`](docs/validation-procedure.md): code, functional specification,
tests and regulatory documents in one repository, drafted with AI agents, checked by scripts,
approved and signed by people, released under one version. The code and the documents are
placeholders; the scripts under `scripts/` and `regulation/scripts/` are the real ones.

## Layout

| Path | Contents |
| --- | --- |
| `edc-core/`, `edc-capture/` | Placeholder services: a Python backend (pytest, `mark.spec` links) and a Node frontend each |
| `docs/specs/` | Functional specification; each item names its requirements (`related_requirements`); `known_gaps.txt` |
| `docs/design_review_issues/` | One file per open design review issue (DRI) with its impact assessment; none at the start |
| `regulation/documents/` | Controlled documents `01_concept` … `06_operation`, including one validation report `05.02` per release |
| `regulation/scripts/`, `regulation/schemas/` | Document model and checks, signatures, PDF rendering, archive |
| `scripts/` | Trace (`check_specs.py`), coverage ratchet (`check_gaps.py`), release gate (`check_release.py`), staging commits (`check_staging.py`) |
| `.cursor/rules/` | Agent rules: what the agent updates with every change, and what it never does |
| `VERSION` | The version of the next release (`vX.Y.Z`); bumped right after each release |

## Checks

All run in `checks.yml` and report into the one required status `checks-passed`.

| Check | Job | Runs on |
| --- | --- | --- |
| A – code | `backend`, `frontend` | every pull request |
| B – documents | `documents` | every pull request |
| C – trace and coverage ratchet | `trace` | every pull request |
| D – coverage report (never blocks) | `trace`, job summary | every pull request |
| E – release gate | `release-gate` | into `staging` and `prod` |
| F – signatures | `signatures` | every pull request |
| G – staging commits | `staging-commits` | `staging` → `prod` |

## Repository settings

These live in GitHub, not in the files.

| Setting | Value |
| --- | --- |
| Ruleset `release-branches` | `dev`, `prod`: no deletion, no force-push, pull request with one approval (merge commits, review threads resolved), `checks-passed` required |
| Ruleset `staging` | no deletion, no force-push; direct pushes stay possible for the signing bot, check G catches anything else |
| Ruleset `release-tags` | `v*`: creation, update and deletion only by organisation admins and the Maintain role or higher |
| Ruleset `retired-master` | `master`: frozen |
| Environment `staging` | branch `staging` only; `DEPLOY_TARGET=staging` |
| Environment `production` | tags `v*` only; `DEPLOY_TARGET=production` |

## Working here

```
uv run scripts/check_specs.py --coverage           # C, D
uv run scripts/check_gaps.py [--write]             # C: coverage ratchet
cd regulation && uv run scripts/check_documents.py # B
uv run scripts/check_release.py                    # E
```

Scenarios and expected results: [`docs/test-plan.md`](docs/test-plan.md).
