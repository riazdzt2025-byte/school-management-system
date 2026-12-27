# School Management System (Django)
A web-based Student Management System built with Python and Django, inspired by real-world school administration software. This project demonstrates core full-stack web development skills including database design, CRUD operations, and form handling.

## Demo
An isolated, read-only demo using the same application can be deployed as a separate service. See [ডেমো সেটআপ](docs/DEMO_BN.md). A separate deployed demo URL is not created by this repository change.

Existing website: https://school-management-system-27mn.onrender.com/ (do not assume this is the isolated demo).

**Live Demo:** https://school-management-system-1-471x.onrender.com/ — this is the default `DEMO_URL` (set it to `''` to hide the demo buttons; see `docs/DEMO_BN.md`). Mind the host name: it ends in `471x` (digit **1**), not `47lx` (letter l) — the look-alike spelling is a dead link. The demo buttons sit in the side card of both `/login/` and `/signup/` (and in the layered back-card strip behind the main card).

**Guides & backup (in-app):** every signed-in user gets a Bengali usage guide at `/guide/` — teachers see the phone-first workflow (login → My Classes → Enter marks → corrections), staff/superusers additionally see the admin setup tutorial with the department→permission table. Superusers also get `/backup/`: create a verified backup from the web and download it as a ZIP to keep off the server — step-by-step in [`docs/BACKUP_TUTORIAL_BN.md`](docs/BACKUP_TUTORIAL_BN.md).

## Features
- **Student Management (Full CRUD)**
  - Add new student records through a web form
  - View all students in a structured list
  - Edit existing student information
  - Delete student records with confirmation
- **Subject Management**
  - Store subject details (code, name, full marks)
- **Student-Subject Relationship**
  - Track which subjects each student is enrolled in, along with their marks
- **Search**
  - Search students by name, roll, or class
- **Admin Panel**
  - Full Django admin interface for data management
  - Inline subject/marks entry when adding a student
  - Custom branded admin header
- **Office Module**
   - Transfer Certificate issue and print workflow
   - Character, Study, and Bonafide certificate workflow
   - Class/section student summary with gender counts
   - Student Excel import
   - Update Student IDs by Roll from Excel (Office → Update Student IDs or the Students list): preview before saving, handle ID swaps, and skip repeated/unknown rolls without blocking valid rows
- **Exam Module**
   - Exam and subject-wise bulk marks entry
   - Result sheet, summary, detail result, result card, and top-10 views
   - Published Result Sheet: office printout with letterhead, class info box, roll-order result table and signatures
   - Indoor/outdoor seat-plan generation
   - Teacher signature sheet
   - Exam publish toggle
   - Copy Exam: open the next round (e.g. the annual final scholarship model test) from a previous exam's setup — candidates and papers carry over pre-ticked; marks, publish state and seat plan never copy
- **Admin/HR Module**
   - Employee CRUD
   - Employee status changes and status history
- **Accounts Module**
   - Student-wise money receipts
   - Vouchers with paid/unpaid status
   - Employee salary sheets
   - Finance dashboard with collection and expense aggregates
   - Bulk student promotion by class and section
- **Attendance Correction & Calendar**
   - Per-record correction with a mandatory reason and old/new audit trail
   - Monthly calendar with colour-coded P/A/L/H days and no-record state
   - Monthly summary and CSV export; holidays excluded from the rate
- **Notice Board**
   - Publish dated notices (everyone / staff / students, optional class) with draft, scheduled, active and expired states
   - Active notices appear automatically on the dashboard; full audit trail
- **SMS (templates, composer, log)**
   - Reusable per-institution SMS templates
   - Compose one message for a class/section — guardian numbers resolved and deduped
   - Every composition recorded in the message log (no live gateway yet)
- **Class Routine**
   - Weekly Saturday–Friday × period grid per class/section with subject, teacher, room and times
   - Duplicate-slot guard, print view, audited add/edit/delete
- **Lesson Plan (পাঠ-সংকল্প)**
   - Teachers file and submit their own plans; Office approves or rejects with a reason
   - Draft → Submitted → Approved/Rejected lifecycle with audit and institution scoping
- **Teacher Assignment Registry**
   - Teacher ↔ class/section/subject/session assignment with validation
   - Teacher numbers = founding year + institution number + that branch's own serial
     (e.g. 2011 02 0001 = School 2's first teacher), allocated once, never reused
   - Assign a teacher by typing the number: class → section → subject narrow themselves, session defaults
   - HR/Office permissions, audit trail, employee assignment tab
   - Assigned teachers printed on the exam signature sheet
- **Payroll Period Lock**
   - Lock a salary sheet to freeze its amount/status/date
   - Audited lock/unlock; edit and delete refused while locked
- **Access Control**
   - Django authentication and permission-protected operations
   - Department groups for Admission, Exam, HR, and Accounts
   - Creator tracking for money receipts, vouchers, salary sheets, and status changes
- **Long-form Usability**
   - Every long entry screen (student admission, marks entry, admission application,
     receipts/vouchers/salary, TC/certificates, promotion, teacher assignment, exam
     setup) pins its Save and adjacent navigation actions to the top of the screen;
     marks entry also exposes Back to Subjects and Exam List without scrolling
   - The bar remains visible while editing, forwards Save to the real button
     (keeping `name`/`value`, `confirm()` and browser validation), follows a
     disabled Save, and never prints. The original controls stay available if
     JavaScript is off; the teacher phone navigation and “back to top” stay at the bottom
   - Opt-in: `data-sticky-save` on the `<form>`, `data-sticky-save-button` on
     button(s), and optional `data-sticky-save-link` for navigation links
     (`students/static/students/js/sticky_form_actions.js`); adjacent footer links
     are also detected automatically

## Tech Stack
- **Backend:** Python, Django 6.1
- **Database:** SQLite (development)
- **Frontend:** HTML, CSS, Bootstrap 5 (Django Templates)
- **Deployment:** Render.com (Gunicorn) · Vercel (serverless — [`docs/VERCEL_DEPLOY_BN.md`](docs/VERCEL_DEPLOY_BN.md))
- **Version Control:** Git & GitHub

## Screenshots
### Dashboard
![Dashboard](dashboard.png)
### Student List
![Student List](student_list.png)
### Add Student Form
![Add Student](add_student.png)
### Student Detail
![Student Detail](student_detail.png)

## Project Structure
<img width="466" height="276" alt="image" src="https://github.com/user-attachments/assets/c0c7d0f9-d3b7-4762-b92b-50d41ef1a631" />

## Documentation

- [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) — full module status, verification evidence (550 Django + 6 Node tests), and what is still live-unverified.
- [`docs/TASK_BACKLOG.md`](docs/TASK_BACKLOG.md) — P0–P2 backlog with complete/partial/missing/unverified status, priority, and acceptance per task.
- [`docs/BACKUP_AND_RESTORE.md`](docs/BACKUP_AND_RESTORE.md) — backup runbook: what is backed up, how to back up/restore, retention.
- [`docs/BACKUP_RESTORE_GUIDE.md`](docs/BACKUP_RESTORE_GUIDE.md) — operator guide: which command for which failure, backup / retention / encryption / off-box copy, drills, production restore.
- [`docs/DATA_SAFETY_STATUS.md`](docs/DATA_SAFETY_STATUS.md) — what is protected against (app failure vs. database loss vs. accidental deletion vs. media loss), and what is verified locally versus still unverified in production.
- [`docs/VERCEL_DEPLOY_BN.md`](docs/VERCEL_DEPLOY_BN.md) — **বাংলায়: Vercel-এ ডিপ্লয়** — `vercel.json`/`api/index.py` কীভাবে কাজ করে, Production (Neon + S3) বনাম Demo (`VERCEL_DEMO=1`) সেটআপ, environment variables, migrate, সীমাবদ্ধতা ও ট্রাবলশুটিং।
- [`docs/FREE_TIER_MEDIA_STORAGE.md`](docs/FREE_TIER_MEDIA_STORAGE.md) — why `USE_S3` is needed on Render free tier and how to wire an S3-compatible bucket.
- [`docs/OWNER_RENDER_OPS_TUTORIAL.md`](docs/OWNER_RENDER_OPS_TUTORIAL.md) — step-by-step owner tutorial for Render persistent disk / bucket / cron.
- [`docs/PRODUCTION_CHECKLIST.md`](docs/PRODUCTION_CHECKLIST.md) — P0-7 live checklist before release.
- [`docs/OFFLINE_LOCAL_SERVER_BN.md`](docs/OFFLINE_LOCAL_SERVER_BN.md) — **বাংলায়: ইন্টারনেট না থাকলে (৫–৭ দিন) কীভাবে কাজ চালাবেন** — অফিসের এক কম্পিউটারে সার্ভার (`manage.py serve_local`), একবারের সেটআপ (`manage.py offline_setup`), প্রতিদিনের ব্যাকআপ, নেট ফিরলে লোকাল বনাম ক্লাউড কোনটা “আসল”, আর ব্রাউজারের “সংযোগ নেই” বাংলা পাতা।
- [`docs/SUBJECT_WORKFLOW_BN.md`](docs/SUBJECT_WORKFLOW_BN.md) — বাংলায়: নতুন বিষয় কোথায় যোগ ও assign করবেন, নম্বর বণ্টন কোথায় সেট করবেন, কোথা থেকে নম্বর দেবেন, কোথায় publish করবেন, আর বিষয় না দেখালে কী কী পরীক্ষা করবেন।
- [`RESULT_PUBLISHING_GUIDE.md`](RESULT_PUBLISHING_GUIDE.md) — marks, CQ/MCQ/Practical/Weekly Test split, pass rules, publishing results, and the Excel import template.
- [`docs/PROVISIONAL_RESULT_BN.md`](docs/PROVISIONAL_RESULT_BN.md) — বাংলায়: ১০ বিষয়ের পরীক্ষায় ১/২ বিষয়ের নম্বর বাকি থাকলে সবার F আসে কেন, এখনই অস্থায়ী ফল দেখার Provisional পাতা, বিকল্প উপায়, আর বিষয়ে নম্বর দিতে না পারলে কোথায় দেখবেন।
- [`docs/RESULT_PERFORMANCE_BN.md`](docs/RESULT_PERFORMANCE_BN.md) — রেজাল্টের delay কমানোর পরিবর্তন, মাপা query reduction, regression/browser প্রমাণ এবং local static assets-সহ deploy checklist।
- [`DEPLOY_NOTES.md`](DEPLOY_NOTES.md) — what to check after a deploy to Render, including the duplicate-subject cleanup.
- [`GROUP_RULE_DEPLOY_NOTES.md`](GROUP_RULE_DEPLOY_NOTES.md) — group logic (groups only from class 9) and deploy notes.

## How to Run Locally

`requirements.txt` pins Django 6.1, which needs **Python 3.12+**. On Python 3.11
install Django 5.2 instead (`pip install "Django>=5.2,<6"`) — this project uses no
6.x-only API, and the test suite passes on both.

1. Clone the repository
   ```
   git clone https://github.com/riazdzt2025-byte/school-management-system.git
   cd school-management-system
   ```
2. Install dependencies
   ```
   pip install -r requirements.txt
   ```
3. Apply migrations
   ```
   python manage.py migrate
   ```
4. Load the institution data
   ```
   python manage.py loaddata students/fixtures/institutions.json
   ```
5. Create an admin user
   ```
   python manage.py createsuperuser
   ```
6. Run the development server
   ```
   python manage.py runserver
   ```
7. Run the test suite
   ```
   python manage.py test students
   ```
8. Open in browser
   - Main site: http://127.0.0.1:8000/
   - Admin panel: http://127.0.0.1:8000/admin/

Behind an HTTPS reverse proxy (Render, Nginx) set `TRUST_FORWARDED_PROTO=True`
and `CSRF_TRUSTED_ORIGINS=https://your-host` — without them, login POSTs fail with
a CSRF 403. See [`.env.example`](.env.example).

### Database on Neon (app stays on Render)

The app reads `DATABASE_URL`, so the database can live anywhere Postgres does —
including [Neon](https://neon.tech) instead of Render's own Postgres (whose free
tier expires after 30 days):

1. Create a Neon project (pick a region near the Render service) and copy its
   connection string, keeping `?sslmode=require`.
2. In Render → service → **Environment**, set `DATABASE_URL` to that string.
3. Redeploy. `scripts/render_start.sh` runs `migrate` + `ensure_baseline_data`
   on boot, so an empty Neon database is brought up automatically.
4. Moving existing data: with the old `DATABASE_URL` still set, run
   `manage.py backup_data` (writes a `pg_dump` custom-format `db.dump`), then
   point `DATABASE_URL` at Neon and run
   `manage.py restore_backup --backup <backup-folder> --yes` — it restores into
   whichever database is configured. Both commands need the PostgreSQL client
   tools (`pg_dump` / `pg_restore`) on `PATH`.

Idle Neon computes suspend; Django's connection health checks are enabled so
the first request after a cold start reconnects instead of erroring.

### Deploy on Vercel (serverless, optional)

Vercel runs the app as a Python serverless function (`api/index.py` +
`vercel.json`), with two shapes chosen by environment variables:

- **Production:** set `DATABASE_URL` (Neon/Vercel Postgres), `SECRET_KEY`,
  `DEBUG=False` and the `USE_S3` bucket variables. Host/CSRF entries for the
  rotating `*.vercel.app` URLs are added automatically from Vercel's own
  `VERCEL_URL` / `VERCEL_BRANCH_URL` / `VERCEL_PROJECT_PRODUCTION_URL`.
- **Demo:** set `VERCEL_DEMO=1` and no `DATABASE_URL` — a throwaway SQLite
  database in `/tmp` is migrated and seeded with fictional rows per instance,
  and every write is refused.

Vercel has no persistent disk and no cron, so backups (`manage.py backup_data`,
`scripts/backup_cron.sh`) cannot run there and uploads need S3. Full Bengali
walkthrough: [`docs/VERCEL_DEPLOY_BN.md`](docs/VERCEL_DEPLOY_BN.md).

## Roadmap — portfolio status (2026-09-17, `main` @ ee2bc7b)

> Checked against `docs/PROJECT_STATUS.md` §3. Branch `main` is the source of truth — see that file for evidence per item. Two items remain owner/live-only (Postgres switch + `USE_S3` bucket — both CI-proven, free-tier portfolio can stay on SQLite + filesystem with documented trade-off).

- [x] Enforce the exam publish flag on every result view and result-card endpoint
- [x] Add Excel import for exams and bulk exam marks (per-subject import + template download)
- [x] Add a proper admission application model and application form workflow (`AdmissionApplication` with office→accounts state machine)
- [x] Add Office approval and handoff to Accounts
- [x] Add class-wise Accounts confirmation and payment approval (`Fee` schedule pre-fills & warns on mismatch)
- [x] Generate receipt numbers and MoneyReceipt records automatically after approved payment (`ADM-YYYY-…` + `RC-…`)
- [x] Add admission-room next-step status and receipt verification workflow — partial: `next_step` via workflow; no separate receipt-verification step (not requested)
- [x] Add promotion history, academic session validation, and rollback support (history + rollback + `PromotionBatch.institution`)
- [x] Add audit history for changes to students, exams, employees, and financial records (`AuditLog` + `changed_fields` on edits)
- [x] Add automated tests for permissions, imports, result publishing, approvals, and receipts — 550 Django + 6 Node, CI on sqlite & `postgres:16`
- [x] Display subjects and marks on the student detail page (Subjects tab = live `SubjectRequirement` assignments)
- [x] Attendance module (bulk mark, report, summary + sidebar group)
- [x] Fees and payment workflow enhancements (fee schedule, auto receipts, server-side `MinValue(0)` validation, rate limiting)
- [ ] Switch to PostgreSQL for production — code ready (`DATABASE_URL` via `dj-database-url`), **CI proven on `postgres:16`**; live `DATABASE_URL` switch still owner-only (see `docs/PRODUCTION_CHECKLIST.md`)

## 📋 Release work plan — 28 session prompts

এই রিলিজের কাজ ২৮টি ক্রমিক সেশন-প্রম্পটে ভাগ করা আছে (যাচাই → Exam → Office → Dashboard/security → Attendance → Employee → final verification)।

| দরকার | ফাইল |
|---|---|
| সব প্রম্পটের ক্লিকযোগ্য লিংক (md · copy-paste text · START block · Word) | [`docs/prompts/LINKS.md`](docs/prompts/LINKS.md) |
| কোন প্রম্পট চলছে / শেষ হয়েছে | [`docs/prompts/PROGRESS.md`](docs/prompts/PROGRESS.md) |
| নতুন সেশনে শুরু করার নিয়ম (মাত্র ২টি জিনিস পাঠাতে হয়) | [`docs/prompts/HANDOFF-START.md`](docs/prompts/HANDOFF-START.md) |
| PDF (কভার + সূচি + ২৮টি, ৮৯ পৃষ্ঠা) | [`docs/prompts/export/School-Prompts-28-BN.pdf`](docs/prompts/export/School-Prompts-28-BN.pdf) |
| Word (সব একসাথে / প্রতি সেশনের আলাদা ফাইল) | [`docs/prompts/export/`](docs/prompts/export/) |

```bash
python3 scripts/show_prompt.py        # ২৮টির তালিকা
python3 scripts/show_prompt.py 4      # START-ব্লক + পুরো প্রম্পট ০৪, কপি-রেডি
```

**লোকালি নামানো (git ছাড়াও চলে):**

```bash
git checkout main && git pull     # ✅ PR #34 merge হয়েছে — সব প্রম্পট ফাইল main-এ
bash scripts/fetch_prompts.sh     # অথবা git ছাড়া: শুধু docs/prompts → ./prompts-bundle/
```

## Author
**Habib** — Learning full-stack web development while building real-world projects.
[GitHub Profile](https://github.com/riazdzt2025-byte)

Developed by **riOn Dev**.
```

