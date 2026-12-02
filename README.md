# validation-release-flow-test

A minimal sandbox for testing a pull request and release flow on GitHub:
branch rules, required checks, environments and release tags. The code is a
placeholder. Only the workflows and the repository settings matter.

## Layout

| Path | Contents |
| --- | --- |
| `core/`, `capture/` | Two placeholder services, each with a backend (Python) and a frontend (Node) and one test per part |
| `.github/workflows/checks.yml` | Runs the tests on pull requests and enforces which branch may merge into which |
| `.github/workflows/images.yml` | Simulated build and deploy on a push to `test` or a `v*` tag; prints instead of deploying |
| `docs/test-plan.md` | Scenarios to run and the expected result of each |

## Branch model

```
feature/*  ──PR──▶  dev  ──PR──▶  test  ──PR──▶  prod  ──tag v*──▶ production
                                    │
                                    └─ push runs images.yml in the `test` environment
hotfix/*   ──PR──────────────────────────────▶  prod
```

`dev` is the default branch. Merge commits only; squash and rebase merging are off.

## Repository settings

These live in GitHub, not in the files.

**Ruleset `release-branches`** on `dev`, `test`, `prod` (and the default branch):
no deletion, no force-push, changes only through a pull request (merge method:
merge; review threads must be resolved; zero approvals required), and the
status check `checks-passed` must pass.

**Ruleset `release-tags`** on `refs/tags/v*`: no creation, update or deletion,
except by organisation admins and the Maintain repository role.

**Ruleset `retired-master`** on `master`: no updates, deletion or force-push.

**Environments**

| Environment | Who may deploy | Variable `DEPLOY_TARGET` |
| --- | --- | --- |
| `test` | branch `test` | `test` |
| `production` | tags `v*` | `production` |

## Running a test

Make a change, push a branch and open a pull request. To make the checks fail,
change a return value in any `app.py` or `app.mjs` without updating its test.
See `docs/test-plan.md` for the full list of scenarios.
