# Agent Instructions & Persistent Workflow Rules (`AGENTS.md`)

এই ফাইলটি এই রিপোজিটরিতে কাজ করা যেকোনো কোডিং এজেন্টের স্থায়ী মেমোরি ও বাধ্যতামূলক নিয়মাবলী। প্রতিটি সেশনের শুরুতে ও কাজ শেষ করার সময় এই নিয়মগুলো অনুসরণ করতে হবে।

---

## ১. কাজ শেষে `main`-এ মার্জ করার বাধ্যতামূলক নিয়ম (Standing Owner Policy)

Owner-এর স্থায়ী নির্দেশ অনুযায়ী **প্রতিটি কাজ শেষে কোড ও ডকুমেন্টেশন `main` ব্রাঞ্চে মার্জ করে দিতে হবে** (কেবল যদি ব্যবহারকারী ওই মেসেজে স্পষ্টভাবে মার্জ না করতে বলেন, অথবা টেস্ট/CI লাল থাকে বা কোনো অমীমাংসিত নীতিগত প্রশ্নে কাজ ব্লকড থাকে, তবেই ব্যতিক্রম হবে):

1. **কাজের ব্রাঞ্চ:** সব কাজ বর্তমান সেশনের নির্ধারিত ব্রাঞ্চে (`<current-branch>`, যেমন `arena/...`) করবে। অন্য ব্রাঞ্চে সুইচ করবে না এবং `main`-এ সরাসরি `git push` করবে না।
2. **যাচাই (Validation):** কোড বা কনফিগ পরিবর্তনের পর সংশ্লিষ্ট লোকাল যাচাই চালাবে:
   - `python manage.py check`
   - `python manage.py makemigrations --check --dry-run`
   - পরিবর্তিত অংশের ফোকাসড Django টেস্ট এবং প্রয়োজনে পূর্ণ `python manage.py test students`
   - JS পরিবর্তনে `node --test students/js/*.test.js`
   - *(Python 3.11 পরিবেশে `requirements.txt`-এর `Django==6.1` ইনস্টল না হলে README-তে নথিবদ্ধ `"Django>=5.2,<6"` fallback ব্যবহার করবে।)*
3. **Commit ও Push:** `.env`, `db.sqlite3`, `media/`, `backups/`, `.restore-drill/` ইত্যাদি যেন স্টেজ না হয় তা `git status` দিয়ে নিশ্চিত করে ছোট ও স্পষ্ট মেসেজে commit করবে এবং `git push origin <current-branch>` চালাবে।
4. **Pull Request তৈরি:** সেশন ব্রাঞ্চ থেকে `main`-এর বিপরীতে PR খুলবে:
   ```bash
   gh pr create --base main --head <current-branch> --title "..." --body "..."
   ```
5. **CI যাচাই ও `main`-এ Merge:** PR-এর চেকগুলো (`gh pr checks <PR>`) সবুজ নিশ্চিত করে **কাজ শেষে PR-টি `main`-এ মার্জ করবে**:
   ```bash
   gh pr merge <PR> --merge
   ```
   *(মার্জ কমান্ডে `--auto`, পাইপ `|`, রিডাইরেক্ট বা `;`/`||` ব্যবহার করবে না, যাতে exit code সরাসরি সফলতা নিশ্চিত করে।)*

---

## ২. প্রজেক্টের স্থায়ী সুরক্ষা ও কোড নিয়ম

- **SSC Registration / BoardResult পুনরুদ্ধার নিষিদ্ধ:** Migration `0035`-এ এটি স্থায়ীভাবে বাদ দেওয়া হয়েছে; `RetiredBoardFeatureTests` সবসময় সবুজ থাকতে হবে।
- **Live / Production সুরক্ষা:** প্রোডাকশন ডাটাবেস, লাইভ Render সার্ভিস, S3 বাকেট বা ক্রেডেনশিয়াল স্পর্শ করা যাবে না। চ্যাটে কখনো পাসওয়ার্ড বা টোকেন চাওয়া যাবে না।
- **Migrations:** বিদ্যমান কোনো migration ফাইলের `operations` সম্পাদনা করা যাবে না; স্কিমা পরিবর্তনে সবসময় নতুন append-only migration তৈরি করতে হবে।
- **গোপনীয়তা ও PII:** `.env`, `db.sqlite3`, `media/`, `backups/`, `.restore-drill/` বা প্রকৃত শিক্ষার্থী/স্টাফদের ব্যক্তিগত তথ্য কখনো Git-এ commit করা যাবে না; টেস্টে কেবল সিনথেটিক ডেটা ব্যবহার করতে হবে।
- **Smallest Coherent Change:** রুট কজ বা চাহিদা পূরণে প্রয়োজনীয় ন্যূনতম ও পরিচ্ছন্ন পরিবর্তন করতে হবে; বিদ্যমান প্রতিষ্ঠান-ভিত্তিক ডেটা আইসোলেশন (institution scoping) ও পারমিশন গার্ড অক্ষুণ্ণ রাখতে হবে।
- **প্রম্পট ফাইল আপডেট রাখলে:** `docs/prompts/prompt-*.md` সম্পাদনা করলে অবশ্যই `scripts/build_prompt_exports.py --variants all` এবং `scripts/prompt_links.py --branch main` চালিয়ে `ALL_PROMPTS.md`, `copy-paste/*.txt`, `kickoff/*-START.txt`, `HANDOFF-START.md`, PDF ও DOCX এক্সপোর্টগুলো সিঙ্ক রাখতে হবে।
