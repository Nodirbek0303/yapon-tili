# 💸 100% Tekin (0 so'm, karta so'ramaydigan) 24/7 Ishga Tushirish Qo'llanmasi

Server sotib olmasdan va **bir tiyin ham sarflamasdan** botni kun-u tun (24/7) ishlatishning eng oson va tekin usuli — **Render.com (Free) + cron-job.org (Free)** kombinatsiyasidir. Ikkalasi ham **bank kartasini talab qilmaydi**.

> ⚠️ **Muhim:** Bulutda ishga tushirishdan oldin kompyuterdagi bot oynasini yoping (aks holda bitta token ikki joydan ulanib to'qnashuv beradi).

---

## 1-qadam: Kodni GitHub ga yuklash (tekin)

1. `github.com` da bepul hisob oching (agar bo'lmasa) va yangi **Private** (yopiq) repozitoriy yarating, masalan `yapon-test-bot`.
2. Ushbu `ALI_TEST` papkasidagi fayllarni GitHub ga yuklang (`.env` fayli `.gitignore` tufayli yuklanmaydi — tokeningiz maxfiy qoladi).

---

## 2-qadam: Render.com da tekin ishga tushirish (karta kerak emas)

1. `render.com` saytiga kiring va **GitHub** orqali tekin ro'yxatdan o'ting.
2. **New +** -> **Blueprint** (yoki **Web Service**) ni bosing va `yapon-test-bot` repozitoriyingizni tanlang.
   - Agar **Web Service** ni qo'lda tanlasangiz:
     - **Instance Type:** `Free` (`$0/month`)
     - **Build Command:** `pip install -r requirements.txt`
     - **Start Command:** `python -m bot.main`
3. **Environment Variables** bo'limiga tokenni kiriting:
   - Key: `BOT_TOKEN`
   - Value: `<bot tokeningiz>`
4. **Deploy** tugmasini bosing. 1–2 daqiqada bot ishga tushadi va sizga `https://yapon-test-bot-xxxx.onrender.com` kabi manzil beriladi.

---

## 3-qadam: Bot uxlab qolmasligi uchun tekin ping qo'yish (24/7)

Render'ning tekin tarifi 15 daqiqa kiruvchi so'rov bo'lmasa uxlab qoladi. Buni oldini olish uchun:

1. `cron-job.org` (yoki `uptimerobot.com`) saytida tekin ro'yxatdan o'ting.
2. **Create Cronjob** tugmasini bosing:
   - **URL:** `https://yapon-test-bot-xxxx.onrender.com/` (2-qadamdagi Render manzilingiz)
   - **Execution schedule:** Every `10 minutes` (har 10 daqiqada)
3. Saqlang (**Create**).

Tamom! Endi kompyuteringiz butunlay o'chiq bo'lsa ham `@yapon_test_bot` 24/7 tekinga ishlab turadi (Render oyiga 750 soat tekin beradi — 1 oy esa 744 soat, ya'ni to'liq yetadi).

---

## Qo'shimcha tekin muqobil: Hugging Face Spaces (Docker Free)

Agar Render o'rniga boshqa tekin variant kerak bo'lsa:
- `huggingface.co/spaces` da **Docker (Free CPU basic)** Space oching, fayllarni yuklang, **Settings -> Variables and secrets** ga `BOT_TOKEN` va `PORT=7860` qo'shing — karta so'ramaydi va 16 GB RAM bilan tekin ishlaydi.
