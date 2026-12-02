# Test plan

Each scenario lists what to do and what GitHub should do. Record the pull
request, run or push output as evidence.

## Pull requests

| # | Action | Expected |
| --- | --- | --- |
| PR-1 | `feature/x` into `dev`, tests pass | All jobs run; `checks-passed` passes; merge allowed (merge commit only) |
| PR-2 | `feature/x` into `dev`, a test fails | `checks-passed` fails; merge blocked |
| PR-3 | `feature/x` into `test` | `checks-passed` fails at "Source branch allowed for the target"; merge blocked |
| PR-4 | `feature/x` into `prod` | As PR-3 |
| PR-5 | `hotfix/x` into `prod` | All jobs run; `checks-passed` passes; merge allowed |
| PR-6 | Change the base of an open PR-1 from `dev` to `test` | Checks re-run; `checks-passed` fails; merge blocked |
| PR-7 | `dev` into `test` | `backend` and `frontend` skipped; `checks-passed` passes; merge allowed |
| PR-8 | `test` into `prod` | As PR-7 |
| PR-9 | Leave an unresolved review comment on a passing PR | Merge blocked until the thread is resolved |
| PR-10 | Try squash or rebase merge | Not offered |

## Direct changes to protected branches

| # | Action | Expected |
| --- | --- | --- |
| BR-1 | `git push` straight to `dev`, `test` or `prod` | Rejected: changes must go through a pull request |
| BR-2 | `git push --force` to any of them | Rejected |
| BR-3 | Delete any of them | Rejected |

## Deployments

| # | Action | Expected |
| --- | --- | --- |
| DEP-1 | Merge PR-7 (`dev` into `test`) | `images` runs in the `test` environment; log shows "would roll test onto <sha>" |
| DEP-2 | Merge PR-8 (`test` into `prod`) | Nothing runs |
| DEP-3 | On a feature branch, add that branch to the `push` trigger in `images.yml` and push | Jobs fail: the branch is not allowed to deploy to `test` |

## Release tags

| # | Action | Expected |
| --- | --- | --- |
| TAG-1 | User without bypass pushes `v0.0.1` | Rejected by `release-tags` |
| TAG-2 | User with bypass tags the tip of `prod` | `images` runs in `production`; log shows "would roll production onto v0.0.1" |
| TAG-3 | User with bypass tags a commit not on `prod` | "Release tags must point at prod" fails; nothing else runs |
| TAG-4 | Delete or move an existing `v*` tag without bypass | Rejected |
