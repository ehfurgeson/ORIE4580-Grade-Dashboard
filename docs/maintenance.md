# Dashboard Maintenance

This guide explains the dashboard data flow and how to add labs, standards, exams, checkmark kinds, or data sources. For releasing reviewed changes to Ubuntu, see [`deployment.md`](deployment.md).

## 1. How lab checkmarks flow through the system

A lab opportunity has up to two independent facts:

1. A Google Sheet checkbox or the Lab 10 standards list records the staff checkoff.
2. A configured Gradescope assignment records an autograder pass.

An autograded opportunity earns green only when both facts are complete. A declared manual-only opportunity earns green from the Google Sheet alone.

The main files are:

| File | Responsibility |
|---|---|
| `sync/standards.py` | Shared standard IDs and wording |
| [`standards.md`](standards.md) | Reviewed opportunity mappings and import migration rules |
| `sync/checkoff_mappings.py` | Sheet columns, opportunity IDs, labels, explicit manual-only/autograded policy sets, and mapping version |
| `deployment/gradescope.toml.example` | Executable production course and exact autograder contracts |
| `sync/gradescope.py` | Strict Gradescope configuration and submission validation |
| `sync/combined_checkoffs.py` | Merge manual and autograder requirements |
| `sync/completion_cache.py` | Positive-result cache tied to exact contracts and mapping version |
| `static/simple-dashboard.js` | Browser validation and rendering |
| `templates/simple_student_dashboard.html` | Generated student-page shell |
| `tests/` | Mapping, merge, cache, frontend, and deployment behavior |

### 1.1 Lab 4 worked example

The standards are defined in `sync/standards.py`. The Lab 4 Sheet columns, requirement policies, and Gradescope contracts are recorded in [`standards.md`](standards.md#3-green-lab-mappings). The implementation work was:

- Added the S4 and S5 display text and all three exact Sheet headers.
- Added `MANUAL_ONLY_OPPORTUNITY_IDS` and derived the autograded set from it (the policy at that historical release).
- Bumped `LAB_MAPPING_VERSION` from `lab-mapping-v1` to `lab-mapping-v2`.
- Changed the merger, validator, browser, and cache so a manual-only Lab is first-class and cannot accidentally receive an autograder rule or cached autograder evidence.
- Added the two real Gradescope rules to the deployment config, but deliberately added no Q1 rule.
- Updated the dashboard explanation, README, authoritative [`standards.md`](standards.md) mapping tables, and regression tests.
- Validated the current 174-row Sheet and performed a successful live one-student refresh against all 10 configured Lab assignments at that release.

### 1.2 Lab 5 worked example

Lab 5 has three independent manual-only opportunities. `Lab 5 - Q1` maps to S3, `Lab 5 - Q2` maps to S4, and `Lab 5 - Q3` maps to S5. The three opportunities earn green from their Google Sheet checkboxes alone; Lab 5 has no Gradescope portion or autograding. Add the exact columns and stable opportunity IDs to `sync/checkoff_mappings.py`, add all three IDs to `MANUAL_ONLY_OPPORTUNITY_IDS`, and do not add Gradescope assignment rules.

Because the effective mapping changes, increment `LAB_MAPPING_VERSION`. The Gradescope assignment snapshot contract does not change, but the positive completion cache will be rebuilt under the new mapping version during the next full refresh.

### 1.3 Lab 6 worked example

Lab 6 has two independent autograded opportunities. `Lab 6 - Q1` maps to S5 and `Lab 6 - Q2` maps to S6, and Q2 introduces a new standard in the catalog. Both opportunities earn green only when the Google Sheet checkoff and the matching Gradescope autograder are both complete.

The implementation work was:

- Added the S6 display text to `sync/standards.py`.
- Added the two exact Sheet headers, stable opportunity IDs, and header groups to `sync/checkoff_mappings.py`.
- Added `lab6-q1` and `lab6-q2` to `AUTOGRADER_OPPORTUNITY_IDS`; neither is manual-only.
- Bumped `LAB_MAPPING_VERSION` from `lab-mapping-v4` to `lab-mapping-v5`.
- Added the two real Gradescope rules to the deployment config, with the exact assignment IDs, full scores, test counts, and ordered test maxima observed from live submissions.
- Updated the dashboard explanation, README, authoritative [`standards.md`](standards.md) mapping tables, and regression tests.

Because Lab 6 adds autograded assignments, the Gradescope assignment contract changes. The previous private snapshot must be retired before the first refresh, and the positive completion cache is rebuilt under the new mapping version.

### 1.4 Lab 7 manual-only opportunities

`Lab 7 - Q1` maps to S6 (`lab7-q1`), and `Lab 7 - Q2` maps to S7 (`lab7-q2`). Both are manual-only green opportunities. No Gradescope rule or contract change is required. The Lab 7 release used `LAB_MAPPING_VERSION = "lab-mapping-v6"`, so the positive Lab cache is rebuilt; retain the existing Gradescope assignment snapshot.

S7 uses the owner-approved (log-)likelihood and likelihood-maximization description. Its manual checkoff requires at least six total (sub)questions from the Canvas Likelihood Drills; Q1 requires completing the Lab question and asking for a checkoff. The grade formulas now use seven standards (fourteen linked boxes); their constants and rules are unchanged. A newly empty standard can lower the estimated grade.

Before deploying, audit existing Sheet cells in the newly mapped columns as True/False checkboxes. Existing private Exam 2 publication state must be migrated as described in `deployment.md` before refresh; it lacks S7 and may still quarantine the two newly mapped headers. Do not delete it and lose the ON/OFF choice. The migration preserves visibility, adds an empty S7, and removes the now-mapped pending headers without inferring credit. A normal refresh then collects the actual Lab 7 marks.

## 2. Adding a new lab

Mapping v9 adds `Lab 10 - Others`, a space-separated list of S1–S7 standards, alongside the independent `Lab 10 - S8` and `Lab 10 - S9` checkboxes. All Lab 10 checks are manual-only. Keep the existing 13-assignment Gradescope config and snapshot. The positive completion cache rebuilds automatically. Before refreshing, use `scripts.migrate_lab10_publication` to remove these headers from saved pending metadata; it preserves existing marks and visibility and does not infer credit. See [Lab 10 deployment](deployment.md#lab-10-manual-only-checkoffs-and-s89-display).

### 2.1 Collect the facts first

For every green checkmark, record all of the following before editing code:

- Exact Google Sheet column header.
- Display standard ID and authoritative standard wording.
- A stable opportunity ID, such as `lab4-q2`.
- Whether it is manual-only or manual plus autograder.
- Exact Gradescope title and assignment ID when autograded.
- Exact full score, number of autograder tests, and ordered maximum score of each test.

Never guess a standard, assignment ID, or autograder contract. The pipeline intentionally fails closed when one changes.

Put new or revised standard wording in `sync/standards.py`. Record the approved opportunity mapping, policy, and contract in [`standards.md`](standards.md) first. That reviewed document is the opportunity-mapping authority.

### Quarantining new Sheet columns

Staff may add a valid Sheet column before its code mapping is ready. The next refresh quarantines the header in `unmapped_columns` and shows it under **Pending Sheet mappings**. A quarantined column has no standard, opportunity ID, or Gradescope policy. It cannot earn a checkmark or affect totals and allocation. The importer neither interprets nor publishes its raw cell values. Invalid headers and malformed values in already mapped columns still stop publication.

Before activating a quarantined column, course staff must complete a mapping audit:

1. Confirm the exact header, display label, stable opportunity ID, and standard against the handout and this document.
2. Audit and backfill every existing cell in the column so each value is a valid checkbox value.
3. Classify the opportunity explicitly in exactly one policy set: `MANUAL_ONLY_OPPORTUNITY_IDS` or `AUTOGRADER_OPPORTUNITY_IDS`. Never infer the standard or policy from the header.
4. For a manual-only opportunity, add no Gradescope rule. For an autograded opportunity, add and verify the exact Gradescope assignment contract.
5. Add the reviewed mapping and increment `LAB_MAPPING_VERSION`, then update tests and deploy through the normal release process.

The unknown column alone does not require a mapping-version bump or Gradescope change. Its later activation is an effective mapping change and does require the normal mapping-version bump. Bump a Gradescope `contract_version` only when an autograded assignment contract is added or changed. Do not retire a Gradescope snapshot merely because an unknown or manual-only column appeared.

### 2.2 Update the source mapping

Mirror the approved mapping from `standards.md` into `sync/checkoff_mappings.py`:

1. Add new standards to `sync/standards.py` only; mappings use their S IDs directly.
2. Add each exact Sheet header to `COLUMN_MAPPINGS`.
3. Use the same opportunity ID for multiple Sheet columns that jointly form one checkmark.
4. Add each opportunity's exact allowed header set (or reviewed alternative sets) to `OPPORTUNITY_HEADER_GROUPS`; omitting one header from a grouped opportunity must fail closed.
5. Add each opportunity ID to exactly one of `MANUAL_ONLY_OPPORTUNITY_IDS` or `AUTOGRADER_OPPORTUNITY_IDS`.
6. Add a Gradescope rule only for IDs in `AUTOGRADER_OPPORTUNITY_IDS`.
7. Increment `LAB_MAPPING_VERSION` when the effective mapping changes; quarantine alone is not a mapping change.

Example shapes:

```python
COLUMN_MAPPINGS = {
    # One checkbox, no autograder.
    "Lab 5 - Q1": ("S3", "lab5-q1", "Lab 5 · Q1"),

    # One checkbox plus one configured Gradescope assignment.
    "Lab 6 - Q1": ("S5", "lab6-q1", "Lab 6 · Q1"),

    # Several checkboxes jointly produce one opportunity.
    "Lab 3 - Q2.1": ("S3", "lab3-q2", "Lab 3 · Q2.1–2.4"),
    "Lab 3 - Q2.2": ("S3", "lab3-q2", "Lab 3 · Q2.1–2.4"),
}

OPPORTUNITY_HEADER_GROUPS = {
    "lab5-q1": (frozenset({"Lab 5 - Q1"}),),
    "lab6-q1": (frozenset({"Lab 6 - Q1"}),),
    "lab3-q2": (frozenset({"Lab 3 - Q2.1", "Lab 3 - Q2.2"}),),
}
MANUAL_ONLY_OPPORTUNITY_IDS = frozenset({"lab5-q1"})
AUTOGRADER_OPPORTUNITY_IDS = frozenset({"lab6-q1", "lab3-q2"})
```

All grouped Sheet columns must be complete before their single manual requirement is complete.

### 2.3 Configure each autograded opportunity

Add one block to `deployment/gradescope.toml.example`. Do not add a block for a manual-only opportunity.

```toml
[assignments."GRADESCOPE_ASSIGNMENT_ID"]
opportunity_id = "lab6-q1"
contract_version = "lab6-q1-v1"
expected_score = "2"
expected_test_count = 2
expected_test_maxima = ["1", "1"]
title_mapping_override = false
seal_when_closed = false
```

The Gradescope title should follow `Lab N, QN` or `Lab N, QN-N`. Keep `title_mapping_override = false` unless a reviewed legacy title cannot follow that convention.

Bump `contract_version` whenever the assignment's test contract changes. Update the expected score, count, and maxima at the same time. A version change prevents stale pass evidence from being treated as proof under a different contract.

### 2.4 Update tests and documentation

At minimum:

- Add the new Sheet mapping to `tests/test_simple_checkoffs.py`.
- Test manual-only and two-source behavior in `tests/test_combined_checkoffs.py`.
- Test title/config behavior in `tests/test_gradescope.py`.
- Test cache eligibility in `tests/test_completion_cache.py`.
- Confirm the opportunity mapping still matches [`standards.md`](standards.md) and references IDs in the shared catalog.
- Update user-facing copy only if the requirement types or policy changed.

Run the complete preflight checks in [`deployment.md`](deployment.md#21-before-connecting-to-ubuntu). Then perform a one-student live preview before production:

```sh
rm -rf generated/combined-env-preview
.venv/bin/python -m scripts.refresh_combined_dashboard \
  imports/gradescope/config.toml \
  generated/combined-env-preview/students \
  generated/combined-env-state.json \
  --worksheet-id 41104109 \
  --spreadsheet-id 1e_5BQpysMUWfKrNw4MS7qg--2TySAno8rCBmuKapiME \
  --disable-completion-cache \
  --copy-assets-to generated/combined-env-preview
```

The selected canary comes from `GRADESCOPE_TEST_STUDENT_EMAIL` in the ignored `.env` file.

### 2.5 Seal a closed assignment

Once Gradescope reports that an assignment no longer accepts submissions, no new
evidence can appear for it. The refresh can then run **one final full check**,
record the terminal result for every roster member, and serve that record on
every later run without reading Gradescope again.

Sealing is opt-in per assignment:

```toml
[assignments."8532407"]
opportunity_id = "lab1-q1-2"
# ...
seal_when_closed = true
```

Behavior once enabled:

- Each run reads the course assignment table once and checks
  `submission_window.accepting_submissions`. The installed `gradescope_tool`
  dataclass drops that field, so `PrivateWebGradescopeSource.assignment_closure()`
  reads it from the same page the client already requests.
- The first run that observes the assignment closed performs a **normal full
  read** of every roster member, then stores the result in
  `cache["sealed_assignments"]`, keyed by the same contract fingerprint the Lab
  cache already uses.
- Later runs serve those results directly: **zero** Gradescope submission reads
  and no closure probe at all for that assignment.
- A sealed assignment skips the per-run contract canary, because sealing is the
  stronger guarantee.
- `seal_recheck_hours` (default 24) bounds staleness. Once a seal is older than
  that, the next run re-reads every member once and refreshes the table, so an
  assignment a TA reopens is noticed instead of being served stale forever.

A seal is **invalidate-on-drift**: if the assignment contract changes (score,
test count, maxima, or `contract_version`), the fingerprint no longer matches, the
seal is discarded, and the run falls back to a full read. A changed contract can
never inherit results graded under the old one.

Two deliberate fail-closed rules:

- If a roster member is absent from a sealed table, the run **aborts** rather
  than guessing. Late-joining students therefore need one `seal_when_closed = false`
  run (or a cleared seal) before re-enabling.
- Sealing is off by default so nothing changes silently. Enable it per
  assignment after a successful manual run.

To verify a seal before trusting it, compare it against a forced full
revalidation, the same pattern the Lab cache already uses:

```sh
sudo systemctl start --no-block orie4580-checkoffs.service
sudo journalctl -u orie4580-checkoffs.service -f | grep -i sealed
```

The refresh logs `active`, `newly sealed`, `invalidated`, and `recheck reads`
counts on every run.

### 2.6 Exams: add them only after the rubric is final

Exam sealing is intentionally not supported. Instead, keep the existing two-part
rule:

- An exam is **not** added to `gradescope.toml` until its rubric is finalized.
- If it must be present earlier, set `rubric_finalized = false`.

Both are safe. `rubric_finalized` is part of the Exam contract fingerprint, and
`_apply_positive_cache` reuses a cached completion only when
`rule.rubric_finalized` is true, so an unfinalized exam carries nothing forward.
Flipping the flag to `true` changes the fingerprint and retires anything recorded
under the draft rubric. Until then the exam import soft-fails to `not_graded`
and Lab publication continues.

## 3. Adding or changing an exam

Exam 1 is more specialized than labs. Its mapping is currently explicit in `sync/gradescope_exam.py`, and `sync/gradescope.py` currently validates the finalized six-question Exam 1 contract. A second exam is therefore a code change, not only a TOML addition.

For an Exam 1 mapping change:

1. Update the authoritative exam mapping and earning rule in [`standards.md`](standards.md).
2. Mirror it in `EXAM_OPPORTUNITIES` in `sync/gradescope_exam.py`.
3. Set each opportunity ID, question number, standard ID, label, and kind (`purple` or `shiny_purple`).
4. Increment `EXAM_MAPPING_VERSION`.
5. Update `[exam]` in `deployment/gradescope.toml.example` with the exact assignment ID, human-readable title, rubric version, question count, question maximum, and threshold.
6. Increment `rubric_version` whenever the rubric or earning rule changes.
7. Update `tests/test_gradescope_exam.py`, cache tests, and combined-record tests, then confirm the executable mapping matches `standards.md`.

For Exam 2 or a different exam format, first generalize the singular `[exam]` config and `EXAM_OPPORTUNITIES` model into a list of versioned exam rules. Do not copy Exam 1 and silently reuse its IDs or six-question assumptions. Preserve these properties:

- Raw scores are never written to student dashboard JSON.
- Each question maps explicitly to one catalog standard.
- Purple versus shiny-purple is explicit.
- Threshold comparison is explicit, including equality behavior.
- Rubric drift invalidates cached evidence.
- Optional exam failure remains isolated from strict Lab publication unless course policy intentionally changes.

## 4. Adding another source or checkmark kind

A new source or a new checkmark kind requires a schema change rather than a mapping-only edit. Update, in order:

1. The normalized source adapter and its strict validator.
2. The combined record schema and server-side validation.
3. The browser validator and renderer.
4. Cache policy and versioning, if positive evidence is reusable.
5. Fixtures and end-to-end tests.
6. User-facing legend and explanatory copy.
7. Deployment credentials and systemd sandbox permissions, if the source needs them.

Do not expose raw grades, free-form grader output, credentials, submission IDs, or student emails in generated JSON or logs.

## 5. In-progress autograders

The private Gradescope reader recognizes `processing`, `pending`, `queued`, and
`autograder_task_started` as in-progress submission states. It re-fetches only
that submission every 60 seconds, up to 15 times, then resumes the existing
crawl. Polling uses the same guarded transport and request budget as other reads.
Partial or stale results on an in-progress submission cannot earn credit.

After the polling limit, that submission remains `pending`; the reader continues
through older submissions, so a historical full pass can still earn credit.
Pending results are not cached as passes or sealed as final results. A later
scheduled refresh checks them again. Unknown statuses, malformed completed
results, and exhausted transport budgets still fail closed. Polling messages
contain no student or submission identifiers.

The constants `AUTOGRADER_POLL_INTERVAL_SECONDS` and `AUTOGRADER_MAX_POLLS` in
`sync/gradescope.py` define this policy. The existing systemd two-hour service
limit still applies to the whole refresh, including all polling waits.

## 6. Maintenance checklist

- [ ] Authoritative mapping and wording recorded.
- [ ] Pending Sheet mappings reviewed; raw unknown cell values were not published.
- [ ] New Sheet headers and all existing cells audited before mapping activation.
- [ ] Manual-only versus autograded policy explicit.
- [ ] Gradescope IDs and contracts observed, not guessed.
- [ ] Mapping and rubric/contract versions bumped where required.
- [ ] Full tests, JavaScript syntax check, Zola check, and `git diff --check` pass.
- [ ] One-student live preview validates.
- [ ] Changes are ready for the process in [`deployment.md`](deployment.md).

## 7. Lab 8 and Lab 9 activation

Lab 8 Q1 is manual-only S8. Lab 9 Q1 is autograded S7; Lab 9 Q2 is manual-only S9. The exact Sheet columns and all 174 rows were audited on November 12, 2026 with valid True/False values. `Lab 9, Q1` is Gradescope `9030150`, 3 points, three tests with ordered maxima `[1, 1, 1]`, verified from three processed submissions. See `standards.md` for the approved requirements.

This release adds S8 and S9 with the handout wording, advances `LAB_MAPPING_VERSION` to `lab-mapping-v7`, and adds only `lab9-q1-v1` to the Gradescope allowlist (13 assignments). Existing assignment contract versions stay unchanged. Retire the old private Lab snapshot because the assignment set changes; the positive completion cache rebuilds automatically. Migrate private S1–S7 publication state with `scripts.migrate_lab89_publication` before refresh, preserving exam visibility settings. It adds empty S8/S9 and removes only the three newly mapped pending headers, without inventing credit. Current records use nine standards and eighteen linked boxes with unchanged grading rules. Follow [the release procedure](deployment.md#lab-8-and-lab-9-activation).
