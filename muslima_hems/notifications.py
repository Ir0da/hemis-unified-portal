"""
🔔 Bildirishnoma: yangi ball qo'yilganda bot talabaga o'zi xabar yuboradi.

Qanday ishlaydi:
  * Bot fonda har CHECK_INTERVAL soniyada bildirishnomasi yoqilgan
    foydalanuvchilarning JORIY semestr ballarini HEMIS dan oladi.
  * Oldingi saqlangan holat (snapshot) bilan solishtiradi.
  * O'zgarish bo'lsa (JN, ON, YN yoki umumiy ball) xabar yuboradi.
  * Birinchi tekshiruvda faqat holat saqlanadi, xabar yuborilmaydi
    (aks holda barcha mavjud ballar "yangi" bo'lib chiqib ketardi).

bot.py da:
    from notifications import register as register_notifications, run_loop
    register_notifications(dp)                       # dp yaratilgandan keyin
    asyncio.create_task(run_loop(bot))               # main() ichida
"""

import asyncio
import html
import logging

from aiogram import F
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from analytics import grade_of, to_float
from database import (
    delete_cookies,
    get_cookies,
    get_notify,
    get_notify_users,
    get_snapshot,
    save_snapshot,
    set_notify,
)
from hemis import SessionExpired, get_current_semester, get_semester_grades

MENU_TEXT = "🔔 Bildirishnoma"

CHECK_INTERVAL = 30 * 60        # soniya: tekshiruv oralig'i (30 daqiqa)
PAUSE_BETWEEN_USERS = 2         # soniya: HEMIS'ni ortiqcha yuklamaslik uchun

FIELDS = (("jn", "JN"), ("on", "ON"), ("yn", "YN"), ("total", "Umumiy"))


# =========================
# MA'LUMOT VA SOLISHTIRISH
# =========================

async def fetch_current(cookies):
    """(semestr_raqami, {fan: {jn,on,yn,total}}).
    Sessiya eskirgan bo'lsa SessionExpired. Semestrni aniqlab bo'lmasa (None, {})."""

    sem = await get_current_semester(cookies)
    if sem is None:
        return None, {}

    grades = await get_semester_grades(cookies, str(sem + 10))
    if grades is None:
        raise SessionExpired()

    subjects = {
        g["subject"]: {k: str(g.get(k, "0")) for k, _ in FIELDS}
        for g in grades
    }
    return sem, subjects


def compute_changes(old, new):
    """old, new: {fan: {jn,on,yn,total}} -> [(fan, {maydon: (eski, yangi)})].
    Eski holatda yo'q fan faqat ballari bor bo'lsa hisoblanadi."""

    changes = []

    for name, cur in new.items():

        prev = old.get(name)
        diff = {}

        for key, _ in FIELDS:

            new_v = to_float(cur.get(key))
            old_v = to_float(prev.get(key)) if prev else 0.0

            if new_v != old_v:
                diff[key] = (old_v, new_v)

        if diff:
            changes.append((name, diff))

    return changes


def format_changes(sem, changes):
    labels = dict(FIELDS)
    lines = [f"🔔 <b>{sem}-semestr: yangi ballar</b>", ""]

    for name, diff in changes:

        lines.append(f"📘 <b>{html.escape(name)}</b>")

        for key, (old_v, new_v) in diff.items():
            lines.append(f"   {labels[key]}: {old_v:g} → <b>{new_v:g}</b>")

        if "total" in diff:
            g = grade_of(diff["total"][1])
            if g:
                lines.append(
                    "   Baho: <b>5 ⭐</b>" if g == 5
                    else f"   Baho: <b>{'Yiqildi' if g == 2 else g}</b>"
                )

        lines.append("")

    return "\n".join(lines).rstrip()


# =========================
# BITTA FOYDALANUVCHINI TEKSHIRISH
# =========================

async def check_user(bot, user_id):
    """Natija: "changed" | "nochange" | "baseline" | "expired" | "error"."""

    cookies = get_cookies(user_id)
    if not cookies:
        return "expired"

    try:
        sem, subjects = await fetch_current(cookies)
    except SessionExpired:
        delete_cookies(user_id)
        try:
            await bot.send_message(
                user_id,
                "⚠️ HEMIS sessiyasi eskirgan, bildirishnomalar to'xtadi.\n\n"
                "Qayta kirish uchun /start bosing."
            )
        except Exception:
            pass
        return "expired"
    except Exception as e:
        logging.warning("Bildirishnoma: %s foydalanuvchi xatosi: %s", user_id, e)
        return "error"

    # HEMIS vaqtincha bo'sh javob qaytarsa, holatni buzmaymiz
    if sem is None or not subjects:
        return "error"

    snap = get_snapshot(user_id)

    # Birinchi marta yoki yangi semestr boshlandi: faqat holatni saqlaymiz
    if not snap or snap.get("semester") != sem:
        save_snapshot(user_id, {"semester": sem, "subjects": subjects})
        return "baseline"

    old = snap.get("subjects", {})
    changes = compute_changes(old, subjects)

    # Holatni yangilaymiz (HEMIS'dan vaqtincha tushib qolgan fanlar yo'qolmasin)
    save_snapshot(user_id, {"semester": sem, "subjects": {**old, **subjects}})

    if not changes:
        return "nochange"

    try:
        await bot.send_message(
            user_id, format_changes(sem, changes), parse_mode="HTML"
        )
    except TelegramForbiddenError:
        set_notify(user_id, False)          # foydalanuvchi botni bloklagan
        return "error"
    except Exception as e:
        logging.warning("Xabar yuborilmadi (%s): %s", user_id, e)
        return "error"

    return "changed"


async def run_loop(bot):
    """Fon vazifasi: main() ichida asyncio.create_task(run_loop(bot))."""

    await asyncio.sleep(60)             # bot to'liq ishga tushsin

    while True:
        try:
            for user_id in get_notify_users():
                try:
                    await check_user(bot, user_id)
                except Exception as e:
                    logging.exception("Bildirishnoma xatosi: %s", e)
                await asyncio.sleep(PAUSE_BETWEEN_USERS)
        except Exception as e:
            logging.exception("Bildirishnoma sikli xatosi: %s", e)

        await asyncio.sleep(CHECK_INTERVAL)


# =========================
# TUGMALAR
# =========================

def _status_text(enabled, sem=None):
    status = "yoqilgan ✅" if enabled else "o'chirilgan ❌"
    return (
        f"🔔 <b>Bildirishnoma:</b> {status}\n\n"
        "Yangi JN, ON, YN yoki umumiy ball qo'yilganda bot sizga o'zi xabar "
        "yuboradi.\n"
        f"Tekshiruv har {CHECK_INTERVAL // 60} daqiqada, joriy semestr bo'yicha."
    )


def _status_kb(enabled):
    rows = [[InlineKeyboardButton(
        text="❌ O'chirish" if enabled else "✅ Yoqish",
        callback_data="nt_off" if enabled else "nt_on",
    )]]
    if enabled:
        rows.append([InlineKeyboardButton(
            text="🔄 Hozir tekshirish", callback_data="nt_check"
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def show_status(message: Message):
    user_id = message.from_user.id

    if not get_cookies(user_id):
        await message.answer("⚠️ Avval /start orqali HEMIS tizimiga kiring.")
        return

    enabled = get_notify(user_id)
    snap = get_snapshot(user_id) or {}
    await message.answer(
        _status_text(enabled, snap.get("semester") if enabled else None),
        reply_markup=_status_kb(enabled),
        parse_mode="HTML",
    )


async def turn_on(callback: CallbackQuery):
    user_id = callback.from_user.id
    cookies = get_cookies(user_id)

    if not cookies:
        await callback.answer("Sessiya topilmadi!", show_alert=True)
        return

    await callback.answer()
    await callback.message.edit_text("⏳ Hozirgi ballar saqlanmoqda...")

    try:
        sem, subjects = await fetch_current(cookies)
    except SessionExpired:
        delete_cookies(user_id)
        await callback.message.edit_text(
            "⚠️ HEMIS sessiyasi eskirgan.\n\nQaytadan /start bosing."
        )
        return
    except Exception as e:
        logging.exception("Bildirishnoma yoqish xatosi: %s", e)
        await callback.message.edit_text(
            "❌ HEMIS dan ma'lumot olib bo'lmadi. Keyinroq urinib ko'ring."
        )
        return

    if sem is None or not subjects:
        await callback.message.edit_text(
            "⚠️ Joriy semestr fanlari topilmadi. Keyinroq urinib ko'ring."
        )
        return

    # Boshlang'ich holat: shu paytdagi ballar "eski" hisoblanadi
    save_snapshot(user_id, {"semester": sem, "subjects": subjects})
    set_notify(user_id, True)

    await callback.message.edit_text(
        _status_text(True, sem)
        + f"\n\n📌 {len(subjects)} ta fan kuzatilmoqda.",
        reply_markup=_status_kb(True),
        parse_mode="HTML",
    )


async def turn_off(callback: CallbackQuery):
    set_notify(callback.from_user.id, False)
    await callback.answer()
    await callback.message.edit_text(
        _status_text(False),
        reply_markup=_status_kb(False),
        parse_mode="HTML",
    )


async def check_now(callback: CallbackQuery):
    await callback.answer("Tekshirilmoqda...")

    result = await check_user(callback.bot, callback.from_user.id)

    if result == "nochange":
        await callback.message.answer("✅ Tekshirildi: yangi ball yo'q.")
    elif result == "baseline":
        await callback.message.answer(
            "✅ Hozirgi ballar saqlandi. Keyingi o'zgarishda xabar beraman."
        )
    elif result == "error":
        await callback.message.answer(
            "❌ HEMIS dan ma'lumot olib bo'lmadi. Keyinroq urinib ko'ring."
        )
    # "changed" — xabar allaqachon yuborilgan, "expired" — ham


def register(dp):
    dp.message.register(show_status, F.text == MENU_TEXT)
    dp.callback_query.register(turn_on, F.data == "nt_on")
    dp.callback_query.register(turn_off, F.data == "nt_off")
    dp.callback_query.register(check_now, F.data == "nt_check")