import logging
import re

import aiohttp
from bs4 import BeautifulSoup

from config import HEMIS_BASE_URL

log = logging.getLogger(__name__)


class SessionExpired(Exception):
    """HEMIS sessiyasi eskirgan."""

BASE_URL = HEMIS_BASE_URL.rstrip("/")

LOGIN_URL = f"{BASE_URL}/dashboard/login"

PERFORMANCE_URL = f"{BASE_URL}/education/performance"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 "
        "(Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 "
        "(KHTML, like Gecko) "
        "Chrome/154.0 Safari/537.36"
    )
}


# =========================
# HEMIS LOGIN
# =========================

async def hemis_auth(login, password):

    session = aiohttp.ClientSession(
        headers=HEADERS
    )

    try:

        # LOGIN SAHIFASI
        async with session.get(
            LOGIN_URL
        ) as response:

            html = await response.text()

        soup = BeautifulSoup(
            html,
            "html.parser"
        )

        csrf = soup.find(
            "input",
            {
                "name": "_csrf-frontend"
            }
        )

        csrf_token = (
            csrf.get("value")
            if csrf
            else ""
        )

        # LOGIN
        data = {
            "_csrf-frontend": csrf_token,
            "FormStudentLogin[login]": login,
            "FormStudentLogin[password]": password
        }

        async with session.post(
            LOGIN_URL,
            data=data,
            allow_redirects=False
        ) as response:

            if response.status not in (
                200,
                302
            ):

                await session.close()

                return None

        # COOKIE
        cookies = {}

        for cookie in session.cookie_jar:

            cookies[cookie.key] = cookie.value

        if not cookies:

            await session.close()

            return None

        # COOKIE ISHLASHINI TEKSHIRISH
        test_url = (
            f"{PERFORMANCE_URL}"
            "?semester=11"
            "&_pjax=%23admin-grid"
        )

        headers = {
            "X-PJAX": "true",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": LOGIN_URL
        }

        async with session.get(
            test_url,
            headers=headers,
            allow_redirects=False
        ) as response:

            if response.status in (
                301,
                302,
                303,
                307,
                308
            ):

                await session.close()

                return None

            if response.status != 200:

                await session.close()

                return None

        await session.close()

        return cookies

    except Exception:

        await session.close()

        raise


# =========================
# COOKIE ORQALI SESSION
# =========================

async def create_session(cookies):

    session = aiohttp.ClientSession(
        headers=HEADERS
    )

    for key, value in cookies.items():

        session.cookie_jar.update_cookies({
            key: value
        })

    return session


# =========================
# COOKIE ISHLAYDIMI?
# =========================

async def check_cookies(cookies):

    session = await create_session(
        cookies
    )

    try:

        url = (
            f"{PERFORMANCE_URL}"
            "?semester=11"
            "&_pjax=%23admin-grid"
        )

        headers = {
            "X-PJAX": "true",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": LOGIN_URL
        }

        async with session.get(
            url,
            headers=headers,
            allow_redirects=False
        ) as response:

            if response.status in (
                301,
                302,
                303,
                307,
                308
            ):

                location = response.headers.get(
                    "Location",
                    ""
                )

                if "login" in location.lower():

                    return False

            if response.status != 200:

                return False

            html = await response.text()

            if (
                "FormStudentLogin" in html
                or "dashboard/login" in html
            ):

                return False

            return True

    except Exception:

        return False

    finally:

        await session.close()


# =========================
# SEMESTR BAHOLARINI OLISH
# =========================

_EMPTY_MARKS = ("", "-", "—", "–", "−")


def _cell(values, i):
    """i-ustun qiymati; bo'sh, '-' yoki yo'q bo'lsa '0'."""
    if i >= len(values):
        return "0"
    v = values[i].strip()
    return "0" if v in _EMPTY_MARKS else v


def _parse_table_rows(table):
    """Jadvaldan fanlar ro'yxatini oladi.

    Ballar hali qo'yilmagan bo'lsa ham (bo'sh yoki '-') fan ro'yxatga
    kiradi, ballari '0' bo'ladi. Ustunlar soni 6 dan kam bo'lsa ham
    qator tashlab yuborilmaydi."""

    grades = []

    for row in table.find_all("tr"):

        values = [
            cell.get_text(" ", strip=True)
            for cell in row.find_all(["td", "th"])
        ]

        # kamida: № va fan nomi
        if len(values) < 2:
            continue

        # sarlavha va yig'indi qatorlari: birinchi ustun raqam emas
        if not values[0].strip().isdigit():
            continue

        subject = values[1].strip()
        if not subject:
            continue

        grades.append({
            "subject": subject,
            "jn": _cell(values, 2),
            "on": _cell(values, 3),
            "yn": _cell(values, 4),
            "total": _cell(values, 5),
        })

    return grades


async def _fetch_performance(
    cookies,
    semester_code
):

    session = await create_session(
        cookies
    )

    try:

        url = (
            f"{PERFORMANCE_URL}"
            f"?semester={semester_code}"
            "&_pjax=%23admin-grid"
        )

        headers = {
            "X-PJAX": "true",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": (
                f"{PERFORMANCE_URL}"
                f"?semester={semester_code}"
            )
        }

        async with session.get(
            url,
            headers=headers,
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=20)
        ) as response:

            if response.status in (301, 302, 303, 307, 308):
                return None

            if response.status != 200:
                return None

            html = await response.text()

        soup = BeautifulSoup(html, "html.parser")

        # Login sahifasi qaytgan bo'lsagina (parol maydoni bor) sessiya eskirgan.
        # Oddiy matn qidirish ("dashboard/login") xato ishlaydi: u havola
        # sifatida oddiy sahifalarda ham uchrashi mumkin.
        if soup.find("input", {"name": "FormStudentLogin[password]"}):
            return None

        semester_name = f"{int(semester_code) - 10}-semestr"

        grades = []

        # 1) Sarlavhasida shu semestr nomi bor bloklar
        for box in soup.select("div.box"):

            title = box.select_one(".box-title")

            if not title:
                continue

            if semester_name.lower() not in title.get_text(
                " ", strip=True
            ).lower():
                continue

            for table in box.find_all("table"):
                grades.extend(_parse_table_rows(table))

            if grades:
                break

        # 2) Zaxira FAQAT sahifada semestr bloklari (div.box) umuman bo'lmasa.
        #    Bloklar bor-u, shu semestrniki yo'q bo'lsa — bo'sh qaytaramiz,
        #    aks holda boshqa semestrlar fanlari aralashib ketadi.
        if not grades and not soup.select("div.box"):

            for table in soup.find_all("table"):
                grades.extend(_parse_table_rows(table))

        if not grades:
            log.info("%s: baholar sahifasida fanlar yo'q", semester_name)

        return grades

    finally:

        await session.close()


# =========================
# REYTING DAFTARCHA: SEMESTR FANLARI RO'YXATI
# =========================
# Baholar sahifasida joriy semestr uchun ball qo'yilmaguncha fanlar
# ko'rinmaydi. "Reyting daftarcha" sahifasida esa semestrning barcha
# fanlari (ballsiz ham) ko'rinadi.

ACADEMIC_URL = f"{BASE_URL}/education/academic-data"


def _to_float(value):
    try:
        return float(str(value).replace(",", ".").strip())
    except (ValueError, TypeError):
        return 0.0


def _name_key(name):
    return " ".join(str(name).lower().split())


def parse_academic_subjects(html, semester_number):
    """Reyting daftarcha sahifasidan fanlar ro'yxati.
    Ustunlar: № | Fanlar | Fan turi | Yuklama | Kredit | Reyting/Ball | Baho"""

    soup = BeautifulSoup(html, "html.parser")

    # Sahifa so'ralgan semestrnikimi? (param e'tiborga olinmagan bo'lsa,
    # boshqa semestr fanlarini aralashtirib yubormaslik uchun)
    header = parse_semester_header(html)
    if header is not None:
        shown = header[0]
    else:
        m = re.search(r"(\d+)\s*-\s*semestr", soup.get_text(" ", strip=True), re.I)
        shown = int(m.group(1)) if m else None

    if shown is not None and shown != semester_number:
        return None          # boshqa semestr sahifasi (parametr e'tiborga olinmagan)

    subjects = []

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):

            values = [
                c.get_text(" ", strip=True)
                for c in row.find_all(["td", "th"])
            ]

            if len(values) < 2 or not values[0].strip().isdigit():
                continue

            name = values[1].strip()
            if not name:
                continue

            subjects.append({
                "subject": name,
                "credit": _to_float(values[4]) if len(values) > 4 else None,
                "total": values[5].strip() if len(values) > 5 else "",
            })

    return subjects


def find_semester_link(html, semester_number):
    """Sahifadagi 1–8 semestr tugmalaridan kerakli semestr havolasi."""
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        if a.get_text(strip=True) == str(semester_number):
            href = a["href"]
            if "semester" in href or "academic-data" in href:
                return href
    return None


async def get_semester_subjects(cookies, semester_code):
    """Semestr fanlari va kreditlari (Reyting daftarcha). Xatoda bo'sh ro'yxat."""

    session = await create_session(cookies)
    number = int(semester_code) - 10

    async def fetch(url):
        async with session.get(
            url,
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=20)
        ) as response:
            if response.status != 200:
                return None
            return await response.text()

    try:

        html = await fetch(f"{ACADEMIC_URL}?semester={semester_code}")
        if html is None:
            return []

        result = parse_academic_subjects(html, number)

        # Parametr e'tiborga olinmadi (boshqa semestr ochildi) —
        # sahifadagi semestr tugmasining havolasidan olamiz
        if result is None:

            link = find_semester_link(html, number)
            if not link:
                log.info("Reyting daftarcha: %s-semestr havolasi topilmadi", number)
                return []

            from urllib.parse import urljoin
            html2 = await fetch(urljoin(BASE_URL + "/", link))
            if html2 is None:
                return []

            result = parse_academic_subjects(html2, number) or []

        return result

    finally:

        await session.close()


async def get_semester_credits(cookies, semester_code):
    """{fan_nomi: kredit} — GPA hisoblash uchun."""
    subjects = await get_semester_subjects(cookies, semester_code)
    return {
        s["subject"]: s["credit"]
        for s in subjects
        if s.get("credit") is not None
    }


# Semestr sarlavhasi: "5-semestr ( 02 sentabr, 2026 / 30 yanvar, 2027 )"
_MONTHS = {
    "yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4, "may": 5, "iyun": 6,
    "iyul": 7, "avgust": 8, "sentabr": 9, "oktabr": 10, "noyabr": 11,
    "dekabr": 12,
}

_HEADER_RE = re.compile(
    r"(\d+)\s*-\s*semestr\s*\(\s*"
    r"(\d{1,2})\s+([^\W\d_]+),?\s*(\d{4})\s*[/\-–]\s*"
    r"(\d{1,2})\s+([^\W\d_]+),?\s*(\d{4})\s*\)",
    re.I,
)

_CURRENT_CACHE = {}              # cookie izi -> (vaqt, semestr)
CURRENT_CACHE_TTL = 6 * 3600     # semestr kam o'zgaradi


def _today():
    from datetime import date
    return date.today()


def parse_semester_header(html):
    """Sahifada ko'rsatilgan semestr: (raqam, boshlanish, tugash) yoki None."""
    from datetime import date

    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    m = _HEADER_RE.search(text)
    if not m:
        return None

    num, d1, mon1, y1, d2, mon2, y2 = m.groups()
    mon1, mon2 = _MONTHS.get(mon1.lower()), _MONTHS.get(mon2.lower())
    if not mon1 or not mon2:
        return None

    try:
        return int(num), date(int(y1), mon1, int(d1)), date(int(y2), mon2, int(d2))
    except ValueError:
        return None


async def get_current_semester(cookies):
    """Talabaning joriy semestri: bugungi sana qaysi semestr sana oralig'iga
    tushsa, o'sha. Hech biriga tushmasa (ta'til) — eng oxirgi boshlangan semestr.
    Sessiya eskirgan bo'lsa SessionExpired; aniqlab bo'lmasa None."""

    import json
    import time as _time
    from urllib.parse import urljoin

    cache_key = json.dumps(cookies, sort_keys=True)
    hit = _CURRENT_CACHE.get(cache_key)
    if hit and _time.time() - hit[0] < CURRENT_CACHE_TTL:
        return hit[1]

    session = await create_session(cookies)

    async def fetch(url):
        async with session.get(
            url,
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=20)
        ) as response:
            if response.status in (301, 302, 303, 307, 308):
                raise SessionExpired()
            if response.status != 200:
                return None
            return await response.text()

    try:

        html = await fetch(ACADEMIC_URL)
        if html is None:
            return None

        if BeautifulSoup(html, "html.parser").find(
            "input", {"name": "FormStudentLogin[password]"}
        ):
            raise SessionExpired()

        headers = {}                       # {semestr: (boshlanish, tugash)}
        shown = parse_semester_header(html)
        if shown:
            headers[shown[0]] = (shown[1], shown[2])

        today = _today()

        def pick():
            for n, (start, end) in sorted(headers.items()):
                if start <= today <= end:
                    return n
            return None

        sem = pick()

        # Standart sahifa joriy semestrni ko'rsatmagan bo'lishi mumkin:
        # qolgan semestrlar sahifalarini ham ko'rib chiqamiz.
        if sem is None:

            async def one(n):
                page = await fetch(f"{ACADEMIC_URL}?semester={n + 10}")
                h = parse_semester_header(page) if page else None
                if h is None or h[0] != n:
                    link = find_semester_link(html, n)
                    page = await fetch(urljoin(BASE_URL + "/", link)) if link else None
                    h = parse_semester_header(page) if page else None
                return n, h

            for n in range(1, 9):
                if n in headers:
                    continue
                try:
                    _, h = await one(n)
                except SessionExpired:
                    raise
                except Exception as e:
                    log.info("Semestr %s sahifasi o'qilmadi: %s", n, e)
                    continue
                if h and h[0] == n:
                    headers[n] = (h[1], h[2])

            sem = pick()

            if sem is None:
                started = [n for n, (start, _) in headers.items() if start <= today]
                sem = max(started) if started else None

        # Sana oralig'i topilmasa — eski usul: sarlavhadagi raqam
        if sem is None and shown is None:
            m = re.search(
                r"(\d+)\s*-\s*semestr",
                BeautifulSoup(html, "html.parser").get_text(" ", strip=True),
                re.I,
            )
            sem = int(m.group(1)) if m else None

        if sem:
            _CURRENT_CACHE[cache_key] = (_time.time(), sem)

        return sem

    finally:

        await session.close()


def merge_subjects(grades, subjects):
    """Baholar sahifasidagi fanlarni daftarcha ro'yxati bilan birlashtiradi.
    Daftarchada bor-u, baholarda yo'q fan ballari '0' bilan qo'shiladi."""

    by_name = {_name_key(g["subject"]): g for g in grades}
    merged = []
    used = set()

    for sub in subjects:
        key = _name_key(sub["subject"])
        if key in by_name:
            merged.append(by_name[key])
            used.add(key)
        else:
            total = sub.get("total", "")
            merged.append({
                "subject": sub["subject"],
                "jn": "0",
                "on": "0",
                "yn": "0",
                "total": total if _to_float(total) > 0 else "0",
            })

    # Baholarda bor-u, daftarchada nomi mos kelmagan fanlar yo'qolmasin
    for key, g in by_name.items():
        if key not in used:
            merged.append(g)

    return merged


async def get_semester_grades(cookies, semester_code):
    """Semestr fanlari va ballari.

    Avval baholar sahifasi olinadi. Agar u bo'sh bo'lsa yoki baribir
    ballari qo'yilmagan fanlar bo'lsa (joriy semestr), fanlar ro'yxati
    Reyting daftarchadan to'ldiriladi (ballari 0)."""

    grades = await _fetch_performance(cookies, semester_code)

    if grades is None:                 # sessiya eskirgan
        return None

    # Tugagan semestr: hamma fanda umumiy ball bor — qo'shimcha so'rov shart emas
    if grades and all(_to_float(g["total"]) > 0 for g in grades):
        return grades

    try:
        subjects = await get_semester_subjects(cookies, semester_code)
    except Exception as e:
        log.warning("Reyting daftarcha xatosi: %s", e)
        return grades

    if not subjects:
        return grades

    return merge_subjects(grades, subjects)


# =========================
# SHAXSIY MA'LUMOTLAR
# =========================

# Profil sahifasi uchun ehtimoliy manzillar (eng ehtimolligi birinchi).
# Muhimi: endi "birinchi 200 qaytargan sahifa" olinmaydi,
# balki eng ko'p maydon topilgan sahifa tanlanadi.
PROFILE_URLS = [
    f"{BASE_URL}/dashboard/profile",
    f"{BASE_URL}/student/profile",
    f"{BASE_URL}/profile",
    f"{BASE_URL}/dashboard",
]

# Maydon nomlari (label). Solishtirish normalizatsiyadan keyin
# ANIQ tenglik yoki "boshlanishi" bo'yicha bo'ladi — "kurs" so'zi
# menyu va boshqa joylarga tasodifan mos kelmasligi uchun.
PROFILE_FIELDS = {
    "full_name": [
        "f.i.sh", "fish", "f.i.o", "fio", "ф.и.о", "фио",
        "ism familiya", "ism-familiya", "ism sharifi",
        "full name", "student name", "talaba",
    ],
    "faculty": ["fakultet", "факультет", "faculty"],
    "direction": [
        "yonalish", "talim yonalishi", "mutaxassislik",
        "направление", "специальность", "specialty",
        "education direction",
    ],
    "course": ["kurs", "курс", "course", "bosqich", "level"],
    "group": ["guruh", "группа", "group"],
    "last_name": ["familiya"],
    "first_name": ["ismi", "ism"],
    "middle_name": ["sharifi", "otasining ismi"],
}

NOT_FOUND = "Ma'lumot topilmadi"


def _norm(text):
    """Label ni solishtirish uchun tozalash: kichik harf, tutuq belgilari
    va ikki nuqta olib tashlanadi."""
    text = (text or "").lower()
    for ch in ("'", "’", "‘", "ʻ", "ʼ", "`", "´", ":", "*", "º", "°"):
        text = text.replace(ch, "")
    return " ".join(text.split())


def extract_pairs(soup):
    """Sahifadagi barcha 'label -> value' juftliklarini yig'adi.
    HEMIS (Yii2 DetailView) asosan <th>label</th><td>value</td> ishlatadi."""
    pairs = []

    # 1) <tr><th>label</th><td>value</td></tr> (va td/td variant)
    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        texts = [c.get_text(" ", strip=True) for c in cells]
        # juft-juft: (0,1), (2,3) — ba'zi jadvallarda 2 ta juftlik bo'ladi
        for i in range(0, len(texts) - 1, 2):
            if texts[i] and texts[i + 1]:
                pairs.append((_norm(texts[i]), texts[i + 1]))

    # 2) <dt>label</dt><dd>value</dd>
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd:
            value = dd.get_text(" ", strip=True)
            if value:
                pairs.append((_norm(dt.get_text(" ", strip=True)), value))

    # 3) <label>label</label> + keyingi qo'shni element
    for label in soup.find_all("label"):
        sib = label.find_next_sibling()
        if sib:
            value = sib.get_text(" ", strip=True)
            if value:
                pairs.append((_norm(label.get_text(" ", strip=True)), value))

    # 4) Umumiy usul: matni qisqa bo'lgan "bargli" element (b, span, div...)
    #    va uning keyingi qo'shnisi yoki ota-element qolgan matni
    for el in soup.find_all(["b", "strong", "span", "div", "p", "li",
                             "small", "h4", "h5", "h6", "label"]):
        if el.find(True):          # ichida boshqa teg bo'lsa — bargli emas
            continue
        text = el.get_text(" ", strip=True)
        if not text or len(text) > 40:
            continue

        value = None
        sib = el.find_next_sibling()
        if sib:
            value = sib.get_text(" ", strip=True)
        if not value and el.parent:
            whole = el.parent.get_text(" ", strip=True)
            rest = whole.replace(text, "", 1).strip(" :\u00a0")
            if rest and rest != whole:
                value = rest
        if not value and el.parent:
            psib = el.parent.find_next_sibling()
            if psib:
                value = psib.get_text(" ", strip=True)
        if value and value != text:
            pairs.append((_norm(text), value))

    return pairs


def pick_value(pairs, keywords):
    """Juftliklar ichidan kalit so'zga mos birinchi qiymatni qaytaradi."""
    keys = [_norm(k) for k in keywords]

    # avval aniq tenglik
    for label, value in pairs:
        if label in keys:
            return value

    # keyin "kurs (bosqich)" kabi qavsli variantlar
    for label, value in pairs:
        if any(label.startswith(k + " (") for k in keys):
            return value

    return None


def parse_profile(html):
    soup = BeautifulSoup(html, "html.parser")
    pairs = extract_pairs(soup)

    result = {}
    for field, keywords in PROFILE_FIELDS.items():
        result[field] = pick_value(pairs, keywords)

    # Ism: familiya + ism + sharif dan yig'iladi
    if not result["full_name"]:
        parts = [result.get("last_name"), result.get("first_name"),
                 result.get("middle_name")]
        joined = " ".join(p for p in parts if p)
        if joined:
            result["full_name"] = joined

    # Ism uchun zaxira: sahifa tepasidagi foydalanuvchi nomi
    if not result["full_name"]:
        for selector in (".user-name", ".profile-name", ".user-panel .info",
                         ".navbar .user-menu .hidden-xs"):
            el = soup.select_one(selector)
            if el and el.get_text(strip=True):
                result["full_name"] = el.get_text(" ", strip=True)
                break

    return result


PUBLIC_FIELDS = ("full_name", "faculty", "direction", "course", "group")


async def get_student_profile(cookies):

    session = await create_session(cookies)

    pages = []   # (url, html)

    try:

        for url in PROFILE_URLS:

            try:

                async with session.get(
                    url,
                    allow_redirects=True,
                    timeout=aiohttp.ClientTimeout(total=20)
                ) as response:

                    final_url = str(response.url).lower()
                    status = response.status
                    html = await response.text()

            except Exception as e:

                log.warning("Profil URL xatosi %s: %s", url, e)
                continue

            log.info("Profil URL: %s -> %s (%s)", url, final_url, status)

            if status != 200:
                continue

            if (
                "dashboard/login" in final_url
                or "FormStudentLogin" in html
            ):
                return {"error": "login"}

            pages.append((url, html))

        if not pages:
            return {"error": "profile_not_found"}

        # Barcha sahifalardagi juftliklarni birlashtiramiz
        merged = []
        for url, html in pages:
            soup = BeautifulSoup(html, "html.parser")
            merged.extend(extract_pairs(soup))

        result = {}
        for field, keywords in PROFILE_FIELDS.items():
            result[field] = pick_value(merged, keywords)

        # To'liq ism uchun qayta hisoblash (familiya/ism/sharif)
        if not result["full_name"]:
            parts = [result.get("last_name"), result.get("first_name"),
                     result.get("middle_name")]
            result["full_name"] = " ".join(p for p in parts if p) or None

        missing = [f for f in PUBLIC_FIELDS if not result.get(f)]

        if missing:

            # Diagnostika: sayt ichidagi havolalar (to'g'ri sahifani topish uchun)
            links = set()
            for url, html in pages:
                for a in BeautifulSoup(html, "html.parser").find_all(
                    "a", href=True
                ):
                    href = a["href"]
                    if href.startswith("/") and len(href) > 1:
                        links.add(href.split("?")[0])

            log.warning(
                "Profil: topilmadi: %s. Sayt havolalari: %s",
                missing, sorted(links)
            )

            # Har bir sahifani alohida faylga saqlaymiz
            for n, (page_url, page_html) in enumerate(pages, 1):
                name = page_url.rstrip("/").split("/")[-1] or "root"
                with open(f"debug_{n}_{name}.html", "w",
                          encoding="utf-8") as f:
                    f.write(page_html)

            log.warning("Sahifalar debug_*.html fayllariga saqlandi")

        if not any(result.get(f) for f in PUBLIC_FIELDS):
            return {"error": "parse_failed"}

        return {
            f: (result.get(f) or NOT_FOUND)
            for f in PUBLIC_FIELDS
        }

    finally:

        await session.close()