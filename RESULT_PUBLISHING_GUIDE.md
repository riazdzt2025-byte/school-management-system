# Result Publishing Guide

How to take an exam from "nothing marked" to "results published", and what each
setting actually changes. Everything below matches the current code; if a screen
looks different, the deploy is behind — see [`DEPLOY_NOTES.md`](DEPLOY_NOTES.md).

Short version:

> Subject assignments → Mark Evaluation Settings → create the exam (with a
> group) → enter or import marks → read the result sheet → publish.

---

## 0. Once per class: subject assignments

Marks entry and the result sheet both work off **Subject Assignments**
(`Office → Subject Assignments`), keyed by Institution + Class + Group.

- A subject with a blank group (Bangla, English…) counts for every group.
- A subject assigned to `SCI` never appears in a `BUS` exam, and vice versa.
- There is **no Subjects master page** any more. A brand-new subject is created
  on the *Assign Subject* form itself: leave the Subject dropdown empty and fill
  in the code, name, full marks and category that appear below it. The code and
  the name must both be unique across the whole system.
- **Optional** subjects need one more step: each student's choice has to be
  recorded (`Office → Students → Edit student`). Mandatory subjects and each
  student's own religion paper are derived automatically and need no choice row.

**No fallback:** a class with no assignment rows offers **no subjects at all** —
marks entry, the Excel import and the result sheet all refuse to guess, and each
page now says *why* the list is empty (nothing assigned / switched off in Mark
Evaluation / no student takes it) with a link to the screen that fixes it. There
is deliberately no fallback to the whole Subject master list, because that is
how one group's subjects used to leak into another group's exam.

**A subject assigned today joins an already-published exam only once someone
has a mark for it.** Assignments are read when a result is calculated, not
stored on the exam — but a subject the exam holds no mark for at all is *not*
a result column (see the pass rules), so merely assigning a subject can never
rewrite an old result: the sheet names it in a notice instead. The moment the
first mark is entered, the subject becomes a column on that exam's sheets, and
from then on a student without a mark in it is graded F. The Subject
Assignments list, the Assign Subject form and Mark Evaluation all list the
published exams this would touch *before* you save. An **Optional** subject
only counts for the students who actually chose it.

## 1. Mark Evaluation Settings (`Exam → Mark Evaluation`)

Pick Institution + Class + Exam Type, then per subject:

| Column | Meaning |
|---|---|
| Full Marks | What the subject is marked out of **for this exam type** |
| CQ / MCQ | Split of the written paper. Blank = no such part |
| Practical | Practical marks (e.g. Physics 75 + 25). Blank = no practical |
| Weekly Test | Only for exam types that carry one (Mid Term) |
| Pass % | Pass mark as a percentage of Full Marks; 40 is the SSC rule |
| Pass Marks | Read-only result of the above |
| Parts total | Green when the parts add up to Full Marks, **red when they do not** |
| Each part must pass | See the pass rules below |

Notes:

- Settings are per **exam type**: Second Term can be 100 marks with a practical,
  Mid Term 50 without one. With no setting row, the subject's own defaults apply.
- A part bigger than Full Marks is refused. A red "Parts total" is only a warning
  — but marks above a part total are rejected during entry, so fix it.
- Clearing a row's Full Marks leaves the subject alone entirely.

## 2. Pass rules

A subject passes when **both** hold, unless you tick *Each part must pass*:

1. total obtained ≥ Full Marks × Pass % ;
2. nothing is configured-but-missing.

With **Each part must pass** ticked, every configured part must reach its own pass
mark (`part max × Pass %`): with Physics 75 + 25 at 40%, a student needs 30 in
theory **and** 10 in practical. Failing any part makes the whole subject **F** with
0.00 points — the total does not save it, and the student's result becomes Fail with
GPA 0.00.

A part that is configured but left blank for a student **counts as a failed part**.
That is the difference between "student did not sit the practical" and "we forgot to
enter the practical": both are missing marks, and neither may be read as a pass.

**A subject with no mark entered *for that student* fails them** (the NCTB/SSC
reading): the result sheet prints **AB** (Absent), never a 0, but the subject is
graded **F** and counted as 0 out of its Full Marks, so the student's result
becomes **Fail with GPA 0.00**. Not sitting a paper is not the same as scoring
nothing on it — the AB keeps that visible on paper — but it is not an exemption
either. This applies as soon as the subject holds a mark for *anyone* in the
exam: 40 marks entered and one box empty means that one student did not sit it.

**One token everywhere (D-MIS, decision 2026-09-17).** Every surface that
prints subject cells uses the same tokens — the same data never wears two
faces, and no view recomputes a result on its own (they all read the one
`build_exam_results` source):

| Cell content | Token on the page | Counted in total/GPA? |
|---|---|---|
| Assigned subject, nothing entered for this student | **AB** (+ grade **F** badge) | Yes — 0 out of Full Marks, result becomes Fail |
| Same blank, with `EXAM_ABSENT_SUBJECT_FAILS=False` | **AB** (grade shows `–`) | No — left out of the total and the GPA |
| A real entered 0 | **0** | Yes — a genuine zero, fails like any 0 |
| Optional subject this student did not select | *(blank cell)* | No |
| Religion paper not assigned for this student | *(blank cell)* | No |
| Subject with no marks for *anyone* in the exam | no column at all — named in the notice | No |

`AB` is what the register (Result Sheet), the student Result Detail, the Result
Card print, and Result Analysis (Subject Fail, class Result Cards) all print.
The ranking outputs (Result Summary, Top 10, Full Rank List, merit slides,
multi-term) print no subject cells — they show the same status/GPA and a
"(N absent)" count. A student with *no* marks anywhere prints `No Marks`, is
left unranked, and TC/DISCONTINUED students are not in the register at all.

**A subject the exam holds no mark for at all is not a column.** It is left out
of the register, the totals and the GPA entirely, and the result sheet names it
in a notice instead. Two reasons this matters:

- Assignments are keyed to the *class*, not to the exam, and are read when a
  result is calculated. Without this rule, a subject assigned to the class
  **after** an exam was published arrived as a brand-new empty column and failed
  every student in it — a published Pass 5.00 became Fail 0.00 just because
  someone added a subject. The column appears as soon as the first mark is
  entered.
- It is also how an un-entered subject shows up: if a paper *was* examined and
  nobody's marks are in yet, the register will be missing that column rather
  than failing the whole class. **Read the notice** — it is the difference
  between "not examined" and "not entered yet".

To go back to leaving un-entered subjects out of the total for individual
students as well, set `EXAM_ABSENT_SUBJECT_FAILS=False` in the environment;
nothing else about the AB/zero distinction changes.

The one exception is a student with **no marks in any subject**: they are listed as
`No Marks`, left unranked and not counted as Fail — nobody sat the exam, nobody
should get a fabricated GPA 0.00 in the position list.

### Final GPA and the fourth subject (D-GPA)

**Owner-corrected policy, 2026-09-23:** the old automatic **4.90–4.99 → 5.00**
benefit does **not** apply. A student is graded on their main subjects, with at
most one selected **fourth subject** giving a bonus. A fourth subject is a
selected paper whose Subject category is **FOURTH** (for example *Agriculture
Studies (4th Subject)*); an ordinary `OPTIONAL` subject remains a main subject.

For **N main subjects**, the calculation is:

```
final GPA = min(5.00, (sum(main subject GPA points) + max(0, fourth point - 2.00)) / N)
```

The fourth paper is **not** an extra denominator: 10 main papers plus
Agriculture are still graded over 10 main papers, never 11. Decimal
`ROUND_HALF_UP` makes the final two-place display deterministic, and the final
GPA is always capped at **5.00** — no result can display 5.10 or 5.20.

| Main point sum / N | Fourth-subject point | Calculation | Published GPA / grade |
|---|---:|---|---|
| 49 / 10 | none | 49 / 10 | 4.90 |
| 49 / 10 | F = 0.00 | (49 + 0) / 10 | 4.90 — Pass if all main papers pass |
| 48 / 10 | A+ = 5.00 | (48 + 3) / 10 = 5.10 | **5.00 / A+** |
| 50 / 10 | A+ = 5.00 | (50 + 3) / 10 = 5.30 | **5.00 / A+** |

A fourth-subject **F** (including an AB under the default absent policy) earns
zero bonus but **does not make the main result Fail**. A failed or absent **main
subject** still makes the whole result Fail with GPA 0.00. The selected fourth
paper is included in displayed **total marks, full marks and percentage**; an
AB therefore adds 0 obtained out of its full marks, but does not fail the main
result. It remains outside the main GPA denominator and main pass/fail decision.
When its bonus brings final GPA to 5.00, the published overall grade is A+.

**Merit / position rule:** every passing student receives a unique position,
ordered by **letter grade** (A+ before A, then A-, B, C, D), then the exact
**uncapped** fourth-subject formula GPA, then displayed total marks (including
the fourth paper), then the **lowest numeric roll**. The uncapped GPA is an
internal tie-break only; published GPA remains two-decimal and capped at 5.00.
If a duplicate/missing roll needs a final stable fallback, name then record ID
are used; failed and `No Marks` students are unranked.

A school can offer several FOURTH papers so pupils can choose, but each student
may select **at most one**. Publishing is blocked with the named student and
subject list if a pupil has two or more fourth-subject choices; correct the
student's subject choices before publishing. There is no separate GPA/result
Excel-export route at present; browser print / Save as PDF uses these same
rendered result pages.

## Combined subjects (two subjects added up under one name)

A **combined subject** is entered as two numbers — one per component subject —
which the system adds up, and it is graded as **one** subject on that total:
one column on the result sheet, one grade, one GPA point. *Physics + Chemistry →
Science* is the usual shape.

**Create it:** `Office → Subject Assignments → + Assign Subject`. Leave the
Subject dropdown empty, fill in the new code and name, tick **Combine two
existing subjects under this new name**, pick the first and second subject and
save. Full Marks is the sum of the two subjects' Full Marks, so it is not typed.
The two subjects must be different, ordinary subjects (a combined subject cannot
be built from another combined one) and the new subject cannot be a religion
paper — every student sits their own.

**Enter marks:** `Enter Marks` for the combined subject shows two boxes per
student, one per component subject, each out of that subject's Full Marks for
this exam type. Saving stores the total only.

- Both boxes empty → the student is absent in the combined subject.
- One box empty → that paper was not sat and adds 0 to the total.
- Pass/fail and the grade are decided on the total; there is no per-part rule.
- Re-opening the page shows both boxes empty (the split is not stored) and
  saving replaces the total.

**Import from Excel:** the combined subject's sheet has one column per component
subject, headed with that subject's name, and the two are added up on import.

**Mark Evaluation:** the combined row has no parts — its Full Marks is derived
from the two component rows, so only **Pass %** and the **Count** tick are set
there. Change a component's Full Marks and the combined subject follows.

**Old exams do not change.** The rule applies to **new** exams only: a new exam
is created with **Use combined subjects** already ticked when its class has a
combined subject, while an exam that already existed keeps its separate columns
and its published result. To apply it to an existing exam, tick **Use combined
subjects** in `Exam List → Edit Exam` — refused for a published exam and for one
that already holds marks, so create a new exam instead. A special exam may carry
a combined subject as a paper, but never together with one of its components.

## 3. Create the exam

`Exam → Add Exam`. Class, Section and Group are dropdowns; the exam **name is
generated** from exam type + session (e.g. *Second Term Examination-2026*), it is
not typed for an ordinary exam.

**Set the group** for classes 9–12. One exam per group is the clean model:
then marks entry, marks import, seat plan and the result sheet all show exactly
that group's students and subjects, and no group picker appears. An exam without a
group still works — every marks page then offers a group picker — but the exam
matches every group's subjects until you pick one.

### Special exam (বৃত্তি পরীক্ষা / competitive test)

An ordinary exam is a **register**: its cohort is class + section + group, and
every active student in it sits it — there is no way to leave one pupil out.
A **special exam** is the opposite: the candidates and the papers are ticked by
hand, so any student of the institution can sit it whatever their class.

Use it whenever a result must cover *only some* students:

- the class-8 **scholarship / বৃত্তি** test, or
- a term test where one group of pupils sits the full paper and the rest sit
  something else — **both** exams have to be special, otherwise the ordinary one
  picks up the other group's students and prints AB/F (GPA 0.00) for pupils who
  never sat it.

Tick **Special exam (pick students & subjects by hand)** and two panels open:

| Panel | What to do |
|---|---|
| Candidates | Filter by Class / Section, search by name, ID or roll, then tick. *Select all shown* takes everyone the filters leave on screen; the counter above says how many are ticked, and warns when ticks are hidden by a filter. A list of rolls / Student IDs can be pasted into *Quick pick* instead of clicking fifty names. |
| Papers | Tick every paper the exam is held on — including one the pupils never sit makes them all AB/F. |

Rules that hold for a special exam:

- **Class still matters** — it drives the marks distribution (Mark Evaluation)
  and the printed heading, even though the cohort ignores it.
- **Section and group are cleared**: they describe a register, not a hand-picked
  cohort, and the form blanks them on save.
- **Every candidate sits every ticked paper**; the per-student optional subject
  choices of the admission register are not consulted.
- The picker only offers **active, non-archived** students of the institution,
  so a TC/discontinued pupil cannot be a candidate.

**Name.** A special exam may take a title of its own (*Exam name (optional)*,
e.g. *বৃত্তি পরীক্ষা-২০২৬*). Two hand-picked exams of the same class and term
would otherwise be identical in the Exam List: same generated name, same type,
same class, same session. Leave the box empty to keep the generated title.
Ordinary exams ignore the box. The Exam List also prints how many **candidates**
and **papers** each special exam holds.

Everything downstream — marks entry, Excel import, result sheet, summary, Top 10,
rank list, seat plan, result cards — reads the same hand-picked cohort and
papers, so nothing else needs setting up. Use `Exam List → Enter Marks`;
`Exam → Enter Marks` looks an exam up by type + session and can land on the other
exam of the same term.

## 4. Enter the marks

Two routes, same screens:

- `Exam List → Enter Marks` (subject picker for one exam), or
- `Exam → Enter Marks` (pick institution, class, group, exam type, session and
  subject — this creates the exam row if it does not exist yet).

Rules that matter:

- **Leave a box empty when the student did not sit that paper. Never type 0.**
  A blank is stored as "nothing entered" and prints **AB** (Absent) on the result,
  while a 0 is a real mark of zero. Both fail the subject (see the pass rules), but
  only the 0 claims the student sat the paper and scored nothing — keep the record
  truthful.
- Boxes are per configured part (CQ / MCQ / Practical / Weekly Test) and the
  total is added up for you. Re-saving a row overwrites it; nothing is appended.
- Invalid entries are reported per student and skipped, the rest still saves.

### Import from Excel instead

`Exam List → Import Marks` → pick **one subject** → **Download current list**.
The file is built from the **live Student List** for that exam’s class/section/group
(sheet title like `9SC Physics`). If students join or leave, download again — do
not reuse last term’s sheet. Old IDs that are no longer on the roll are skipped
on import. Columns match how teachers already fill marks:

`Roll | ID | Name | CQ | MCQ | PT` (and `WT` when a weekly test is configured).
A subject with no parts has a single `Marks` column instead.

The Physics teacher fills Physics; the Bangla teacher fills Bangla. Do not put
other subjects on the same sheet.

- Identify students by the **ID** column (roll is a fallback).
- Leave a cell blank when the student did not sit that paper — blank is skipped,
  while 0 is a real mark of zero.
- A mark above that part's maximum, an unknown or out-of-scope student, or a
  duplicate row **rejects the whole upload** — nothing is partially imported.

Import writes the part fields (CQ / MCQ / Practical / Weekly Test) and the total,
so *Each part must pass* still works. An older three-column file (`Student ID,
Subject Code, Marks`) is still accepted for the selected subject, but it only
stores a total.

## 5. Check before publishing

Read them in this order:

1. **Result Sheet** (`Exam List → Result Sheet`) — the grid: **AB** for absent,
   `*` and red for a failed subject, hover any cell for the part breakdown and the
   pass mark. A yellow notice at the top lists marks held in **subjects that are
   not assigned to this exam** (they are deliberately excluded from the numbers —
   fix the assignments or the marks, then re-check).
2. **Result Summary / Published Result** — Pass/Fail counts, totals, positions,
   and per-student detail links. It prints in **roll order** (see below).
3. **Top 10** — ranking sanity check: ties share a position, and a student whose
   marks sit only in unassigned subjects must not be ranked.
4. **One result card** — print preview, because that is what parents see.

### Published Result print order (owner decision, 2026-11-03)

The **Published Result** page is a register, not a merit list. Its rows follow
numeric roll order — students without a roll last, ties broken by name then
record ID — on screen, in **Print all / Save PDF** (`?print=1`) and in a normal
browser print; position never decides the row order. Fail / No Marks students
therefore stay in their own roll slot instead of being pushed to a tail.

The computed merit position is still printed, but as the table's **last** column
(after Status), so the printed sheet opens with Roll / ID / Name, like the Result
Sheet's "Place" column. Sorting the rows does not recalculate or change any
student's position. **Top 10** and **Full Rank List** remain merit-ordered
ranking reports. This supersedes the one `exam_result_summary` row of the EX-02
ordering matrix.

A student with no entered marks at all shows `No Marks` and is left unranked. A
student who sat some subjects but not others shows `Fail` with the missed subjects as
**AB** — read those before publishing, because a box left empty by mistake costs
a student their whole result.

### Seeing a result while 1–2 subjects are still unmarked (Provisional Result)

Entering 9 of 10 subjects and opening the Result Sheet is *supposed* to look bad:
a blank assigned subject is graded **F** and counted as 0, so every student in
that class reads Fail with GPA 0.00. That is the correct final reading — but it is
useless as a progress check, and it is dangerous to publish.

`Exam List → Provisional` (or the **Provisional (pending marks)** button on the
result sheet) opens a read-only working sheet for exactly this moment:

- it works on an **unpublished** exam — no publishing is needed to see it;
- a subject with no marks *anywhere* stays a **column**, marked `—`, instead of
  disappearing from the sheet;
- a `—` cell is left out of the total, the percentage, the GPA and pass/fail;
- an entered mark is graded exactly as the official sheet grades it, so a real
  0 or a real low mark **still shows Fail** — provisional never hides bad news;
- **Position is withheld** for any student who still has a pending subject:
  ranking someone on 8 papers against a class that sat 10 is meaningless;
- the top of the page names every subject that still has no marks, how many
  students it is missing for, and links straight to `Enter Marks` for that paper.
  A subject missing for the *whole class* is usually a setup problem (not
  assigned to the class, group mismatch, or **Count** unticked in Mark
  Evaluation) rather than a mass absence.

The provisional page changes nothing: no mark, no publish flag, no result. As
soon as every subject has marks it says so and points at the official sheet. The
official pages keep the F rule (`EXAM_ABSENT_SUBJECT_FAILS`), so a half-entered
exam is never published green — publish only after the provisional page reports
all subjects complete. Bengali walkthrough: [`docs/PROVISIONAL_RESULT_BN.md`](docs/PROVISIONAL_RESULT_BN.md).

## 6. Publish

`Exam List → Publish`. Publishing only gates the result pages (sheet, summary,
Top 10, detail, card) — an unpublished exam redirects those visitors to the exam
list, and the result card carries a *DRAFT* banner if printed anyway.

After publishing, the printable **Published Result Sheet**
(`Exam List → Published Sheet`, also linked from the result sheet and the
Published Result list) is the office copy handed to guardians: the school
letterhead and class info box (Year / Class / Section-Group / Pass Rate in
Class / Total A Plus / Golden A Plus), one row per student in roll order
(Roll No., ID No., Student Name, Grade, GP, Total, Place, A Plus, Fail,
Comments), and a closing Section/Group summary box with the Controller of
Exam / Head Teacher signatures. The letterhead, the "Guide Teacher" line and
"Page x of y" repeat on every printed page, with the print date, print user
and copyright line under the rule. **Golden A Plus** counts only students with
A+ in *every* paper (stricter than GPA 5.00, which the **Total A Plus** row
counts); the info box prints the class pass rate truncated ("54 %"), while the
closing summary prints the exact rate ("54.86 %"). Print with the page's
Print / Save PDF button (A4 portrait).

Two more pages use the same portrait sheet (letterhead + class info box +
ruled register):

- **Top Ten** (`Result Analysis → Top 10`, or the Top 10 button on the result
  pages) prints "Top Ten (10)" in merit order with the columns Roll No. / ID
  No. / Student Name / Grade / GP / Total / Place / A Plus / Fail / Comments.
  Place prints as an ordinal (1st, 2nd, … 10th); **A Plus** is the student's
  A+ subject count and **Fail** the failed subject count; **Comments** writes
  `Golden` for a Golden A Plus and `Potential` for a student exactly one paper
  away from one. The Controller of Exam / Head Teacher overlines close it.
- **Published Result** (`Exam → Published Result`) keeps its own columns —
  Roll, ID, Name, Total, Percentage, GP, Grade, Status, Place — and now prints
  A4 portrait, chunked 40 rows to a sheet: `Print all / Save PDF` gives a
  letterhead on every page, no student split across a page break, and a footer
  with "Page x of y", the print date and the print user. The closing summary
  box (Total Student / Pass / Fail / Pass Rate) and the two signatures appear
  on the last sheet only.

**Only an administrator can delete an exam** (the Exam department cannot). Use
that for a mistaken exam, not for routine corrections. Marks behind a published
exam are **locked** — see the next section for how a correction is made.

## 7. Correcting a published result

Publishing is what makes the sheet official, so the marks behind it are locked
from that moment: `Enter Marks` and `Import Marks` refuse to save anything for a
published exam and say so on the page.

To make a correction:

1. Open `Enter Marks` (or `Import Marks`) for that exam and press
   **Unlock to edit published result**.
2. Save the corrected marks — the register, summary, ranking and result cards
   all follow straight away.
3. Re-check the result sheet and **reprint** anything already issued: a corrected
   mark can change a GPA, a position and a Pass/Fail.

Both the unlock and every write made while unlocked are written to the audit
log, and so is every write the lock refused. The unlock lasts for your login
session on that exam; unpublishing clears it, so re-publishing starts locked
again. Set `EXAM_LOCK_PUBLISHED=False` to switch the lock off entirely — not
recommended, because it removes the only warning between a typo and a result
that has already gone home with a student.

### Getting to the right subject quickly (Ctrl/Cmd + Click)

**Where:** only the **Result Sheet** (subject cells) and the **Full Rank List** (rows).
Student detail, result card, summary and analysis pages have no shortcut (owner decision, EX-07).

**Who:** only accounts with `students.add_exammark` — the same permission the `Enter Marks`
page enforces on the server. Without it the pages render **no** correction URL, `data-*`
attribute, tooltip hint, link or script at all (nothing hidden in the HTML), and typing the
URL by hand still gives 403. `change_exammark` alone is not enough.

**How:** hold **Ctrl** (Windows/Linux) or **Cmd** (macOS) and **left-click** a subject cell —
that subject's `Enter Marks` page opens **in a new tab**, same exam and same group, so the
register stays open. On the Full Rank List a click on a row (not on a link inside it) opens
the exam's `Enter Marks` subject chooser. The Religion column opens the paper *that student* sits.

| Action | Result |
|---|---|
| Plain click, print | nothing — register reading/printing is untouched |
| Ctrl/Cmd + left-click | correction page in a new tab |
| Shift/Alt + Ctrl/Cmd, middle- or right-click, keyboard activation | nothing (browser default) |
| Links/buttons inside a row | normal browser behaviour, never hijacked |
| Touch / pen / long-press (mobile) | **off** — no accidental correction page |

**Without the keyboard shortcut:** a visible **Correct marks (choose subject)** button in the page
toolbar (hidden when printing) opens the same `Enter Marks` chooser in a new tab with the group kept.

**Limits:** the shortcut exists only on published results (unpublished exams redirect from these pages).
It never bypasses the published-marks lock: the opened page is still locked until
**Unlock to edit published result** is pressed and every blocked/allowed write is audited.
Exam/institution scoping is server-side — a tampered exam or subject id gives 404 or a redirect and saves nothing.

---

## Housekeeping that affects results

- **Duplicate subjects.** `Bangla 1st Paper` and `BANGLA FIRST PAPER` are two rows,
  so marks split between them and both can show up as a separate subject column.
  Back up, then run `python manage.py merge_duplicate_subjects` (dry run), check
  the KEEP/MERGE report, then `--apply`. See
  [`DEPLOY_NOTES.md`](DEPLOY_NOTES.md) for the exact steps.
- **Section on the exam.** Blank section = the whole class. Set it to publish one
  section at a time.
- **Zero-padded classes.** `9` and `09` are treated as the same class everywhere in
  the exam module; if a new screen ever filters on a raw string, that is a bug.
