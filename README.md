# 🇯🇵 Yapon tili Test Telegram Boti (@yapon_test_bot)

Yapon tilini **Kana (Hiragana & Katakana)** dan **JLPT N5, N4, N3** darajalarigacha interaktiv testlar orqali o'rganish va bilimlarni sinash uchun Telegram bot.

## ✨ Imkoniyatlari

- **120 ta tekshirilgan savol** (`Kana`, `N5`, `N4`, `N3` — Hiragana/Katakana, lug'at, iboralar, grammatika, o'qish; xitoy iyerogliflarisiz, toza yapon yozuvida).
- **Variantlarni avtomatik aralashtirish** va har bir javobdan keyin o'qilishi (`furigana/romaji`) hamda o'zbek tilida batafsil izoh.
- **Telegram Quiz Poll (`/quiz`)** — Telegramning rasmiy viktorina rejimi.
- **Xatolar ustida ishlash (`/mistakes`)** — noto'g'ri javob berilgan savollar SQLite bazada saqlanadi va to'g'ri yechilganda ro'yxatdan o'chiriladi.
- **XP, Unvonlar va Reyting (`/stats`, `/top`)** — 🌱 Shogird darajasidan 🐉 Yapon tili Senseyi darajasigacha.
- **Tezkor qo'llanma (`/kana`)** — Hiragana, Katakana, sonlar va grammatik zarrachalar jadvali.

## 🚀 Ishga tushirish

1. `.env` faylida `BOT_TOKEN` ko'rsatilganligini tekshiring (`.env.example` dan nusxa oling).
2. Kutubxonalarni o'rnating:
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip.exe install -r requirements.txt
   ```
3. Botni ishga tushiring:
   ```powershell
   .venv\Scripts\python.exe -m bot.main
   ```
   Yoki Windows'da `run_bot.bat` faylini ikki marta bosing.

## 🧪 Testlarni tekshirish

```powershell
.venv\Scripts\pytest.exe
```
