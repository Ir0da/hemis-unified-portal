import asyncio
import importlib.util
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_isolated_module(folder_path: str, file_name: str, module_alias: str):
    sys.path.insert(0, folder_path)
    try:
        for mod in [
            "hemis",
            "config",
            "database",
            "analytics",
            "analytics_handlers",
            "notifications",
            "calculator",
        ]:
            sys.modules.pop(mod, None)
        spec = importlib.util.spec_from_file_location(
            module_alias, os.path.join(folder_path, file_name)
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_alias] = module
        spec.loader.exec_module(module)
        return module
    finally:
        if folder_path in sys.path:
            sys.path.remove(folder_path)


# 1. Iroda modulini yuklaymiz
iroda_bot_dir = os.path.join(BASE_DIR, "iroda_hems", "hemis_bot")
if not os.path.exists(iroda_bot_dir):
    iroda_bot_dir = os.path.join(BASE_DIR, "iroda_hems")

if iroda_bot_dir not in sys.path:
    sys.path.insert(0, iroda_bot_dir)

from core.auth import LoginState as IrodaLoginState, build_auth_router as iroda_auth
from core.config import BASE_URL as IRODA_BASE_URL
from core.db import get_token as iroda_get_token, init_db as iroda_init_db
from student import ROLE as IRODA_ROLE, handlers_daily, handlers_overall, handlers_semester

# 2. Muslima modulini yuklaymiz
muslima_mod = load_isolated_module(
    os.path.join(BASE_DIR, "muslima_hems"), "bot.py", "muslima_bot_mod"
)

# 3. Nigina modulini yuklaymiz
nigina_mod = load_isolated_module(
    os.path.join(BASE_DIR, "nigina_hems"), "bot.py", "nigina_bot_mod"
)


# =========================
# CHIROYLI WEB SAHIFA
# =========================
HTML_PAGE = """<!DOCTYPE html>
<html lang="uz">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>HEMIS Unified Student Portal</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', system-ui, sans-serif; }
        body {
            min-height: 100vh; display: flex; align-items: center; justify-content: center;
            background: linear-gradient(135deg, #090d16, #131c31); color: #f8fafc; padding: 20px;
        }
        .card {
            background: rgba(30, 41, 59, 0.8); backdrop-filter: blur(12px);
            border: 1px solid rgba(148, 163, 184, 0.2); border-radius: 24px;
            padding: 40px 32px; max-width: 460px; width: 100%; text-align: center;
            box-shadow: 0 25px 50px rgba(0, 0, 0, 0.5);
        }
        .badge {
            display: inline-flex; align-items: center; gap: 8px;
            background: rgba(34, 197, 94, 0.15); color: #4ade80;
            padding: 6px 16px; border-radius: 999px; font-size: 13px; font-weight: 600; margin-bottom: 20px;
        }
        .dot { width: 9px; height: 9px; background: #22c55e; border-radius: 50%; box-shadow: 0 0 12px #22c55e; }
        h1 { font-size: 26px; margin-bottom: 12px; background: linear-gradient(90deg, #60a5fa, #a78bfa); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
        p { color: #94a3b8; font-size: 15px; line-height: 1.6; margin-bottom: 24px; }
        .grid { display: grid; gap: 10px; margin-bottom: 28px; text-align: left; }
        .item { background: rgba(15, 23, 42, 0.6); border: 1px solid rgba(148, 163, 184, 0.15); padding: 12px 16px; border-radius: 12px; font-size: 14px; }
        .btn {
            display: inline-block; width: 100%; background: linear-gradient(90deg, #3b82f6, #6366f1);
            color: white; text-decoration: none; padding: 14px 28px; border-radius: 14px;
            font-weight: 600; transition: 0.25s; box-shadow: 0 10px 20px rgba(59, 130, 246, 0.3);
        }
        .btn:hover { transform: translateY(-2px); }
    </style>
</head>
<body>
    <div class="card">
        <div class="badge"><span class="dot"></span> Server 24/7 Onlayn</div>
        <h1>🎓 HEMIS Talabalar Portali</h1>
        <p>Uchta mustaqil tizimni birlashtirgan yagona talabalar yordamchi boti.</p>
        <div class="grid">
            <div class="item">🎓 <b>1-Bo'lim:</b> Kunlik davomat va semestr nazorati</div>
            <div class="item">📊 <b>2-Bo'lim:</b> Baholar, GPA analitika va bildirishnoma</div>
            <div class="item">📅 <b>3-Bo'lim:</b> Kunlik va haftalik dars jadvali</div>
        </div>
        <a class="btn" href="https://t.me/iiau_talaba_bot" target="_blank">Telegramda ochish ↗</a>
    </div>
</body>
</html>"""


class PingHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML_PAGE.encode("utf-8"))

    def log_message(self, format, *args):
        pass


def start_http_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), PingHandler)
    print(f"🌐 HTTP server {port}-portda ochildi")
    server.serve_forever()


# =========================
# KLAVIATURALAR VA MENYULAR
# =========================
portal_router = Router()

portal_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🎓 1-Bo'lim: Davomat va Semestr")],
        [KeyboardButton(text="📊 2-Bo'lim: Baholar va Analitika")],
        [KeyboardButton(text="📅 3-Bo'lim: Dars Jadvali")],
    ],
    resize_keyboard=True,
)

back_to_portal_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="🏠 Bosh portalga qaytish")]],
    resize_keyboard=True,
)


def iroda_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Davomatni ko'rish")],
            [KeyboardButton(text="📅 Kunlik davomat")],
            [KeyboardButton(text="📈 Umumiy davomat")],
            [KeyboardButton(text="🚪 Hisobdan chiqish")],
            [KeyboardButton(text="🏠 Bosh portalga qaytish")],
        ],
        resize_keyboard=True,
    )


@portal_router.message(CommandStart())
@portal_router.message(F.text == "🏠 Bosh portalga qaytish")
async def portal_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 <b>HEMIS Yagona Talabalar Portaliga xush kelibsiz!</b>\n\n"
        "Kerakli bo‘limni tanlang (har bir bo‘lim o‘z tizimi bilan ishlaydi):\n"
        "<i>Istalgan vaqtda bosh menyuga qaytish uchun /start yoki pastdagi tugmani bosing.</i>",
        reply_markup=portal_kb,
        parse_mode="HTML",
    )


@portal_router.message(F.text == "🎓 1-Bo'lim: Davomat va Semestr")
async def open_iroda_section(message: Message, state: FSMContext):
    await state.clear()
    if iroda_get_token(message.from_user.id, IRODA_ROLE):
        await message.answer(
            "🎓 <b>1-Bo'lim (Davomat va Semestr)</b>\n\n"
            "Siz tizimga kirgansiz. Kerakli amalni tanlang:",
            reply_markup=iroda_kb(),
            parse_mode="HTML",
        )
        return

    await message.answer(
        "🎓 <b>1-Bo'lim (Davomat va Semestr)</b>\n\n"
        "HEMIS loginingizni (ID raqamingizni) kiriting:",
        reply_markup=back_to_portal_kb,
        parse_mode="HTML",
    )
    await state.set_state(IrodaLoginState.waiting_for_login)


async def main():
    threading.Thread(target=start_http_server, daemon=True).start()

    iroda_init_db()
    muslima_mod.init_db()

    token = os.environ["BOT_TOKEN"]
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # 1. Umumiy portal va orqaga qaytish tugmasi
    dp.include_router(portal_router)

    # 2. Iroda bo'limi routerlari
    iroda_auth_router = iroda_auth(
        IRODA_ROLE,
        IRODA_BASE_URL,
        iroda_kb,
        "🎓 <b>1-Bo'lim (Davomat va Semestr)</b>\n\nHEMIS loginingizni (ID raqamingizni) kiriting:",
    )
    dp.include_router(iroda_auth_router)
    dp.include_router(handlers_daily.router)
    dp.include_router(handlers_semester.router)
    dp.include_router(handlers_overall.router)

    # 3. Muslima bo'limi routeri
    dp.include_router(muslima_mod.muslima_router)

    # 4. Nigina bo'limi routeri
    dp.include_router(nigina_mod.router)

    # Muslima fon bildirishnomasi
    asyncio.create_task(muslima_mod.run_loop(bot))

    print("🚀 Yagona HEMIS Portal boti ishga tushdi!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())