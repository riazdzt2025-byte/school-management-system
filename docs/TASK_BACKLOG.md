# Task Backlog — first production release scope

_Last updated: ২০২৬-১২-১৪ (উপরে ভেসে থাকা সেভ ও নেভিগেশন বার — UX-SAVE-1..3, শুধু template/static; previous: ২০২৬-১২-০৯ office/LAN offline arrangement — see the 2026-12-09 update below; previous: ২০২৬-১১-০৪ re-verification session `arena/c0cb5ee3`, base `aec57cd` = `origin/main` after PR #83 — user-referenced branch `arena/6c9ccd2f-school-management-system` does not exist on remote; AT-01, AT-02, EM-01, EM-03 + DB-02/DB-03 + FN-01 merged via PR #80; full **1176 Django + 29 Node pass**, `check` 0, `makemigrations --check` clean (leaf 0054); EM-02 owner-policy blocked; live ops unverified)_
_Priorities: P0 = required before first production release · P1 = after release · P2 = optional_
_Status values verified this session: **Complete** / **Partial** / **Missing** / **Unverified** — see tables. Every remaining task lists Task ID, purpose, status, evidence, priority, dependencies, acceptance, tests, migration/data risk, decision, and small-session scope._

## Update — 2026-12-14 · বড় ফর্মে নিচে স্ক্রল না করেই সেভ · ✅ কোড/টেস্ট সম্পন্ন (live-unverified)

**User request (৪번):** *“ইনপুট সেভ করার জন্য স্ক্রলিং করা লাগে, নিচে গিয়ে সেভ এ ক্লিক করা লাগে, বিব্রতকর।”*

| Task | Status | Evidence |
|---|---|---|
| **UX-SAVE-1** উপরে-পিন করা সেভ ও নেভিগেশন বার | **Complete (local)** | `students/static/students/css/sticky_form_actions.css` + `students/static/students/js/sticky_form_actions.js`; `base.html` (ও standalone public admission পাতায়) লোড হয় |
| **UX-SAVE-2** কোন ফর্মে | **Complete (local)** | অপ্ট-ইন মার্কার: ফর্মে `data-sticky-save`, বাটনে `data-sticky-save-button`, নেভিগেশনে `data-sticky-save-link` (পাশের footer লিংক অটো শনাক্ত)। ২১টি দীর্ঘ ফর্মে যুক্ত (শিক্ষার্থী ভর্তি/সম্পাদনা, ভর্তি আবেদন ও পাবলিক আবেদন, নম্বর এন্ট্রি, মার্ক ইভ্যালুয়েশন, হাজিরা, ইমপোর্ট, মনি রিসিট/ভাউচার/বেতন, TC/সার্টিফিকেট, প্রমোশন, শিক্ষক অ্যাসাইনমেন্ট, পরীক্ষা তৈরি, নোটিশ/রুটিন/পাঠ-পরিকল্পনা, সিট প্ল্যান) |
| **UX-SAVE-3** ব্যবহার-নির্দেশনা | **Complete (local)** | `/guide/`-এ বাংলা ধাপ ৭ (*উপরে ভেসে থাকা সেভ ও পেজের লিংক*), `id="sticky-save-tip"` |

**নিয়ম:** বার সবসময় উপরে থাকে; নিচের আসল বাটন/লিংক JavaScript চালু থাকলে আর দেখায় না, JavaScript বন্ধে fallback থাকে; ক্লিক আসল বাটনেই যায় (name/value, `confirm()`, ব্রাউজার ভ্যালিডেশন অপরিবর্তিত); নম্বর এন্ট্রিতে Back to Subjects ও Exam List উপরে আছে; সারি-অ্যাকশন/টগল ফর্ম ছোঁয়া হয় না; প্রিন্টে বার থাকে না; ফোনে শিক্ষকের বটম-নেভিগেশন ও “উপরে ফিরুন” বাটনের সঙ্গে ওভারল্যাপ হয় না।

**প্রমাণ:** `students/test_sticky_form_actions.py` ও `students/js/sticky_form_actions.test.js`; সম্পূর্ণ Django suite **1561 (5 skipped)**, Node **105 pass**, ডেস্কটপ/মোবাইল ব্রাউজারে উপরের বার, নেভিগেশন, সেভ ও no-JS fallback যাচাই; `check` 0; `makemigrations --check` clean (কোনো নতুন migration নেই — শুধু template/static)।

---

## Update — 2026-12-09 · অফিস (লোকাল) সার্ভার — ইন্টারনেট ছাড়া কাজ · ✅ কোড/টেস্ট সম্পন্ন (live-unverified)

**User request:** *“৫–৭ দিন নেট নাই তখন আমি প্রতিষ্ঠানের কাজ করব কিভাবে … যা লাগে কর।”*

| Task | Status | Evidence |
|---|---|---|
| **OFL-1** `LOCAL_SERVER` মোড | **Complete (local)** | LAN হোস্টে চলে, HTTPS redirect/Secure cookie বন্ধ, photos local disk-এ; fallback SECRET_KEY এখানেও প্রত্যাখ্যাত। `students.W016` (সব check) + `students.E017` (deploy check-এ পাবলিক হোস্ট = Error)। CI-তে ২টি নতুন deploy-guard step। |
| **OFL-2** এক কমান্ডে অফিস ইনস্টল | **Complete (local)** | `manage.py offline_setup` — `.env` (নিজের SECRET_KEY), migrate, প্রতিষ্ঠান, অ্যাডমিন, `collectstatic`; রিমোট DB দেখলে থেমে যায়; `--write-env/--force/--lan-host`। |
| **OFL-3** অফিসে সার্ভার চালানো | **Complete (local)** | `manage.py serve_local` (waitress, `0.0.0.0`, LAN ঠিকানা ব্যানার) + `scripts/start_local.bat` / `.sh`। লোকাল মেশিনে 200 যাচাই। |
| **OFL-4** “সংযোগ নেই” বাংলা পাতা | **Complete (local)** | `/offline/` + `/sw.js` (`OFFLINE_SHELL`, ডিফল্ট বন্ধ); worker শুধু ওই এক পাতা ক্যাশ করে — কোনো ডেটা/POST নয়; ফ্ল্যাগ বন্ধে self-unregister। |
| **OFL-5** ঘড়ি ঢাকার সময়ে | **Complete (local)** | `TIME_ZONE=Asia/Dhaka` ডিফল্ট (env override), `views.py`-এ `date.today()` → `timezone.localdate()` (৬টি)। রাত ১২–৬টার “আজ” আর পিছিয়ে যায় না। |
| **OFL-6** CDN-শূন্য পাতা | **Complete (local)** | public admission ৩টি পাতা + `employee_detail.html` লোকাল vendor assets ব্যবহার করে, তাই LAN কম্পিউটারেও ঠিক দেখায়। |
| **OFL-7** দুই সার্ভারের তথ্য মেলানো | **Missing (ইচ্ছাকৃত)** | কোনো sync নেই; `docs/OFFLINE_LOCAL_SERVER_BN.md` §৮-এ পদ্ধতি (একটাই “আসল” ধরা, কাগজ/Excel কপি দেখে হাতে তোলা)। দুই দিকের অটো-sync ডেটা-সুরক্ষা নীতির (§২ এক লেখার DB) বিরুদ্ধে। |

**প্রমাণ:** `students/test_offline_local_server.py` **৪৩ pass**; full `manage.py test students` → **1542 OK** (5 skipped); `node --test students/js/*.test.js` → **90 pass**; `check` 0; `makemigrations --check` clean (leaf `0063`, নতুন migration নেই)। ইচ্ছাকৃত pin-হালনাগাদ: `test_admission_capacity_trend` (UTC→Dhaka), `test_route_guards` (২টি নতুন পাবলিক রুট), `test_public_admission_status` (`internal_targets`-এ `/static/` বাদ)।

**এখনো বাকি (owner/live):** আসল অফিস কম্পিউটারে `offline_setup` + `start_local.bat`, আসল মোবাইল দিয়ে ল্যান ঠিকানা, রাউটারের ইন্টারনেট কেবল খুলে §৩.৪ চেকলিস্ট, প্রতিদিনের ব্যাকআপ অভ্যাস, এবং নেট ফেরার পর কোনটা “আসল” সার্ভার — সেই সিদ্ধান্ত।

---

---

## Status legend

- **Complete** — code + migration (if any) + tests land, verified by `manage.py test students` pass in this session (৬৬৮)
- **Partial** — code exists but live switch / bucket wiring / doc tick / behavior gap still owner-only or small fix needed
- **Missing** — not built, intentionally deferred (large / destructive) or quick-fix not yet done
- **Unverified** — needs live Render check, cannot be verified from sandbox (rule 7)


## Update — 2026-11-03 · remaining-work session (`arena/e2d5c9b9`) · ✅ কোড/টেস্ট সম্পন্ন

**User request:** "arena/1928885f-school-management-system এর বাকী কাজ করে মেইনে মার্জ করে দাও।" The referenced branch **does not exist** on the remote (`git ls-remote --heads origin` + GitHub branches API; 84 branches, none matching). The remaining backlog was completed on the session branch `arena/e2d5c9b9-school-management-system` (base `9ff07f4` = `origin/main`) and merged via PR.

| Task | Status | Evidence |
|---|---|---|
| **AT-01** Attendance entry/correction | **Complete** | `correct_attendance` page (Office/Exam + `change_attendancerecord`, mandatory reason, old/new AuditLog, future-date block), report filters + Correct link, invalid status skipped, shared rate helper. New `test_attendance_correction_calendar.py`. |
| **AT-02** Attendance calendar / accuracy | **Complete** | `attendance_calendar` (server-rendered month grid, P/A/L/H, no-record, month rollover, print CSS) + `attendance_calendar_export` (CSV monthly summary). Rate `(P+L)/(P+A+L)`, H excluded, archived excluded; summary + employee detail use the same helper. |
| **EM-01** Teacher assignment | **Complete** | `TeacherAssignment` model + migration `0052`, validation (class offered, employee in institution, subject in curriculum), conditional unique active row, registry UI, HR/Office permissions, audit, employee detail tab, signature-sheet integration. New `test_teacher_assignment.py`. **২০২৬-১১-১৭ শিক্ষক নম্বর (owner সিদ্ধান্ত ৪টি + ২য় রাউন্ড):** `Employee.teacher_no` (migrations `0056`–`0059`) — `2011` + **প্রতিষ্ঠান নম্বর (২ অঙ্ক)** + **সে-প্রতিষ্ঠানের ৪-অঙ্ক সিরিয়াল** (যেমন `2011 02 0001` = স্কুল ২-এর প্রথম শিক্ষক), প্রতিষ্ঠান আলাদা করে সিরিয়াল ১ থেকে, তবু পুরো সিস্টেমে unique; `Institution.number` (কলেজ ১, স্কুল ২, শিশুকানন ৩, মাদ্রাসা ৪ — নতুন প্রতিষ্ঠানে সবচেয়ে ছোট ফাঁকা নম্বর অটো, নম্বর বেরোনোর পর আর বদলানো যায় না), per-branch `DocumentSequence` scope (`TEACHER-01`…), একবারই allot, অবসর/ডিলিটে পুনর্ব্যবহার হয় না, শুধু `designation`-এ teacher থাকলে (অশিক্ষক = `NULL`), migration `0058` পুরোনো নম্বর নতুন ফরম্যাটে বদলে দেয়; Assign Teacher স্ক্রিন এখন **শিক্ষক নম্বর-ভিত্তিক** (Institution/Active লুকানো, সেশন অটো, শ্রেণি→সেকশন/বিষয় স্বয়ংসীমিত), Employee list/detail/admin-এ নম্বর; report `reports/teacher-number-2026-11-17.md`. |
| **EX-MC** Mark correction applications | **Complete (২০২৬-১১-১৯)** | `MarkCorrectionRequest` (migration `0060`): Office ড্রাফট ফাইল করে → প্রিন্ট করা আবেদনে শিক্ষকের সই → সাবমিট (নম্বর লক) → **Exam বিভাগ** অনুমোদন করলে তখনই `ExamMark`-এ নম্বর লেখা হয়, প্রত্যাখ্যানে কারণ বাধ্যতামূলক; অনুমোদনের আগে আবেদনকৃত নম্বর **কোনো রেজাল্ট শিট/র‍্যাংক/রেজাল্ট কার্ডে পড়া হয় না** (owner-শর্ত), স্টেল-আবেদন গার্ড, এক মার্কে একটাই খোলা আবেদন, সব ধাপ AuditLog-এ; লিস্টে প্রতিষ্ঠান/শ্রেণি/সেকশনসহ প্রিন্টযোগ্য রেজিস্টার; সাথে সিগনেচার শিট/স্যালারি তালিকা/অ্যাসাইনমেন্ট তালিকায় শিক্ষক নম্বর — `test_mark_correction_request` **২৫**, full **১৩৩৫ Django + ৬৩ Node**, leaf `0060`; report `reports/mark-correction-2026-11-19.md`. |
| **TCH-01** শিক্ষকের নিজের লগইন ও নিজের ক্লাস | **Complete (২০২৬-১১-১৭)** | `Employee.user` (migration `0061`) — employment record-এ লগইন লিংক করাই শিক্ষক-অ্যাকাউন্ট তৈরির ধাপ, এবং সেই একই লিংক স্কোপ ঠিক করে. নতুন `teacher_scope.py` (সক্রিয় `TeacherAssignment`; সেকশন খালি = পুরো ক্লাস; resigned/OSD = শূন্য; admin কখনো সংকুচিত নয়). লগইনে Teacher ডিপার্টমেন্ট-পিল, লিংক থাকলে `InstitutionAccess(Teacher)` নিজে তৈরি + `Teacher` গ্রুপ; dashboard শিক্ষককে `/teacher/`-এ পাঠায়. **My Classes** (`/teacher/`) ক্লাস·সেকশন·বিষয়·শিক্ষার্থী + Enter marks; **My Corrections** (`/teacher/corrections/`) নিজের শিক্ষার্থীর আবেদন খোলা/প্রিন্ট/**submit** — Approve/Reject শুধু Exam (`can_decide`), ফাইলিং/উইথড্র শিক্ষকের জন্য বন্ধ, হাতে টাইপ করা URL-এও অন্য ক্লাস/বিষয়/প্রতিষ্ঠান ৪০৪ বা রিডাইরেক্ট — `test_teacher_login` **৩২**, full **১৩৬৭ Django + ৬৩ Node**, leaf `0061`; report `reports/teacher-login-2026-11-17.md`. |
| **EM-03** Payroll closed-period lock | **Complete** | `SalarySheet.locked_at/locked_by/lock_reason` (migration `0052`), audited lock/unlock, edit/delete frozen while locked, scoped 404. New `test_payroll_lock.py`. |
| **DB-02** Developer branding | **Verified clean** | `grep -rn "Arena Agent" students/migrations/` → empty; no change needed. |
| **DB-03** SEC-FU-1/SEC-FU-2 | **Verified implemented** | `CACHES` + `RATE_LIMIT_CACHE=locmem\|db` (`test_rate_limit_cache.py`); `sync_user_department_permissions` strips HR/Subjects/Audit at login (`test_department_group_sync.py`). |
| **FN-01** Release verification | **Complete** | `docs/prompts/reports/FN-01.md`; full **1131 Django + 29 Node**, `check` 0, `makemigrations --check` clean (leaf `0052`). Live Render/Postgres/S3/browser **not verified** from sandbox. |
| **EM-02** Leave | **⛔ Blocked (owner policy)** | No leave model / payroll deduction policy; not implemented. Needs written owner policy before code. |

**Full suite:** `manage.py test students` → **Ran 1131 tests — OK**; `node --test students/js/*.test.js` → **29 pass**; `check` 0; `makemigrations --check` clean. New focused tests: **41 pass** (attendance correction/calendar + teacher assignment + payroll lock).

**Still open (owner/live):** EM-02 leave policy; P0-7, P0-8-live, P1-11-live, P1-10-live, D-8 live checks; real browser/print; Postgres CI; production deploy/backup. No production DB, Render, S3 or credentials touched.

---
## Complete backlog at `44cbcc3` (verified 2026-09-17)

| ID | Title | Status | Verified evidence (550 tests) |
|----|-------|--------|-------------------------------|
| P0-1 | Fix student-detail 500 when TC exists (BUG-1) | **Complete** | `school_system/templates/students/student_detail.html` uses `view_tc` + real fields; `test_student_detail_with_transfer_certificate_does_not_500` passes |
| P0-2 | Institution isolation — list-level `?institution=` override (SEC-1/2) | **Complete** | `_resolve_requested_institution` + `_scope_by_allowed_institutions` on `student_list`/`employee_list`/`download`/`archived`/`class_section_summary`; 16 isolation tests |
| P0-3 | Institution isolation — object-level pk views (SEC-3) | **Complete** | `_get_scoped_object_or_404` + `_scope_write_queryset` + `clean_institution` on all read/write/bulk/import/promotion views; 50 isolation tests |
| P0-4 | Promotion institution-scoped (SEC-4) | **Complete** | `PromotionBatch.institution` (0037) + query fallback; rollback/history scoped + Institution column; 3 tests |
| P0-5 | Server-side money validation (SEC-7) | **Complete** | `MinValue(0)` + `MaxValue` on 4 forms; `test_money_validation.py` 8 tests |
| P0-6 | Regression tests for isolation & endpoints | **Complete** | 50 isolation + TC + money + rate-limit; suite 550 green |
| P0-8-tooling | Backup/restore tooling + runbook + disposable drill | **Complete** | `backup_data`/`restore_backup`/`check_backups`/`backup_cron.sh`/`backup_smoke_test.sh`/`render.cron.yaml` + docs; **72** backup tests; drill byte-identical verified locally on sqlite+postgres (CI) |
| P0-10 | Dead-code cleanup | **Complete** | Duplicate route + orphan templates + shadowed `student_detail.html` + admin placeholder removed |
| P0-11 | Single source of truth for group permissions (PERM-1) | **Complete** | `setup_groups` delegates to `ensure_default_groups()`; Exam `delete_exam` drift fixed |
| P1-1 | Voucher institution isolation (SEC-5, D-3) | **Complete** | `Voucher.institution` FK (0036) + scoped list/dashboard/pk 404 + deny-by-default; 6 tests |
| P1-2 | Class-wise fee schedule & payment rules (D-4) | **Complete** | `Fee` model (0038) + pre-fill/warning; `test_fee_schedule.py` |
| P1-3 | Auto receipt numbers | **Complete** | `receipt_no` auto `RC-<year>-<code>`; `test_auto_receipts.py` |
| P1-4 | Navigation: Attendance + Promotion entries | **Complete** | Sidebar Attendance group + Promotion link, permission-gated; `test_navigation.py` |
| P1-5 | Student detail Subjects tab current assignments (D-10) | **Complete** | Uses `get_applicable_subjects`; legacy `StudentSubject` not rendered; `test_curriculum_tab.py` |
| P1-6 | Exam form class choices beyond 1–12 | **Complete** | `ExamForm` choices from `institution.classes`; `test_exam_class_choices.py` |
| P1-7 | Excel import honours `SectionCapacity` | **Complete** | Over-capacity rows skipped; `test_import_capacity.py` |
| P1-8 | Zero-padding tolerance in `save_student_subject_choices` | **Complete** | `class_filter_variants`; test |
| P1-9 | Public admission rate limit (D-5) | **Complete** | 5 POSTs/10 min per-IP cache + banner; `test_rate_limiting.py` |
| P2-1 | CI: GitHub Actions | **Complete** | `workflows/tests.yml`: `check` + `makemigrations --check` + sqlite + `postgres:16` matrix + Node |
| P2-2 | Login rate limiting / lockout | **Complete** | 5 fails → 15 min lockout; `test_rate_limiting.py` |
| P2-4 | Audit for `edit_student`/`edit_employee` | **Complete** | `record_audit` with `changed_fields`; `test_edit_audit.py` |
| P2-5 | Delete stale `.elastic-copilot/memory` | **Complete** | Deleted 2026-08-28 auto-notes |
| P2-6 | Dashboard quick links | **Complete** | Quick actions card, permission-gated; `test_navigation.py` |
| P1-11-tooling | Media storage (S3-compatible) — tooling | **Complete** | `USE_S3` + `media_storage_config()` + `copy_media_to_storage` + E011/W010; `test_media_storage.py` (33); docs. Live bucket wiring is P1-11-live below |
| — | Guardian contact unification (0039-0042) | **Complete** | Backfill blank only, AuditLog archive, RemoveField, required, HMATH mandatory; `test_guardian_contact.py` |
| — | Result analysis (institution-scoped) | **Complete** | 6 views + templates scoped; `test_result_analysis.py` |
| — | Full Rank List + numeric roll order + row-action gating | **Complete** | `full_rank_list.html` + alias, `result_sheet` roll sort, sticky headers, button system, `student_row_actions.js` (6 Node) |

---

## Remaining work — detailed (only these are still open; each lists all required fields)

> অগ্রাধিকার ক্রম (নির্দেশ ৭): যাচাই → নিরাপত্তা ও backup → দ্রুত ব্যবহারযোগ্য সংশোধন → বিষয় ও ফলাফল → Office → Attendance/Employee → Dashboard → final verification। গুরুতর security/data-loss ঝুঁকি সবার আগে। Missing marks ও GPA আগে current vs proposed লিখে owner decision, পরে দুটো আলাদা PR। Accounts full fee engine / guardian portal / online payment future backlog-এ।

### 0) এই সেশনে সম্পন্ন — যাচাই (reference)

**TASK-VERIFY-01 — Isolated test baseline (this session)**
- **Purpose:** বর্তমান checkout (`44cbcc3`) নিরাপদ isolated env-এ verify করা, আগের snapshot-কে main ধরে না নেওয়া।
- **Status:** **Complete** (2026-09-17)
- **Evidence:** `git status` clean, `44cbcc3`=origin/main, `/tmp/audit_venv` Django 5.2.17, `check` 0, `check --deploy` 6 warnings, `makemigrations --check` clean, `test students` 550 OK + Node 6 OK, no prod DB touched (`audit_venv` SQLite), no secrets, disposable data.
- **Priority:** P0 (already done)
- **Dependencies:** —
- **Acceptance:** 550+6 pass, no prod DB, documented in `PROJECT_STATUS.md` §1/§19.
- **Tests:** counted above.
- **Migration/data risk:** none.
- **Decision:** —
- **Small session scope:** done (docs-only + test setup).

---

### P0 — নিরাপত্তা ও backup (সবার আগে, data-loss ঝুঁকি)

#### P0-7 · Production configuration verification checklist (run on Render before release)
- **Task ID & Purpose:** P0-7 — live Render-এ production env/config সঠিক কি না read-only যাচাই।
- **Current status:** **Unverified** (docs ready, live unknown — rule 7)
- **Evidence:** `school_system/settings.py` has DEBUG guard + fallback `ImproperlyConfigured`, `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS`/`TRUST_FORWARDED_PROTO`/`USE_X_FORWARDED_HOST` env parsing; `docs/PRODUCTION_CHECKLIST.md` has 8-item runbook; no live access from sandbox.
- **Priority:** **P0**
- **Dependencies:** — (read-only; owner must provide Render access)
- **Acceptance:** All 8 checked on live and recorded in `HANDOFF.md` §Production state: (1) `DEBUG=False` + real `SECRET_KEY` (fallback not in prod), (2) `ALLOWED_HOSTS` + `CSRF_TRUSTED_ORIGINS` contain prod host `school-management-system-27mn.onrender.com`, (3) `TRUST_FORWARDED_PROTO=True` + `USE_X_FORWARDED_HOST=True` behind proxy, (4) `EXAM_ABSENT_SUBJECT_FAILS` matches school rule, (5) DB engine + persistent disk (sqlite vs postgres, ephemeral vs persistent), (6) group permissions vs `permissions.py` (`setup_groups` now delegates), (7) `merge_duplicate_subjects --apply` state, (8) live backup health (`check_backups` exit 0). Any deviation → new task. No code change in this session.
- **Tests:** n/a (live inspection). Guard: `DEBUG=False SECRET_KEY=<long> python manage.py check --deploy` → 2 optional warnings only expected.
- **Migration/data risk:** none (read-only). Branch rule: never request secret/token in chat; owner pastes into Render env, not chat.
- **Decision needed:** Owner to confirm (a) whether Render cron can read web service DB (if not, backup must use off-box bucket, not `P0B_BACKUP_ROOT` on cron fs), (b) intended `EXAM_ABSENT_SUBJECT_FAILS` value, (c) how many of 6 institutions are live.
- **Small session scope:** Yes — doc update only: fill `HANDOFF.md` table from live inspection (1 PR, no code).

#### P0-8-live · Render backup scheduling / off-box storage / alert wiring
- **Task ID & Purpose:** P0-8-live — daily backup actually সেখানে চলে কি না, এবং off-box copy + alert কাজ করে কি না।
- **Current status:** **Unverified** (tooling Complete, live not run)
- **Evidence:** `backup_data`/`restore_backup`/`check_backups` + `backup_cron.sh` + `render.cron.yaml` + `backup_utils` encryption (openssl/age) + off-box `BACKUP_OBJECT_STORAGE_*` + 72 tests + `backup_smoke_test.sh` (sqlite 15/15, postgres 16/16 locally, CI both engines). `docs/BACKUP_AND_RESTORE.md`, `BACKUP_RESTORE_GUIDE.md`, `DATA_SAFETY_STATUS.md` §7 ordered prerequisites.
- **Priority:** **P0** (biggest open risk if neglected — free-tier SQLite on ephemeral disk wiped on deploy; `FREE_TIER_MEDIA_STORAGE.md` §6)
- **Dependencies:** P0-8-tooling (done), D-8 (DB engine), P0-7 findings
- **Acceptance:** Cron creates `backups/backup-YYYYMMDDTHHMMSSZ/` daily with `db.sqlite3`/`media.tar.gz`/`manifest.json` (SHA OK), `check_backups` exits 0, `HEALTHCHECK_PING_URL` pings success/fail, `fetch_backup --latest` restores to disposable target byte-identical (never prod DB), off-box bucket holds `BACKUP_OBJECT_STORAGE_KEEP` bundles (server-side encrypted, pruned), retention `KEEP_BACKUPS=7` healthy.
- **Tests:** 72 tests cover encryption, file modes (0600/0700), `PG*` env, off-box stub upload, retention, `check_backups` health gate; `backup_smoke_test.sh` end-to-end (CI runs both engines + moto S3 mock). Live still manual proof.
- **Migration/data risk:** none (tooling), but cron fs is ephemeral — `P0B_BACKUP_ROOT` **must** be persistent (paid disk or worker with disk) or off-box bucket; otherwise backup itself is lost on deploy. Ordered prerequisites in `DATA_SAFETY_STATUS.md` §7.
- **Decision needed:** (1) Where to store backups (R2/S3 bucket vs persistent disk worker — owner to choose, we recommend R2 bucket per `FREE_TIER_MEDIA_STORAGE.md`), (2) passphrase location (`BACKUP_PASSPHRASE_FILE` 0600, not `BACKUP_PASSPHRASE` env), (3) health check service (hc-ping.com etc.).
- **Small session scope:** Yes — one PR to document chosen vars in `.env.example` comments only; actual Render cron enable is owner dashboard action (no code).

#### P1-11-live · Create bucket + set 6 env vars on Render (free-tier media durability)
- **Task ID & Purpose:** P1-11-live — student photos redeploy-এ না হারানোর জন্য bucket wiring।
- **Current status:** **Partial (tooling Complete, env Unverified)**
- **Evidence:** `school_system/settings.py:media_storage_config()` + `USE_S3` → `storages.backends.s3.S3Storage`, `checks.py` E011 (missing storages/boto3) + W010 (ephemeral media) + E012 (private student-photo deploy guard), `copy_media_to_storage` command, `requirements.txt` `django-storages==1.14.6 boto3==1.43.90`, `FREE_TIER_MEDIA_STORAGE.md` + `PRODUCTION_CHECKLIST.md` §3, `test_media_storage.py` 39 tests, CI installs.
- **Priority:** **P1** (data-loss risk, but after P0 backup; prompt depends on whether photos already exist)
- **Dependencies:** D-7 (resolved: S3-compatible bucket), P0-7
- **Acceptance:** Owner confirmed student photos remain private (2026-10-07). Use bucket (R2/S3/MinIO) + scoped key; Render env `USE_S3=True` + bucket/credentials (+ endpoint/region for R2/B2), unset `AWS_S3_PUBLIC_BASE_URL`, no public ACL; signed URLs + `Cache-Control: private, no-store`. `check --deploy` must pass `students.E012`; it cannot inspect bucket policy, so owner verifies anonymous access is blocked. A production filesystem (including persistent disk) is rejected without a reviewed authenticated proxy. Old `MEDIA_ROOT` files copied via `copy_media_to_storage --dry-run` then real (free service has no shell — see docs §3 step 4 routes). Live wiring remains unverified.
- **Tests:** `test_media_storage.py` 39 (config/URL/checks/copy/private guard); latest CI runs synthetic private/public deploy checks. No live bucket or redeploy test from sandbox.
- **Migration/data risk:** low (additive, opt-in; half-configured bucket raises `ImproperlyConfigured` at boot instead of silently falling back to wiped disk). No migration.
- **Decision:** private student photos (owner confirmed 2026-10-07); deployed env and bucket anonymous-read policy verification remains owner-only.
- **Small session scope:** Yes — docs-only: no code, just owner dashboard action; a doc PR to tick `PRODUCTION_CHECKLIST.md` after owner confirms.

#### P1-10-live · Switch production DB to Postgres (live switch)
- **Task ID & Purpose:** P1-10-live — ephemeral SQLite ঝুঁকি কমাতে Postgres-এ switch।
- **Current status:** **Partial (CI proven, live not switched)**
- **Evidence:** `settings.py` `dj_database_url.config(default=sqlite, conn_max_age=600)`, `requirements.txt` `psycopg2-binary`, `.env.example` `DATABASE_URL`, `workflows/tests.yml` matrix `postgres:16` (full 550 run twice, conditional unique constraints proven), `BACKUP_AND_RESTORE.md` §9 staged migration runbook.
- **Priority:** **P1**
- **Dependencies:** D-8, P0-7, P0-8-live (backup before switch)
- **Acceptance:** Live `DATABASE_URL` = `postgres://…`, migrations apply, `AttendanceRecord` conditional uniques verified on Postgres (CI), backup taken before switch, rollback plan documented, no data loss.
- **Tests:** CI postgres job green; local not run this session (sqlite isolate). `backup_smoke_test.sh --postgres` drill exists.
- **Migration/data risk:** **Medium — real data migration** (requires own session + backup + approval; never in doc-only session). Do not run without fresh backup (DEPLOY_NOTES hard rule).
- **Decision needed:** Owner to choose (a) stay on SQLite + persistent disk (cheaper) vs (b) Postgres (managed, safer for constraints). Either works; code supports both.
- **Small session scope:** No — needs dedicated session + backup + staging (not small). Listed separately from small fixes.

---

### P1 — দ্রুত ব্যবহারযোগ্য সংশোধন (quick wins, small session each)

#### E1 · Marks import শেষে একই exam-এর import page-এ থাকা — ✅ DONE (2026-09-17)
- **Task ID & Purpose:** E1 — import সফল হলে teacher একই exam-এর import page-এ থাকে (stay-on-page, ?subject=... preserved; was exam_list redirect).
- **Current status:** **Partial** (import works, redirect wrong)
- **Evidence:** `students/views.py:3391-3392` `return redirect('exam_list')` after `len(validated_rows)… imported successfully.`; open PR #23 proposes staying on page but not merged at `44cbcc3`; template `import_exam_marks.html` exists, per-subject validation + group picker works; tests `ExamWorkflowTests.test_import_exam_marks_success` expects current redirect.
- **Priority:** **P1** (usability, small)
- **Dependencies:** —
- **Acceptance:** Successful import → stay on `import_exam_marks` for same `exam.pk` + same `?subject=&group=` (so teacher can import next subject without re-navigating), `messages.success` still shown, `skipped_count` still shown, no double-import on refresh (POST-redirect-GET to same page). Existing `exam_list` redirect path removed or only on explicit “Done” button. PR #23 behavior if approved.
- **Tests required:** Update `test_import_exam_marks_success` to assert redirect to `import_exam_marks` not `exam_list`; add test `test_import_stays_on_same_exam_page` (subject preserved, group preserved).
- **Migration/data risk:** none (view redirect only).
- **Decision needed:** Owner to confirm desired stay-on-page vs exam_list (we recommend stay-on-page as per spec).
- **Small session scope:** Yes — one view + one test file (≤2 files), no migration.
- **হালনাগাদ (2026-09-19, EX-01 / PR #39):** Acceptance-এর `?subject=&group=` অংশ এখন পুরোপুরি test-এ pinned — আগের `test_import_stay_on_page_redirects_to_same_page`-এর পাশে নতুন `test_import_stay_on_page_preserves_subject_and_group` (group param সংরক্ষণ)। আচরণ `views.py:3803-3810`-এ main-এ ছিলই; এই সেশনে শুধু regression pin + (প্রম্পট ০২ অনুযায়ী) Exam flyout-এ Analysis subtab ও cross-link এসেছে। পুরোনো PR #23 superseded মনে করা যেতে পারে (owner-সিদ্ধান্ত)। → E1 পুরোপুরি **Complete**।

#### O2 · List pagination: default/max ১০০, selectable ১–১০০ — ✅ Complete (local + CI; PR #54 OPEN) (OF-02, 2026-10-01)
- **Task ID & Purpose:** O2 / OF-02 — সব high-volume list এবং ছোট reference list-এ bounded UI; exports/print ও totals পূর্ণ ডেটা।
- **Current status:** ২৮ frontend list/report/history surface + students-app admin changelists implemented; **796 Django + 29 Node local pass**; CI sqlite / postgres:16 / Node pass (PR #54)। আগের ৪/১৫ view baseline gap এখন কোডে দূর — পূর্ণ inventory `docs/prompts/reports/OF-02.md` §২।
- **Owner decision (2026-10-01):** default/max ১০০, user কমাতে/বাড়াতে পারেন (১–১০০); reference list-এও একই। Institution/Subject/Fee-এর standalone frontend list নেই — admin list-এ প্রয়োগ, `?all` cap bypass নয়। Dropdown/input workflows পূর্ণ থাকবে।
- **Acceptance implemented:** first/prev/next/last + count/empty state; GET filters/search/institution/sort/repeated params বজায়; filter/size বদলালে page reset; invalid page → safe first/last, invalid size → ১০০, oversized → ১০০; unique ordering ties। `download_*`/funnel export ও dedicated signature/class-card print unpaginated; printable reports **Print all**। Full aggregates/GPA/merit/duplicate flags এবং arrangement confirm UI slice-এর আগে।
- **Evidence:** `students/pagination.py`, `students/admin_pagination.py`, reusable partials; `test_list_pagination.py` **44 test** + navigation/fee/audit/register **46 regression**, combined **90 pass**; Node **29**, check **0**, migrations clean; local 796 Django + 29 Node pass; CI sqlite / postgres:16 / Node pass (PR #54)। Query-count test: ১→১০০ rows-এ FK query per row বাড়ে না; ২১০ attendance summary entity-তে bounded queries।
- **Priority / dependencies:** P1 / OF-01 (PR #53 merged `a128376`)।
- **Migration/data risk:** none; production/live/credentials unchanged। Full cohort calculation/export/print server cost remains intentional; no grading/caching refactor।
- **Owner action:** review/approve PR #54 (OPEN, CI সবুজ), manual browser/PDF smoke test; অনুমোদন ছাড়া merge নয়। পরের prompt ১১ নিজে থেকে শুরু নয়।

#### E8 · Result cell থেকে Ctrl/Cmd+Click correction shortcut — ✅ DONE (2026-09-17; EX-07 hardening 2026-10-01: permission-gated rendering, strict modifier/touch rules, visible fallback — `reports/EX-07.md`)
- **Task ID & Purpose:** E8 — result sheet-এর subject cell থেকে Ctrl/Cmd+Click করলে সরাসরি `enter_marks` correction page (same exam+subject+group) খোলা।
- **Current status:** **Complete** — `result_sheet.html` cells carry `data-subject-pk` (Religion cells use `sr.paper.pk`, the paper that student sits) + `data-group`, inside `.result-table-card[data-enter-marks-base]`; `static/students/js/result_cell_shortcut.js` opens `enter_marks` in a **new tab** on Ctrl/Cmd+Click and ignores plain clicks (print stays clean). `full_rank_list.html` has no subject columns, so its rows carry `data-shortcut-url` → `select_marks_subject` (group preserved). Without `students.add_exammark` the cell is `data-shortcut-disabled="true"` and the tooltip says “Ask Exam dept”. Documented in `RESULT_PUBLISHING_GUIDE.md` §7.
- **Evidence:** `students/static/students/js/result_cell_shortcut.js`, `students/templates/students/result_sheet.html`, `students/templates/students/full_rank_list.html`, `views.result_sheet` (`enter_marks_base_url`), `views.full_rank_list` (`marks_entry_url`).
- **Priority:** **P1** (office correction speed)
- **Dependencies:** E1 (optional, but independent)
- **Acceptance:** Published `result_sheet`/`full_rank_list` subject cells have `data-subject-pk` + `data-group` + JS: `Ctrl/Cmd+Click` → `window.open(enter_marks_url, '_blank')` (new tab, not replacing register), plain click does nothing (print-friendly), permission: if `perms.students.add_exammark` false → shortcut disabled with tooltip “Ask Exam dept”. Works with `ReligionColumn` (paper_for student). Documented in `RESULT_PUBLISHING_GUIDE.md`.
- **Tests:** `students/js/result_cell_shortcut.test.js` (8 Node tests: Ctrl+Click builds the URL with the group querystring, Cmd works, plain click does nothing, disabled cell inert, no-group case, rank-list row, URL builder units) + Django `ResultCellShortcutTests` — `test_result_cell_ctrl_click_url_resolves_with_group`, `test_result_cell_shortcut_is_disabled_without_marks_permission`, `test_full_rank_list_row_links_to_the_exam_marks_entry`. Run: `node --test students/js/` and `python manage.py test students`.
- **Migration/data risk:** none (template+JS).
- **Decision (owner-approved 2026-09-17):** opens a **new tab**, so the register is never replaced.
- **Small session scope:** Yes — `result_sheet.html` + `full_rank_list.html` + small JS + tests.

---

### P1 — বিষয় ও ফলাফল (subject & result)

#### D-HM · Higher Math — no code task (verified complete, doc for traceability)
- **Status:** **Complete** — see `PROJECT_STATUS.md` §2.1 E5 (curriculum mandatory in SCI 9/10, migration 0042, assigned via SubjectRequirement). No new task; future change would be `curriculum_data` edit + data migration.

#### D-GPA · চতুর্থ/অতিরিক্ত বিষয় GPA — ✅ DONE (EX-06 policy correction, 2026-09-23)
- **Owner-corrected rule:** the automatic 4.90–4.99→5.00 benefit is removed. For N main subjects: `final = min(5.00, (sum(main points) + max(0, fourth point−2.00)) / N)`, then deterministic `ROUND_HALF_UP` to two places. A fourth F/AB earns 0 bonus but does not fail the result; a main F/AB still gives Fail/0.00.
- **Scope:** only a selected `Subject.category='FOURTH'` paper (such as `AGRI4`) is fourth. An ordinary `OPTIONAL` paper stays a main subject. One fourth choice per student; publishing blocks and names a student with multiple selected FOURTH papers. No migration/model/UI redesign.
- **Evidence:** `students/result_utils.py::calculate_final_gpa` is the one display calculation source for `build_exam_results`; the selected fourth paper is in total/full/percentage but outside GPA denominator and main pass/fail. Merit is unique: grade → `calculate_uncapped_gpa` → all-paper total → lowest numeric roll. A cap-reached 5.00 is A+.
- **Tests:** `students/test_fourth_subject_gpa.py` covers formula/cap (no 5.10/5.20), old no-fourth 4.90 behaviour, fourth F versus main F, selected-category scope, total/percentage inclusion, grade/raw-GPA/total/roll merit order, all existing sheet/detail/card/rank/analysis surfaces, and the publish block. `students/tests.py` retains no-fourth 4.90 regression.
- **Documentation:** `RESULT_PUBLISHING_GUIDE.md` §2 gives formula/examples/limits; `PROJECT_STATUS.md` E7 records the verified state.
- **Migration/data risk:** none. Existing published marks are calculated on read, so a result with a selected FOURTH paper may change when reprinted; production data was not accessed.

#### D-MIS · Missing/null marks policy — ✅ DONE (decision 2026-09-17: blank = F, AB display, TC/inactive exclusion)
- **Background (current vs proposed — decision needed before code):**
  - **Current (verified, EXAM_ABSENT_SUBJECT_FAILS=True default):** assigned subject with no row → dash cell but graded **F/0** and counted (total 0/full, gpa_points includes 0.00, result often Fail). All-blank → `No Marks` (not Fail, no ranking). Entered 0 → real 0/F counted. Optional/religion not applicable → dash not counted, not FAIL. Rationale: NCTB/SSC reading “did not sit = did not pass”.
  - **Proposed (alternative to decide):** blank stays **exempt** (ABSENT excluded from total/GPA, never fails; e.g., subject assigned after publish or student exempt never drags result down; or mode `EXAM_ABSENT_SUBJECT_FAILS=False` globally, or per-subject `exempt` flag). Owner must choose which blank means “fail” vs “not counted”.
- **Task ID & Purpose:** D-MIS-0 — Documented current (blank→F `EXAM_ABSENT_SUBJECT_FAILS=True`) vs proposed (exempt); owner kept **blank=F**.
- **Current status:** **Partial (current works, proposed needs decision)**
- **Evidence:** `result_utils.compute_subject_result` (L592-L646) + `absent_subject_fails_result()` + `build_exam_results` unmarked handling + `RESULT_PUBLISHING_GUIDE.md` explains toggle; env `EXAM_ABSENT_SUBJECT_FAILS` already exists.
- **Priority:** **P1** (result correctness; do not silently change published Fail→Pass without approval)
- **Dependencies:** —
- **Acceptance (decision):** Owner chooses (a) keep `True` (blank = F, current), (b) switch to `False` (blank = dash excluded), or (c) per-subject exempt flag (e.g., Higher Math for Science? but HMATH is now mandatory). Documented.
- **Tests:** —
- **Migration/data risk:** none for decision.
- **Decision needed:** **Owner MUST choose** current vs proposed (and whether switch is global env vs per-subject). Affects all `Fail` vs `Pass` boundaries.
- **Small session scope:** Yes — decision doc only.

- **Follow-up PR 1 (if current kept):** keep `True`, add docs/notice for “unmarked_subjects / missing_mark_subjects” warnings already in `result_sheet.html`, test `test_unentered_subject_is_graded_f_and_makes_the_result_fail` already exists — reinforce. **✅ EX-05 (২০২৬-০৯-২৩) সম্পন্ন:** absent-সেল token সব cell-প্রিন্টিং surface-এ `AB` একক token-এ একীভূত (result_card `– absent`, detail `— (no mark entered)`, analysis `Absent` → `AB`), `EXAM_ABSENT_SUBJECT_FAILS=False` display path truthfully render হয়, `RESULT_PUBLISHING_GUIDE.md` §2-তে প্রদর্শন-টেবিল, ৬টি cross-view consistency test (`students/test_absent_token_consistency.py`) — রিপোর্ট `docs/prompts/reports/EX-05.md`।
- **Follow-up PR 2 (if proposed adopted):** set env `EXAM_ABSENT_SUBJECT_FAILS=False` (or per-subject exempt) + adjust `compute_subject_result` → ABSENT excluded + `build_exam_results` avg ignores absent + tests (`test_absent_rule_can_be_switched_off` exists) — **published results will flip from Fail to Pass** for blanks, so own session + backup.

#### R1 · Published/historical result — closed-period lock — ✅ DONE (2026-09-17)
- **Task ID & Purpose:** R1 — published exam-এর marks edit lock (historical safety hardening)।
- **Current status:** **Complete** — while `exam.is_published=True`, `enter_marks` and `import_exam_marks` refuse every write and say so on the page; an explicit **Unlock to edit published result** POST opens the lock for that session. `exam_marks_unlocked`, `exam_marks_write_blocked` and the existing `exam_published`/`exam_unpublished` all go to the audit log. `EXAM_LOCK_PUBLISHED=False` switches the lock off.
- **Evidence:** `views.published_marks_lock_state` / `_unlock_published_marks` / `_reject_locked_marks_write` (+ guards in `enter_marks` and `import_exam_marks`), `settings.EXAM_LOCK_PUBLISHED`, banners in `enter_marks.html` / `import_exam_marks.html`, `RESULT_PUBLISHING_GUIDE.md` §7.
- **Priority:** **P1**
- **Dependencies:** D-MIS decision
- **Acceptance:** When `exam.is_published=True`, `enter_marks`/`import_exam_marks` show warning and require explicit “Unlock to edit published result” POST (audited) before allowing writes; or `EXAM_LOCK_PUBLISHED` env toggle. Existing `toggle_publish_exam` logs.
- **Tests:** `students/test_published_lock_and_cell_shortcut.py::PublishedMarksLockTests` — `test_published_exam_blocks_marks_entry_until_unlocked`, `test_unpublish_allows_entry_again`, `test_published_lock_blocks_excel_import`, `test_published_lock_can_be_switched_off_by_setting`. `ReligionPaperTests.test_enter_marks_skips_students_who_do_not_sit_the_paper` now unlocks first (its exam is published).
- **Migration/data risk:** none (view guard). No migration needed.
- **Decision (owner-approved 2026-09-17):** **warning + audit, not a hard block** — a teacher who needs to fix a typo unlocks explicitly, and the unlock is on the record. Both acceptance options were implemented: the unlock flow *and* the `EXAM_LOCK_PUBLISHED` env toggle.
- **Small session scope:** Yes — two views + tests.

---

### P1 — Office

#### O4 · Admission Share Link-এর পাশে উন্নত Reports
- **Task ID & Purpose:** O4 — admission + class performance আরও analytics (বর্তমান class_section_summary ছাড়াও funnel/section-wise pass funnel)। স্থায়ী পরিচয়: **ADM-REPORTS** (`docs/WORK_TRACKER.md`)।
- **Current status:** **Complete** (মূল funnel/report চাহিদা পূর্ণ); **follow-up (২০২৬-১০-০৬):** owner-অনুমোদিত capacity vs enrolled + payment-vs-enrolment/date-wise trend রিপোর্টও যোগ হয়েছে — তাই `ADM-REPORTS-OPT-1`-ও **Complete** (নিচে P2 সারি দেখুন)
- **Evidence:** `views.admission_funnel_report` + `views.admission_funnel_export` (routes `reports/admission-funnel/`, `reports/admission-funnel/export/`), template `admission_funnel_report.html`; institution scoping `_resolve_requested_institution` + `_scope_institution_qs`; guard `students.view_admissionapplication` (`raise_exception`) + Office/Accounts department; `?from`/`?to` date filter (`submitted_at` whole-day inclusive); Excel-এ multi-institution scope হলে `By Institution` sheet। **মূল navigation চাহিদা:** `admission_application_list.html`-এ `📲 Share Application Link`-এর ঠিক পাশে `📊 Reports / রিপোর্টস` (named URL, কোনো query string নেই — session-selected institution নিরাপদভাবে বহাল); Office flyout `Admission Funnel` + `class_section_summary` cross-link অক্ষত। `download_admission_sheet` ও public form/Thank You page অপরিবর্তিত (public পেজে internal report link নেই)। **PR/merge:** PR #32 **MERGED** (`11cd35d`, 2026-09-18) — funnel code `main`-এ যাচাইকৃত; PR #33 **MERGED** (`2026-09-19`)। **Live deployment: Unverified**। **Follow-up (২০২৬-১০-০৬, prompt 12 §৮ owner-সিদ্ধান্ত):** একই view/export-এ `_capacity_vs_enrolled` (limit বনাম seat gate-এর `status='ACTIVE'` student; `No limit`/`Over by N`; capacity 0 → `—`; দুই aggregate query, N+1 নয়, দুই-শত সারিতে bounded কিন্তু export full) + `_trend_rows` (payment-vs-enrolment ও date-wise trend; `?bucket=day|week|month`, timezone-aware `TruncDate`, আলাদা `Undated` সারি; পেজ ২০০ bucket bounded, export full) + `_funnel_stage_keys` (**Accounts payment stage-সীমিত** — `ACCOUNT_PENDING → PAYMENT_APPROVED → ENROLLED`; পেজ/Excel funnel sheet/trend একই slice, তাই export দিয়ে view বাড়ে না)। Excel sheets: `Admission Funnel` / `Capacity vs Enrolled` / `Trend` (+ multi-institution scope-এ `By Institution`)। কোনো model/migration/URL/JS বদল নেই; guard/scope/date-filter অপরিবর্তিত।
- **Priority:** **P1** → সম্পন্ন
- **Dependencies:** — (কোনো model/migration নেই)
- **Acceptance:** (a) admission funnel counts per status with date filter — **done** (institution-scoped, print-friendly, Excel export)। Share link stays as is — **done** (অপরিবর্তিত, regression test আছে)। মূল navigation চাহিদা (Share Link-এর পাশে Reports) — **done** (PR #33)। (b) section-wise student bar chart/export ও (c) capacity vs enrolled per class/section — ২০২৬-১০-০৬-এ **owner অনুমোদন দিয়েছেন ও implement হয়েছে** (capacity vs enrolled + payment-vs-enrolment ও date-wise trend, table + CSS bar — নতুন JS dependency ছাড়া); মূল চাহিদার শর্ত ছিল না, তাই O4 আগেও Complete ছিল এবং এখন আরও সম্পূর্ণ।
- **Tests required → run:** `test_reports_show_funnel_counts` ✅, `test_reports_scoped_by_institution` ✅, `test_report_excel_export` ✅ — সবগুলো আছে ও pass করেছে। `students/test_admission_funnel_report.py` = **২৪ tests OK** (২০ মূল + ৪টি boundary/cross-link regression pin: same-day inclusive, inverted/future range safe, Class/Section link — PR #57); follow-up-এ আরও **২৬টি** নতুন টেস্ট — `students/test_admission_capacity_trend.py` (capacity vs enrolled, trend buckets/Undated/truncation, Accounts slice, empty scope) → **সব pass**। লোকাল ফুল suite **৮২৬ Django + ২৯ Node pass**, `manage.py check` 0 issue, `makemigrations --check` clean, `node --test` 29 pass (Django 5.2.17 / Python 3.11 sandbox; CI (sqlite + postgres:16 + Node) PR #57-এ ৩/৩ সবুজ ছিল, follow-up চেক PR-এ)।
- **Migration/data risk:** none (query-only) — যাচাইকৃত: `makemigrations --check` → No changes detected।
- **Decision needed:** নেই — funnel-first সিদ্ধান্ত কার্যকর হয়েছে। **Owner সিদ্ধান্ত (২০২৬-১০-০৬):** Accounts শুধু **payment stage-সীমিত view** পাবে (implement হয়েছে: পেজ/export/trend একই slice); chart রূপ = **table + CSS bar** (নতুন JS chart library নয়); তিনটি report-ই অনুমোদিত।
- **Small session scope:** Yes — হয়ে গেছে (এক view + template + tests, কোনো migration নেই)।
- **অবশিষ্ট:** follow-up PR-এর CI + owner merge; এরপর চাইলে live Render যাচাই (sandbox থেকে সম্ভব নয়)। ভবিষ্যতের (ঐচ্ছিক, চাহিদা নয়): section-wise student bar chart/export — trend রিপোর্টের bucket প্যাটার্ন পুনর্ব্যবহার করে করা যাবে।


#### O5 · Student photo upload, display ও retention (admission photo নয়)
- **Task ID & Purpose:** OF-05 / O5 — enrolled Student-এর photo-র secure upload/display, authorized clear ও storage lifecycle; AdmissionApplication photo এই scope-এ নেই।
- **Current status (২০২৬-১০-০৭):** implementation ও isolated local validation সম্পন্ন; **review/merge gate pending**। `Student.photo` validator: ২ MiB max, 300×300–4096×4096 px inclusive; JPG/JPEG/PNG/GIF; opaque UUID storage key। Migration `0047_alter_student_photo.py` state-only; `0048_studentphotodeletionjob.py` durable deletion-outbox table/index যোগ করে। কোনো existing media/data backfill নেই।
- **Retention/actions:** photo archive/TC-তেও row থাকা পর্যন্ত থাকে। Student detail-এ permission-gated per-student clear (archived row-সহ); bulk clear active ও archived list থেকে, সর্বোচ্চ ১০০ unique student, `_scope_write_queryset`-এর institution-scoped all-or-nothing check ও audit সহ। Clear/replace/hard-purge transaction-এ outbox row তৈরি; commit-এর পর immediate delete, ব্যর্থ হলে command retry করে।
- **Display:** student list lazy thumbnail + initials fallback; archived list thumbnail; student detail portrait; ID card, single/class result cards ও result detail-এ photo/fallback। List photo rendering-এর N+1 query-count regression আছে; Merit Slides-এর পুরোনো display অক্ষত।
- **Storage/tests:** `test_upload_security` 12 + `test_student_photo_workflow` 26 + `test_institution_write_isolation` 44 + `test_media_storage` 39 = **121 focused pass**; full **860 Django + 29 Node pass**, `check` 0, migration check clean। `0047` SQL no-op; `0048` creates only outbox table/index. Filesystem lifecycle uses a temporary directory; S3 config/UUID key/signed URL/cache header via fake R2 settings, no network/bucket request. Private `check --deploy` accepts synthetic private settings and rejects public settings with E012. Outbox failure/retry mock-tested; periodic runner not configured. Details `docs/prompts/reports/OF-05.md`; Draft PR #61 open/draft; privacy-guard CI passed 3/3 on `4ff84e2` (run `37593462790`).
- **Priority:** **P1** (student PII ও media lifecycle)
- **Dependencies:** privacy policy confirmed; `P1-11-live` deployed private bucket config/policy verification remains a separate live-only task.
- **Acceptance:** secure upload/replace/clear; approved dimensions/types/size; list/detail/ID/result-card/print display + fallback; permission/institution scope; archive/TC retention; hard-purge storage cleanup — locally verified. Admission photo intentionally excluded.
- **Migration/data risk:** no student/media backfill or destructive data change; `0047` is state-only, `0048` adds an empty outbox table/index. Existing files retain old storage keys; new uploads use opaque UUID keys. Durable retry exists, but an approved periodic scheduler for `retry_student_photo_deletions` is **not configured/verified**; failed jobs persist until it runs. **Owner confirmed private student photos (2026-10-07).** Deploy check `students.E012` now rejects public URL/ACL/signing/cache settings and production filesystem media; deployed environment and bucket policy still require owner verification.
- **Owner সিদ্ধান্ত (২০২৬-১০-০৬):** admission photo নয়; max 2 MiB, min 300×300, max 4096×4096; photo remains through archive/TC, clear per student and in institution-scoped bulk, delete file on hard purge.
- **Owner সিদ্ধান্ত (২০২৬-১০-১২, merge-এ):** উপরের 2 MiB cap **1 MB**-তে বদলানো হলো (PR #62-এর নীতি বজায়); admission photo-ও বাদ থাকেনি — PR #62-এর `applicant_photo` (internal form, 1 MB) main-এ আছে। Dimension bounds, privacy guard ও outbox অপরিবর্তিত।
- **অবশিষ্ট / merge gate:** Fresh Django 6.1 SQLite/Postgres/Node CI for private-media guard commit `4ff84e2` passed 3/3 (run `37593462790`; local Python 3.11 uses Django 5.2.17 fallback). Browser/print/PDF and deployed MEDIA_URL/bucket policy remain unverified. Live S3/production/Render access is deliberately prohibited. Private policy is owner-confirmed; owner still must verify effective deployed config, plus configure/approve a periodic runner for the durable deletion queue. Do not merge until these operational checks are reviewed.
- **Small session scope:** Yes — student photo workflow, no admission form field or admission migration.

#### P0-9 · Documentation refresh (doc-only) — ✅ DONE (2026-09-17)
- **Task ID & Purpose:** P0-9 — README roadmap ticks + stale SSC mentions fix।
- **Current status:** **Partial** (docs/PROJECT_STATUS accurate, README stale, agent doc stale)
- **Evidence:** `README.md` roadmap still shows `[ ]` todo for done items (§3); `.github/agents/school-system-maintainer.agent.md` mentions SSC registrations.
- **Priority:** **P0** (small, but blocks accurate handoff)
- **Dependencies:** —
- **Acceptance:** (a) README roadmap items that are **Complete** above ticked `[x]` with note “verified at 44cbcc3, 550+6 tests”, partials reworded; (b) agent doc SSC reference → historical note only; (c) `grep -r SSCRegistration docs/ .github/agents` only historical; (d) no doc claims live verified.
- **Tests:** n/a (doc-only). Guard: `grep -c "\[ \]" README.md` reduced.
- **Migration/data risk:** none.
- **Decision needed:** —
- **Small session scope:** Yes — 2 files, no code.

---

### P1 — Attendance

#### A3 · Calendar view এবং attendance percentage accuracy hardening
- **Task ID & Purpose:** A3 — calendar grid + percentage accuracy (বর্তমান list + summary, no month calendar)।
- **Current status:** **Partial** (entry/report/summary complete, calendar missing)
- **Evidence:** `students/views.py:attendance_report` (list), `attendance_summary` (date range, rates), `mark_attendance_bulk` (P/A/L/H). No month-calendar template (`grep -rn "calendar" templates` none).
- **Priority:** **P1**
- **Dependencies:** —
- **Acceptance:** (a) Month calendar page (e.g., `/attendance/calendar/?month=2026-09&class=9&section=A`) showing days with P/A/L/H colors + holiday distinction, institution-scoped; (b) accuracy: `unmarked` (no record that day) ≠ `Absent` vs `Holiday` (counts separately in summary, holiday not counted toward absent%); (c) percentage = `present / (present+absent+late)` excluding `holiday` + `unmarked` (documented). Export per month optional.
- **Tests required:** `test_calendar_shows_p_a_l_h_distinctly`, `test_holiday_excluded_from_percentage`, `test_unmarked_not_counted_as_absent`.
- **Migration/data risk:** none (view/template).
- **Decision needed:** Owner to confirm holiday handling (whether holiday should still require marking or auto-skip).
- **Small session scope:** Yes — one view + template + tests.

---

### P1/P2 — Employee

#### H2 · Teacher-class-subject assignment
- **Task ID & Purpose:** H2 — teacher কোন class/section-এর কোন subject পড়ান, তা assign করা।
- **Current status:** **Missing**
- **Evidence:** `models.Employee` fields: institution, name, designation, status, photo*, no `assigned_classes`/`assigned_subjects`; `SubjectRequirement` is class-level, not teacher-level; no `TeacherAssignment` model.
- **Priority:** **P1** (after attendance; needed for seat plan signature + result card guide teacher? Currently free-text)
- **Dependencies:** —
- **Acceptance:** New `TeacherAssignment(employee, institution, admission_class, section, subject, role)` (M2M through), admin + Office CRUD (scoped), `employee_detail` shows assignments, `result_sheet` guide teacher can be auto-filled from assignment (optional), no effect on marks entry.
- **Tests required:** `test_teacher_assignment_scoped_by_institution`, `test_assignment_appears_on_employee_detail`.
- **Migration/data risk:** **New table** — additive, safe.
- **Decision needed:** Whether one teacher can teach multiple subjects/classes (we recommend yes, many rows).
- **Small session scope:** Yes — model + migration + form + view + template + tests (one session).

#### H3 · Leave workflow
- **Task ID & Purpose:** H3 — ছুটির আবেদন → অনুমোদন workflow।
- **Current status:** **Missing** (only status ON_LEAVE)
- **Evidence:** `Employee.status` choices `ACTIVE/INACTIVE/ON_LEAVE` + `EmployeeStatusLog`; no `Leave` model.
- **Priority:** **P2** (future, after H2)
- **Dependencies:** H2 (optional)
- **Acceptance:** `LeaveApplication(employee, institution, from_date, to_date, leave_type, reason, status, approver, remarks)` + Office submit + HR/Office approve/reject + balance? (simple: no balance, just dates) + audit + list filtered by institution.
- **Tests required:** `test_leave_workflow_transitions`, `test_leave_scoped`.
- **Migration/data risk:** new table, safe.
- **Decision needed:** Leave types (CL/SL/EL?) and approver role (HR vs Office).
- **Small session scope:** Yes — but defer until H2 done; own session.

#### H4 · Salary approval, duplicate prevention ও closed-period controls
- **Task ID & Purpose:** H4 — salary sheet closed-period (month lock) + duplicate prevention hardening।
- **Current status:** **Partial** (CRUD + money validation + unique employee/month done, no lock)
- **Evidence:** `models.SalarySheet` unique `(employee, month)` (need verify in models: check), `views.salary_sheet_list/add/edit` CRUD, no `is_locked`/`closed_period` field; PAID sheets still editable.
- **Priority:** **P1**
- **Dependencies:** —
- **Acceptance:** `SalarySheet.is_locked` or `ClosedPeriod(institution, month, locked_by, locked_at)` — when locked, edit/delete → 403 with message “Month closed, unlock with audit”. `finance_dashboard` shows lock badge. Lock/unlock audited.
- **Tests required:** `test_locked_month_blocks_edit`, `test_unlock_allows_edit_with_audit`, `test_duplicate_employee_month_rejected`.
- **Migration/data risk:** additive column/table, safe. Existing PAID sheets stay unlocked until explicitly locked (no auto-lock).
- **Decision needed:** Who can lock (Accounts vs Admin) and whether lock is per-institution.
- **Small session scope:** Yes — model/field + view guard + tests.

---

### P1 — Dashboard & final

#### D-DASH · Dashboard role-appropriate hardening + nav
- **Task ID & Purpose:** D-DASH — role-based dashboard counts/links already done, final polish (no new feature, just audit remaining nav gaps).
- **Current status:** **Complete** (but keep as verification task)
- **Evidence:** `dashboard` + `base.html` flyouts permission-gated, quick actions, institution selector. No missing dept per `permissions.py`.
- **Priority:** **P1** (low)
- **Dependencies:** P0-7 (live perms may differ)
- **Acceptance:** Verify on staging that each role (Office/Exam/Accounts/HR) sees only its links and no 403 on click.
- **Tests:** `test_navigation.py` already 5+2 tests.
- **Migration/data risk:** none.
- **Decision needed:** —
- **Small session scope:** Yes — verification only, no code unless gap found.

#### FINAL · Final verification before release
- **Task ID & Purpose:** FINAL — all P0/P1 merged → full isolated + staging verification।
- **Current status:** **Unverified**
- **Evidence:** Not yet done; depends on all above P0/P1.
- **Priority:** **P0** (last)
- **Dependencies:** P0-7, P0-8-live, E1, O2, R1, D-GPA, D-MIS, O4, O5, A3, H4 (at least)
- **Acceptance:** `check` 0, `check --deploy` dev 6 / prod 2 warnings, `makemigrations --check` clean, `test students` 550+new all pass (target 560+ with new tests), `backup_smoke_test.sh` both engines + moto all steps pass, manual smoke on staging (create admission → approve → enroll → enter marks → publish → result_sheet roll-order + GPA + print).
- **Tests:** full suite green.
- **Migration/data risk:** none (verification).
- **Decision needed:** Owner sign-off on GPA/missing-marks choices.
- **Small session scope:** No — one verification session (docs + test run).

---

## P2 — Optional / deferred

| ID | Task | Status at `44cbcc3` | Notes |
|---|---|---|---|
| P2-3 | i18n / Bengali UI strings | **Missing** (deferred, large) | Entire UI English; needs marks + runbook + locale switcher — own session(s) |
| P2-7 | Remove legacy `StudentSubject` model entirely | **Missing** (deferred, destructive) | Keep admin-only; drop needs backup + migration (destructive) — own session, after FINAL |
| ADM-REPORTS-OPT-1 | Admission reports — capacity / trend charts | **Complete** (২০২৬-১০-০৬) | Owner-অনুমোদিত (prompt 12 §৮): capacity vs enrolled per class/section (`SectionCapacity` বনাম ACTIVE student; দুই aggregate query) + payment-vs-enrolment ও date-wise trend (`?bucket=day|week|month`, timezone-aware `TruncDate`, `Undated` সারি) — table + CSS bar, নতুন JS chart library নেই; Excel-এ `Capacity vs Enrolled`/`Trend` sheet। Accounts payment stage-সীমিত view। Evidence: `bbcaa3a`, `students/test_admission_capacity_trend.py` ২৬ tests OK, full ৮২৬ Django + ২৯ Node pass. বাকি (ঐচ্ছিক): section-wise student bar chart/export। Migration/data risk: none (query-only)। |

## Future backlog — out of implementation scope per instruction (do not start now)

These are **intentionally not in P0/P1 implementation** this release; parked here per §7 of instructions.

- **Accounts full fee engine** (installment schedules, due dates, late fees, discounts/scholarships, ledger) — beyond current `Fee` guideline + `MoneyReceipt` auto-number; needs product spec + owner decision on installments.
- **Guardian portal** (login for parents to view student attendance/results/fees, message teacher) — needs auth model + portal app + institution isolation; large.
- **Online payment** (bKash/Nagad/card gateway, IPN, reconciliation) — needs merchant account + webhook + PCI considerations; do not enable SMS/email/payment without approval.
- **Other large expansions** (SMS/email notifications, mobile app) — future.

Each will become its own P1/P2 epic after release 1, with spec + decision + backup + staging.

---

## Business decisions required (updated 2026-09-17)

| ID | Question | Status at `44cbcc3` |
|---|---|---|
| D-1 | Is strict per-institution isolation hard requirement? | **Resolved (yes, implemented, 50 isolation tests)** — works even with single institution (admin unscoped) |
| D-2 | May a user hold access to several institutions and switch in one session? | **Resolved (implemented)** — `_resolve_requested_institution` honours allowed set |
| D-3 | Are vouchers per-institution or school-wide? | **Resolved — per-institution** (0036, owner confirmed) |
| D-4 | Admission/fee amounts: free-form or class-wise fee schedule? | **Resolved — class-wise `Fee` schedule guideline + warning** (P1-2) |
| D-5 | Keep unauthenticated public admission form? Protection? | **Resolved — keep form, rate limit 5/10min** (P1-9) |
| D-6 | Confirm intended permission sets (Exam `delete_exam`? Accounts `Exam`/`ExamMark`?) | **Unverified / policy** — single source `permissions.py`, live policy unknown until P0-7 check |
| D-7 | Student photos: storage and privacy policy | **Resolved — private S3-compatible storage (`USE_S3`, owner confirmed private 2026-10-07); deploy guard `students.E012`; live bucket/config policy still unverified (P1-11-live)** |
| D-8 | Production DB: SQLite on persistent disk or Postgres? | **Partial** — CI Postgres proven; live engine **UNKNOWN** (P0-7) → P1-10-live |
| D-9 | Promotion scoping: query-only vs column? | **Resolved — column added (0037)** |
| D-10 | Legacy `StudentSubject` data: keep forever, migrate, or drop? | **Resolved — keep admin-only, stop rendering (P1-5); drop deferred to P2-7** |
| **D-GPA** | **Final GPA / fourth-subject bonus** | **✅ Owner-corrected 2026-09-23 — old 4.90–4.99→5.00 boost removed; one selected FOURTH subject uses the documented bonus formula** |
| **D-MIS** | **Missing/null marks: blank = F (keep `EXAM_ABSENT_SUBJECT_FAILS=True`)** | **✅ Decided 2026-09-17 — keep blank=F, show AB, exclude TC/DISCONTINUED from register** |

---

## Update — 2026-09-16 → 2026-09-17 · সেশন ০১ verification

**Base:** `44cbcc3` = `origin/main` (`158b98a` → `44cbcc3` via PRs #23–#27). This session intentionally adds **no feature code, no migration, no data change**; verifies checkout and rebuilds docs per detailed audit (Exam 9 + Office 8 + Dashboard 5 + Attendance 3 + Employee 4 = 29 items, each Complete/Partial/Missing/Unverified with file evidence). Docs rebuilt: `PROJECT_STATUS.md` (§1, §2, §19), `TASK_BACKLOG.md` (full remaining with priority/dependency/acceptance/tests/risk/decision/small-scope), `DEVELOPMENT_GUIDE.md` (new), `HANDOFF.md` (2026-09-17). SSC not restored, no prod DB touched.

**Evolution of test counts:** 2026-09-08: 159 → 214 → 260 → 293; 2026-09-16: 452 (contact/result/rank/row gating); 2026-09-17 am: **550** (backup/media now 105 tests total = +98); 2026-09-17 pm: **605 Django + Node green** (+43 SEC session-02 + baseline drift). All green in isolated venv (Django 5.2.17; the sandbox PyPI mirror does not carry the pinned `Django==6.1`, verification pinned to the same 5.2.17 baseline as session ০১).

---

## Update — 2026-09-17 · সেশন ০২ — bounded security batch (SEC)

**Scope (one bounded batch, not a full audit):** task-1 config/upload audit → highest-risk fixes, task-2/3 role & institution isolation re-verification on the riskiest remaining surfaces with negative tests, task-6 CI guards. SSC Registration/Summary not touched; no prod data/secrets anywhere.

**Fixed (code, this session):**
- **SEC-IP — rate-limit/lockout spoofing closed.** `_client_ip` keyed on the first `X-Forwarded-For` entry, which is client-controlled; an attacker rotated it to dodge the P2-2 login lockout and the P1-9 admission throttle. Now keys on the right-most entry (the one the closest trusted proxy appends) with REMOTE_ADDR fallback. 4 new tests (`test_rate_limiting.py`).
- **SEC-AUDIT — audit trail now follows institution isolation.** `AuditLog.institution` (migration **0043**, nullable/PROTECT) filled by `record_audit` from the audited object (direct `.institution`, or via `.student`/`.employee`); `audit_log_list`/`audit_log_detail` scoped deny-by-default (NULL rows admin/staff-only, same rule as legacy vouchers). Model-class aggregates (`attendance_marked`) no longer store the pk-descriptor string as `object_id`. 11 tests (`test_audit_log_scoping.py`).
- **SEC-E016 — new deploy check.** `DEBUG=False` with the wildcard `ALLOWED_HOSTS=['*']` fallback is a `check --deploy` **Error** (Host-header validation off — same fail-fast philosophy as the SECRET_KEY boot guard). 5 tests (`test_security_settings.py`).
- **SEC-IMPORT — scoped-clerk import must name an institution.** A clerk bound to institutions could create NULL-institution students (invisible to them afterwards, admin-only). Rows without an institution are now skipped with an explicit error for scoped accounts; admin behaviour unchanged.
- **Template robustness:** `archived_students.html` no longer crashes on legacy rows with NULL `archived_by`.

**Verified (tests/CI):**
- **68 isolation tests** (16 read + 52 write) incl. new negative batch: `download_admission_sheet`/`download_marks_import_template` exports; result pages (rank/top-10/summary/detail/card); `view_tc`/`view_certificate`/`certificate_list`/`student_id_card`/`student_exams`; `money_receipt_list`/`finance_dashboard` totals; archived list; attendance reads; publish-toggle / marks-import GET+POST / seat-plan generate+clear / purge+restore (single & bulk) / quick-type- / attendance-mark cross-institution refusals.
- Full suite: **605 Django tests OK** (`check` 0, `makemigrations --check` clean, migration rollback test hardened to restore to leaf nodes and query historical models), Node suite green.
- CI (`workflows/tests.yml`) gained three **ephemeral-only** deploy-guard steps: fallback SECRET_KEY must fail, wildcard ALLOWED_HOSTS must fail via E016, production-shaped config must pass. No real secrets/hosts in CI.
- **CI post-mortem (Django 6.x):** the first PR run went red only on the third guard step. Root cause: Django 6.0's new Error-level deploy check `mail.E001` rejects the hardcoded console backend in `MAILERS['default']` — invisible locally (sandbox capped at Django 5.2.17, no `mail` check tag) and in plain `manage.py check` (deploy-tagged checks skipped). Fix: `MAILERS_BACKEND` env-driven (console stays the default; nothing in the app sends email, no AdminEmailHandler configured), production-shaped guard pins the SMTP backend, `.env.example` + checklist updated. Re-run green end-to-end (PR #31).
- Menu-hiding never relied on: every new negative test reaches the URL directly with the view permissions granted, proving the guard is server-side.

**Unverified (unchanged, live-only):** P0-7 live Render env, P0-8-live cron/off-box backup, P1-11-live bucket wiring, D-8 live DB engine; the assumption that Render's edge appends the client IP as the right-most XFF entry (standard behaviour, confirmable only from live logs); live S3/Pillow media path.

**Residual risks & follow-up tasks (before the next feature where marked):**
1. **SEC-FU-1 (P1, follow-up task):** rate-limit counters live in LocMemCache — per-process, lost on restart/redeploy, shared by several gunicorn workers. Move to a shared cache (Redis/DB) behind an env flag before relying on the lockout against a patient attacker. Code-ready seam: `_rate_limit_exceeded` / `_login_fail_*`.
2. **SEC-FU-2 (P2, policy):** `sync_user_department_permissions` maps only Office/Exam/Accounts — a HR/Subjects/Audit group assigned to an InstitutionAccess user is stripped at login. Intentional today (D-6); revisit when HR login is needed.
3. **SEC-FU-3 (P1):** P0-7/P0-8-live remain the highest *real-world* risks (mis-set prod env, no durable backup) — owner checklist `docs/PRODUCTION_CHECKLIST.md`.
4. Quirk noted: other unguarded `archived_by`-style lookups may exist in templates (DEBUG-only crash, silent in prod); sweep is P2.

---

## Update — 2026-09-19 · সেশন ০০ — নতুন baseline যাচাই (প্রম্পট ০১/২৮)

**Base:** `8b7aa62` = `origin/main` (PR #35 merge) · branch `arena/01a0b9da-school-management-system` · **কোনো feature code/migration/data change নেই** — শুধু যাচাই + ডক।

**যাচাই করা সংখ্যা (isolated venv, Django 5.2.17):** `check` 0 issue · `check --deploy` ৬ dev warning · `makemigrations --check` clean (migrations `0001`–`0043`) · **`Ran 625 tests` → OK (231.4s)** · **Node 14 pass / 0 fail** · `backup_smoke_test.sh` sqlite **১৫/০ pass** ও moto-S3 off-box **২৮/০ pass** (disposable ডেটা; `.restore-drill/` gitignored, work শেষে পরিষ্কার)।

**এই update-এ সংশোধিত entry:**
- `O2` — status `Missing` → **`Partial`**: ৪টি view-এ `Paginator(...,100)` আছে (student/archived/employee/attendance), বাকি ১১টি list view-এর তালিকা entry-তে যোগ করা হলো।
- `O5` — status `Partial`: admission photo field অনুপস্থিত + student list-এ ছবি নেই + purge-এ ছবির ফাইল মুছে ফেলা হয় না — তিনটি গ্যাপ entry-তে যোগ করা হলো।
- `E1` / `D-GPA` / `D-MIS` / `E8` / `O4` / `R1` — baseline-এ যাচাই করে **সঠিক** পাওয়া গেছে (কোনো পরিবর্তন দরকার হয়নি)।

**নতুনভাবে Baseline-এ Complete প্রমাণিত (backlog-এ আলাদা কাজ দরকার নেই):** EX-01 (PR #39) + EX-02 (PR #41) + EX-03 (0044 group-aware — `reports/EX-03.md`) + EX-04 (Higher Math — curriculum 0042 + seeds + ৪৭+ test) + EX-05 (missing marks → AB/F — `EXAM_ABSENT_SUBJECT_FAILS=True` + টেস্ট) + EX-06 (তৎকালীন GPA 4.90–4.99 → 5.00 boost + টেস্ট; **2026-09-23-এ fourth-subject policy দিয়ে superseded**) + EX-07 (Ctrl/Cmd+Click — Node ৮ + Django ৩) + OF-01 (guardian contact 0039–0041 + ৩৯ test) + OF-03 (Subject Assignment subtab + ২৮ test; **regression pin ২০২৬-১০-০৫ `reports/OF-03.md` — 796+29, dead link শূন্য, cross-link উভয় দিকে**) + DB-01 (dashboard scoping + nav টেস্ট) + DB-04/DB-05/DB-06 (settings/CI/backup tooling + drill এই সেশনে হাতে চালিয়ে pass)।

**অপরিবর্তিত বাকি কাজ (এই baseline-এও খোলা):** EX-01 Analysis subtab · EX-02 বাকি output-এর roll-order নিয়ম · EX-03 `SubjectMarkSetting.group` · OF-02 বাকি list views · OF-05 তিন গ্যাপ · OF-06 public progress page + share · OF-07/OF-08 integrity audit · DB-02 `0034`-এর agent-নামের comment · DB-03 SEC-FU-1/SEC-FU-2 · AT-01 per-record correction · AT-02 calendar view · EM-01 assignment · EM-03 closed-period · FN-01 final verification। পূর্ণ matrix: `docs/prompts/reports/০০-baseline.md`।
**২০২৬-০৯-২০ হালনাগাদ (EX-03 + বাকি কাজ সম্পন্ন):** EX-01 ✅ (PR #39) · EX-02 ✅ (PR #41) · **EX-03 ✅** (PR পরবর্তী — `SubjectMarkSetting.group` 0044 + group-aware chain + ১৭ test (১৫+২) + **weekly_test column non-MID-এ hide** finishing — `reports/EX-03.md`)। **এখন খোলা:** OF-02 বাকি ৭টি list views · OF-05 তিন গ্যাপ · OF-06 public progress page + share · OF-07/OF-08 integrity audit · DB-02 `0034`-এর agent-নামের comment · DB-03 SEC-FU-1/SEC-FU-2 · AT-01 per-record correction · AT-02 calendar view · EM-01 assignment · EM-03 closed-period · FN-01 final verification।

**⚠️ Note:** এই ফাইলের `44cbcc3`-ভিত্তিক section-গুলোর সংখ্যা (৫৫০/৬০৫ test) ঐতিহাসিক; সর্বশেষ verified সংখ্যা **৬৭০ Django + ১৪ Node** (EX-03 + finishing পর্যন্ত)। `P0-9` entry-র heading (✅ DONE) ও body (Partial) পরস্পরবিরোধী — ২০২৬-০৯-২০-এও README-তে `[ ]` থাকতে পারে; DB-04/FN-01 সেশনে যাচাইযোগ্য।

## Update — 2026-09-23 · সেশন EX-05 — Missing marks → Absent/Fail (প্রম্পট ০৬/২৮)

- **D-MIS follow-up সম্পন্ন:** baseline-এ Complete থাকা নীতির (blank = F + counted 0, `EXAM_ABSENT_SUBJECT_FAILS=True` default; all-blank = `No Marks` unranked; entered 0 = counted Fail; optional/religion `not_applicable` = blank ও never counted; TC/DISCONTINUED register-এ নেই) একমাত্র খোলা অসঙ্গতি দূর করা হলো — absent-সেলের **display token সব জায়গায় `AB`** (আগে: result_sheet `AB`, result_card `– absent`, student_result_detail `— (no mark entered)`, analysis result_cards/subject_fail `Absent`)।
- **`EXAM_ABSENT_SUBJECT_FAILS=False` path:** result_sheet-এর হার্ডকোডেড F-badge → আসল grade (`–` + muted badge), tooltip/ফুটনোট "counted as 0" → "left out of the total and the GPA"; student_result_detail-এর ফুটনোটও policy-aware।
- **Single source যাচাই:** ১০টি result surface (register, summary, top 10, full rank list, detail, card, subject-fail, class cards, multi-term, merit slides) সবই `build_exam_results` পড়ে — কোনো view নিজে হিসাব করে না (grep-verified)।
- **Docs:** `RESULT_PUBLISHING_GUIDE.md` §2-তে প্রদর্শন-token টেবিল (কোন অবস্থায় `AB` / `0` / blank / no column) + পুরনো "dash" শব্দগুলো `AB`-তে সংশোধন।
- **Tests:** নতুন `students/test_absent_token_consistency.py` (৬ — cross-view GPA/status একমুখ, AB token সব surface-এ, entered-0 ≠ AB, False-path display, TC/DISCONTINUED বাদ)। **পূর্ণ suite ৭২১ Django + ১৪ Node pass** (৭১৫+৬), `check` 0, `makemigrations --check` clean (leaf 0046), কোনো migration নেই।
- রিপোর্ট: `docs/prompts/reports/EX-05.md`। পরবর্তী খোলা কাজ অপরিবর্তিত (OF-02/OF-05/OF-06/OF-07/OF-08/DB-02/DB-03/AT-01/AT-02/EM-01/EM-03/FN-01)।

## Update — 2026-10-12 · সেশন OF-06 — Public success page ও progress (প্রম্পট ১৪/২৮) · ✅ সম্পন্ন

- **আগের খোলা আইটেম বন্ধ:** baseline **Partial** ছিল “public status/progress route নেই + success page-এ share/copy নেই”। এখন দুটোই আছে — নতুন public route **`admission/status/`** (`public_admission_status`) + ছাপার-উপযোগী **slip**। কোনো model/migration/JS dependency লাগেনি (migration leaf 0047 অপরিবর্তিত)।
- **Owner সিদ্ধান্ত ৩টি (২০২৬-১০-১২):** যাচাই = **Application No. + guardian contact-এর শেষ ৪ ডিজিট** · REJECTED = **সাধারণ বার্তা + অফিসে যোগাযোগ (কারণ নয়)** · lookback = **সব session**।
- **নতুন public surface:** `PublicAdmissionStatusForm` (lowercase/hyphen/prefix-ছাড়া number ও বাংলা অঙ্ক চলে) · এক query-তে number+tail মিলিয়ে status · ৪-ধাপ **timeline** (তারিখসহ) · masked name/contact · ENROLLED-এ Student ID · slip-এ print CSS, Copy details, WhatsApp share, জমার তারিখ; পুরোনো internal `dashboard` link সরানো; তিন public template-এ `noindex, nofollow`।
- **Privacy (pinned):** ভুল number / ভুল tail / malformed input — সবেতেই একই generic বার্তা এবং (visitor-এর নিজের typed number echo বাদে) একই byte-body ⇒ enumeration oracle নয়; cross-applicant isolation দুই দিকেই; remarks/actor/amount/`next_step` কোনো public template-এ নেই (source pin).
- **Throttle:** P1-9 helper reuse — ৩০ lookup/১০মিনিট per address + ৫ ভুল/১৫মিনিট per (address, application number); XFF-এর বাঁ দিক spoof করে bypass হয় না; `RATE_LIMIT_CACHE=db`-তেও কাজ করে।
- **প্রমাণ:** নতুন `students/test_public_admission_status.py` **৩৫**; regression ৬ মডিউলে **১১৭**; পূর্ণ suite **৮৭৩ Django + ২৯ Node pass**, `check` 0, `makemigrations --check` clean। রিপোর্ট `docs/prompts/reports/OF-06.md`; PR #63 (OPEN, owner merge সাপেক্ষ)।
- **এখন খোলা (ক্রম অনুযায়ী):** OF-07 integrity audit (baseline Unverified) · OF-08 archive/promotion/certificates audit · DB-02 `0034`-এর agent-নামের comment · DB-03 SEC-FU-1/SEC-FU-2 · AT-01 per-record correction · AT-02 calendar view · EM-01 assignment · EM-03 closed-period · FN-01 final verification + **OF-06-এর নতুন owner-decision আইটেম** (institution contact phone field হবে কি না)। OF-02-এর ৭টি list view ও OF-05-এর তিন গ্যাপ এর মধ্যে বন্ধ হয়েছে (PR #54 / PR #62 MERGED)।

## Update — 2026-10-13 · সেশন OF-07 — Admission/import integrity (প্রম্পট ১৫/২৮) · ✅ কোড/টেস্ট সম্পন্ন

- owner-সিদ্ধান্ত: capacity race = block · duplicate roll/ID = reject · fee mismatch = block।
- Fix: fee block; approval/import/office transition-এ row lock; import `09`/`9` re-run ও capacity bypass বন্ধ; duplicate roll reject (import + Add/Edit form)।
- **প্রমাণ:** `students` **942 Django OK** (নতুন ৩৮); Node **29/29**; `check` 0; `makemigrations --check` clean।
- **খোলা বাকি (OF-07):** আসল parallel race test (শুধু SQLite-এ যাচাই); Add Student form-এর capacity lock; import all-or-nothing নীতি (owner); class-কে institution class list-এর সাথে মেলানো (নীতি নয়, এখনো নেই); marks import-এ sheet/subject যাচাই।
- **এখন খোলা (ক্রম অনুযায়ী):** OF-08 archive/promotion/certificates audit · DB-02 · DB-03 · AT-01 · AT-02 · EM-01 · EM-03 · FN-01।

## Update — 2026-10-15 · সেশন OF-08 — Archive/promotion/certificates (প্রম্পট ১৬/২৮) · ✅ কোড/টেস্ট সম্পন্ন

- **owner-সিদ্ধান্ত ৩:** purge = warn-only + audit (block নয়) · নম্বর year-wise-ই কিন্তু collision-safe ও পুনর্ব্যবহার-মুক্ত · একই class+session-এ দ্বিতীয় promotion run block (rollback করলে আবার অনুমোদিত)।
- **Fix:** `DocumentSequence` counter (migration `0050`) — TC/certificate নম্বর এখন lock করা counter থেকে, হাতে বসানো নম্বরের সাথে ধাক্কা খেলেও 500 নয়, purge-এর পরেও নম্বর ফেরে না; `issue_tc`/`issue_certificate`-এ audit row; purge-এ `destroyed_documents` audit + warning + archived পেজে সতর্কবার্তা; certificate form-এ field error; promotion duplicate-run block (`_promotion_already_run`, spelling-tolerant)।
- **প্রমাণ:** `students` **৯৯৩ Django OK** (নতুন `test_archive_promotion_certificate_audit.py` ৫১); Node **29/29**; `check` 0; `makemigrations --check` clean; প্রাক-ফিক্স কোডে নতুন test ১৪টি fail (bug-প্রমাণ)। রিপোর্ট `docs/prompts/reports/OF-08.md`।
- **খোলা বাকি (OF-08):** counter lock-এর আসল parallel test (Postgres); certificate eligibility নীতি (owner); read view-এর permission নীতি (এখন login-only); print-এর চেহারা/আসল প্রিন্টার যাচাই।
- **এখন খোলা (ক্রম অনুযায়ী):** DB-01 regression (baseline Complete) · DB-02 `0034`-এর agent-নামের comment · DB-03 SEC-FU-1/SEC-FU-2 · AT-01 per-record correction · AT-02 calendar view · EM-01 assignment · EM-03 closed-period · FN-01 final verification।
