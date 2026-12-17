<div align="center">

# 🎓 IIAU Student — HEMIS Yagona Talabalar Portali

### *O‘zbekiston xalqaro islom akademiyasi (IIAU) talabalari uchun yagona Telegram ekotizimi*

**Davomat** • **Baholar & GPA analitikasi** • **Dars jadvali** — barchasi bitta qulay botda!

<br/>

<p>
  <a href="https://t.me/iiau_talaba_bot" target="_blank">
    <img src="https://img.shields.io/badge/Telegram%20Bot-@iiau__talaba__bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram Bot" />
  </a>
  <a href="https://hemis-unified-portal.onrender.com" target="_blank">
    <img src="https://img.shields.io/badge/Server-24%2F7%20Render-46E3B7?style=for-the-badge&logo=render&logoColor=black" alt="Render Server" />
  </a>
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Matplotlib-11557C?style=for-the-badge&logo=python&logoColor=white" alt="Matplotlib" />
</p>

<br/>

[🤖 Botga kirish](https://t.me/iiau_talaba_bot) &nbsp;|&nbsp;
[✨ Imkoniyatlar](#-asosiy-imkoniyatlar) &nbsp;|&nbsp;
[📸 Skrinshotlar](#-botdan-skrinshotlar) &nbsp;|&nbsp;
[📂 Tuzilma](#-loyiha-tuzilmasi) &nbsp;|&nbsp;
[⚙️ Ishga tushirish](#%EF%B8%8F-ishga-tushirish) &nbsp;|&nbsp;
[👥 Jamoa](#-jamoa)

</div>

---

## 🌟 Loyiha haqida

**HEMIS Yagona Talabalar Portali (`@iiau_talaba_bot`)** — bu uchta alohida modulni bitta tezkor va qulay Telegram bot ichiga birlashtirgan tizim. Endi kerakli ma'lumotni topish uchun turli sahifalarga kirish shart emas — talaba istalgan vaqtda `/start` buyrug‘i yoki **«🏠 Bosh portalga qaytish»** tugmasi orqali bo‘limlar o‘rtasida bir soniyada o‘tishi mumkin:

> 🎓 **1-Bo‘lim:** Davomat va Semestr (`iroda_hems`)  
> 📊 **2-Bo‘lim:** Baholar va Analitika (`muslima_hems`)  
> 📅 **3-Bo‘lim:** Dars Jadvali (`nigina_hems`)

---

## ✨ Asosiy imkoniyatlar

| Bo‘lim | Imkoniyatlar |
| :--- | :--- |
| **🎓 1. Davomat va Semestr** | • Semestr bo‘yicha umumiy va **fanlar kesimidagi** qoldirilgan dars soatlari<br>• **Kunlik davomat:** *Bugun*, *Kecha*, *Oxirgi 7 kun* yoki istalgan sanani kiritib tekshirish<br>• Har bir oynada **«🏠 Bosh portalga qaytish»** tugmasi |
| **📊 2. Baholar va Analitika** | • HEMIS tizimiga xavfsiz kirish va 1–5 semestrlar bo‘yicha **JN, ON, YN, UM, Baho** ballari<br>• **`matplotlib`** yordamida semestrlar bo‘yicha **GPA o‘sish dinamikasi** va **baholar taqsimoti** grafiklari<br>• Umumiy analitika: kredit bo‘yicha GPA, eng kuchli/zaif va yiqilgan fanlar ro‘yxati |
| **📅 3. Dars Jadvali** | • *Bugungi*, *Ertangi*, *Haftalik* jadval hamda *Kunni tanlash* imkoniyati<br>• **1-guruh** va **2-guruh** kesimida fan nomi, turi, auditoriya va o‘qituvchi ismi<br>• *Guruhim* va *Chiqish* tugmalari |

---

## 📸 Botdan skrinshotlar

<div align="center">

| 🏠 Bosh portal menyusi | 🎓 Kunlik va semestr davomati |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/302b0f81-2185-4483-8307-084cf2151020" width="430" alt="Bosh portal menyusi"/> | <img src="https://github.com/user-attachments/assets/b8f59d68-f4c8-4640-8046-0b9807a526db" width="430" alt="Kunlik davomat"/> |

| 📊 5-semestr baholari (JN / ON / YN) | 📈 GPA grafiki va Umumiy analitika |
| :---: | :---: |
| <img src="https://github.com/user-attachments/assets/ffef804a-39c5-49fe-ab39-148817f31310" width="430" alt="5-semestr baholari"/> | <img src="https://github.com/user-attachments/assets/5159666e-bd96-43ef-bd8a-74413aa9b844" width="430" alt="GPA grafiki va analitika"/> |

| 📅 Bugungi dars jadvali (1/2-guruh) |
| :---: |
| <img src="https://github.com/user-attachments/assets/1ecc9049-3477-4364-bf45-e2d3e4dd2858" width="480" alt="Bugungi dars jadvali"/> |

</div>

---

## 📂 Loyiha tuzilmasi

```text
hemis-unified-portal/
├── iroda_hems/          # 1-Bo'lim: Davomat va Semestr moduli
├── muslima_hems/        # 2-Bo'lim: Baholar, GPA va matplotlib analitika moduli
├── nigina_hems/         # 3-Bo'lim: Dars jadvali moduli
├── main_bot.py          # Barcha modullarni birlashtiruvchi asosiy bot va server
├── requirements.txt     # Kerakli Python kutubxonalari (matplotlib va b.)
└── .gitignore           # Git'ga yuklanmaydigan fayllar ro'yxati
