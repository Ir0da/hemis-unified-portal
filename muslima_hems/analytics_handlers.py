"""
Botga "📈 Analitika" bo'limini ulaydigan modul.

Tugma bosilganda tanlov chiqadi: Umumiy yoki 1–8 semestrdan biri.

bot.py da dp yaratilgandan DARHOL keyin chaqiring (catch-all handler'dan oldin):
    from analytics_handlers import register as register_analytics
    register_analytics(dp)
"""

import asyncio
import logging
import time

from aiogram import F
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from analytics import (
    analyze,
    analyze_semester,
    build_semester_text,
    build_text,
    find_risks,
    render_chart,
    render_semester_chart,
    risks_text,
)
from database import delete_cookies, get_cookies
from hemis import (
    SessionExpired,
    get_current_semester,
    get_semester_credits,
    get_semester_grades,
)

MENU_TEXT = "📈 Analitika"

# HEMIS semestr kodlari: 11 = 1-semestr, 12 = 2-semestr ...
SEMESTERS = list(range(1, 9))           # 1–8 semestr

_limit = asyncio.Semaphore(3)           # HEMIS'ga bir vaqtda 3 tadan ko'p so'rov yo'q

# Kesh: (user_id, semestr) -> (vaqt, fanlar). Tugma qayta bosilganda HEMIS'ga
# qayta so'rov yubormaslik uchun.
CACHE_TTL = 300                         # soniya
_cache = {}


_current_cache = {}                     # user_id -> (vaqt, joriy semestr)
CURRENT_TTL = 3600                      # semestr kam o'zgaradi: 1 soat


async def _current_semester(user_id, cookies):
    """Talabaning joriy semestri (1–8). Aniqlab bo'lmasa None.
    Sessiya eskirgan bo'lsa SessionExpired."""
    hit = _current_cache.get(user_id)
    if hit and time.time() - hit[0] < CURRENT_TTL:
        return hit[1]

    try:
        sem = await get_current_semester(cookies)
    except SessionExpired:
        raise
    except Exception as e:
        logging.warning("Joriy semestr aniqlanmadi: %s", e)
        return None

    if sem and 1 <= sem <= len(SEMESTERS):
        _current_cache[user_id] = (time.time(), sem)
        return sem
    return None


def _semesters_upto(current):
    """Talaba o'qigan semestrlar: 1..joriy. Aniqlanmasa — hammasi."""
    return SEMESTERS[:current] if current else list(SEMESTERS)


# =========================
# MA'LUMOT OLISH (keshli)
# =========================

async def _fetch_one(user_id, cookies, sem):
    key = (user_id, sem)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]

    async with _limit:
        items = await get_semester_grades(cookies, str(sem + 10))

    if items is None:
        raise SessionExpired()

    _cache[key] = (time.time(), items)
    return items


async def _fetch_credit_one(user_id, cookies, sem):
    """{fan_nomi: kredit}. Xatoda bo'sh lug'at (GPA oddiy o'rtachaga qaytadi)."""
    key = (user_id, sem, "credits")
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL * 6:     # kreditlar kam o'zgaradi
        return hit[1]

    try:
        async with _limit:
            credits = await get_semester_credits(cookies, str(sem + 10))
    except Exception as e:
        logging.warning("Kreditlar olinmadi (%s-semestr): %s", sem, e)
        return {}

    if credits:
        _cache[key] = (time.time(), credits)
    return credits


async def _fetch_credits(user_id, cookies, sems):
    """{'N-semestr': {fan: kredit}}"""
    results = await asyncio.gather(
        *(_fetch_credit_one(user_id, cookies, s) for s in sems)
    )
    return {f"{s}-semestr": r for s, r in zip(sems, results)}


async def _fetch_many(user_id, cookies, sems):
    """{semestr: fanlar yoki Exception} qaytaradi. Sessiya eskirsa SessionExpired."""
    results = await asyncio.gather(
        *(_fetch_one(user_id, cookies, s) for s in sems),
        return_exceptions=True,
    )
    if any(isinstance(r, SessionExpired) for r in results):
        raise SessionExpired()
    return dict(zip(sems, results))


# =========================
# KLAVIATURA
# =========================

def _choice_kb(current=None):
    rows = [[InlineKeyboardButton(
        text="📊 Umumiy analitika", callback_data="an_all"
    )]]
    row = []
    for n in _semesters_upto(current):
        row.append(InlineKeyboardButton(
            text=f"{n}-sem", callback_data=f"an_sem_{n}"
        ))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


# =========================
# HANDLERLAR
# =========================

async def show_choice(message: Message):
    if not get_cookies(message.from_user.id):
        await message.answer("⚠️ Avval /start orqali HEMIS tizimiga kiring.")
        return

    user_id = message.from_user.id
    cookies = get_cookies(user_id)

    try:
        current = await _current_semester(user_id, cookies)
    except SessionExpired:
        delete_cookies(user_id)
        await message.answer("⚠️ HEMIS sessiyasi eskirgan.\n\nQaytadan /start bosing.")
        return

    where = f"\nSiz hozir <b>{current}-semestr</b>dasiz." if current else ""

    await message.answer(
        f"📈 <b>Analitika</b>{where}\n\nQaysi bo'yicha ko'rmoqchisiz?",
        reply_markup=_choice_kb(current),
        parse_mode="HTML",
    )


async def _expired(callback: CallbackQuery, loading):
    delete_cookies(callback.from_user.id)
    await loading.edit_text("⚠️ HEMIS sessiyasi eskirgan.\n\nQaytadan /start bosing.")


async def show_overall(callback: CallbackQuery):
    user_id = callback.from_user.id
    cookies = get_cookies(user_id)

    if not cookies:
        await callback.answer("Sessiya topilmadi!", show_alert=True)
        return

    await callback.answer()
    loading = await callback.message.answer("⏳ Barcha semestrlar tahlil qilinmoqda...")

    try:
        current_sem = await _current_semester(user_id, cookies)
        sems_all = _semesters_upto(current_sem)
        data = await _fetch_many(user_id, cookies, sems_all)
    except SessionExpired:
        await _expired(callback, loading)
        return

    semesters = {}
    errors = 0
    for sem, res in data.items():
        if isinstance(res, Exception):
            errors += 1
            logging.warning("Analitika: %s-semestr xatosi: %s", sem, res)
            continue
        semesters[f"{sem}-semestr"] = res

    if errors == len(sems_all):
        await loading.edit_text("❌ HEMIS dan ma'lumot olib bo'lmadi. Keyinroq urinib ko'ring.")
        return

    # Kreditlar faqat ma'lumoti bor semestrlar uchun olinadi
    with_data = [
        sem for sem in sems_all
        if f"{sem}-semestr" in semesters and semesters[f"{sem}-semestr"]
    ]
    credits = await _fetch_credits(user_id, cookies, with_data)

    stats = analyze(semesters, credits)

    if not stats:
        await loading.edit_text("⚠️ Hali baholangan fanlar topilmadi.")
        return

    png = await asyncio.to_thread(render_chart, stats)

    await callback.message.answer_photo(BufferedInputFile(png, filename="analytics.png"))

    last_items = next(
        (v for v in reversed(list(semesters.values())) if v), []
    )
    text = build_text(stats) + risks_text(find_risks(last_items))
    await callback.message.answer(text, parse_mode="HTML")

    try:
        await loading.delete()
    except Exception:
        pass


async def show_semester(callback: CallbackQuery):
    user_id = callback.from_user.id
    cookies = get_cookies(user_id)

    if not cookies:
        await callback.answer("Sessiya topilmadi!", show_alert=True)
        return

    sem = int(callback.data.split("_")[2])

    await callback.answer()
    loading = await callback.message.answer(f"⏳ {sem}-semestr tahlil qilinmoqda...")

    sems = [sem] + ([sem - 1] if sem > 1 else [])

    try:
        data = await _fetch_many(user_id, cookies, sems)
    except SessionExpired:
        await _expired(callback, loading)
        return

    current = data[sem]
    if isinstance(current, Exception):
        logging.warning("Analitika: %s-semestr xatosi: %s", sem, current)
        await loading.edit_text("❌ HEMIS dan ma'lumot olib bo'lmadi. Keyinroq urinib ko'ring.")
        return

    prev = data.get(sem - 1)
    if isinstance(prev, Exception):
        prev = None

    credits_map = await _fetch_credits(user_id, cookies, sems)

    stats = analyze_semester(
        current,
        prev,
        credits_map.get(f"{sem}-semestr"),
        credits_map.get(f"{sem - 1}-semestr"),
    )

    if not stats:
        await loading.edit_text(f"⚠️ {sem}-semestr uchun fanlar topilmadi.")
        return

    name = f"{sem}-semestr"
    png = await asyncio.to_thread(
        render_semester_chart, stats, f"{name}: fanlar bo'yicha ballar"
    )

    await callback.message.answer_photo(
        BufferedInputFile(png, filename=f"semester_{sem}.png")
    )
    await callback.message.answer(
        build_semester_text(stats, name), parse_mode="HTML"
    )

    try:
        await loading.delete()
    except Exception:
        pass


def register(dp):
    dp.message.register(show_choice, F.text == MENU_TEXT)
    dp.callback_query.register(show_overall, F.data == "an_all")
    dp.callback_query.register(show_semester, F.data.regexp(r"^an_sem_[1-8]$"))