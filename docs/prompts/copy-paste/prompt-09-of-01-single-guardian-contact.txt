# প্রম্পট ০৯ / ২৮ — সেশন OF-01 · একটি Guardian Contact

_বিভাগ: Office · ধরন: সংশোধন · নির্ভরতা: প্রম্পট ০৮ (EX-07)_

> **ব্যবহার:** নীচের সম্পূর্ণ অংশ (এই শিরোনামসহ) কপি করে এজেন্টকে দিন। এজেন্টকে উত্তর শুরুর ও শেষের স্ট্যাটাস ব্লক অবশ্যই দেখাতে হবে, যাতে বোঝা যায় কত নম্বরের প্রম্পট চলছে এবং কত নম্বরের প্রম্পট শেষ হয়েছে।

---

## ০. স্ট্যাটাস ব্লক (বাধ্যতামূলক)

উত্তরের **প্রথম লাইনেই** হুবহু এই কাঠামোয় লিখবে (কোণ-বন্ধনী পূরণ করে):

```
▶ চলছে: প্রম্পট ০৯ / ২৮ (prompt 09/28) — সেশন OF-01 · সংশোধন · বিভাগ: Office
   পূর্ববর্তী: প্রম্পট ০৮ / ২৮ (EX-07 — Ctrl/Cmd+Click correction) → <✅ সম্পন্ন / 🟡 আংশিক / ⛔ ব্লকড / ⏭️ চালানো হয়নি>
   এই প্রম্পট: 🔄 চলমান · পরবর্তী: প্রম্পট ১০ / ২৮ (OF-02 — সর্বোচ্চ ১০০-র pagination)
```

উত্তরের **একদম শেষে** (সংক্ষিপ্ত ফলাফলের পরে) লিখবে:

```
✔ শেষ হয়েছে: প্রম্পট ০৯ / ২৮ (prompt 09/28) — সেশন OF-01 → <✅ সম্পন্ন / 🟡 আংশিক / ⛔ ব্লকড>
   প্রমাণ: <ফোকাসড টেস্ট> · পূর্ণ suite <n> Django + <m> Node · check <result>
   Commit: <sha> · PR: #<n> (MERGED) · ডক আপডেট: <files>
   পরের প্রম্পট: প্রম্পট ১০ / ২৮ (OF-02 — সর্বোচ্চ ১০০-র pagination) — এক লাইনে কী বাকি
```

## ১. প্রেক্ষাপট (এই checkout-এ যাচাই করা অবস্থা)

- Unification আগের সেশনে হয়েছে (দাবি): migration `0039_unify_guardian_contact` → `0040_drop_legacy_contact_columns` (backfill → AuditLog-এ `legacy_contact_dropped` archive → `Student.contact_no` ও `AdmissionApplication.applicant_contact_no` RemoveField) → `0041_student_guardian_contact_required`।
- এখন canonical field: `Student.guardian_contact_no` ও `AdmissionApplication.guardian_contact_no` (single, text — leading zero সংরক্ষিত)।
- টেস্ট: `students/test_guardian_contact.py`।
- যাচাই বাকি: template/form/view/import/export-এর কোথাও পুরোনো field নাম, দ্বিতীয় contact ইনপুট বা দুই নম্বরের প্রদর্শন আছে কি না (public admission form, internal form, admission sheet download, funnel export, student list/detail/search/export, bulk update, TC/certificate/id-card print, Excel import template ও parsing)।

## ২. এই সেশনের চাহিদা

- পুরো সিস্টেমে **একটি** guardian contact: প্রতিটি screen-এ একবারই ইনপুট/প্রদর্শন; কোথাও dual-write বা খালি পুরোনো column নয়।
- Excel import: contact ছাড়া row স্পষ্ট row-level error সহ skip (silent নয়); header alias থাকলে তা ডকুমেন্টেড ও এক জায়গায়।
- Admission → Student enrolment-এ contact ঠিকভাবে transfer হয় (এক field থেকেই), এবং পুরোনো AuditLog archive থেকে পুনরুদ্ধার পথ ডকুমেন্টেড।
- কোনো migration operation বদলানো যাবে না; শুধু কোড/টেমপ্লেট/ফর্ম/টেস্ট সংশোধন।

## ৩. যা করতে হবে (ক্রমে)

1. Repo-wide grep: `contact_no`, `applicant_contact_no`, legacy alias যেকোনো রকম (`phone`, `mobile`, `contact_number`) — প্রতিটি hit-কে দেখে ঠিক করা দরকার কি না তা ঠিক করো (`AuditLog` action নাম ও migration ফাইল ব্যতিক্রম, বদলাবে না)।
2. Public ও internal admission form, `download_admission_sheet`, funnel export, student import (), student list/detail/export, bulk update, TC/certificate/id-card print — প্রতিটিতে single field নিশ্চিত করো।
3. Import validation: contact খালি/ভুল ফরম্যাট হলে row-level error message; ইনপুট template-এ একটি কলাম।
4. টেস্ট: (i) ফর্মে একটির বেশি contact field নেই, (ii) খালি contact reject, (iii) enrolment-এ contact সংরক্ষিত, (iv) export-এ এক কলাম, (v) legacy সংখ্যা AuditLog-এ পুনরুদ্ধারযোগ্য।
5. চালাও §৫; ডকে "single contact — কোথায় কোথায় যাচাই করা হয়েছে" তালিকা লেখো।

## ৪. সীমা ও নিয়ম (সব প্রম্পটে প্রযোজ্য)

- **branch:** সব কাজ চলমান সেশন branch-এ করবে (অন্য কোনো branch-এ যাওয়া নয়; `main`-এ সরাসরি `git push` না করে PR-এর মাধ্যমে `main`-এ মার্জ করবে)। শেষে `git push origin <current-branch>`।
- **PR ও `main`-এ মার্জ:** পরিবর্তন থাকলে ওই সেশন branch থেকেই PR খুলবে (`gh pr create --base main`), PR বিবরণে যাচাই করা অবস্থা, যাচাই না হওয়া অংশ ও ঝুঁকি আলাদা করে লিখবে, এবং **কাজ ও যাচাই (লোকাল টেস্ট/check ও CI) শেষ হলে PR-টি `main`-এ merge করবে** (`gh pr merge <PR> --merge`)।
- **SSC Registration / BoardResult:** পুনরুদ্ধার করা যাবে না (migration 0035 irreversible); `RetiredBoardFeatureTests` pass থাকবে।
- **live/production:** production DB, live Render, credentials, S3/bucket, cron — কিছুই ছোঁয়া বা সক্রিয় করা যাবে না। কোনো password/token chat-এ চাওয়া বা লেখা যাবে না (owner নিজে Render env-এ দেবেন)।
- **git:** `reset --hard`, `git clean`, force-push নয়। pre-existing uncommitted change স্পর্শ করা যাবে না। commit ছোট ও বর্ণনামূলক।
- **migration:** বিদ্যমান migration ফাইলের operations কখনো edit নয়; দরকার হলে **নতুন** append-only migration + `makemigrations --check` clean। destructive migration-এর আগে backup gate (DEVELOPMENT_GUIDE §7)।
- **secret/PII:** `.env`, `db.sqlite3`, `media/`, `backups/`, `.restore-drill/`, আসল কোনো ব্যক্তিগত ডেটা — commit/log/template-এ নয় (`.gitignore` মান্য)। টেস্টে শুধু বানানো (synthetic) ডেটা।
- **smallest coherent change:** এই প্রম্পটের scope-এর বাইরে refactor বা নতুন UI redesign নয়, নাম-পরিবর্তন নয়। নতুন paid service, SMS/email/payment activation, নতুন JS chart লাইব্রেরি — owner approval ছাড়া নয়।
- **প্রমাণ ছাড়া দাবি নিষেধ:** শুধু চালানো টেস্ট/check-এর ফলই "সম্পন্ন" হিসেবে লেখা যাবে; যাচাই না হলে `Unverified` / `Partial` লিখবে (repo নিয়ম: `docs/WORK_TRACKER.md`)।
- **ডকুমেন্টেশন:** প্রতিটি সেশনে সংশ্লিষ্ট doc entry (PROJECT_STATUS / TASK_BACKLOG / HANDOFF) যাচাই করা অবস্থা অনুযায়ী হালনাগাদ, এবং শেষে `docs/prompts/PROGRESS.md`-এ এই প্রম্পটের সারি (স্ট্যাটাস, তারিখ, commit, PR, টেস্ট প্রমাণ) আপডেট।

## ৫. যাচাই ও প্রমাণ (এই সেশনে চালাতে হবে)

**Isolated env (নতুন shell — স্যান্ডবক্সে ডিফল্টভাবে Django নেই):**

```bash
python3 -m venv /tmp/audit_venv && . /tmp/audit_venv/bin/activate
pip install "Django>=5.2,<6" openpyxl Pillow python-dotenv dj-database-url whitenoise psycopg2-binary django-storages boto3
# Python 3.12+ হলে সরাসরি: pip install -r requirements.txt   (Django 6.1)
# টেস্ট DB = throwaway SQLite; কখনো production DB নয়।
```

**Commands (এগুলো চালিয়ে প্রকৃত ফল রিপোর্ট করবে):**

```bash
python manage.py test students.test_guardian_contact
python manage.py test students.test_institution_isolation
python manage.py test students.test_import_capacity
python manage.py check
python manage.py makemigrations --check
python manage.py test students
node --test students/js/*.test.js
```

- Baseline ধরা হয় ≈৬২৫ Django + ≈১৪ Node (সেশন ০০-এর যাচাই সেটি নিশ্চিত/সংশোধন করবে)। নতুন টেস্ট যোগ হলে প্রকৃত সংখ্যা ডকে ও স্ট্যাটাস ব্লকে লিখবে।
- কোনো কমান্ড fail করলে লুকাবে না — root cause-সহ লিখবে এবং সেশন বন্ধ করার আগে ঠিক করার চেষ্টা করবে; না পারলে স্ট্যাটাস **🟡 আংশিক**।
- **CI:** PR-এ `.github/workflows/tests.yml` (sqlite + postgres:16 + Node) pass হতে হবে; `gh pr checks <PR>` দিয়ে যাচাই করে ফল PROGRESS.md-এ লিখবে।

## ৬. commit, push, PR ও `main`-এ merge

- প্রতিটি কারণের জন্য ছোট commit; message-এ session ID (যেমন `OF-01: <সংক্ষিপ্ত>`)।
- `git add` করার আগে `git status` দিয়ে নিশ্চিত হবে যে `.env`/`db.sqlite3`/`media/`/`backups/` ঢুকছে না।
- `git push origin <current-branch>`।
- `gh pr create --base main --head <current-branch>` — title-এ session ID, body-তে: কী বদলেছে · কী যাচাই হয়েছে · কী যাচাই হয়নি · owner-এর করণীয়।
- ডক ও `PROGRESS.md` আপডেটসহ সব লোকাল টেস্ট/check এবং PR-এর CI checks (`gh pr checks <PR>`) সবুজ হলে **কাজ শেষে PR-টি `main`-এ merge করবে** (`gh pr merge <PR> --merge`)।

## ৭. ডক ও ট্র্যাকার আপডেট (এই সেশনের অবিচ্ছেদ্য অংশ)

1. `docs/prompts/PROGRESS.md` → প্রম্পট ০৯-এর সারিতে `স্ট্যাটাস / তারিখ / Commit / PR / টেস্ট প্রমাণ / নোট` পূরণ।
2. সংশ্লিষ্ট doc entry হালনাগাদ — সাধারণত `docs/PROJECT_STATUS.md` (entry row), `docs/TASK_BACKLOG.md` (remaining list), `docs/HANDOFF.md` (নতুন সেশন-নোট)।
3. সেশন-রিপোর্ট (ছোট, ১ পৃষ্ঠা): `docs/prompts/reports/OF-01.md` — আগের অবস্থা → এখনকার অবস্থা, প্রমাণ (কমান্ড + ফল), যাচাই হয়নি এমন অংশ, বাকি ঝুঁকি, owner-সিদ্ধান্ত।
4. এই সেশনের পরের প্রম্পটটি এখনো `⏳ অপেক্ষমাণ` — সেটি কেউ নিজে থেকে শুরু করবে না; owner ক্রমিকভাবে দেবেন।

## ৮. owner-এর সিদ্ধান্ত প্রয়োজন হলে

- Contact ফরম্যাট validation (১১-ডিজিট BD mobile কঠোর?) — সুপারিশ: নরম validation (spaces/dashes normalize করে 11 digit হলে গ্রহণ), owner নিশ্চিত করবেন।
- একই নম্বর দুই ছাত্রের জন্য অনুমোদিত কি না (ভাইবোন) — সুপারিশ: অনুমোদিত, তবে duplicate report (management command `contact_conflict_report` আছে কি না দেখো)।
> সিদ্ধান্ত ছাড়া কাজ আটকে গেলে: কোড বদলাবে না, `docs/prompts/PROGRESS.md`-এ স্ট্যাটাস `⛔ ব্লকড (owner decision)` লিখবে, সিদ্ধান্ত-অনুরোধ `docs/prompts/reports/OF-01.md`-এ লিখবে (প্রশ্ন · কেন দরকার · প্রতিটি বিকল্পের প্রভাব · সুপারিশ), এবং শেষ ব্লকে পরিষ্কারভাবে বলবে।

## ৯. আউটপুট ফরম্যাট

১–২ বাক্যে ফলাফল → **পরিবর্তিত ফাইল** (তালিকা) → **যাচাই কমান্ড ও ফল** (সংখ্যা/ফলাফল) → **কী যাচাই হয়নি / বাকি ঝুঁকি** → **owner-এর করণীয় (যদি থাকে)** → **PR লিংক** → §০-এর সমাপ্তি স্ট্যাটাস ব্লক।
