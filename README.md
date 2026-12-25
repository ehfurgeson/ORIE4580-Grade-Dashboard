# ORIE 4580 Grade Dashboard

`Lab 10 - Others` awards a green check for each distinct standard in a space-separated list such as `S1 S3 S7`. Leave it blank for none. S8 and S9 have separate manual checkboxes. The student dashboard pools marks for both standards into one S8/9 row with two shared linked boxes. To update the display from existing data, follow [Rebuild presentation from saved data](docs/deployment.md#rebuild-presentation-from-saved-data). To activate Lab 10 checkoffs, follow [Lab 10 deployment](docs/deployment.md#lab-10-manual-only-checkoffs-and-s89-display).

For local exam review publishing, see [the pull setup and permissions guide](docs/examiner-publication.md).

A small Zola frontend and Python publishing pipeline for the Fall 2026 standards-based grade dashboard. The UI allocates green, purple, and shiny-purple checkmarks to the syllabus checkbox system and shows the first currently satisfied grading threshold.

> **Deployment status:** the combined Google Sheets + Gradescope + Exam 1 pipeline passed a class-scale staging refresh for 174 unique NetIDs and all generated schema-v4 records validated. Deploy one manual Ubuntu refresh and pass the owner/cross-user/explicit-staff Shibboleth authorization matrix before enabling the production timer.

See [`docs/deployment.md`](docs/deployment.md) for the shortest safe Ubuntu release procedure. See [`docs/maintenance.md`](docs/maintenance.md) for adding labs, exams, checkmark kinds, or data sources. [`sync/standards.py`](sync/standards.py) is the shared standards catalog; [`docs/standards.md`](docs/standards.md) records the opportunity mappings and import migration rules.

## Requirements

- Python 3.11 or newer
- Node.js (for JavaScript syntax and DOM regression checks)
- [Zola](https://www.getzola.org/) 0.23

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
node --check static/simple-dashboard.js
node tests/simple-dashboard-dom.test.js
zola check
```

## Local demo

The `static/students/` tree is ignored because anything under `static/` is copied into the public build. Use only the fake fixture there during local development:

```sh
mkdir -p static/students/me
cp fixtures/grades.json static/students/me/grades.json
zola serve
```

Remove it before a production build:

```sh
rm -rf static/students
zola build
```

The browser requests the relative URL `students/me/grades.json`, so local and staging builds do not contact the production site.

## Standalone grade calculator

Serve `static/` and visit `/grade_calculator/`. The calculator loads shared
checkmark and navigation assets and needs no student data or build. Select
4580/5580 for eight pairs of linked boxes (S8 and S9 share one pair) or 5581
for S1–S5. The calculator highlights the first matching row of the final
cutoffs, including alternatives through B− for 4580/5580 and A− for 5581.
Each alternative stands alone. Switching courses keeps typed counts in memory
and ignores inactive rows. Reset clears all counts. The result is a scenario,
and no official grades are loaded. Run `node tests/grade_calculator.test.js`
to compare with the Python allocation and final thresholds (requires Python 3).

## Data model and grading rules

`fixtures/grades.json` is the canonical example. `fixtures/ehf38-grades.fake.json` is clearly labeled fake data for the first authenticated server test. Each record contains:

- `course`: `ORIE 4580`, `ORIE 5580`, or `ORIE 5581`.
- `standards`: all currently defined standards (S1–S9) for 4580/5580, or an evaluated subset for 5581.
- `kind`: `green` for a lab, `purple` for an exam/exam-like opportunity, or `shiny_purple` for a challenging purple problem.
- `status`: `complete`, `incomplete`, `not_graded`, or `excused`.

Only `complete` earns a checkmark. For each standard, two linked boxes are filled in priority order: purple, shiny purple, then green. Extra ordinary purple and green checkmarks do not count. Every shiny purple not selected for a linked box fills an unlimited shiny box. A shiny purple counts in the purple and shiny totals whether it occupies a linked or shiny box, but it occupies only one box. Missing is the number of empty standard-linked boxes.

The grade calculation checks A+ through C in order. Every threshold is interpreted as “at least,” except missing is “at most.” In particular, A+ requires `floor(2n)` purple and `n - 1` shiny purple; A requires `floor(1.5n)` purple and one shiny purple. The displayed result is an estimate, not an official grade, and the syllabus says conditions may be made easier.

Validate and atomically replace each generated JSON file with:

```sh
python -m scripts.sync_grades records.json generated/students
```

The command validates and serializes the whole input batch before it writes. A machine-level I/O failure can still leave a mixed-version batch, so publish from a staged release rather than treating this command as a transactional deployment.

### Google Sheets adapter

`sync.google_sheets.rows_to_records` accepts one standard per row. The required columns are `updated_at`, `course`, `student_id`, `student_name`, and `standard_id` (a current S1–S9 ID). Rows with an opportunity also use `opportunity_id`, `opportunity_label`, `source`, `kind`, and `status`. Use additional rows when one standard has multiple opportunities; a standard with no opportunity still needs one row with the opportunity columns empty.

Test the complete CSV-export path with fake data:

```sh
rm -rf generated/google-sheet-test
python -m scripts.import_google_sheet_csv \
  fixtures/google-sheet.fake.csv \
  generated/google-sheet-test
```

For a real manual export, save the private file under the ignored `imports/` directory and generate only into the ignored `generated/` directory. Never commit either directory. The live API client uses only the `spreadsheets.readonly` OAuth scope. Copy `.env.example` to the ignored `.env`, set `GOOGLE_APPLICATION_CREDENTIALS` to the service-account JSON's absolute path, set `GOOGLE_SHEET_ID`, enable the Google Sheets API in that credential's Cloud project, and share the sheet with the service-account email as Viewer. Then run:

```sh
rm -rf generated/google-api-test
python -m scripts.import_google_sheet_api generated/google-api-test
```

The client discovers the worksheet title from worksheet ID `0`, never logs cell values, sends the rows through the same adapter and validation, and writes only under the ignored output directory.

### Local Gradescope adapter

A read-only, local-only adapter is implemented in `sync/gradescope.py` and `scripts/import_gradescope.py`. It uses pinned `gradescope-tool==0.1.4` to authenticate to Gradescope's unofficial private web interface, then validates the structured `AssignmentSubmissionViewer` properties for every current and historical submission. It does not use free-form autograder output or the package's broken `scores.csv` parser.

Copy `deployment/gradescope.toml.example` to an ignored path such as `imports/gradescope/config.toml`, then configure an explicit course allowlist and one assignment rule per autograded checkmark opportunity. Manual-only opportunities, including Lab 4 Q1 and all Lab 5 questions, must not have a Gradescope rule. Every rule contains a contract version, expected full score, exact test count, and exact ordered test-maxima vector. The role allowlists and roster minimum must also be confirmed from a live structural probe; the observed student role is `"0"`. Credentials stay in the ignored `.env` file:

```dotenv
GRADESCOPE_EMAIL=staff-account@example.edu
GRADESCOPE_PASSWORD=use-a-secret-store-in-production
```

Run one local canary first. Canary mode requires `--no-carry-forward` and a new output path so it cannot replace a full snapshot:

```sh
python -m scripts.import_gradescope \
  imports/gradescope/config.toml \
  generated/gradescope-canary.json \
  --student-netid abc123 \
  --no-carry-forward
```

The normalized output contains only NetIDs, opportunity IDs, statuses, aggregate submission counts, and minimal pass-evidence provenance. It does not retain emails, member/submission IDs, HTML, source files, scores, cookies, CSRF tokens, or autograder output. A student passes an opportunity only when one individual current or historical submission is processed, has no autograder error, has the configured test count and score contract, and earns full credit on every required test. Tests from different submissions are never combined.

Normal repeated runs should omit `--no-carry-forward`. A prior verified pass is then preserved when the course and assignment contract are unchanged, protecting the “ever passed” rule from later private-history truncation. A changed contract aborts and requires an explicit migration. The adapter enforces timeouts, bounded GET retries, request pacing, request/response/roster/history limits, same-origin redirects, strict schema checks, mode-600 atomic output, and last-known-good preservation on failure.

### Local combined dashboard canary

Schema version 6 combines the normalized Gradescope snapshot with the existing Google Sheet opportunities and any available Exam marks. Autograded opportunities display two independent requirements: **Manual checkoff** and **Autograder**, and require both to complete. Lab 4 Q1 and all Lab 5 questions are manual-only: their green checkmarks depend on the recorded checkoffs and do not display or require an autograder.

Gradescope Lab titles are mapped by the reviewed convention `Lab N, QN` or `Lab N, QN-N`. In particular, `Lab 1, Q1-2` maps to the one `lab1-q1-2` opportunity that aggregates the three sheet columns `Lab 1 - Q1.3`, `Lab 1 - Q2.3`, and `Lab 1 - Q2.4`. Other recognized titles map one-to-one. Non-Lab assignments are ignored because they are not allowlisted. Malformed, unknown, duplicate, or conflicting Lab mappings fail closed. A reviewed config can set `title_mapping_override = true` as an explicit fallback; there is no fuzzy matching.

The deployment-path refresh command can build a one-student local preview directly. By default it derives the canary NetID from `GRADESCOPE_TEST_STUDENT_EMAIL` in `.env`:

```sh
rm -rf generated/combined-env-preview
python -m scripts.refresh_combined_dashboard \
  imports/gradescope/config.toml \
  generated/combined-env-preview/students \
  generated/combined-env-state.json \
  --worksheet-id 41104109 \
  --spreadsheet-id 1e_5BQpysMUWfKrNw4MS7qg--2TySAno8rCBmuKapiME \
  --disable-completion-cache \
  --copy-assets-to generated/combined-env-preview
python -m http.server 8000 --bind 127.0.0.1 --directory generated/combined-env-preview
```

Open `http://localhost:8000/students/<fake-netid>/`. This path is strict: every current autograded sheet opportunity must have exactly one configured Lab assignment; manual-only Lab 4 Q1 and all Lab 5 questions must have none. The selected student must occur in both sources, and any fetch, contract, mapping, or validation error prevents publication. `scripts.build_combined_canary` remains available only for diagnostics where unconfigured opportunities need to be displayed explicitly.

For production, the same command uses `--all-students --allow-missing-gradescope-students`. Google Sheets is the authoritative dashboard roster. Any Google student absent from Gradescope still receives a protected dashboard, but every listed autograder requirement is `not_found` and earns no checkmark. Manual-only Lab 4 Q1 and all Lab 5 questions are unaffected. This one-way mismatch is unbounded so later Gradescope roster removals do not block refreshes. A Gradescope student absent from Google still aborts. The configured minimum canonical Gradescope roster size also remains a separate guard against a severely truncated response.

The supplied systemd service receives the Gradescope login, Google service-account key, and Gradescope config through systemd's per-service credential directory. It keeps normalized pass-history state under `/var/lib/orie4580-dashboard/` and atomically replaces the protected `students/` tree only after the strict Lab sources and merge validate. It retains one hidden previous student tree for manual rollback. systemd prevents concurrent starts of the same oneshot service.

Use the dedicated, non-login `orie4580-dashboard` system account from the unit. This prevents ordinary interactive accounts—including `ehf38`—from reading the short-lived runtime credential files. Root-owned source credentials remain mode `0600`. As with every server-side secret, a user with `root` or unrestricted `sudo` can still retrieve it; Linux cannot hide a service credential from the administrator who controls that service.

### Optional Exam 1 results

The same schema-version-6 dashboard includes any available Exam 1 question results; standards without Exam opportunities remain valid. The checked-in Gradescope config names the allowlisted assignment `Exam 1`; title matching treats spaces and upstream underscore separators as equivalent. Each question must appear in the Gradescope CSV export as exactly 1 point. A numeric score strictly greater than `0.8` earns its configured purple or shiny-purple checkmark; exactly `0.8` does not. Questions 1, 2, and 6 map to S2. Questions 3, 4, and 5 map to S1. Questions 5 and 6 are shiny purple.

Exam ingestion remains deliberately soft-failing to isolate the optional source, although the rubric is finalized and versioned. A missing assignment, changed title, missing or non-1-point question column, nonnumeric/out-of-range score, duplicate student, or unavailable export converts all Exam 1 entries to **Not available yet** and does not block the strict Lab refresh. Raw question scores are never written to student JSON. Lab source, contract, roster, and merge errors still fail closed and preserve the prior release.

### Exam 2: collect privately, show or hide on demand

The reviewed eight Gradescope versions map to one logical Exam 2 with twelve
question opportunities. Q1 needs at least 4/5 fully correct parts, Q2 7/8,
Q3 5/6; Q4–7 and Q9–12 require every part correct. Q8 awards one shiny purple
when all four parts are correct; otherwise parts 8.1 and 8.2 correct earn one
ordinary purple. Versions and raw scores are not included in student records.

Once the reviewed `[exam2.sources]` settings and updated service are installed,
every scheduled refresh collects Exam 2 automatically into a mode-600 private
publication snapshot, **even while hidden**. Visibility defaults OFF. Hidden
means Exam 2 is omitted from student JSON, not merely concealed by JavaScript.
Existing configs without Exam 2 remain valid. Exam 2 rereads current exports
without positive caching; Exam 1 and Lab cache behavior is unchanged.

Before lecture, run the normal refresh and verify its success. At lecture time,
use the local-only switch described in `docs/deployment.md`:

```sh
sudo -u orie4580-dashboard -g www-data /opt/orie4580-grade-dashboard/.venv/bin/python -m scripts.set_exam2_visibility on /var/lib/orie4580-dashboard/exam-publication.json /var/www/html/orie4580_fa26/students --lock-file /var/lib/orie4580-dashboard/refresh.lock
```

Use `off` instead of `on` to hide it again. Run from the installed checkout.
The switch republishes already collected records locally without Google or
Gradescope calls. It preserves the current visibility choice across later
refreshes. Students must reload their dashboard; already viewed grades cannot
be revoked. This is an operator command, not a browser button.

For unpublished local tests use `--exam2-preview --disable-completion-cache`,
`--exam-state local_notes/preview/exam-publication.json`, a local lock file,
and output/state paths entirely inside `local_notes/`. Never reuse production
state for a local preview or serve the private state directory. See
`local_notes/exam2_findings_and_plan.md` for research and validation.

### Positive completion cache

Production uses `/var/lib/orie4580-dashboard/completion-cache.json` to retain only verified positive results under exact versioned contracts. Lab `passed` results can skip repeated student history reads. One deterministic live contract canary is still checked for each assignment that had no uncached compatible submission. Finalized Exam 1 `complete` results are monotone under `exam1-final-v1`; incomplete and unavailable questions are still read from the current export. Current Gradescope roster membership is required for every cache reuse, and current Google manual status still controls whether a green checkmark is earned.

The cache is strict JSON, mode `0600`, outside the served tree, and written atomically only after the protected student release and normalized snapshot succeed. A missing or invalid cache causes a full strict refresh. The process also holds `/var/lib/orie4580-dashboard/refresh.lock`, so a manual invocation cannot race the timer. Use `--force-full-revalidation` to perform all Lab checks while preserving prior verified positive results, or `--disable-completion-cache` for isolated one-student canaries.

Google Sheets still performs one complete read per refresh. Exam 1 still performs one CSV request per refresh. Conditional requests remain disabled because stable ETag behavior has not been proven for either source.

## Lab 7 manual checkoffs

`Lab 7 - Q1` earns a green S6 mark and `Lab 7 - Q2` earns a green S7 mark from Google Sheets alone. Neither requires Gradescope. S7 covers (log-)likelihood functions and their maximization; its checkoff requires at least six total (sub)questions from the Canvas Likelihood Drills. The Lab 7 release introduced seven standards; the current Lab 8/9 release uses nine standards and eighteen linked boxes. See `docs/deployment.md` for the required one-time migration of an existing six-standard Exam 2 publication snapshot before refreshing.

## Simple NetID-protected checkoff dashboard

The protected worksheet dashboard maps each known checkoff column to the standard named in the Lab 1–6 handouts. The mapping lives in `sync/checkoff_mappings.py` and remains authoritative. A valid unknown Sheet column is quarantined and displayed under **Pending Sheet mappings** instead of being assigned to a standard. It cannot earn a checkmark, affect totals or allocation, or require a Gradescope assignment. Only the column name is published in `unmapped_columns`; raw cell values are not interpreted or published. Invalid headers and malformed values in mapped columns still fail closed.

Generated schema-version-6 records require the `unmapped_columns` array, which is empty when all columns are mapped. The browser treats the pending list as empty for compatible schema versions 3–5. Multi-column opportunities are aggregated explicitly: the three recorded Lab 1 Q1–2 milestones produce one S1 green checkmark and all must be complete. Records retain the mapped source requirements for auditability.

All importers and validators read the S1–S9 catalog in `sync/standards.py`. Lab and Exam mappings use those IDs directly. Categories and separate descriptive keys have been removed. See [`docs/standards.md`](docs/standards.md) for the opportunity mappings and how to replace imports from the retired tentative catalog.

Each generated NetID directory contains its own HTML, JSON, and authorization rule. Access is granted to the student owner, the explicit staff users.

```text
students/ehf38/
├── index.html
├── checkoffs.json
└── .htaccess   # owner OR explicit staff list
```

Generate student pages with `scripts.refresh_combined_dashboard` as shown above. Sheet rows must be merged with Gradescope results before publication; the manual-only publisher has been removed. Malformed checkbox values in mapped columns, unsafe NetIDs, and duplicate NetIDs fail closed.

Deploy `static/simple-dashboard.js`, `static/simple-style.css`, `static/checkmarks.css`, `static/exam-review.js`, and `static/exam-review.css` as public assets under the course root, then publish the protected student tree. An owner page is available at:

```text
https://zivscully.orie.cornell.edu/orie4580_fa26/students/ehf38/
```

Apache must read `.htaccess`, `index.html`, and `checkoffs.json`; the generated files use group-readable modes so deployment must assign the web-server group. Confirm `AllowOverride` permits the auth/header rules and `Options -Indexes`. Do not use a copy glob that drops `.htaccess`. The standards dashboard and its files remain unchanged.

### Production credentials with systemd

The unit requires systemd 247 or newer (`systemd --version`). Create a dedicated non-login account and root-only credential sources:

```sh
sudo useradd --system --no-create-home --home-dir /nonexistent \
  --shell /usr/sbin/nologin --gid www-data orie4580-dashboard
sudo install -d -o root -g root -m 0700 /etc/orie4580-dashboard
sudo install -o root -g root -m 0600 \
  deployment/gradescope.toml.example /etc/orie4580-dashboard/gradescope.toml
sudo install -o root -g root -m 0600 \
  /secure/source/google-service-account.json \
  /etc/orie4580-dashboard/google-service-account.json
```

Enter the Gradescope login without placing the password in shell history:

```sh
read -r -p 'Gradescope email: ' GS_EMAIL
read -r -s -p 'Gradescope password: ' GS_PASSWORD; echo
printf '%s\n' "$GS_EMAIL" | sudo tee /etc/orie4580-dashboard/gradescope-email >/dev/null
printf '%s\n' "$GS_PASSWORD" | sudo tee /etc/orie4580-dashboard/gradescope-password >/dev/null
unset GS_EMAIL GS_PASSWORD
sudo chown root:root /etc/orie4580-dashboard/gradescope-email \
  /etc/orie4580-dashboard/gradescope-password
sudo chmod 0600 /etc/orie4580-dashboard/gradescope-email \
  /etc/orie4580-dashboard/gradescope-password
```

`LoadCredential=` copies these files into a private, read-only credential directory only for the service invocation. The Python process reads the email and password from files, not environment values. Do not use `Environment=GRADESCOPE_PASSWORD=...`, an environment file containing the password, command-line arguments, Git, or the journal.

Prepare the existing site root for atomic replacement by the dedicated publisher while keeping Apache read access:

```sh
SITE=/var/www/html/orie4580_fa26
sudo chown orie4580-dashboard:www-data "$SITE"
sudo chmod 2750 "$SITE"
# The publisher must be able to retain and later remove the previous release.
sudo chown -R orie4580-dashboard:www-data "$SITE/students"
if [ -d /var/lib/orie4580-dashboard ]; then
  sudo chown -R orie4580-dashboard:www-data /var/lib/orie4580-dashboard
  sudo chmod 0700 /var/lib/orie4580-dashboard
fi
```

Copy the reviewed unit, reload systemd, and test one manual run before touching the timer:

```sh
sudo install -o root -g root -m 0644 deployment/orie4580-checkoffs.service \
  /etc/systemd/system/orie4580-checkoffs.service
sudo install -o root -g root -m 0644 deployment/orie4580-checkoffs.timer \
  /etc/systemd/system/orie4580-checkoffs.timer
sudo systemctl daemon-reload
sudo systemctl start --no-block orie4580-checkoffs.service
sudo journalctl -fu orie4580-checkoffs.service
```

`--no-block` returns control immediately. The journal reports each phase, then aggregate progress after student 1, every 10 students, and the final student. It never logs NetIDs, emails, scores, or submission identifiers. Press `Ctrl-C` to stop following the journal; this does not stop the service. In another shell, check the current state with:

```sh
sudo systemctl status orie4580-checkoffs.service
sudo systemctl show orie4580-checkoffs.service -p ActiveState -p SubState -p Result -p ExecMainStatus
```

A full run can take several minutes because requests are paced and historical submissions are checked. `activating (start)` is normal during the crawl. Success ends as an inactive oneshot with `Result=success` and `ExecMainStatus=0`.

Inspect one owner page and repeat the authorization matrix: owner allowed; another student denied; each explicit staff user (`ehf38`, `jrf298`, `tm693`, `as4268`, `mw2244`, and `zds22`) allowed; and an authenticated user in none of those categories denied. Only then enable the schedule:

```sh
sudo systemctl enable --now orie4580-checkoffs.timer
```

### Authorization-only update

The staff-only `/students/` index supports searching the roster and a **Show checkmarks** button. Checkmark columns start hidden; **Hide checkmarks**, Escape, switching tabs, or returning to the page hides them again. On first reveal, it reads the existing protected student JSON files (six requests at a time), respecting published Exam 2 visibility. Each row shows counted purple marks (including shiny purple), missing linked boxes, each standard's two linked boxes, and shiny overflow. S8 and S9 share a single S8/9 column and two boxes, matching the student dashboard. Click any column heading to sort, and click again to reverse. Standard columns sort by purple boxes (including shiny), then purple + green boxes, then shiny purple boxes. Unavailable values stay last. Hiding checkmarks resets grade-based ordering to NetID for privacy and preserves sorting by roster columns. Standards outside a student's course catalog show N/A. Failed summaries show an error instead of zero totals; hide and show again to retry. Reload to pick up newly synced results. This page uses the existing `simple-dashboard.js`, `simple-style.css`, `checkmarks.css`, and `exam-review.js` assets, which need to be updated along with the generated index.

Staff authorization and the protected staff index can be updated without fetching Google Sheets or Gradescope and without changing any student HTML or JSON:

```sh
sudo -u orie4580-dashboard -g www-data \
  /opt/orie4580-grade-dashboard/.venv/bin/python \
  -m scripts.update_dashboard_authorization \
  /var/www/html/orie4580_fa26/students
```

The command validates all student directory names before writing, atomically replaces each per-student `.htaccess`, rebuilds `students/index.html` from those validated NetIDs, and updates the protected parent index rule last. It is intended for narrow authorization changes; normal refreshes continue to generate the same rules automatically.

### Private staff roster

Optionally install a UTF-8 CSV outside the web root at
`/var/lib/orie4580-dashboard/student-names.csv`. `NetID` is the only required
header. For example, a roster can contain:

```csv
NetID,First Name,Last Name,Class
abc123,Alice,Example,4580
xy99,Xavier,Example,5581
```

```sh
sudo install -o orie4580-dashboard -g www-data -m 0600 \
  /path/to/student-names.csv \
  /var/lib/orie4580-dashboard/student-names.csv
```

The `Class` field accepts 4580, 5580 or 5581. Full publication uses it to limit
5581 dashboards and staff totals to S1–S5, Labs 1–5 and Exams 1–2. It omits
later review pages and denies access to retained review JSON and PDFs even when
those exams are visible to the other courses. The calculator link opens in 5581
mode. Without a roster match or a Class column the full catalog applies.
Run `sudo sh scripts/rebuild_dashboard.sh` after enrollment changes. The
authorization-only updater leaves student pages and data unchanged.

A full rebuild computes final letter grades from the released checkmarks and
exam summaries. It requires a matching Class, Exams 1 and 2 in the record,
and, for 4580/5580, all three later exam visibility switches on. A student
who missed an exam can still receive a grade. If no cutoff applies, the
reveal control and grade field are omitted.

The student's protected `checkoffs.json` includes the computed `final_grade`.
The button reveals it immediately without another request. Escape, focus loss,
or navigation clears the display. S/U students see their letter
equivalent. No official grade CSVs are needed. A refresh recomputes grades,
so changes to the underlying checkmarks can change the displayed letter.

The private CSV is read automatically by both normal publication (including the
Exam 2 visibility switch) and the authorization/index updater. It is never copied
into the served tree. The staff-protected index shows NetID first as the dashboard
link, then the other columns in CSV order. All roster columns are sortable and
searchable. Add, rename, remove, or reorder a CSV column and refresh the index
to apply the change.

When the CSV exists, the index lists only NetIDs present in both the CSV and the
student output. Students omitted from the CSV keep their folders, authorization,
and dashboards. CSV entries without a dashboard are not listed. A header-only
CSV lists nobody. Without a CSV, the index lists all available NetIDs. NetIDs
are trimmed and lowercased. Duplicate NetIDs, duplicate or empty headers, and
malformed rows stop publication.

After installing or editing the CSV, rebuild the index without fetching grades
or restarting services (run from `/opt/orie4580-grade-dashboard`):

```sh
sudo -u orie4580-dashboard -g www-data \
  env PYTHONDONTWRITEBYTECODE=1 \
  flock -n /var/lib/orie4580-dashboard/refresh.lock \
  .venv/bin/python -m scripts.update_dashboard_authorization \
  /var/www/html/orie4580_fa26/students
```

Retry after the refresh finishes if the lock is busy. When first deploying this
feature, also install the updated shared JavaScript and CSS as usual.

### Scheduled refresh

After the owner/staff authorization tests pass and the full simple site replaces the old document root, Ubuntu can refresh the sheet with the supplied systemd unit and timer:

```text
deployment/orie4580-checkoffs.service
deployment/orie4580-checkoffs.timer
```

The timer runs every three hours with a randomized delay and persistent catch-up after downtime. The service uses `--all-students --allow-missing-gradescope-students`; enable it only after the successful manual run and authorization matrix. There is no NetID-entry landing page. Install `apache/course-root-redirect.conf` inside the active HTTPS virtual host so Shibboleth authenticates the course-root request and Apache redirects from trusted `REMOTE_USER` to the matching generated student directory. Keep the per-student `.htaccess` authorization in place.

The importer fetches and validates the complete sheet before replacing the generated tree. A fetch or validation failure leaves the previous release intact. Check runs with:

```sh
sudo systemctl status orie4580-checkoffs.service
sudo journalctl -u orie4580-checkoffs.service
systemctl list-timers orie4580-checkoffs.timer
```

## Production security gate

Grades are FERPA-sensitive. Zola must own presentation, Python must own data, and Apache/Shibboleth must own authentication and authorization. Never place real grade JSON in `static/`, `public/`, or Git.

The previously tested rule below proves login only; it does **not** provide per-student privacy:

```apache
AuthType shibboleth
ShibRequestSetting requireSession 1
Require valid-user
```

Before real deployment, the server configuration must:

1. Map `students/me/grades.json` to the authenticated, trusted `REMOTE_USER`/NetID.
2. Deny direct access to another student's predictable path.
3. Allow authorized course staff through a separate rule.
4. Send `Cache-Control: private, no-store` for grade JSON.
5. Keep generated data outside the Zola output and publish it with restrictive ownership and permissions.
6. Pass this server-side test matrix: anonymous denied; student A→A allowed; A→B denied; B→A denied; TA→A/B allowed.

Do not infer authorization in JavaScript. A course-wide AD group is useful for site access, but it is not enough to protect individual grades.

## Repository layout

```text
apache/               Temporary fake-data authorization test configuration
config.toml           Canonical Zola configuration (`zola.toml` is a compatibility symlink)
content/              Zola content entry point
templates/            Dashboard HTML
static/               Public CSS and JavaScript only
fixtures/              Fake grade record
sync/                  Validation, grading, adapters, and generation
scripts/sync_grades.py JSON generation CLI
tests/                 Python tests
```

Run `python -m pytest -q && zola check` before sharing or deploying changes.

## Local exam reviews

Exam 4 uses the same version 1 review format. Q1–9 award ordinary purple
marks for S1–S9, with Q8 and Q9 sharing the S8/9 allocation on student pages.
Q10–13 award shiny purple marks for S1, S3, S4, and S6 respectively.
The exporter records each result in `normal_credit`. Optional grader comments
appear inside the question, with a feedback badge visible when collapsed.
Preview [a partial synthetic export](fixtures/exam4/synthetic-student.json)
in the local viewer. See [Exam 4 staging and release](docs/examiner-publication.md#exam-4-staging-and-release)
for the hidden import and independent release switch.

Open `static/exam-review.html` and select an individual JSON file produced by
the exam exporter. The file is read locally in the browser;
no upload or server is needed. `fixtures/exam3/synthetic-student.json` is an invented
Q1–Q9 example with embedded scan images, correct/incorrect/blank outcomes, and code
output. Its answers and judgments are illustrative, not exam solutions.

The review uses the dashboard stylesheet, large standard-labeled earned marks,
compact answer/scan pairs, and a click-to-zoom scan overlay. Old exports without
images still open; re-export from Examiner to include the aligned original work.
Distribution plots use filled histograms and step CDFs for discrete distributions,
with axes, explicit plot types, sample counts, and sampled/expected legends. Only
CDFs and histograms are displayed; diagnostic tables are omitted. Re-export with
the updated Examiner to use its curated summary and complete plot labels.
Exam 3 Q7 plots have explicit IDs supplied by Examiner; the viewer orders those IDs
without guessing distributions from titles or numeric data. Older Q7 exports
without IDs show a request to re-export instead of an inferred summary.
The student dashboard makes one grade request for the protected `checkoffs.json`.
The staff index makes one such request per student when checkmarks are revealed.
The publisher adds an optional `exam_summaries` object keyed by `exam3`, `exam_retry`,
and `exam4` for visible reviews only. It includes question IDs, standards and credit
decisions for assignment rows, standard allocations and staff totals. Only the
individual review pages download the full reviews with answers, feedback and images.
Assignment links open the review page for that exam. Missing or hidden reviews
show empty boxes in the assignment summary and have disabled navigation tabs.
Opening a review directly shows that the exam is unavailable. Failed loads name
the affected exam.

Each review links to its published PDF, and zoom overlays link to the page
for their scan. The header shows the NetID and the export time as Last synced.
All questions start collapsed. See [local exam publication](docs/examiner-publication.md)
for import and rebuild behavior.

All dashboard and calculator marks load `static/checkmarks.css` directly.
The dashboard, calculator, and local exam review pages share `course-nav.css` and `course-nav.js`.
Calculator links carry a validated student NetID solely for navigation; access
to student data remains controlled by Apache.

## Lab 8 and Lab 9

`Lab 8 - Q1` earns S8 from its Sheet checkoff alone. `Lab 9 - Q1` earns S7 only with both its Sheet checkoff and a full-credit Gradescope submission (`9030150`, 3 × 1-point tests). `Lab 9 - Q2` earns S9 from its Sheet checkoff alone. S8 covers Markov chains/event-driven simulation; S9 covers evidence-based modeling and optimization decisions. The catalog has nine standards and eighteen linked boxes, with unchanged grade formulas. See [deployment instructions](docs/deployment.md#lab-8-and-lab-9-activation) for publication-state migration and snapshot retirement before refresh.
