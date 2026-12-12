# Branch protection and repository visibility: findings and a proposal for the owner (6 December 2026)

Nothing here was changed. The token this development environment uses cannot read or write branch protection
(`GET /repos/.../branches/main/protection` answers 403 "Resource not accessible by integration"), cannot start a
workflow by hand (`POST .../actions/workflows/soak.yml/dispatches`, 403), and may not change the repository's visibility
without the owner's explicit approval. The owner makes these changes in the repository's Settings.

## Findings

| What | As read on 6 December 2026 | Source |
| --- | --- | --- |
| Visibility | **public** (`private: false`), as the owner chose on 26 November 2026 (`PUBLIC_REPOSITORY.md` records that day's check: no credential, no raw dataset in history) | `GET /repos/Praveenkumar101508/ira-care` |
| Rulesets | none (`GET .../rulesets` is an empty list) | the same API |
| Classic branch protection on `main` | unreadable from here (403); its state is unknown to the development side | the same API |
| Merges | every pull request of this programme was squash-merged by the development token through the REST API after reading its check runs; nothing enforced that | `scripts`, this programme's reports |
| `delete_branch_on_merge` | off; 30 merged feature and docs branches remain on GitHub (`docs/ira-…`, `feat/ira-…`), plus `fix/ira-call-rule-anchor` noted on 4 December | `GET .../branches` |
| Merged with a failed job | #221: the `dataset-provenance` job failed (figshare's answer had no licence field) and the pull request was merged | `actions/runs/47213257577` |
| Secrets | the secret scan (gitleaks) runs on every pull request and has found nothing; `IRA_WATCH_TEST_DASHBOARD_PASSWORD` is a repository secret the owner created; no value appears in the repository | `.github/workflows/test.yml` |

## What the public repository exposes, and what it does not

- Exposed: all code, documents, evidence files, the synthetic conversation dataset, model cards and the frozen
  evaluation sets. The repository was built for this; `scripts/ci/check_staged_files.py` refuses raw datasets, archives
  and processed arrays, and the licence register (`docs/datasets/LICENCES.md`) governs what research data may be used.
- Not exposed: dataset archives (never committed), adapters (kept in a private Kaggle kernel's output; only checksums
  are committed), the test dashboard password, provider keys. SisFall is the owner's **private** Kaggle dataset.
- Risk to weigh: a public repository can be forked at any time, and the IRA CARE identity, the authorship record and the
  "not clinically validated" statements travel with it. Making it private later does not withdraw earlier forks.

## Proposal (owner's decision; nothing applied)

1. **Visibility stays the owner's recorded choice** (public since 26 November 2026, `PUBLIC_REPOSITORY.md`). The audit
   of 6 December confirms it is public and changes nothing; if the owner ever wants it private, they make the change and
   record the date, knowing earlier forks are not withdrawn. The development side never changes it.
2. **A ruleset on `main`** (Settings, Rules, Rulesets): require a pull request; require these status checks to pass
   before merging, by name: `Backend lint`, `Backend unit tests`, `Backend database tests`, `Readiness tells the
   truth`, `Secret scan (gitleaks)`, `Container images build`, and the component jobs when they run (`Watch app`,
   `Family app (Expo)`, `Family app Android build`, `Carer dashboard (Next.js)`); block force pushes; block deletion.
   With that, a merge like #221's cannot happen again, and the "never merge with failed applicable mandatory checks"
   rule is the platform's, not the operator's.
3. **Turn on `delete_branch_on_merge`**, and delete the merged branches listed by `GET .../branches` once; the
   development token cannot delete branches.
4. **Keep the development token as it is**: it can open and merge pull requests but cannot bypass rules it does not
   see, start workflows, or change settings. Workflow dispatch for the manual workflows (`soak.yml`, the device test
   server, the deployment guide) stays the owner's action in the Actions tab.
5. **Report CI results as four counts** in every closure record: passed, failed, skipped, cancelled. "Green" is not a
   count.

## Record of the attempts made on 6 December 2026

```
POST /repos/Praveenkumar101508/ira-care/actions/workflows/soak.yml/dispatches  ->  403 Resource not accessible by integration
GET  /repos/Praveenkumar101508/ira-care/branches/main/protection                ->  403 Resource not accessible by integration
GET  /repos/Praveenkumar101508/ira-care/rulesets                                ->  []
GET  /repos/Praveenkumar101508/ira-care                                         ->  visibility public, delete_branch_on_merge false
GET  /repos/Praveenkumar101508/ira-care/actions/workflows/soak.yml/runs         ->  total_count 0
```

## Addendum, 12 December 2026: the safety gate (safety audit R7, D-165)

Still nothing applied from here; the token cannot read or write rulesets (403 on 12 December as on 6 December),
and `POST .../actions/runs/{id}/rerun-failed-jobs` and `.../jobs/{id}/rerun` answer 403 too, so a job that failed
on the runner's side (the deployment guide binding port 443, run 48971929879) can only be re-run from the Actions
tab. Two things are now in the repository for the ruleset to require:

1. `.github/CODEOWNERS` names the owner for every safety path (the care modules on the alert chain, the schema,
   the watch's check-in, outbox, sensors and service code, sign-in, deployment, the workflows and the file itself).
   In the ruleset: **Require a pull request before merging** with **Require review from Code Owners**.
2. The `Safety tests` job in `.github/workflows/test.yml` runs exactly the safety suites on every pull request and
   has no `needs` or `if`, so it cannot be skipped by the change detector. In the ruleset: add **`Safety tests`**
   to the required status checks named in proposal item 2.

`tests/readiness/test_safety_gate.py` fails the build when CODEOWNERS names a path that is gone, when a safety suite
is missing or the job's list and the test's list disagree, or when `CONTRIBUTING.md` stops saying what the gate is.

