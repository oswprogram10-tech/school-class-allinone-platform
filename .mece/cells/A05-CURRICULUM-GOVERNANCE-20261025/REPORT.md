# A05-CURRICULUM-GOVERNANCE-20261025 report

Status: **blocked**. Official curriculum content loading was not implemented and no
official text was imported, stored, or cited. No code, schema, route, or test was
changed in this cell. Not committed or deployed.

## 1. Result

A05 cannot be completed honestly with the information and authority available in
this workspace. The product already has a reviewed-import contract with source,
license, edition, hash, and status metadata, but it does not have:

- an approved official Korean curriculum source/edition;
- reuse or display permission for the official text;
- an authorized reviewer role or approval evidence;
- an errata/edition retirement process.

Importing content now would either fabricate official provenance or create a
compliance risk. The cell is therefore recorded as blocked rather than marked
complete, and no placeholder "official" data was added.

## 2. What exists today

### 2.1 Import contract

`서버/essay_curriculum.py` accepts only `think-grow-curriculum/v1` packages with:

- `release.title`, `release.edition`;
- `release.source_title`, HTTPS `release.source_url`;
- `release.source_file_sha256`;
- `release.license_name`, HTTPS `release.license_url`;
- `release.review_note`;
- 1–500 standards, each with code, body, subject, grade band, content area, and
  source location;
- a 180 KB package cap and duplicate-code rejection within one release.

The preview returns a hash and requires explicit acknowledgement before import.
The notice states that the app does not automatically certify official status.

### 2.2 Governance metadata

`서버/essay_stage2.py` and `cloud/curriculum_data.py` accept and normalize:

| Field | Allowed values | Default |
| --- | --- | --- |
| `review_status` | `official_approved`, `reviewed`, `unverified` | `reviewed` |
| `license_status` | `verified`, `unverified`, `custom` | `unverified` |
| `errata_status` | `errata_checked`, `pending_check`, `not_applicable` | `pending_check` |

Unknown values fall back to the conservative default. These fields describe a
teacher's recorded check; they are not an independent official certification.

### 2.3 Existing use

- Releases and standards are owner-scoped and teacher-only.
- Archived releases are excluded from normal search.
- Problem learning specs may reference only the teacher's own, non-archived
  standards whose subject matches the problem.
- A06 evidence aggregation reads only stored standard snapshots; A07 shows stored
  `unit`/`explanation`, not an official curriculum claim.

## 3. Why this is blocked

1. **Source selection.** No decision names the official source, edition, or file
   hash that the product may use. The existing fields can record a decision but
   cannot make one.
2. **Licensing.** No written reuse/display permission is available. The manifest
   can state a license, but a teacher-entered license name is not proof of
   permission.
3. **Reviewer authority.** `official_approved` can currently be supplied in an
   import payload. Without an authorized reviewer role and stored approval
   evidence, allowing that label would overstate official status. The field is
   documented as a recorded check, not a certification.
4. **Edition/errata governance.** There is no owner or cadence for errata review,
   no rule for retiring a superseded edition, and no migration policy for problems
   aligned to the old edition.

## 4. Decisions needed

| Decision | Owner needed | Blocks |
| --- | --- | --- |
| Approved source, edition, URL, file hash | School/product curriculum owner | Any official import |
| License/permission scope (store, display, excerpt, derive) | Rights holder and school | Official content display |
| Authorized reviewer identity and evidence | School administrator | `official_approved` |
| Errata owner, cadence, superseded-edition policy | Curriculum owner | Long-term correctness |

Until these are recorded, the correct product behaviour is to keep using
teacher-reviewed, self-entered standards with explicit source and license fields,
and to avoid any "official" claim.

## 5. What was deliberately not done

- No official curriculum file was downloaded, scraped, transcribed, or bundled.
- No sample or placeholder standards were inserted.
- No `official_approved` release was created.
- No automatic reviewer identity, license verification, or errata check was
  simulated.
- No schema change, endpoint, dependency, commit, push, merge, or deploy.
- No production data or real account was used.

## 6. Verification

No new behaviour was implemented, so no new test was added. The existing contract
is covered by the synthetic curriculum tests, including the W07 status-hardening
case in `tests/test_essay_stage2.py`. Those tests assert that the status fields are
accepted, normalized, and defaulted conservatively; they do **not** prove official
source authenticity or licensing.

## 7. Follow-up that is independent of the blockers

These can be done later without importing official content, if the user wants:

- surface `review_status` / `license_status` / `errata_status` in the teacher
  curriculum catalog and problem-alignment screens;
- require an explicit acknowledgement before any release is labelled
  `official_approved`, and keep that label unavailable until a reviewer role
  exists;
- add a governance checklist to the preview that names the missing decisions;
- add an operator report of releases whose errata check is pending.

They were not implemented in this cell to keep A05's blocked status unambiguous.

## 8. Implementation update — governance enforcement (2026-10-25)

The follow-ups above that do **not** require official content are now
implemented. Official content import remains blocked.

### 8.1 Status is displayed, never implied

`학생용_프로그램/essay-curriculum.js` adds `curriculumStatusText()` and
`curriculumStatusWarning()` and renders a `자료 상태:` line in the import
preview, the imported-release catalog, curriculum search, and the
learning-specification search. The line names the recorded review, license and
errata state and explicitly says the app has not certified the release as
official. Unverified standards hide the link button and explain that they
cannot be linked into a problem or achievement analysis.
`학생용_프로그램/essay.css` adds `.curriculum-status` / `.is-warning`.

### 8.2 `official_approved` is untrusted and normalized

| File | Change |
| --- | --- |
| `서버/essay_stage2.py` | `curriculum_package()` maps `official_approved` → `reviewed`; unknown values fall back to `reviewed`. |
| `cloud/curriculum_data.py` | same normalization for the Firestore path. |
| `서버/essay_curriculum.py` | `save_learning_spec()` rejects `review_status='unverified'` with 409; `require_learning_review()` re-reads the release document at publish time and rejects unverified; `learning_analysis()` drops unverified standards from `standards_progress`. |
| `cloud/assessment_data.py` | `save_problem()` rejects an unverified standard (`CURRICULUM_STANDARD_UNVERIFIED`); `_require_learning_review()` rejects an unverified release (`CURRICULUM_RELEASE_UNVERIFIED`). |
| `cloud/ai_authoring.py` | `_verify_and_load_standards()` rejects unverified releases (`RELEASE_UNVERIFIED`). |
| `cloud/learning_extensions.py` | `release_is_active()` excludes unverified releases from `learning-analysis`. |

### 8.3 Policy decisions recorded

- `review_status='unverified'` is a **hard block** for linking, publishing and
  achievement analysis, because unreviewed material must not look official or
  enter growth statistics.
- `license_status` and `errata_status` stay **warnings, not blockers**. The app
  cannot verify a licence, and hard-blocking them would make the existing
  synthetic fixtures unusable. A real rollout still needs a licensing decision.
- An `official_approved` label stays unavailable: there is no authenticated
  reviewer role, no approved source hash, and no errata/edition-retirement
  policy, so no client value can create that state.

### 8.4 Verification

- `python -B -m unittest discover -s tests -p test_essay_curriculum.py`:
  **12 OK**, including the new local A05 case (official claim normalized,
  unverified standard refused at link time, excluded from `standards_progress`
  and `student_evidence`, and refused again at publish time).
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **57 OK**, including the new cloud A05 case (normalization, link refusal,
  analysis exclusion, publish refusal) and the A16 bundle case.
- Regression: `test_essay_stage2.py` 27 OK, `test_essay_extensions.py` 28 OK,
  `test_firebase_backup.py` 43 OK, `test_firebase_backup_consistency.py` 24 OK.

### 8.5 Incident — test-file corruption and recovery

While adding the A05 cloud test, a PowerShell
`Get-Content -Raw | Set-Content -NoNewline` rewrite of
`tests/test_firebase_learning_extensions.py` replaced 628 Korean characters with
`U+FFFD`. The file was rebuilt by replaying the 31 recorded `edit`/`write` tool
calls made since `HEAD` (read back from the OpenCode session database) and
re-inserting one 3-line helper that had been added outside the recorded log.

Verified after recovery: 3206 lines, **0** `U+FFFD`, 2057 Hangul characters,
`git diff --stat` = **1404 insertions / 0 deletions** against `HEAD`, and the
full suite passes. A repo-wide scan of `.py/.js/.css/.html/.json/.md/.txt`
found **no other file** containing `U+FFFD`.

Operational rule: never rewrite Korean source files with PowerShell
`Get-Content` / `Set-Content` / `Add-Content`; use the file edit/write tools.

## 9. Teacher responsibility warning (2026-10-25)

The teacher curriculum catalog and the file preview now show a warning that the
teacher must prepare the curriculum file and is fully responsible for checking
its original source, current edition, accuracy, usage rights, registration, and
classroom use. The notice also says the app does not certify official status,
accuracy, or usage rights. Before saving, the teacher must separately confirm
the existing source/content/license review and the new responsibility statement.
The save button remains disabled until both boxes are checked.

Verification: `node --check 학생용_프로그램/essay-curriculum.js` passed and
`node --test tests/test_essay_browser.js` passed **31/31**, including the new
warning and acknowledgement-gate case. `tests/run_curriculum_browser.js` could
not run because Playwright is not installed in this checkout; no dependency was
installed. No deployment or production check was performed.

