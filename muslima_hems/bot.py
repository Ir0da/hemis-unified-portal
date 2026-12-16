import asyncio
import html
import logging

from aiogram import F, Router
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from analytics_handlers import register as register_analytics
from notifications import register as register_notifications, run_loop

from database import (
    init_db,
    save_cookies,
    get_cookies,
    delete_cookies,
    save_last_position,
    get_last_position
)

from hemis import (
    hemis_auth,
    check_cookies,
    get_semester_grades
)

logging.basicConfig(level=logging.INFO)

muslima_router = Router()

register_analytics(muslima_router)
register_notifications(muslima_router)

back_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="🏠 Bosh portalga qaytish")]],
    resize_keyboard=True
)

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="📊 Baholarim"),
            KeyboardButton(text="📈 Analitika")
        ],
        [
            KeyboardButton(text="🔔 Bildirishnoma"),
            KeyboardButton(text="🚪 Tizimdan chiqish")
        ],
        [
            KeyboardButton(text="🏠 Bosh portalga qaytish")
        ]
    ],
    resize_keyboard=True
)


class AuthStates(StatesGroup):
    login = State()
    password = State()


def semester_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📚 1-semestr", callback_data="sem_11_1-semestr"),
                InlineKeyboardButton(text="📚 2-semestr", callback_data="sem_12_2-semestr")
            ],
            [
                InlineKeyboardButton(text="📚 3-semestr", callback_data="sem_13_3-semestr"),
                InlineKeyboardButton(text="📚 4-semestr", callback_data="sem_14_4-semestr")
            ],
            [
                InlineKeyboardButton(text="📚 5-semestr", callback_data="sem_15_5-semestr")
            ],
            [
                InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_main")
            ]
        ]
    )


@muslima_router.message(F.text == "📊 2-Bo'lim: Baholar va Analitika (Muslima)")
async def start_cmd(message: Message, state: FSMContext):
    user_id = message.from_user.id
    await state.clear()
    cookies = get_cookies(user_id)

    if not cookies:
        save_last_position(user_id, section="login")
        await message.answer(
            "📊 <b>2-Bo‘lim (Baholar va Analitika)</b>\n\n"
            "HEMIS talaba ID raqamingizni kiriting:",
            reply_markup=back_kb,
            parse_mode="HTML"
        )
        await state.set_state(AuthStates.login)
        return

    valid = await check_cookies(cookies)
    if not valid:
        delete_cookies(user_id)
        save_last_position(user_id, section="login")
        await message.answer(
            "⚠️ HEMIS sessiyangiz eskirgan.\n\n"
            "Qaytadan login kiriting:",
            reply_markup=back_kb
        )
        await state.set_state(AuthStates.login)
        return

    position = get_last_position(user_id)
    last_section = position.get("section")
    last_semester = position.get("semester")

    if last_section == "grades":
        text = "👋 Xush kelibsiz!\n\nHEMIS sessiyangiz saqlangan. ✅\n"
        if last_semester:
            text += f"\n📚 Oxirgi tanlangan semestr: {last_semester}"
        text += "\n\nKerakli bo‘limni tanlang:"
        await message.answer(text, reply_markup=main_menu)
        return

    await message.answer(
        "👋 Xush kelibsiz!\n\n"
        "HEMIS sessiyangiz saqlangan. ✅\n\n"
        "Kerakli bo‘limni tanlang:",
        reply_markup=main_menu
    )


@muslima_router.message(AuthStates.login)
async def process_login(message: Message, state: FSMContext):
    login = (message.text or "").strip()
    if not login:
        await message.answer("❌ ID raqam bo‘sh bo‘lishi mumkin emas.", reply_markup=back_kb)
        return

    await state.update_data(login=login)
    await message.answer("🔐 Endi HEMIS parolingizni kiriting:", reply_markup=back_kb)
    await state.set_state(AuthStates.password)


@muslima_router.message(AuthStates.password)
async def process_password(message: Message, state: FSMContext):
    password = (message.text or "").strip()
    if not password:
        await message.answer("❌ Parol bo‘sh bo‘lishi mumkin emas.", reply_markup=back_kb)
        return

    data = await state.get_data()
    login = data.get("login")

    try:
        await message.delete()
    except Exception:
        pass

    status_msg = await message.answer("⏳ HEMIS tizimiga kirilmoqda...")

    try:
        cookies = await hemis_auth(login, password)
    except Exception as e:
        logging.exception("HEMIS login xatosi: %s", e)
        await status_msg.edit_text(
            "❌ HEMIS tizimiga ulanishda xatolik yuz berdi.\n\n"
            "Qaytadan /start bosing."
        )
        await state.clear()
        return

    if not cookies:
        await status_msg.edit_text(
            "❌ Login yoki parol noto‘g‘ri.\n\n"
            "Qaytadan /start bosing."
        )
        await state.clear()
        return

    save_cookies(message.from_user.id, cookies)
    save_last_position(message.from_user.id, section="main")
    await state.clear()

    await status_msg.edit_text("✅ HEMIS tizimiga muvaffaqiyatli kirildi!")
    await message.answer("Kerakli bo‘limni tanlang:", reply_markup=main_menu)


@muslima_router.message(F.text == "📊 Baholarim")
async def select_semester(message: Message):
    user_id = message.from_user.id
    cookies = get_cookies(user_id)

    if not cookies:
        await message.answer("⚠️ Avval bo‘limni tanlab HEMIS tizimiga kiring.", reply_markup=back_kb)
        return

    save_last_position(user_id, section="grades")
    await message.answer(
        "📊 <b>Baholarim</b>\n\n"
        "Qaysi semestrni ko‘rmoqchisiz?",
        reply_markup=semester_keyboard(),
        parse_mode="HTML"
    )


@muslima_router.callback_query(F.data.startswith("sem_"))
async def show_grades_detail(callback: CallbackQuery):
    user_id = callback.from_user.id
    cookies = get_cookies(user_id)

    if not cookies:
        await callback.answer("Sessiya topilmadi!", show_alert=True)
        return

    parts = callback.data.split("_", 2)
    sem_code = parts[1]
    sem_name = parts[2]

    save_last_position(user_id, section="grades", semester=sem_name)
    await callback.answer()
    await callback.message.edit_text(f"⏳ {sem_name} baholari yuklanmoqda...")

    try:
        grades = await get_semester_grades(cookies, sem_code)
    except Exception as e:
        logging.exception("Baholar xatosi: %s", e)
        await callback.message.edit_text("❌ Baholarni olishda xatolik yuz berdi.")
        return

    if grades is None:
        await callback.message.edit_text("⚠️ HEMIS sessiyasi eskirgan.\n\nQaytadan /start bosing.")
        delete_cookies(user_id)
        return

    if not grades:
        await callback.message.edit_text(f"⚠️ {sem_name} uchun fanlar topilmadi.")
        return

    text = f"📊 <b>{sem_name} baholari</b>\n━━━━━━━━━━━━━━\n\n"

    for i, item in enumerate(grades, 1):
        subject = str(item.get("subject", "Fan"))
        jn = str(item.get("jn", "0"))
        on = str(item.get("on", "0"))
        yn = str(item.get("yn", "0"))
        total = str(item.get("total", "0"))

        try:
            ball = float(total.replace(",", "."))
        except Exception:
            ball = 0

        if ball == 0:
            baho = "—"
        elif ball >= 90:
            baho = "5 ⭐"
        elif ball >= 70:
            baho = "4"
        elif ball >= 60:
            baho = "3"
        else:
            baho = "Yiqildi"

        if len(subject) > 38:
            subject = subject[:35] + "..."

        subject = html.escape(subject)
        jn = html.escape(jn)
        on = html.escape(on)
        yn = html.escape(yn)
        total = html.escape(total)

        block = (
            f"<b>{i:02d}. {subject}</b>\n"
            f"JN {jn}  •  ON {on}  •  YN {yn}\n"
            f"UM <b>{total}</b>  •  Baho <b>{baho}</b>\n\n"
        )

        if len(text) + len(block) > 3900:
            await callback.message.answer(text, parse_mode="HTML")
            text = ""

        text += block

    if text:
        await callback.message.answer(text, parse_mode="HTML")

    try:
        await callback.message.delete()
    except Exception:
        pass


@muslima_router.callback_query(F.data == "back_main")
async def back_main(callback: CallbackQuery):
    user_id = callback.from_user.id
    save_last_position(user_id, section="main")
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer("🏠 Asosiy menyu:", reply_markup=main_menu)


@muslima_router.message(F.text == "🚪 Tizimdan chiqish")
async def logout(message: Message, state: FSMContext):
    user_id = message.from_user.id
    delete_cookies(user_id)
    await state.clear()
    await message.answer(
        "🚪 HEMIS tizimidan muvaffaqiyatli chiqdingiz.\n\n"
        "Keyingi kirishda login va parol so'raladi.",
        reply_markup=back_kb
    )