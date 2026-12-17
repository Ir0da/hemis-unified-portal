# IIAU Student — HEMIS Yagona Talabalar Portali

**O‘zbekiston xalqaro islom akademiyasi (IIAU)** talabalari uchun **Davomat**, **Baholar va GPA analitikasi** hamda **Dars jadvalini** bitta joyda birlashtirgan yagona Telegram bot tizimi.

---

## Loyiha haqida

**HEMIS Yagona Talabalar Portali (`IIAU Student`)** — bu uchta alohida modulni bitta qulay Telegram botga birlashtirgan loyiha. Talaba istalgan vaqtda `/start` buyrug‘i yoki **«Bosh portalga qaytish»** tugmasi orqali uchala bo‘lim orasida tez va oson o‘tishi mumkin:

1. **1-Bo‘lim: Davomat va Semestr** (`iroda_hems`)
2. **2-Bo‘lim: Baholar va Analitika** (`muslima_hems`)
3. **3-Bo‘lim: Dars Jadvali** (`nigina_hems`)

---

## Asosiy imkoniyatlar

### 1. Davomat va Semestr
- Semestr bo‘yicha umumiy va **fanlar kesimidagi** qoldirilgan dars soatlari.
- **Kunlik davomat:** Bugun, Kecha, Oxirgi 7 kun yoki istalgan sanani kiritib tekshirish.
- Har bir bo‘limdan asosiy menyuga tez qaytish uchun **«Bosh portalga qaytish»** tugmasi.

### 2. Baholar va Analitika
- HEMIS tizimiga xavfsiz kirish va semestrlar bo‘yicha (1–5 semestr) barcha fanlar ballari (**JN, ON, YN, UM, Baho**).
- **`matplotlib`** yordamida chizilgan vizual grafiklar:
  - Semestrlar bo‘yicha **GPA o‘sish dinamikasi**.
  - **Baholar taqsimoti** (5, 4, 3 va yiqilgan fanlar soni).
- **Umumiy analitika:** Kredit bo‘yicha GPA, baholangan fanlar va jami kreditlar soni, oxirgi semestrdagi o‘zgarish, eng kuchli va eng zaif fanlar, shuningdek yiqilgan fanlar ro‘yxati.

### 3. Dars Jadvali
- **Bugungi**, **Ertangi**, **Haftalik** jadval va **Kunni tanlash** imkoniyati.
- 1-guruh va 2-guruhga bo‘lingan holda fan nomi, mashg‘ulot turi (Laboratoriya / Seminar / Ma'ruza), auditoriya va o‘qituvchi ismi.
- **Guruhim** va **Chiqish** tugmalari.

---

## Botdan skrinshotlar

| Bosh portal menyusi | Kunlik va semestr davomati |
| :---: | :---: |
| <img src="screenshots/menu.png" width="420"/> | <img src="screenshots/attendance.png" width="420"/> |

| 5-semestr baholari (JN / ON / YN) | GPA grafiki va Umumiy analitika |
| :---: | :---: |
| <img src="screenshots/grades.png" width="420"/> | <img src="screenshots/analytics.png" width="420"/> |

| Bugungi dars jadvali (1/2-guruh) |
| :---: |
| <img src="screenshots/schedule.png" width="450"/> |

---

## Loyiha tuzilmasi

```text
hemis-unified-portal/
├── iroda_hems/          # 1-Bo'lim: Davomat va Semestr moduli
├── muslima_hems/        # 2-Bo'lim: Baholar, GPA va matplotlib analitika moduli
├── nigina_hems/         # 3-Bo'lim: Dars jadvali moduli
├── main_bot.py          # Barcha bo'limlarni birlashtiruvchi asosiy bot va server
├── requirements.txt     # Kerakli Python kutubxonalari (matplotlib va boshqalar)
└── .gitignore           # Git'ga yuklanmaydigan fayllar ro'yxati
