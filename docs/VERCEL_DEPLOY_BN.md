# Vercel-এ ডিপ্লয় (বাংলা) — `vercel.com`

এই ডকুমেন্টে Vercel-এ এই Django অ্যাপ চালানোর ব্যবস্থা। Render ও অফিসের লোকাল সার্ভার আগের মতোই অপরিবর্তিত থাকে — Vercel যোগ হয়েছে আলাদা একটি অপশন হিসেবে।

---

## ১. আগে জেনে নিন: Vercel-এ Django কীভাবে চলে

Vercel কোনো সার্ভার প্রসেস চালু রাখে না। এটি প্রতিটি রিকোয়েস্টে একটি **serverless function** চালায় (`api/index.py`)। এর মানে:

| বিষয় | Vercel | Render (আগের মতো) |
|---|---|---|
| প্রসেস | প্রতি রিকোয়েস্টে নতুন ফাংশন, কিছুক্ষণ পর ঘুমিয়ে যায় (cold start) | সার্ভার সবসময় চালু |
| ডিস্ক | শুধু `/tmp` লেখা যায়, স্থায়ী নয় | নির্দিষ্ট ডিস্ক (paid) |
| SQLite | ব্যবহারযোগ্য নয় (প্রতি ইনস্ট্যান্স আলাদা, মুছে যায়) | ডেভেলপমেন্টে চলে |
| ডেটাবেস | অবশ্যই Postgres (`DATABASE_URL`) | Postgres / SQLite |
| স্টুডেন্ট ছবি | অবশ্যই S3-সদৃশ bucket (`USE_S3=True`) | bucket বা ডিস্ক |
| ব্যাকআপ কমান্ড | চলে না (স্থায়ী ডিস্ক/ক্রন নেই) | `manage.py backup_data` + cron |
| ফাইল আপলোড সীমা | রিকোয়েস্ট বডি ~4.5 MB | অনেক বড় |

তাই Vercel-এ দুই ধরনের চালানো সম্ভব, এবং কোনটি হবে তা **environment variable** ঠিক করে:

| ধরন | কখন | কী হয় |
|---|---|---|
| **Production** | `DATABASE_URL` সেট আছে | আসল স্কুলের ডেটা, Postgres-এ; স্বাভাবিক সব নিয়ম বলবৎ |
| **Demo** | `VERCEL_DEMO=1`, `DATABASE_URL` নেই | `/tmp`-এ থ্রোঅ্যাওয়ে SQLite, কাল্পনিক ডেটা, সব লেখা বন্ধ (read-only) |

দুটির কোনোটাই না থাকলে অ্যাপ চালু হয় না — বুটেই স্পষ্ট মেসেজ দিয়ে থেমে যায় (`Neither DATABASE_URL nor VERCEL_DEMO=1`), যাতে ফাঁকা 500 দেখে আন্দাজ করতে না হয়।

কোন ফাইল কী কাজ করে:

| ফাইল | কাজ |
|---|---|
| `vercel.json` | build command, ফাংশনের সাথে `staticfiles/` বান্ডল করা, সব URL → `api/index.py` |
| `api/index.py` | WSGI `app` — Vercel যে ফাংশনটি চালায়; ডেমো ডেটাবেস একবার তৈরি করে |
| `scripts/vercel_build.sh` | `collectstatic`, এবং চাইলে (`VERCEL_RUN_MIGRATIONS=1`) `migrate` + `ensure_baseline_data` |
| `school_system/vercel_settings.py` | Production বনাম Demo বাছাই ও বুট-চেক |
| `school_system/settings.py` | Vercel-এর হোস্টনেম (`VERCEL_URL` ইত্যাদি) স্বয়ংক্রিয়ভাবে `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS`-এ যোগ, proxy হেডার ডিফল্টে চালু, `/tmp` মিডিয়া পাথ |
| `students/test_vercel_deployment.py` | উপরের সবকিছুর regression টেস্ট (কাল্পনিক ডেটা, throwaway পাথ) |

---

## ২. Production ডিপ্লয় (আসল স্কুলের ডেটা)

### ধাপ ১ — Postgres তৈরি করুন

[Neon](https://neon.tech) (ফ্রি) বা Vercel Marketplace-এর যেকোনো Postgres। কানেকশন স্ট্রিং নিন, `?sslmode=require` সহ, যেমন:

```
postgresql://user:password@ep-xxxx.ap-southeast-1.aws.neon.tech/schooldb?sslmode=require
```

### ধাপ ২ — ছবির জন্য bucket (PII নিয়ম)

স্টুডেন্ট ছবি ব্যক্তিগত তথ্য। Vercel-এর ডিস্ক স্থায়ী নয়, তাই **অবশ্যই** S3-সদৃশ bucket (Cloudflare R2 / B2 / AWS S3) — বিস্তারিত: [`FREE_TIER_MEDIA_STORAGE.md`](FREE_TIER_MEDIA_STORAGE.md)। প্রোডাকশনে bucket ছাড়া `manage.py check --deploy` ইচ্ছাকৃতভাবে ব্যর্থ হয় (`students.E012`)।

### ধাপ ৩ — Vercel প্রজেক্ট

Vercel Dashboard → **Add New → Project** → GitHub repo `riazdzt2025-byte/school-management-system` → branch `main`।

- **Framework Preset:** Other
- **Root Directory:** `./`
- **Build Command:** `bash scripts/vercel_build.sh` (`vercel.json` থেকেই আসে, নিজে লিখতে হবে না)
- **Install Command:** `pip install -r requirements.txt`
- **Output Directory:** খালি রাখুন
- **Python Version:** 3.12 বা তার উপরে (Django 6.1-এর ন্যূনতম)

### ধাপ ৪ — Environment Variables

Project → Settings → Environment Variables। Production ও Preview দুটোতেই দিন:

| Key | মান | কেন |
|---|---|---|
| `SECRET_KEY` | লম্বা র‍্যান্ডম স্ট্রিং (৫০+ অক্ষর) | `DEBUG=False`-এ ডিফল্ট key দিয়ে বুট হবে না |
| `DEBUG` | `False` | প্রোডাকশন হার্ডেনিং চালু |
| `DATABASE_URL` | Neon/Postgres স্ট্রিং | ডেটাবেস |
| `USE_S3` | `True` | ছবি bucket-এ |
| `AWS_STORAGE_BUCKET_NAME` | যেমন `school-media` | |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | bucket-এর key | |
| `AWS_S3_ENDPOINT_URL` / `AWS_S3_REGION_NAME` | R2/B2 হলে endpoint ও `auto`; আসল AWS হলে দেবেন না | |
| `MAILERS_BACKEND` | `django.core.mail.backends.smtp.EmailBackend` | Django 6+ এর `check --deploy` (`mail.E001`) পাস করার জন্য |

`ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `TRUST_FORWARDED_PROTO`, `USE_X_FORWARDED_HOST` **নিজে সেট করার দরকার নেই**: Vercel প্রতিটি ডিপ্লয়মেন্টে `VERCEL_URL`, `VERCEL_BRANCH_URL`, `VERCEL_PROJECT_PRODUCTION_URL` নিজেই দেয়, আর সেগুলো থেকেই হোস্ট ও https origin স্বয়ংক্রিয়ভাবে যোগ হয় (`vercel_hostnames()`), proxy হেডারও ডিফল্টে চালু থাকে। নিজের ডোমেইন যোগ করলে সেটি `ALLOWED_HOSTS`-এ হাতে দিতে হবে (নিচের ধাপ ৭)।

`VERCEL_DEMO` **দেবেন না** — ওটা শুধু ডেমোর জন্য।

### ধাপ ৫ — প্রথম ডিপ্লয় ও migrate

প্রথম ডিপ্লয়ে ডেটাবেস ফাঁকা। দুটি উপায়:

1. **বিল্ডে একবার চালান:** Environment-এ `VERCEL_RUN_MIGRATIONS=1` দিয়ে Redeploy করুন, শেষ হলে ভেরিয়েবলটি মুছে দিন (কেন: বিল্ড আর লাইভ ট্রাফিক একসাথে চলতে পারে; নিয়মিত বিল্ডেই migration চালানো নিরাপদ নয়)।
2. **নিজের কম্পিউটার থেকে:** `DATABASE_URL=<প্রোডাকশন স্ট্রিং> python manage.py migrate` তারপর `python manage.py ensure_baseline_data` (প্রথম সুপারইউজার তৈরি করে — `DJANGO_SUPERUSER_USERNAME`/`_PASSWORD`/`_EMAIL` দিয়ে)।

Vercel-এ Render-এর মতো boot script নেই, তাই `scripts/render_start.sh` এখানে চলে না।

### ধাপ ৬ — যাচাই

- `https://<project>.vercel.app/login/` → 200, বাংলা/ইংরেজি লগইন পাতা
- ভুল পাসওয়ার্ডে লগইন চেষ্টা → 403 নয়, সাধারণ "ভুল তথ্য" বার্তা (403 হলে CSRF/host সমস্যা)
- একটি ছবি আপলোড → ছবি দেখা যায় (S3)
- Vercel → Deployments → Functions লগে কোনো traceback নেই

### ধাপ ৭ — নিজের ডোমেইন (ঐচ্ছিক)

Project → Settings → Domains → `school.example.com` যোগ করুন, DNS রেকর্ড দিন, তারপর Environment-এ:

```
ALLOWED_HOSTS=school.example.com
CSRF_TRUSTED_ORIGINS=https://school.example.com
```

Redeploy করুন।

---

## ৩. Demo ডিপ্লয় (কাল্পনিক ডেটা, শুধু দেখা)

আসল ডেটাবেস ছাড়া সফটওয়্যারটি দেখাতে চাইলে:

| Key | মান |
|---|---|
| `SECRET_KEY` | লম্বা র‍্যান্ডম স্ট্রিং |
| `DEBUG` | `False` |
| `VERCEL_DEMO` | `1` |
| `DATABASE_URL` | **দেবেন না** (থাকলে production ধরা হবে) |

কী ঘটে:

- প্রতিটি নতুন ফাংশন ইনস্ট্যান্স `/tmp/vercel-demo/demo.sqlite3`-এ `migrate` চালায় এবং `seed_demo` দিয়ে কাল্পনিক স্কুল, শিক্ষার্থী, শিক্ষক, রসিদ, ভাউচার, বেতন তৈরি করে (`Fictional demo data ready.` লগে দেখা যায়)।
- `DemoMiddleware` সব `POST`/`PUT`/`PATCH`/`DELETE` ব্লক করে, `/admin/` 404 দেয়, বাকি সব পেজ শুধু দেখা যায় — তাই কোনো লেখা কোথাও জমা হয় না।
- Cold start-এ কয়েক সেকেন্ড সময় লাগতে পারে; কয়েক মিনিট নিষ্ক্রিয় থাকলে প্রথম রিকোয়েস্ট ধীর হবে — স্বাভাবিক।
- ডেমোতে ছবি আপলোড হবে না (লেখা বন্ধ), তাই `USE_S3` লাগে না।

লোকালি একই ডেমো পরীক্ষা:

```bash
VERCEL_DEMO=1 VERCEL_DEMO_DB=/tmp/vercel-demo/demo.sqlite3 \
DJANGO_SETTINGS_MODULE=school_system.vercel_settings \
python -c "import api.index"   # বুট + bootstrap
DJANGO_SETTINGS_MODULE=school_system.vercel_settings python manage.py shell
```

`VERCEL_DEMO=1` আর `DATABASE_URL` একসাথে থাকলে **production** জেতে — ভুল করে ডেমো সুইচ অন থাকলেও আসল ডেটাবেস কখনো ছাপা হবে না (টেস্টে এটি পিন করা আছে)।

---

## ৪. সীমাবদ্ধতা (গুরুত্বপূর্ণ)

- **ব্যাকআপ:** `manage.py backup_data`, `scripts/backup_cron.sh`, restore ড্রিল — এসব Vercel-এ চলে না (স্থায়ী ডিস্ক নেই, cron নেই)। Vercel-এ production চালালে ব্যাকআপ অন্য জায়গা থেকে নিতে হবে (যেমন Neon-এর নিজস্ব backup/PITR, অথবা `BACKUP_OBJECT_STORAGE_*` দিয়ে bucket-এ `backup_data` চালানো কোনো আলাদা মেশিন থেকে)। ব্যাকআপ ছাড়া Vercel-কে একমাত্র production বানাবেন না।
- **Excel ইমপোর্ট:** Vercel-এর রিকোয়েস্ট বডি সীমা ~4.5 MB; বড় `.xlsx` (২–১০ MB) আপলোড ব্যর্থ হবে। বড় ফাইল হলে Render/লোকাল সার্ভার ব্যবহার করুন।
- **ফাংশন সময়:** `vercel.json`-এ `maxDuration: 60` — বড় রেজাল্ট শিট/রিপোর্ট জেনারেশন ৬০ সেকেন্ডের মধ্যে থাকা দরকার।
- **স্ট্যাটিক ফাইল:** `collectstatic` বিল্ডে চলে, `staticfiles/**` ফাংশনের সাথে বান্ডল হয়, WhiteNoise সার্ভ করে। বিল্ড না হলে `staticfiles.json` থাকবে না → 500।
- **SQLite:** কোনোভাবেই Vercel-এ production ডেটাবেস হিসেবে ব্যবহার করবেন না।

---

## ৫. সমস্যা হলে

| লক্ষণ | কারণ ও সমাধান |
|---|---|
| সব পেজ 500, লগে `Neither DATABASE_URL nor VERCEL_DEMO=1` | Environment-এ `DATABASE_URL` (production) বা `VERCEL_DEMO=1` (ডেমো) দিন, Redeploy |
| লগে `SECRET_KEY is using the default fallback` | `SECRET_KEY` সেট করুন |
| লগইনে `403 CSRF` | ডোমেইন যোগ করেছেন কিন্তু `CSRF_TRUSTED_ORIGINS`/`ALLOWED_HOSTS`-এ নেই; দুইটাই দিন |
| `Missing staticfiles manifest entry` / CSS-ছবি নেই | বিল্ডে `collectstatic` চলে না বা `staticfiles/**` বান্ডল হয়নি — `vercel.json` বদলেছে কি না দেখুন, Redeploy |
| বুটে `USE_S3 is set but ... missing` | bucket-এর তিনটি ভেরিয়েবল (`AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) একসাথে দিন |
| ছবি আপলোডের পর হারিয়ে যায় | ডিস্ক ব্যবহার হচ্ছে; `USE_S3=True` করুন |
| প্রথম রিকোয়েস্ট ধীর, পরে দ্রুত | cold start; স্বাভাবিক |

---

## ৬. CLI দিয়ে (ঐচ্ছিক)

```bash
npm i -g vercel
vercel link                       # প্রজেক্টে যুক্ত করুন
vercel env add SECRET_KEY production
vercel env add DATABASE_URL production
vercel --prod                     # ম্যানুয়াল প্রোডাকশন ডিপ্লয়
vercel logs <deployment-url>      # রানটাইম লগ
```

GitHub-এ `main`-এ পুশ হলে Vercel নিজেই ডিপ্লয় করবে (Production Branch = `main`)। অন্য ব্রাঞ্চ/PR → Preview ডিপ্লয়, আলাদা URL।

---

## ৭. লোকাল যাচাই (ডিপ্লয়ের আগে)

```bash
python manage.py test students.test_vercel_deployment      # সব Vercel টেস্ট
bash -n scripts/vercel_build.sh                            # শেল সিনট্যাক্স

# বিল্ড অনুকরণ (DEBUG=False → manifest storage)
VERCEL=1 DEBUG=False SECRET_KEY=smoke-only ALLOWED_HOSTS=x.vercel.app \
  STATIC_ROOT=/tmp/vercel-static python manage.py collectstatic --noinput
```

CI-তেও একটি ধাপ (`Vercel deployment config`) এই কনফিগ যাচাই করে, তাই ভাঙা `vercel.json`/শেল স্ক্রিপ্ট `main`-এ যাবে না।
