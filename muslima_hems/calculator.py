"""
🧮 Baho kalkulyatori: "Fandan 5 / 4 / 3 olish uchun YN dan necha ball kerak?"

Suhbat holati (FSM) kerak emas: hamma narsa tugmalar (callback_data) orqali
uzatiladi. Oqim:
    🧮 Kalkulyator -> semestr tanlash -> fan tanlash -> kerakli baho -> natija

bot.py da dp yaratilgandan DARHOL keyin chaqiring:
    from calculator import register as register_calculator
    register_calculator(dp)
"""

import html
import logging

from aiogram import F
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from analytics import GRADE_THRESHOLDS, JN_MAX, ON_MAX, YN_MAX, needed_yn, to_float
from database import delete_cookies, get_cookies
from hemis import get_semester_grades

MENU_TEXT = "🧮 Kalkulyator"

SEMESTERS = range(1, 9)       # 1–8 semestr (HEMIS kodi = semestr + 10)


# =========================
# KLAVIATURALAR
# =========================

def _semester_kb():
    rows, row = [], []
    for n in SEMESTERS:
        row.append(InlineKeyboardButton(
            text=f"{n}-semestr", callback_data=f"calc_sem_{n}"
        ))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _subjects_kb(sem, items):
    rows = []
    for i, it in enumerate(items):
        name = str(it.get("subject", "Fan"))
        if len(name) > 40:
            name = name[:37] + "..."
        rows.append([InlineKeyboardButton(
            text=name, callback_data=f"calc_sub_{sem}_{i}"
        )])
    rows.append([InlineKeyboardButton(
        text="⬅️ Semestrlar", callback_data="calc_back"
    )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _target_kb(sem, idx):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="5 ⭐", callback_data=f"calc_res_{sem}_{idx}_5"),
            InlineKeyboardButton(text="4", callback_data=f"calc_res_{sem}_{idx}_4"),
            InlineKeyboardButton(text="3", callback_data=f"calc_res_{sem}_{idx}_3"),
        ],
        [InlineKeyboardButton(
            text="⬅️ Fanlar", callback_data=f"calc_sem_{sem}"
        )],
    ])


# =========================
# YORDAMCHI
# =========================

async def _load(callback: CallbackQuery, sem):
    """Semestr fanlarini oladi. Xato bo'lsa foydalanuvchiga xabar beradi va
    None qaytaradi."""
    user_id = callback.from_user.id
    cookies = get_cookies(user_id)

    if not cookies:
        await callback.answer("Sessiya topilmadi!", show_alert=True)
        return None

    try:
        items = await get_semester_grades(cookies, str(int(sem) + 10))
    except Exception as e:
        logging.exception("Kalkulyator xatosi: %s", e)
        await callback.message.edit_text("❌ Baholarni olishda xatolik yuz berdi.")
        return None

    if items is None:                       # sessiya eskirgan
        delete_cookies(user_id)
        await callback.message.edit_text(
            "⚠️ HEMIS sessiyasi eskirgan.\n\nQaytadan /start bosing."
        )
        return None

    return items


# =========================
# HANDLERLAR
# =========================

async def start_calc(message: Message):
    if not get_cookies(message.from_user.id):
        await message.answer("⚠️ Avval /start orqali HEMIS tizimiga kiring.")
        return

    await message.answer(
        "🧮 <b>Baho kalkulyatori</b>\n\nQaysi semestr?",
        reply_markup=_semester_kb(),
        parse_mode="HTML",
    )


async def pick_semester(callback: CallbackQuery):
    sem = callback.data.split("_")[2]
    await callback.answer()
    await callback.message.edit_text(f"⏳ {sem}-semestr fanlari yuklanmoqda...")

    items = await _load(callback, sem)
    if items is None:
        return
    if not items:
        await callback.message.edit_text(
            f"⚠️ {sem}-semestr uchun fanlar topilmadi.",
            reply_markup=_semester_kb(),
        )
        return

    await callback.message.edit_text(
        f"🧮 <b>{sem}-semestr</b>\n\nFanni tanlang:",
        reply_markup=_subjects_kb(sem, items),
        parse_mode="HTML",
    )


async def pick_subject(callback: CallbackQuery):
    _, _, sem, idx = callback.data.split("_")
    await callback.answer()
    await callback.message.edit_text(
        "🎯 Qaysi baho kerak?",
        reply_markup=_target_kb(sem, idx),
    )


async def show_result(callback: CallbackQuery):
    _, _, sem, idx, target = callback.data.split("_")
    idx, target = int(idx), int(target)
    await callback.answer()

    items = await _load(callback, sem)
    if items is None:
        return
    if idx >= len(items):
        await callback.message.edit_text("⚠️ Fan topilmadi, qaytadan urinib ko'ring.")
        return

    it = items[idx]
    subject = html.escape(str(it.get("subject", "Fan")))
    jn, on, yn = (to_float(it.get(k)) for k in ("jn", "on", "yn"))
    threshold = GRADE_THRESHOLDS[target]

    head = (
        f"🧮 <b>{subject}</b>\n"
        f"JN <b>{jn:g}</b> / {JN_MAX}  •  ON <b>{on:g}</b> / {ON_MAX}\n"
        f"🎯 Maqsad: <b>{target}</b> (kamida {threshold} ball)\n\n"
    )

    if yn > 0:
        total = jn + on + yn
        verdict = (
            "✅ Maqsadga erishgansiz." if total >= threshold
            else f"❌ Yetmaydi: {threshold - total:.0f} ball kam."
        )
        body = (
            f"YN allaqachon topshirilgan: <b>{yn:g}</b>\n"
            f"Jami: <b>{total:g}</b>\n{verdict}"
        )
    else:
        need, status = needed_yn(jn, on, target)
        if status == "ok":
            body = "✅ JN va ON ballari bilan allaqachon yetarli. YN dan minimal ball kifoya."
        elif status == "impossible":
            body = (
                f"❌ YN dan to'liq {YN_MAX} ball olsangiz ham bu bahoga yetmaydi "
                f"(maksimum jami: {jn + on + YN_MAX:g})."
            )
        else:
            body = f"📌 YN dan kamida <b>{need:.0f}</b> / {YN_MAX} ball olishingiz kerak."

    await callback.message.edit_text(
        head + body,
        reply_markup=_target_kb(sem, idx),
        parse_mode="HTML",
    )


async def back_to_semesters(callback: CallbackQuery):
    await callback.answer()
    await callback.message.edit_text(
        "🧮 <b>Baho kalkulyatori</b>\n\nQaysi semestr?",
        reply_markup=_semester_kb(),
        parse_mode="HTML",
    )


def register(dp):
    dp.message.register(start_calc, F.text == MENU_TEXT)
    dp.callback_query.register(back_to_semesters, F.data == "calc_back")
    dp.callback_query.register(pick_semester, F.data.regexp(r"^calc_sem_\d+$"))
    dp.callback_query.register(pick_subject, F.data.regexp(r"^calc_sub_\d+_\d+$"))
    dp.callback_query.register(show_result, F.data.regexp(r"^calc_res_\d+_\d+_[543]$"))