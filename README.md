# 🇺🇸 SUB-USA

[English](#english) | [فارسی](#persian)

![Last Update](https://img.shields.io/github/last-commit/BS1388/SUB-USA?style=flat-square&label=Last%20Update&color=brightgreen)
![Update Interval](https://img.shields.io/badge/Schedule-Every%2030%20Mins-blue?style=flat-square)
![Protocol](https://img.shields.io/badge/Protocol-VLESS-007EC6?style=flat-square)
![Location](https://img.shields.io/badge/Location-USA%20Only-red?style=flat-square)
![Gemini](https://img.shields.io/badge/Google%20Gemini-Verified-8E75B2?style=flat-square)
![License](https://img.shields.io/badge/License-GPL--3.0-orange?style=flat-square)

---

<a id="english"></a>

## 📖 Overview

Automated, real-time tested **US VLESS** subscription collector powered by **Xray-core** and **GitHub Actions**. Every node published under the **`USA-Vless-[@BS1388]`** subscription is verified for both an active **United States exit IP** and clean, direct access to **Google Gemini**—actively filtering out geo-blocked, captcha-flagged, slow, and insecure nodes.

---

## 🔗 Subscription Links

### Standard (Recommended)
Includes `#profile-title` and auto-update interval headers. Best for **v2rayNG**, **MahsaNG**, **Hiddify**, **NekoBox**, **Happ**, **v2rayN**, and **Streisand**:
~~~text
https://raw.githubusercontent.com/BS1388/SUB-USA/main/USA-Vless-%5B%40BS1388%5D.txt
~~~

### Base64 Encoded
Plain Base64 node list without comment headers, intended for legacy clients that strictly require Base64-encoded subscriptions:
~~~text
https://raw.githubusercontent.com/BS1388/SUB-USA/main/USA-Vless-%5B%40BS1388%5D_b64.txt
~~~

---

## ⚙️ How It Works

Every 30 minutes, GitHub Actions runs `tester.py` through a multi-stage verification pipeline:

1. **Fetch & Deduplicate:** Pulls raw and Base64 VLESS configs from `subs.txt` and the `SUB_URLS` secret, then removes exact duplicates.
2. **Pre-Filtering & Security Checks:** Drops invalid, private, or IPv6 hosts, Russian/whitelist endpoints, malformed Reality parameters, and unencrypted plaintext configs. Strict TLS validation is enforced (no `allowInsecure`).
3. **Fast TCP Pre-Check:** Prioritizes US-hinted configs, caps endpoints to 3 configs per `host:port` for server diversity, and eliminates dead targets via concurrent TCP checks before launching Xray.
4. **Xray-core Batch Testing:** Spins up the latest `Xray-core` release in parallel batches of 100 configs, automatically bisecting batches if any broken config fails to boot.
5. **US Exit IP Verification:** Confirms the true egress country via `ipinfo.io` (with Cloudflare `cdn-cgi/trace` fallback) and keeps only verified `US` nodes.
6. **Direct Google Gemini Check:** Sends a live request to `gemini.google.com/app?hl=en` through each US proxy, discarding nodes that hit regional blocks, Google `/sorry` captchas, EU consent redirects, invalid responses, or sluggish loads.
7. **Latency Sorting & Publishing:** Sorts passing nodes by Gemini response time, standardizes remarks to `🇺🇸 USA-Vless-[@BS1388] #N`, preserves previous files if a run yields zero healthy nodes, and exports both standard and Base64 files.

---

## 🚀 Self-Hosting / Forking

1. **Fork** this repository.
2. Add your source subscription URLs (one per line) to `subs.txt` or save them as a repository secret named `SUB_URLS` under **Settings → Secrets and variables → Actions**.
3. Open the **Actions** tab and enable workflows.
4. Trigger **Update US VLESS Sub** manually via **Run workflow** (optional inputs):
   - `max_minutes`: Maximum runtime budget in minutes (`1–80`, default: `15`).
   - `target_us`: Stop early once this many clean US+Gemini nodes are collected (`0` = unlimited).

---

## ⚠️ Disclaimer

This repository is strictly an automated aggregator and tester for publicly available proxy configurations. No servers are owned, hosted, or operated by the maintainer, and there is no guarantee of uptime, speed, or privacy. Use entirely at your own risk and avoid transmitting sensitive, financial, or unencrypted data over public proxy nodes.

---

## 📄 License

Distributed under the **GNU General Public License v3.0 (GPL-3.0)**. See the `LICENSE` file for details.

---

<a id="persian"></a>

<div dir="rtl">

## 🇮🇷 نسخه فارسی

جمع‌آوری‌کننده و تست‌کننده خودکار سابسکریپشن **VLESS آمریکا** با استفاده از هسته **Xray-core** و **GitHub Actions**. تمامی کانفیگ‌های منتشرشده در سابسکریپشن **`USA-Vless-[@BS1388]`** علاوه بر تایید **آی‌پی واقعی خروج آمریکا**، به صورت مستقیم روی **گوگل جمنای (Google Gemini)** نیز تست می‌شوند تا سرورهای تحریم‌شده، کثیف، کند، ناامن یا دارای کپچای گوگل به صورت خودکار حذف شوند.

---

### 🔗 لینک‌های سابسکریپشن

**نسخه استاندارد (پیشنهادی)**  
شامل تگ اسم ساب و زمان‌بندی آپدیت خودکار؛ مناسب برای **v2rayNG**، **MahsaNG**، **Hiddify**، **NekoBox**، **Happ**، **v2rayN** و **Streisand**:

</div>

~~~text
https://raw.githubusercontent.com/BS1388/SUB-USA/main/USA-Vless-%5B%40BS1388%5D.txt
~~~

<div dir="rtl">

**نسخه Base64**  
لیست خالص کانفیگ‌ها بدون هدر اضافی؛ مناسب برای کلاینت‌های قدیمی‌تر که فقط سابسکریپشن کدگذاری‌شده (Base64) را پشتیبانی می‌کنند:

</div>

~~~text
https://raw.githubusercontent.com/BS1388/SUB-USA/main/USA-Vless-%5B%40BS1388%5D_b64.txt
~~~

<div dir="rtl">

---

### ⚙️ نحوه عملکرد

ورک‌فلوی گیت‌هاب هر **۳۰ دقیقه** یک‌بار اسکریپت `tester.py` را اجرا کرده و کانفیگ‌ها را از این مراحل عبور می‌دهد:

1. **دریافت و حذف تکراری‌ها:** جمع‌آوری کانفیگ‌های VLESS (ساده و Base64) از فایل `subs.txt` و سکرت `SUB_URLS` و پاکسازی موارد تکراری.
2. **پیش‌فیلترینگ و بررسی امنیتی:** حذف آدرس‌های نامعتبر، خصوصی و IPv6، سرورهای روسیه، تنظیمات ناقص Reality و کانفیگ‌های بدون رمزنگاری. اعتبارسنجی گواهی TLS به صورت سخت‌گیرانه انجام می‌شود (بدون `allowInsecure`).
3. **تست سریع TCP:** اولویت‌دهی به کانفیگ‌های با برچسب آمریکا، محدودسازی حداکثر ۳ کانفیگ برای هر سرور جهت تنوع بیشتر و حذف سرورهای خاموش پیش از اجرای Xray.
4. **تست دسته‌ای با Xray-core:** تست هم‌زمان کانفیگ‌ها در دسته‌های ۱۰۰ تایی با آخرین نسخه `Xray-core` و جداسازی خودکار کانفیگ‌های خراب در صورت بروز خطا.
5. **تایید لوکیشن واقعی آمریکا:** بررسی کشور واقعی آی‌پی خروجی از طریق `ipinfo.io` (و کلادفلر به عنوان پشتیبان) و نگه‌داشتن صرفاً سرورهای `US`.
6. **تست مستقیم دسترسی به جمنای:** ارسال درخواست زنده به `gemini.google.com` از طریق هر کانفیگ آمریکا و حذف مواردی که خطای کشور، کپچای گوگل (`/sorry`)، ریدایرکت اروپا، پاسخ نامعتبر یا سرعت بسیار پایین دارند.
7. **مرتب‌سازی و انتشار:** مرتب‌سازی کانفیگ‌های سالم بر اساس زمان پاسخ‌دهی جمنای، تغییر نام یکدست به `🇺🇸 USA-Vless-[@BS1388] #N`، حفظ فایل‌های قبلی در صورت صفر بودن خروجی و ذخیره در دو فرمت استاندارد و Base64.

---

### 🚀 راه‌اندازی شخصی (Fork)

1. این مخزن را **Fork** کنید.
2. لینک منابع سابسکریپشن خود را (هر لینک در یک خط) داخل فایل `subs.txt` یا در بخش `Settings → Secrets and variables → Actions` به عنوان یک Secret با نام `SUB_URLS` وارد کنید.
3. وارد تب **Actions** شده و اجرای ورک‌فلوها را فعال کنید.
4. برای اجرای دستی، وارد ورک‌فلوی **Update US VLESS Sub** شوید و روی **Run workflow** بزنید (پارامترهای اختیاری):
   - `max_minutes`: حداکثر زمان اجرا بر حسب دقیقه (`1` تا `80`، پیش‌فرض: `15`).
   - `target_us`: توقف زودتر پس از پیدا کردن تعداد مشخصی کانفیگ سالم (`0` به معنی نامحدود).

---

### ⚠️ سلب مسئولیت

این مخزن صرفاً یک ابزار خودکار برای جمع‌آوری و تست کانفیگ‌های عمومیِ منتشرشده در سطح اینترنت است. هیچ‌کدام از سرورها متعلق به سازنده این پروژه نیست و توسط او میزبانی یا مدیریت نمی‌شود. هیچ تضمینی بابت پایداری، سرعت یا حفظ حریم خصوصی سرورهای عمومی وجود ندارد و مسئولیت استفاده از آن‌ها تماماً بر عهده خود کاربر است؛ از انجام امور حساس، بانکی یا ارسال اطلاعات رمزنگاری‌نشده روی سرورهای عمومی جداً خودداری کنید.

---

### 📄 لایسنس

این پروژه تحت لایسنس **GNU General Public License v3.0 (GPL-3.0)** منتشر شده است.

</div>
