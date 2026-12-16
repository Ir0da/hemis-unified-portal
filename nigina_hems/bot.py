"""HEMIS dars jadvali Telegram boti (aiogram 3)."""
import asyncio
import json
import logging
import os
import sqlite3
from datetime import date, timedelta

import aiohttp
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
    Message, ReplyKeyboardMarkup,
)

import hemis
from hemis import AuthError, CaptchaError, HemisError

logging.basicConfig(level=logging.INFO)
router = Router()

db = sqlite3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db"))
db.execute("""CREATE TABLE IF NOT EXISTS users (
    tg_id INTEGER PRIMARY KEY, cookies TEXT NOT NULL, my_group INTEGER)""")
db.commit()


def get_user(tg_id: int):
    row = db.execute("SELECT cookies, my_group FROM users WHERE tg_id=?", (tg_id,)).fetchone()
    return (json.loads(row[0]), row[1]) if row else None


def save_user(tg_id: int, cookies: dict):
    db.execute("""INSERT INTO users (tg_id, cookies) VALUES (?, ?)
                  ON CONFLICT(tg_id) DO UPDATE SET cookies=excluded.cookies""",
               (tg_id, json.dumps(cookies)))
    db.commit()


def set_group(tg_id: int, group):
    db.execute("UPDATE users SET my_group=? WHERE tg_id=?", (group, tg_id))
    db.commit()


def delete_user(tg_id: int):
    db.execute("DELETE FROM users WHERE tg_id=?", (tg_id,))
    db.commit()


BTN_TODAY, BTN_TOMORROW = "📅 Bugungi jadval", "📆 Ertangi jadval"
BTN_WEEK, BTN_PICK = "🗓 Haftalik jadval", "🔎 Kunni tanlash"
BTN_GROUP, BTN_LOGOUT = "👥 Guruhim", "🚪 Chiqish"

back_kb = ReplyKeyboardMarkup(
    resize_keyboard=True,
    keyboard=[[KeyboardButton(text="🏠 Bosh portalga qaytish")]]
)

start_kb = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="🔐 Kirish", callback_data="login"),
    InlineKeyboardButton(text="ℹ️ Yordam", callback_data="help"),
]])

main_kb = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text=BTN_TODAY), KeyboardButton(text=BTN_TOMORROW)],
    [KeyboardButton(text=BTN_WEEK), KeyboardButton(text=BTN_PICK)],
    [KeyboardButton(text=BTN_GROUP), KeyboardButton(text=BTN_LOGOUT)],
    [KeyboardButton(text="🏠 Bosh portalga qaytish")],
])

HELP_TEXT = ("Bot HEMIS login va parolingiz orqali dars jadvalingizni ko'rsatadi: "
             "vaqti, xonasi va ustozi bilan.\n\n"
             "🔒 Parol saqlanmaydi. Faqat HEMIS bergan vaqtinchalik sessiya saqlanadi.\n"
             "Sessiya tugasa, qayta kirishingiz so'raladi.")


class LoginForm(StatesGroup):
    login = State()
    password = State()


async def run(target: Message, uid: int, job):
    user = get_user(uid)
    if not user:
        await target.answer("Avval tizimga kiring 👇", reply_markup=start_kb)
        return None
    cookies, group = user
    try:
        return await job(cookies, group)
    except AuthError:
        delete_user(uid)
        await target.answer("⌛ Sessiya tugadi. Qayta kiring 👇", reply_markup=start_kb)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        await target.answer("⚠️ HEMIS hozir javob bermayapti. Birozdan so'ng urinib ko'ring.")
    except HemisError as e:
        await target.answer(f"⚠️ {e}")
    return None


@router.message(F.text == "📅 3-Bo'lim: Dars Jadvali (Nigina)")
async def start(m: Message, state: FSMContext):
    await state.clear()
    if get_user(m.from_user.id):
        await m.answer("📅 <b>3-Bo'lim (Dars Jadvali)</b>\n\nMenyudan tanlang 👇", reply_markup=main_kb)
    else:
        await m.answer("📅 <b>3-Bo'lim (Dars Jadvali)</b>", reply_markup=back_kb)
        await m.answer("Davom etish uchun HEMIS tizimiga kiring:", reply_markup=start_kb)


@router.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer(HELP_TEXT)


@router.callback_query(F.data == "help")
async def help_cb(c: CallbackQuery):
    await c.message.answer(HELP_TEXT)
    await c.answer()


@router.callback_query(F.data == "login")
async def login_cb(c: CallbackQuery, state: FSMContext):
    await state.set_state(LoginForm.login)
    await c.message.answer("HEMIS loginingizni yuboring:", reply_markup=back_kb)
    await c.answer()


@router.message(LoginForm.login, F.text)
async def got_login(m: Message, state: FSMContext):
    await state.update_data(login=m.text.strip())
    await state.set_state(LoginForm.password)
    await m.answer("Endi parolingizni yuboring (xabar darhol o'chiriladi):", reply_markup=back_kb)


@router.message(LoginForm.password, F.text)
async def got_password(m: Message, state: FSMContext):
    data = await state.get_data()
    password = m.text.strip()
    await state.clear()
    try:
        await m.delete()
    except TelegramBadRequest:
        pass
    wait = await m.answer("⏳ Tekshirilmoqda...")
    try:
        cookies = await hemis.login(data["login"], password)
    except CaptchaError as e:
        await wait.edit_text(f"⚠️ {e}")
        return
    except AuthError:
        await wait.edit_text("❌ Login yoki parol noto'g'ri.", reply_markup=start_kb)
        return
    except (aiohttp.ClientError, asyncio.TimeoutError):
        await wait.edit_text("⚠️ HEMIS hozir javob bermayapti. Keyinroq urinib ko'ring.", reply_markup=start_kb)
        return
    except HemisError as e:
        await wait.edit_text(f"⚠️ {e}")
        return
    save_user(m.from_user.id, cookies)
    await wait.edit_text("✅ Muvaffaqiyatli kirdingiz!")
    await m.answer("Menyudan tanlang 👇", reply_markup=main_kb)


async def show_day(target: Message, uid: int, d: date):
    async def job(cookies, group):
        return hemis.fmt_day(await hemis.get_day(cookies, d), group)
    text = await run(target, uid, job)
    if text:
        await target.answer(text)


@router.message(F.text == BTN_TODAY)
async def today(m: Message):
    await show_day(m, m.from_user.id, date.today())


@router.message(F.text == BTN_TOMORROW)
async def tomorrow(m: Message):
    await show_day(m, m.from_user.id, date.today() + timedelta(days=1))


@router.message(F.text == BTN_PICK)
async def pick_day(m: Message):
    monday = date.today() - timedelta(days=date.today().weekday())
    rows, row = [], []
    for i in range(6):
        d = monday + timedelta(days=i)
        row.append(InlineKeyboardButton(text=f"{hemis.DAYS[i][:3]} {d.day}", callback_data=f"d:{d.isoformat()}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    await m.answer("Kunni tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("d:"))
async def pick_day_cb(c: CallbackQuery):
    await show_day(c.message, c.from_user.id, date.fromisoformat(c.data[2:]))
    await c.answer()


async def build_week(cookies, group, week_id=None):
    if week_id is None:
        weeks, selected, days = await hemis.get_current_week(cookies)
    else:
        weeks, selected, days = await hemis.get_week(cookies, week_id)
    if not weeks and not days:
        raise HemisError("Jadval topilmadi (HEMIS sahifasi o'zgargan bo'lishi mumkin).")
    ids = [i for i, _ in weeks]
    title = next((hemis.week_title(t) for i, t in weeks if i == selected), "Haftalik jadval")
    row = []
    if selected in ids:
        k = ids.index(selected)
        if k > 0:
            row.append(InlineKeyboardButton(text="⬅️ Oldingi hafta", callback_data=f"w:{ids[k - 1]}"))
        if k < len(ids) - 1:
            row.append(InlineKeyboardButton(text="Keyingi hafta ➡️", callback_data=f"w:{ids[k + 1]}"))
    kb = InlineKeyboardMarkup(inline_keyboard=[row]) if row else None
    return hemis.fmt_week(days, title, group), kb


@router.message(F.text == BTN_WEEK)
async def week(m: Message):
    res = await run(m, m.from_user.id, build_week)
    if res:
        await m.answer(res[0], reply_markup=res[1])


@router.callback_query(F.data.startswith("w:"))
async def week_nav(c: CallbackQuery):
    wid = int(c.data[2:])
    async def job(cookies, group):
        return await build_week(cookies, group, wid)
    res = await run(c.message, c.from_user.id, job)
    if res:
        try:
            await c.message.edit_text(res[0], reply_markup=res[1])
        except TelegramBadRequest:
            pass
    await c.answer()


@router.message(F.text == BTN_GROUP)
async def group_menu(m: Message):
    if not get_user(m.from_user.id):
        return await m.answer("Avval tizimga kiring 👇", reply_markup=start_kb)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="1-guruh", callback_data="g:1"),
        InlineKeyboardButton(text="2-guruh", callback_data="g:2"),
        InlineKeyboardButton(text="Hammasi", callback_data="g:0"),
    ]])
    await m.answer("Guruh ikkiga bo'lingan darslarda qaysi guruhni ko'rsatay?", reply_markup=kb)


@router.callback_query(F.data.startswith("g:"))
async def group_set(c: CallbackQuery):
    g = int(c.data[2:])
    set_group(c.from_user.id, g or None)
    await c.message.edit_text("✅ Saqlandi: " + (f"{g}-guruh" if g else "ikkala guruh ko'rsatiladi"))
    await c.answer()


@router.message(F.text == BTN_LOGOUT)
@router.message(Command("logout"))
async def logout(m: Message):
    delete_user(m.from_user.id)
    await m.answer("Tizimdan chiqdingiz.", reply_markup=back_kb)
    await m.answer("Qayta kirish uchun:", reply_markup=start_kb)