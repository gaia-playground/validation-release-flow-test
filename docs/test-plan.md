# Test plan

Rehearsal of `release_setup.md`. Each scenario lists what to do and what GitHub should do.
Record the pull request, run or push output as evidence. `author` is the account opening
pull requests; `approver` is the requested reviewer (code owner of `regulation/`).

## Pull requests into dev

| # | Action | Expected |
| --- | --- | --- |
| DEV-1 | `feature/x` changes code and its test | A–F pass; merge allowed |
| DEV-2 | A test fails | A fails; merge blocked |
| DEV-3 | A spec item names `REQ-zzzzzz`, which no document defines | C fails |
| DEV-4 | A test carries `mark.spec("FS-zzzzzz")`, which no spec defines | C fails |
| DEV-5 | A document gets a German word, a bare `REQ-…` in prose or a wrong risk priority | B fails |
| DEV-6 | A changed document is set to `Approved` or gets an `approval` entry by hand | F fails: must be Draft and unsigned on `dev` |
| DEV-7 | A changed document keeps version 1 after a release approved it | F fails: expected version 2 (DC-03) |
| DEV-8 | A change under `regulation/` without the approver's review | Merge blocked: code owner review required |
| DEV-9 | A DRI file is added for an existing gap, complete and pointing to known IDs | C passes; merge allowed |

## Promotion

| # | Action | Expected |
| --- | --- | --- |
| STG-1 | `feature/x` into `staging` | `checks-passed` fails at the source branch rule |
| STG-2 | `dev` into `staging` | A–F pass; job summary of `trace` lists the trace and the gaps (`FS-h6t3vz`: NO TEST) |
| STG-3 | Merge STG-2 | `images` rolls `staging` |
| STG-4 | Merge a change that touches only `regulation/` into `staging` | `images` does not run |

## Release into prod

| # | Action | Expected |
| --- | --- | --- |
| PRD-1 | `staging` into `prod`, no reviewer requested | F passes only if no `Approved` document changes; documents stay Draft |
| PRD-2 | Request the approver as reviewer | F fails: "waiting for the approval of approver" |
| PRD-3 | Approver approves | `sign` commits "Signature <name>" to `staging`; documents `Approved`; `checks-passed` green on the signed head |
| PRD-4 | Approver has no name in the GitHub profile | No signature; comment asking for the name |
| PRD-5 | Author pushes a change to a document after PRD-3 | F fails: content changed after the approval; approve again |
| PRD-6 | `VERSION` already tagged | E fails |
| PRD-7 | Open DRI without impact assessment for `VERSION` | E fails |
| PRD-8 | Open DRI with impact assessment for `VERSION`, residual Medium | E passes |
| PRD-9 | `feature/x` into `prod` | `checks-passed` fails at the source branch rule |
| PRD-10 | `hotfix/x` from `prod` into `prod` | A–F run; signatures as in PRD-2 and PRD-3 |

## Release tag

| # | Action | Expected |
| --- | --- | --- |
| TAG-1 | A user without bypass pushes `v0.1.0` | Rejected by `release-tags` |
| TAG-2 | Tag the tip of `prod` with `VERSION` | `images` rolls `production`; `release` creates the GitHub Release with `evidence-v0.1.0.tar.gz` and the PDFs of the approved documents |
| TAG-3 | Tag differs from `VERSION` | `release` fails |
| TAG-4 | Tag a commit not on `prod` | `images` and `release` fail |

## Direct changes

| # | Action | Expected |
| --- | --- | --- |
| BR-1 | `git push` to `dev` or `prod` | Rejected |
| BR-2 | `git push` to `staging` | Accepted by the ruleset; invalidates the signatures of an open release pull request |
| BR-3 | Force-push or delete `dev`, `staging` or `prod` | Rejected |

## Known questions for release_setup.md

- Signature commits land on `staging` only; `dev` never receives them. Does the next
  `dev` → `staging` merge conflict on `approval` and `state`?
- Evidence is a release asset, not committed under `evidence/vX.Y.Z/`: `prod` takes changes
  only through pull requests, and the workflow token cannot bypass that rule.
