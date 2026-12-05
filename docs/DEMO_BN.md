# আলাদা ডেমো সেবা

ডেমো মূল সফটওয়্যারের একই কোড ও পেজ ব্যবহার করে; main থেকে নতুন সংস্করণ ডেপ্লয় করলে Accounts সহ সেই পরিবর্তন ডেমোতেও আসবে। এটি শুধু দেখার জন্য: ফর্ম জমা, পরিবর্তন ও মুছে ফেলা বন্ধ। সব তথ্য কাল্পনিক। পেইড সংস্করণে ৫–৬টি প্রতিষ্ঠান পরিচালনার বার্তাটি ডেমোতে দেখা যায়; এটি কোনো বিলিং/প্ল্যান বাস্তবায়ন বা সক্ষমতার গ্যারান্টি নয়।

## আলাদা লিংক প্রকাশ

আলাদা Render Web Service তৈরি করে একই repository ও `main` branch নির্বাচন করুন। **মূল production service পরিবর্তন করবেন না।** Build command প্রকল্পের স্বাভাবিক build command; Start command `./scripts/demo_start.sh`। পৃথক service-এর Render URL-ই ডেমো লিংক। main-এ আপডেটের পর ওই service-এ auto-deploy চালু থাকলে নতুন কোড আসবে। মূল service-এর database, S3, credentials বা বাস্তব তথ্য ডেমোতে দেবেন না। `DEBUG=False`, আলাদা `SECRET_KEY`, `ALLOWED_HOSTS`, এবং proxy-র জন্য `TRUST_FORWARDED_PROTO=True` ও `USE_X_FORWARDED_HOST=True` সেট করুন।

ডেমো settings ইচ্ছাকৃতভাবে DATABASE_URL এবং S3 উপেক্ষা করে নিজস্ব `demo.sqlite3` ব্যবহার করে; এতে উৎপাদন database ব্যবহৃত হয় না। স্টার্টে migration ও কাল্পনিক তথ্য তৈরি হয়। Render-এর ephemeral disk-এ restart/deploy-এ তথ্য হারাতে পারে; কোনো বাস্তব তথ্য এখানে ব্যবহার করবেন না। ডেমো অ্যাডমিন প্যানেল ও সব non-GET web request বন্ধ, তবে এটি সম্পূর্ণ security sandbox নয়: ডেমো service আলাদা রাখুন, কখনো production settings/database দিয়ে এটি চালাবেন না। নতুন পরিবর্তন deploy ও যাচাই করতে হবে; স্বয়ংক্রিয়ভাবে live deployment তৈরি হয় না।

লোকাল পরীক্ষায়: `DJANGO_SETTINGS_MODULE=school_system.demo_settings python manage.py migrate`, তারপর `DJANGO_SETTINGS_MODULE=school_system.demo_settings python manage.py seed_demo` এবং একই settings দিয়ে `python manage.py runserver`। আলাদা ডেমো settings ছাড়া seed command চলে না।
