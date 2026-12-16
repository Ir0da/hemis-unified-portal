"""HEMIS (student.iiau.uz) bilan ishlash: kirish, jadvalni olish va o'qish."""
import html
import os
import re
from datetime import date

import aiohttp
import yarl
from bs4 import BeautifulSoup

BASE = os.getenv("HEMIS_BASE", "https://student.iiau.uz")
LOGIN_URL = f"{BASE}/dashboard/login"
TIMETABLE_URL = f"{BASE}/education/time-table"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
}
TIMEOUT = aiohttp.ClientTimeout(total=20)

DAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
MONTHS = ["", "yanvar", "fevral", "mart", "aprel", "may", "iyun",
          "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]
MONTH_NUM = {name: i for i, name in enumerate(MONTHS) if name}


class HemisError(Exception):
    """Umumiy xato (xabari foydalanuvchiga ko'rsatiladi)."""


class AuthError(HemisError):
    """Login/parol noto'g'ri yoki sessiya tugagan."""


class CaptchaError(HemisError):
    pass


def _is_login_url(url) -> bool:
    return urlparse_path(url).rstrip("/").endswith("login")


def urlparse_path(url) -> str:
    return yarl.URL(str(url)).path


# --------------------------------------------------------------- kirish
async def login(login_: str, password: str) -> dict:
    """Muvaffaqiyatli bo'lsa cookie dict qaytaradi, aks holda xato ko'taradi."""
    jar = aiohttp.CookieJar(unsafe=True)
    async with aiohttp.ClientSession(cookie_jar=jar, headers=HEADERS, timeout=TIMEOUT) as s:
        async with s.get(LOGIN_URL) as r:
            page = await r.text()
            page_url = str(r.url)
        soup = BeautifulSoup(page, "html.parser")
        pw = soup.find("input", {"type": "password"})
        form = pw.find_parent("form") if pw else None
        if form is None:
            raise HemisError("HEMIS login sahifasi o'qilmadi (sayt o'zgargan bo'lishi mumkin).")

        data, login_set = {}, False
        for inp in form.find_all("input"):
            name = inp.get("name")
            typ = (inp.get("type") or "text").lower()
            if not name:
                continue
            low = name.lower()
            if "captcha" in low or "verifycode" in low:
                raise CaptchaError("Saytda captcha bor, bot orqali kirib bo'lmaydi.")
            if typ == "hidden":
                data[name] = inp.get("value", "")
            elif typ == "password":
                data[name] = password
            elif typ in ("text", "email") and not login_set:
                data[name] = login_
                login_set = True
            elif typ == "checkbox" and "remember" in low:
                data[name] = "1"          # sessiya uzoqroq saqlansin

        action = yarl.URL(page_url).join(yarl.URL(form.get("action") or page_url))
        async with s.post(action, data=data, headers={"Referer": page_url}) as r:
            await r.read()
            failed = _is_login_url(r.url)
        if failed:
            raise AuthError("Login yoki parol noto'g'ri.")
        return {k: m.value for k, m in jar.filter_cookies(yarl.URL(BASE)).items()}


# --------------------------------------------------------------- olish
async def _fetch_html(cookies: dict, week_id=None) -> str:
    jar = aiohttp.CookieJar(unsafe=True)
    jar.update_cookies(cookies, yarl.URL(BASE))
    params = {"week": week_id} if week_id else None
    async with aiohttp.ClientSession(cookie_jar=jar, headers=HEADERS, timeout=TIMEOUT) as s:
        async with s.get(TIMETABLE_URL, params=params) as r:
            if _is_login_url(r.url):
                raise AuthError("Sessiya tugagan.")
            if r.status != 200:
                raise HemisError(f"HEMIS xato qaytardi ({r.status}).")
            return await r.text()


def parse_weeks(soup):
    """[(week_id, 'matn', selected_bool), ...]"""
    for sel in soup.find_all("select"):
        opts = []
        for o in sel.find_all("option"):
            txt = o.get_text(" ", strip=True)
            val = (o.get("value") or "").strip()
            if val.isdigit() and re.match(r"^\d+\.\s*\d", txt):
                opts.append((int(val), txt, o.has_attr("selected")))
        if opts:
            return opts
    return []


_DAY_RE = re.compile(
    r"(Dushanba|Seshanba|Chorshanba|Payshanba|Juma|Shanba|Yakshanba)\s+(\d{1,2})\s+([^\W\d_]+),\s+(\d{4})"
)
_LESSON_START = re.compile(r"(?<!\S)(?=\d{1,2}\.\s+\D)")
_LESSON_RE = re.compile(
    r"^(\d+)\.\s*(.+?)\s+([^\s/]+)\s*/\s*([^/]+?)\s*/\s*(?:([^/]+?)\s*/\s*)?(.+?)\s+(\d{2}:\d{2})\s*$"
)


def parse_schedule(soup):
    """[{'day','date','lessons':[...]}, ...] sana bo'yicha tartiblangan."""
    s = re.sub(r"\s+", " ", soup.get_text(" ").replace("*", " ")).strip()
    heads = [h for h in _DAY_RE.finditer(s) if h[3].lower() in MONTH_NUM]
    days = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(s)
        seg = s[h.end():end].strip()
        lessons = []
        for chunk in _LESSON_START.split(seg):
            m = _LESSON_RE.match(chunk.strip())
            if m:
                lessons.append({
                    "pair": int(m[1]), "subject": m[2], "room": m[3],
                    "type": m[4], "note": m[5] or "",
                    "teacher": m[6], "time": m[7],
                })
        d = date(int(h[4]), MONTH_NUM[h[3].lower()], int(h[2]))
        days.append({"day": h[1], "date": d, "lessons": lessons})
    return sorted(days, key=lambda x: x["date"])


_RANGE_RE = re.compile(r"(\d{1,2})\s+([^\W\d_]+)\s*/\s*(\d{1,2})\s+([^\W\d_]+)")


def week_contains(text: str, d: date) -> bool:
    m = _RANGE_RE.search(text)
    if not m or m[2].lower() not in MONTH_NUM or m[4].lower() not in MONTH_NUM:
        return False
    sd, sm, ed, em = int(m[1]), MONTH_NUM[m[2].lower()], int(m[3]), MONTH_NUM[m[4].lower()]
    for y in (d.year - 1, d.year):
        try:
            start = date(y, sm, sd)
            end = date(y if em >= sm else y + 1, em, ed)
        except ValueError:
            continue
        if start <= d <= end:
            return True
    return False


def week_title(text: str) -> str:
    return re.sub(r"^\d+\.\s*", "", text)


async def get_week(cookies: dict, week_id=None):
    """(weeks, selected_id, days). weeks = [(id, matn), ...]"""
    page = await _fetch_html(cookies, week_id)
    soup = BeautifulSoup(page, "html.parser")
    opts = parse_weeks(soup)
    weeks = [(i, t) for i, t, _ in opts]
    selected = week_id or next((i for i, _, sel in opts if sel), None)
    if selected is None:
        selected = next((i for i, t in weeks if week_contains(t, date.today())), None)
    return weeks, selected, parse_schedule(soup)

def _week_start(text: str, today: date):
    """Hafta boshlanish sanasi (bugundan keyingi 45 kun ichida bo'lsa)."""
    m = _RANGE_RE.search(text)
    if not m or m[2].lower() not in MONTH_NUM:
        return None
    cands = []
    for y in (today.year, today.year + 1):
        try:
            cands.append(date(y, MONTH_NUM[m[2].lower()], int(m[1])))
        except ValueError:
            pass
    fut = [c for c in cands if 0 <= (c - today).days <= 45]
    return min(fut) if fut else None


def current_week_id(weeks, today: date):
    """Bugunga mos hafta; bo'lmasa eng yaqin keyingisi, u ham bo'lmasa oxirgisi."""
    for i, t in weeks:
        if week_contains(t, today):
            return i
    upcoming = [(i, st) for i, t in weeks for st in [_week_start(t, today)] if st]
    if upcoming:
        return min(upcoming, key=lambda x: x[1])[0]
    return weeks[-1][0] if weeks else None


async def get_current_week(cookies: dict):
    """Saytning standart haftasiga ishonmay, bugungi sanaga mos haftani oladi."""
    weeks, selected, days = await get_week(cookies)
    target = current_week_id(weeks, date.today())
    if target and target != selected:
        weeks, selected, days = await get_week(cookies, target)
    return weeks, selected, days

async def get_day(cookies: dict, d: date):
    weeks, selected, days = await get_week(cookies)
    if not any(x["date"] == d for x in days):
        target = next((i for i, t in weeks if week_contains(t, d)), None)
        if target and target != selected:
            _, _, days = await get_week(cookies, target)
    for x in days:
        if x["date"] == d:
            return x
    return {"day": DAYS[d.weekday()], "date": d, "lessons": []}   # kun ko'rsatilmasa dars yo'q


# --------------------------------------------------------------- ko'rinish
def _e(x) -> str:
    return html.escape(x or "")


def _lesson(l, compact=False) -> str:
    subj, typ = _e(l["subject"]), _e(l["type"])
    room, teacher = _e(l["room"]), _e(l["teacher"])
    if compact:
        t = f"📘 {subj} ({typ}) · 🏫 {room} · 👨‍🏫 {teacher}"
    else:
        t = f"📘 {subj} ({typ})\n🏫 {room}\n👨‍🏫 {teacher}"
    if l["note"]:
        t += f"\nℹ️ {_e(l['note'])}"
    return t


def fmt_day(day, group=None, compact=False) -> str:
    """group: None = hammasi, 1 yoki 2 = faqat shu guruh darslari."""
    d = day["date"]
    head = f"📅 <b>{DAYS[d.weekday()]}, {d.day}-{MONTHS[d.month]}</b>\n\n"
    if not day["lessons"]:
        return head + "Bu kunda dars yo'q 🎉"

    by_pair = {}
    for l in day["lessons"]:
        by_pair.setdefault(l["pair"], []).append(l)

    blocks = []
    for pair, ls in sorted(by_pair.items()):
        block = f"<b>{pair}-para · {ls[0]['time']}</b>"
        if len(ls) == 1:
            block += "\n" + _lesson(ls[0], compact)
        else:   # bir vaqtda bir nechta dars => guruhlarga bo'lingan
            for k, l in enumerate(ls, 1):
                if group and k != group:
                    continue
                block += f"\n👥 <b>{k}-guruh</b>\n" + _lesson(l, compact)
        blocks.append(block)
    return head + "\n\n".join(blocks)


def fmt_week(days, title, group=None) -> str:
    head = f"🗓 <b>{_e(title)}</b>"
    if not days:
        return head + "\n\nBu hafta uchun dars topilmadi."
    for compact in (False, True):
        text = head + "\n\n" + "\n\n━━━━━━━━━━\n\n".join(
            fmt_day(d, group, compact) for d in days)
        if len(text) <= 4000:
            return text
    return text[:3990] + "…"