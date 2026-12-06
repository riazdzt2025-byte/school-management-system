# Render-এ Bad Request (400)

Django-এর `ALLOWED_HOSTS`-এ ব্রাউজারের হোস্টনেম না থাকলে 400 আসতে পারে।
নতুন Render web service-এর ঠিকানা পুরোনো service থেকে আলাদা হলে সেটি ঘটতে পারে;
তবে অন্য কারণেও 400 সম্ভব।

## দ্রুত যাচাই ও সমাধান

1. যে web service-এ সমস্যা হচ্ছে তার Render Dashboard → **Environment** খুলুন।
2. `ALLOWED_HOSTS`-এ `school-management-system-1-471x.onrender.com` আছে কি না দেখুন।
   (সাবধান: শেষে `471x` — ডিজিট **1**; `47lx` লিখলে ভুল হোস্ট হবে, কারণ ছোট হাতের `l` আর ডিজিট `1` দেখতে একরকম।)
   না থাকলে বিদ্যমান প্রয়োজনীয় হোস্টগুলো রেখে কমা দিয়ে এটি যোগ করুন। কেবল
   হোস্টনেম দিন, `https://`, পাথ বা শেষের `/` নয়। `*` ব্যবহার করবেন না।
3. পরিবর্তন সেভ করে service redeploy/restart করুন। লগইন পৃষ্ঠা পুনরায় খুলুন।
4. এখনও 400 হলে Render logs-এ `DisallowedHost` বা অন্য error খুঁজুন। লগ শেয়ার
   করার আগে secret, credentials ও ব্যক্তিগত তথ্য বাদ দিন। 403 CSRF error আলাদা
   সমস্যা; তার জন্য HTTPS origin ও proxy settings যাচাই করুন।

এই কোড deploy হলে Render-এর `RENDER_EXTERNAL_HOSTNAME` থেকে ওই service-এর
নির্দিষ্ট `*.onrender.com` হোস্ট স্বয়ংক্রিয়ভাবে যুক্ত হয়, পুরোনো host তালিকায়
থাকলেও। এটি সব Render subdomain অনুমোদন করে না। Custom domain এখনও স্পষ্টভাবে
`ALLOWED_HOSTS`-এ দিতে হবে। Render-এর environment বা deployment এই রিপোজিটরি
পরিবর্তনের মাধ্যমে স্বয়ংক্রিয়ভাবে যাচাই করা যায় না।
