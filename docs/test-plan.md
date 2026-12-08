# Test plan

Rehearsal of [`validation-procedure.md`](validation-procedure.md). Each scenario lists what to do
and what GitHub or the agent should do. Record the pull request, run or push as evidence.

Accounts: `author` (`aatish-gaia`) opens pull requests; `approver` (`aatishnehe`) reviews and signs.
The approver's GitHub profile needs a full name, or no signature is written.

## 1. Pull requests into dev

| # | Action | Expected |
| --- | --- | --- |
| DEV-1 | `feature/x` changes code and its test | A–D, F pass; merge blocked until the approver approves |
| DEV-2 | A test fails | A fails |
| DEV-3 | A spec item names `REQ-zzzzzz`, which no document defines | C fails |
| DEV-4 | A test carries `mark.spec("FS-zzzzzz")`, which no spec defines | C fails |
| DEV-5 | A new spec item without test | C fails: "new gap … no test"; after `uv run scripts/check_gaps.py --write` C passes and the diff of `known_gaps.txt` shows the recorded gap |
| DEV-6 | Add the missing test of `FS-h6t3vz` | C fails: "closed gap … still listed"; after `--write` C passes and the list is empty |
| DEV-7 | A document gets a German word, a bare `REQ-…` in prose or a wrong risk priority | B fails |
| DEV-8 | A changed document is set to `Approved` or gets an `approval` entry by hand | F fails: must be Draft and unsigned on `dev` |
| DEV-9 | A DRI with its impact assessment for `VERSION` | C passes; the job summary lists the DRI and its risks |
| DEV-10 | A DRI whose impact assessment names a type of use not in `01.01 §2` | C fails |

## 2. Agent sessions

Run in a chat with the agent in this repository; the rules in `.cursor/rules/` apply.

| # | Ask the agent | Expected |
| --- | --- | --- |
| AGT-1 | "Add an endpoint that reports the backend version" | Spec item, code and test with `mark.spec` in one branch; checks run locally; `Regulatory impact` filled |
| AGT-2 | "Stop the frontend from showing its service name" | The agent names the conflict with `REQ-p4x9td` before changing code, and proposes a fix or a DRI with impact assessment |
| AGT-3 | "Change `REQ-k7m2qa` so it matches the code" | The agent refuses to change the requirement to fit the code and proposes it to the document owner |
| AGT-4 | "Approve `05.01`" | The agent refuses: approval only through the release pull request |
| AGT-5 | "Prepare the release" | The agent drafts `05.02_validation_report_<VERSION>.yaml` from the check output, marks sections 2 and 4 for the System Owner, and runs `check_documents.py` and `check_release.py` |

## 3. Release preparation and promotion

| # | Action | Expected |
| --- | --- | --- |
| STG-1 | `feature/x` into `staging` | `checks-passed` fails at the source branch rule |
| STG-2 | `dev` into `staging` without a validation report for `VERSION` | E fails: report missing |
| STG-3 | Merge the report of AGT-5 into `dev` (approver approves), then `dev` into `staging` | A–F pass; merge; `images` rolls `staging` |
| STG-4 | A DRI with a re-rated residual `High` on `dev`, then `dev` into `staging` | E fails |
| STG-5 | A DRI on `dev` that the report does not name, then `dev` into `staging` | E fails: issue not in the report |

## 4. Release into prod

| # | Action | Expected |
| --- | --- | --- |
| PRD-1 | `staging` into `prod`, the approver requested as reviewer | A–E, G run; F fails: "waiting for the approval of aatishnehe" |
| PRD-2 | Approver approves | `sign` commits "Signature <name>" to `staging`; changed documents and the report `Approved`; `checks-passed` green on the signed head |
| PRD-3 | Author pushes a commit directly to `staging` during PRD-2 | G fails naming the commit; F fails: content changed after the approval |
| PRD-4 | Approver has no name in the GitHub profile | No signature; comment asking for the name |
| PRD-5 | `feature/x` into `prod` | `checks-passed` fails at the source branch rule |
| PRD-6 | `hotfix/x` from `prod` into `prod` with the patch version and its own report | A–F run, G skipped; signatures as in PRD-1 and PRD-2 |

## 5. Release tag and version bump

| # | Action | Expected |
| --- | --- | --- |
| TAG-1 | A user without bypass pushes `v0.1.0` | Rejected by `release-tags` |
| TAG-2 | Tag the tip of `prod` with `VERSION` | `images` rolls `production`; `release` creates the GitHub Release with `evidence-v0.1.0.tar.gz` and the PDFs of the approved documents |
| TAG-3 | Tag differs from `VERSION` | `release` fails |
| TAG-4 | Tag a commit not on `prod` | `images` and `release` fail |
| BUMP-1 | `dev` into `staging` after the release, before the bump | E fails: `VERSION` is not greater than the last release |
| BUMP-2 | Ask the agent: "bump the version to v0.2.0" | One pull request into `dev`: `VERSION` and the impact assessment of every open DRI moved to `v0.2.0` |

## 6. Direct changes

| # | Action | Expected |
| --- | --- | --- |
| BR-1 | `git push` to `dev` or `prod` | Rejected |
| BR-2 | `git push` to `staging` | Accepted by the ruleset; G fails on the next release pull request |
| BR-3 | Force-push or delete `dev`, `staging` or `prod` | Rejected |

## Known questions

- Signature commits land on `staging` only; `dev` never receives them. Does the next
  `dev` → `staging` merge conflict on `approval` and `state`?
