# Standards and Opportunity Mappings

## 1. Standards catalog

[`sync/standards.py`](../sync/standards.py) is the single source of truth for standard IDs and wording. It defines the currently approved S1–S9 standards. Both the row-based importer and the live Lab/Exam dashboard use this catalog. Change standard wording there; do not maintain a second catalog here or in `sync/checkoff_mappings.py`.

This document records the reviewed opportunity mappings. Mirror mapping changes in `sync/checkoff_mappings.py`, `sync/gradescope_exam.py`, and `deployment/gradescope.toml.example` as applicable.

Lab and Exam mappings refer directly to the catalog IDs, such as `S1`. There are no separate descriptive keys or categories to maintain.

## 2. Old records and imports

The former tentative twelve-standard catalog has been removed. Its P/M IDs are no longer accepted. Its S IDs also had different wording, so there is no automatic translation from that catalog.

For the row-based CSV/API importer, use the current S1–S9 IDs in `standard_id`. Re-export old source data with an explicit, reviewed assignment to the current standards; do not relabel old rows by number. A CSV row with only an S ID cannot identify which catalog it came from. Regenerate old `grades.json` releases after correcting the source; JSON validation rejects obsolete IDs and wording before publication.

The live pipeline writes schema-version-6 `checkoffs.json` records with `id`, `name`, and `checkmarks` per standard plus the top-level `unmapped_columns` list. This is the single format for Labs and any available Exam marks; standards need not have Exam opportunities. Normalized Sheet rows are internal merge inputs and cannot be published directly. The browser also accepts older combined versions 3–5 and treats their pending list as empty. Deploy the schema-6 JavaScript and CSS before generating new records. Older backend records must be regenerated from the source data.

The standard-ID transition itself changed no Lab or Exam opportunity ID, earning rule, or grading rule, and needed no Google Sheet or Gradescope change. Later releases do change the Gradescope assignment contract: the Lab 6 release added two autograded assignments, so the previous private snapshot must be retired and the positive completion cache is rebuilt under the new mapping version. See [`deployment.md`](deployment.md) for the current release procedure.

Mapping versions have advanced because references now use S IDs. Before the standard-ID refresh, use the [one-time completion-cache migration](deployment.md#one-time-standard-id-cache-migration) to retain verified completions. Without migration, old completion caches are rejected and Gradescope is crawled again. Keep the previous release and cache for rollback.

## 3. Green Lab mappings

Every listed Lab opportunity requires its Google Sheet checkoff. An **Autograded** opportunity additionally requires one full-credit Gradescope submission under the exact configured contract. A **Manual-only** opportunity has no Gradescope assignment and earns green from the recorded checkoff alone.

The table below is authoritative. A valid Sheet column absent from it is quarantined as a pending mapping; it is not temporarily added to this table, assigned a standard, or counted toward grades. Only its header is published, never raw cell values. Before activation, staff must audit and backfill the column's existing cells, approve its mapping, and classify its opportunity explicitly as exactly one of manual-only or autograded. Manual-only opportunities require no Gradescope rule. Autograded opportunities require an exact reviewed Gradescope contract. The system never infers either policy from a header.

| Green opportunity | Opportunity ID | Display standard | Google Sheet column(s) | Policy | Gradescope assignment and contract |
|---|---|---|---|---|---|
| Lab 1, Q1–2 | `lab1-q1-2` | `S1` | `Lab 1 - Q1.3`; `Lab 1 - Q2.3`; `Lab 1 - Q2.4` | Autograded | `8532407`; 11 points; 11 × 1-point tests |
| Lab 1, Q3 | `lab1-q3` | `S1` | `Lab 1 - Q3` | Autograded | `8532445`; 1 point; 1 × 1-point test |
| Lab 2, Q1 | `lab2-q1` | `S1` | `Lab 2 - Q1` | Autograded | `8603427`; 6 points; 6 × 1-point tests |
| Lab 2, Q2 | `lab2-q2` | `S2` | `Lab 2 - Q2` | Autograded | `8603442`; 1 point; 1 × 1-point test |
| Lab 2, Q3 | `lab2-q3` | `S2` | `Lab 2 - Q3` | Autograded | `8603445`; 3 points; 3 × 1-point tests |
| Lab 3, Q1 | `lab3-q1` | `S2` | `Lab 3 - Q1` | Autograded | `8693888`; 1 point; 1 × 1-point test |
| Lab 3, Q2.1–2.4 | `lab3-q2` | `S3` | `Lab 3 - Q2`, or milestone columns `Lab 3 - Q2.1`; `Lab 3 - Q2.2`; `Lab 3 - Q2.3`; `Lab 3 - Q2.4` | Autograded | `8693897`; 2 points; 2 × 1-point tests |
| Lab 3, Q3 | `lab3-q3` | `S3` | `Lab 3 - Q3` | Autograded | `8693907`; 1 point; 1 × 1-point test |
| Lab 4, Q1 | `lab4-q1` | `S3` | `Lab 4 - Q1` | **Manual-only** | None |
| Lab 4, Q2 | `lab4-q2` | `S4` | `Lab 4 - Q2` | Autograded | `8757792`; 3 points; 3 × 1-point tests |
| Lab 4, Q3 | `lab4-q3` | `S5` | `Lab 4 - Q3` | Autograded | `8758286`; 2 points; 2 × 1-point tests |
| Lab 5, Q1 | `lab5-q1` | `S3` | `Lab 5 - Q1` | **Manual-only** | None |
| Lab 5, Q2 | `lab5-q2` | `S4` | `Lab 5 - Q2` | **Manual-only** | None |
| Lab 5, Q3 | `lab5-q3` | `S5` | `Lab 5 - Q3` | **Manual-only** | None |
| Lab 6, Q1 | `lab6-q1` | `S5` | `Lab 6 - Q1` | Autograded | `8900231`; 2 points; 2 × 1-point tests |
| Lab 6, Q2 | `lab6-q2` | `S6` | `Lab 6 - Q2` | Autograded | `8900234`; 1 point; 1 × 1-point test |
| Lab 7, Q1 | `lab7-q1` | `S6` | `Lab 7 - Q1` | **Manual-only** | None |
| Lab 7, Q2 | `lab7-q2` | `S7` | `Lab 7 - Q2` | **Manual-only** | None |
| Lab 8, Q1 | `lab8-q1` | `S8` | `Lab 8 - Q1` | **Manual-only** | None |
| Lab 9, Q1 | `lab9-q1` | `S7` | `Lab 9 - Q1` | Autograded | `9030150`; 3 points; 3 × 1-point tests |
| Lab 9, Q2 | `lab9-q2` | `S9` | `Lab 9 - Q2` | **Manual-only** | None |
| Lab 10, S1 | `lab10-s1` | `S1` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S2 | `lab10-s2` | `S2` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S3 | `lab10-s3` | `S3` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S4 | `lab10-s4` | `S4` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S5 | `lab10-s5` | `S5` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S6 | `lab10-s6` | `S6` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S7 | `lab10-s7` | `S7` | `Lab 10 - Others` | **Manual-only** | None |
| Lab 10, S8 | `lab10-s8` | `S8` | `Lab 10 - S8` | **Manual-only** | None |
| Lab 10, S9 | `lab10-s9` | `S9` | `Lab 10 - S9` | **Manual-only** | None |

### Lab 10 manual checkoffs

Mapping v9 accepts one `Lab 10 - Others` column (also spelled `Lab 10 - others`). Enter uppercase S1 through S7 separated by spaces, for example `S1 S3 S7`. Each distinct listed standard earns one green check. Extra whitespace is fine. A blank cell earns none. Unlisted standards add no empty slots to Lab 10 and do not affect the opportunity total. Invalid entries stop the refresh.

Course staff approved `Lab 10 - S8` → S8 and `Lab 10 - S9` → S9 as two independent manual-only green opportunities. Each earns green only when its own Sheet checkbox is True. Neither accepts a Gradescope rule. Mapping v8 activates strict True/False validation for both columns; malformed cells abort the refresh and preserve the previous release. Audit/backfill live cells before deployment.

The student dashboard pools marks from both standards into one **S8/9** allocation with two shared linked boxes and one shiny overflow. Progress details list each standard's wording and opportunities under the combined allocation. Saved records and the staff index use the separate S8 and S9 IDs.

### Grouped manual checkoffs

Lab 1 Q1–2 is one green opportunity, not three. All three listed Sheet milestones must be present and complete. Lab 3 Q2 may use the aggregate header, all four milestone headers, or both forms during a transition; partial milestone groups fail closed, and every present approved entry must be complete for its one green opportunity.

### Lab 4 student-facing requirements

- **S3 / Q1:** complete Q1, then ask for a checkoff. There is no autograded component.
- **S4 / Q2:** complete Q2, pass the Q2 Gradescope autograder, then ask for a checkoff.
- **S5 / Q3:** complete Q3, pass the Q3 Gradescope autograder, then ask for a checkoff.

### Lab 5 student-facing requirements

- **S3 / Q1:** complete Q1, then ask for a checkoff.
- **S4 / Q2:** complete an **[S4]**-marked practice problem from Canvas, then ask for a checkoff.
- **S5 / Q3:** complete an **[S5]**-marked practice problem from Canvas, then ask for a checkoff.

Lab 5 has no Gradescope portion and no autograding. Its three green checkmarks depend only on the corresponding Google Sheet checkoffs.

### Lab 6 student-facing requirements

- **S5 / Q1:** complete Q1, pass the Q1 Gradescope autograder, then ask for a checkoff.
- **S6 / Q2:** complete Q2, pass the Q2 Gradescope autograder, then ask for a checkoff.

Both Lab 6 opportunities are autograded. Each green checkmark requires both the recorded Google Sheet checkoff and a full-credit Gradescope submission under the exact configured contract.

### Lab 7 student-facing requirements

- **S6 / Q1:** complete Q1, then ask for a checkoff.
- **S7 / Q2:** complete at least **6 total (sub)questions** from the Likelihood Drills posed on Canvas, then ask for a checkoff.

Neither opportunity requires or accepts a Gradescope autograder rule. The shared catalog contains the owner-approved Poisson sampler (S6) and (log-)likelihood maximization (S7) descriptions. The Lab 7 release introduced seven standards and fourteen standard-linked boxes; existing grade formulas adapt to the standard count without changing their rules.

### Lab 8 and Lab 9 student-facing requirements

- **Lab 8, S8 / Q1:** complete Q1, then ask for a checkoff. No autograded component.
- **Lab 9, S7 / Q1:** complete Q1, pass the Q1 autograder, then ask for a checkoff.
- **Lab 9, S9 / Q2:** complete Q2, then ask for a checkoff. No autograded component.

S8 covers Markov chains and event-driven simulation; S9 covers combining evidence and reasoning to make modeling or optimization decisions. Their exact owner-approved wording is in `sync/standards.py`. The active catalog now has nine standards and eighteen linked boxes; grade formulas and allocation rules are unchanged.

The three exact Sheet columns and all 174 existing rows were audited on November 12, 2026: every value was a valid True/False checkbox. Gradescope lists `Lab 9, Q1` as assignment `9030150`, worth 3 points; three processed submissions confirmed the ordered test maxima `[1, 1, 1]`. No Lab 8 or Lab 9 Q2 Gradescope contract is configured.

## 4. Exam 1 mappings

Gradescope assignment `8667062` is the finalized `Exam 1` rubric (`exam1-final-v1`). Each question is out of 1 point. A score strictly greater than `0.8` earns the mapped checkmark; exactly `0.8` does not.

| Exam 1 question | Dashboard opportunity | Display standard | Checkmark kind |
|---|---|---|---|
| Question 1 | `exam1-q1` | `S2` | Purple |
| Question 2 | `exam1-q2` | `S2` | Purple |
| Question 3 | `exam1-q3` | `S1` | Purple |
| Question 4 | `exam1-q4` | `S1` | Purple |
| Question 5 | `exam1-q5` | `S1` | Shiny purple |
| Question 6 | `exam1-q6` | `S2` | Shiny purple |

Exam scores are normalized to completion statuses. Raw question scores are not written to student dashboard JSON.

## 5. Checkmark allocation rules

The opportunity mapping does not alter the rubric allocation rules:

- Each standard has two standard-linked boxes.
- Earned marks fill linked boxes in this order: purple, shiny purple, then green.
- Extra ordinary purple and green marks do not count toward the grade calculation.
- An earned shiny-purple mark not used in a linked box fills an additional shiny box.
- A shiny-purple mark counts toward both purple and shiny totals while occupying only one box.
- “Missing” is the number of empty standard-linked boxes.
- Grade thresholds are minimums except `missing`, which is a maximum.

Student pages show both linked boxes and all earned checkmarks in a compact overview. The shiny pool includes only earned shiny-purple marks left over after linked-box allocation. Each standard also shows its own shiny overflow, and each earned opportunity states whether it fills a linked box, fills the shiny pool, or is an extra mark that does not count toward the grade.

## 6. Change-control rules

When course staff approve a new or changed mapping:

1. Update `sync/standards.py` if standard IDs or wording change.
2. Audit and backfill every existing value before activating a pending Sheet column.
3. Update this document and `sync/checkoff_mappings.py` for Lab opportunity mappings, including each exact allowed Sheet-header group and membership in exactly one explicit manual-only or autograded policy set.
4. Update `sync/gradescope_exam.py` for exam opportunities.
5. Update `deployment/gradescope.toml.example` only for exact autograded Gradescope contracts.
6. Increment `LAB_MAPPING_VERSION` for an activated or changed Lab mapping. An unknown quarantined column alone does not bump it.
7. Increment a Gradescope contract or exam rubric/mapping version only when that corresponding contract, rubric, or mapping changes.
8. Update mapping, merge, cache, frontend, and end-to-end tests.
9. Run a one-student live preview before following [`deployment.md`](deployment.md).

A Sheet header, standard, Gradescope assignment, or rubric that is not explicitly recorded here must not be guessed or silently mapped.
