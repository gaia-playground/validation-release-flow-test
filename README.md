# validation-release-flow-test

A sandbox for rehearsing the release cycle of `release_setup.md` (edc-regulation): code,
functional specification, tests and regulatory documents in one repository, checked by
scripts, signed by people, released under one version. The code and the documents are
placeholders; the scripts under `scripts/` and `regulation/scripts/` are the real ones.

## Layout

| Path | Contents |
| --- | --- |
| `edc-core/`, `edc-capture/` | Placeholder services: a Python backend (pytest, `mark.spec` links) and a Node frontend each |
| `docs/specs/` | Functional specification; each item names its requirements (`related_requirements`) |
| `docs/design_review_issues/` | One file per open design review issue (DRI); none at the start |
| `regulation/documents/` | Controlled documents `01_concept` … `06_operation` in the format of edc-regulation |
| `regulation/scripts/`, `regulation/schemas/` | Document model and checks, signatures, PDF rendering, archive |
| `scripts/check_specs.py` | Trace between specs, tests, DRIs and `regulation/` |
| `VERSION` | The version the next release into `prod` carries (`vX.Y.Z`) |
| `.github/CODEOWNERS` | `regulation/` needs a review by the document approver |

## Branches

| Branch | Holds | Takes pull requests from |
| --- | --- | --- |
| `dev` | Ongoing work; documents are `Draft` | feature branches |
| `staging` | Release candidate; deployed to the staging environment; signatures land here | `dev` |
| `prod` | Released and approved state | `staging`, `hotfix/*` |

Merge commits only. `staging` has no pull request rule: `sign.yml` commits signatures to it
with the workflow token, which cannot bypass a ruleset. A direct push to `staging` during a
release pull request invalidates every signature.

## Checks

All run in `checks.yml` and report into the one required status `checks-passed`.

| Check | Job | Runs on | Blocks |
| --- | --- | --- | --- |
| A – code | `backend`, `frontend` | every pull request, promotions included | failed test |
| B – documents | `documents` | every pull request | violation of `04.01` |
| C – trace | `trace` | every pull request | spec item or test marker naming an unknown ID; incomplete DRI |
| D – coverage | `trace` | `dev` → `staging` | nothing; gaps go to the job summary |
| E – release gate | `trace` | into `prod` | `VERSION` invalid or already tagged; open DRI without impact assessment for `VERSION` or with residual High |
| F – signatures | `signatures` | every pull request | on `dev`/`staging`: changed document not `Draft` or signed, or wrong version; into `prod`: missing or invalidated signature |

## Release

1. Pull request `dev` → `staging`. On merge, `images.yml` rolls the staging environment
   (unless only `regulation/` or `evidence/` changed).
2. Pull request `staging` → `prod`, opened by someone who does not sign, with the approvers
   requested as reviewers. Each **Approve** makes `sign.yml` commit the signature into every
   changed document; when all requested reviewers have signed, the documents become `Approved`.
3. Merge into `prod`.
4. Someone allowed by the ruleset `release-tags` tags the tip of `prod` with the `VERSION`.
   `images.yml` rolls production; `release.yml` creates the GitHub Release with the evidence
   package and the PDFs of the approved documents.

## Repository settings

These live in GitHub, not in the files.

| Setting | Value |
| --- | --- |
| Ruleset `release-branches` | `dev`, `prod`: no deletion, no force-push, pull request required (merge commits, review threads resolved, code owner review), `checks-passed` required |
| Ruleset `staging` | no deletion, no force-push |
| Ruleset `release-tags` | `v*`: creation, update and deletion only by organisation admins and the Maintain role or higher |
| Ruleset `retired-master` | `master`: frozen |
| Environment `staging` | branch `staging` only; `DEPLOY_TARGET=staging` |
| Environment `production` | tags `v*` only; `DEPLOY_TARGET=production` |

## Working here

```
cd regulation && uv run scripts/check_documents.py   # B
uv run scripts/check_specs.py [--coverage] [--release vX.Y.Z]   # C, D, E
```

Scenarios and expected results: [`docs/test-plan.md`](docs/test-plan.md).
