"""
Talaba analitikasi: semestrlar bo'yicha o'rtacha ball, baholar taqsimoti,
eng kuchli/zaif fanlar va diagramma (rasm).

Kirish ma'lumoti: {semestr_nomi: [ {"subject", "jn", "on", "yn", "total"}, ... ]}
(ya'ni hemis.get_semester_grades qaytargan ro'yxatlar).
"""

import io
import statistics

import matplotlib

matplotlib.use("Agg")  # serverda oyna ochmasdan chizish

import matplotlib.pyplot as plt  # noqa: E402


# bot.py dagi chegaralar bilan bir xil
def grade_of(ball):
    if ball <= 0:
        return None          # hali baholanmagan
    if ball >= 90:
        return 5
    if ball >= 70:
        return 4
    if ball >= 60:
        return 3
    return 2                 # yiqilgan


# Ballarning maksimumi. Universitetingizda boshqacha bo'lsa, SHU YERDA o'zgartiring.
JN_MAX = 30
ON_MAX = 20
YN_MAX = 50

# Baho -> kerakli minimal umumiy ball
GRADE_THRESHOLDS = {5: 90, 4: 70, 3: 60}


def to_float(value):
    try:
        return float(str(value).replace(",", ".").strip())
    except (ValueError, TypeError):
        return 0.0


# =========================
# GPA (KREDITLAR BO'YICHA O'RTACHA BAHO)
# =========================

def norm_name(name):
    """Fan nomlarini solishtirish uchun: kichik harf, apostrof/tinish
    belgilarisiz, bo'sh joylar yagona."""
    text = str(name or "").lower()
    for ch in ("'", "’", "‘", "ʻ", "ʼ", "`", "´", ".", ",", ";", ":",
               "(", ")", "-", "–", "—"):
        text = text.replace(ch, " ")
    return " ".join(text.split())


def match_credit(subject, credit_map):
    """credit_map: {fan_nomi: kredit}. Fan nomiga mos kreditni topadi:
    avval aniq (normallashtirilgan), keyin o'xshashlik bo'yicha. Topilmasa None."""
    if not credit_map:
        return None

    key = norm_name(subject)
    normalized = {norm_name(k): v for k, v in credit_map.items()}

    if key in normalized:
        return normalized[key]

    import difflib
    close = difflib.get_close_matches(key, list(normalized), n=1, cutoff=0.82)
    return normalized[close[0]] if close else None


def gpa_of(rows):
    """rows: [{grade, credit}] -> (gpa, kredit_bilan_hisoblandimi, kreditsiz_fanlar_soni, kreditlar_yig'indisi).
    GPA = sum(baho * kredit) / sum(kredit). Kreditlar umuman topilmasa,
    oddiy o'rtacha baho olinadi."""
    if not rows:
        return None, False, 0, 0.0

    weighted = [r for r in rows if r.get("credit") and r["credit"] > 0]

    if weighted:
        total_credit = sum(r["credit"] for r in weighted)
        gpa = sum(r["grade"] * r["credit"] for r in weighted) / total_credit
        missing = sum(1 for r in rows if r.get("credit") is None)
        return gpa, True, missing, total_credit

    return statistics.mean(r["grade"] for r in rows), False, len(rows), 0.0


def analyze(semesters, credits=None):
    """semesters: {nom: [fanlar]} -> statistika lug'ati.
    credits: {nom: {fan_nomi: kredit}} (ixtiyoriy) — GPA kreditlar bo'yicha.
    Bo'sh yoki baholanmagan semestrlar tashlab yuboriladi."""

    credits = credits or {}

    per_semester = []          # [{name, avg, count, grade_avg}]
    all_subjects = []          # [{semester, subject, total, grade}]

    for name, items in semesters.items():

        rows = []
        for it in items or []:
            total = to_float(it.get("total"))
            g = grade_of(total)
            if g is None:
                continue
            subject = str(it.get("subject", "Fan"))
            rows.append({
                "semester": name,
                "subject": subject,
                "total": total,
                "grade": g,
                "credit": match_credit(subject, credits.get(name)),
            })

        if not rows:
            continue

        all_subjects.extend(rows)
        sem_gpa, sem_weighted, _, sem_credits = gpa_of(rows)
        per_semester.append({
            "name": name,
            "avg": statistics.mean(r["total"] for r in rows),
            "grade_avg": statistics.mean(r["grade"] for r in rows),
            "gpa": sem_gpa,
            "weighted": sem_weighted,
            "credits": sem_credits,
            "count": len(rows),
        })

    if not all_subjects:
        return None

    distribution = {5: 0, 4: 0, 3: 0, 2: 0}
    for r in all_subjects:
        distribution[r["grade"]] += 1

    ranked = sorted(all_subjects, key=lambda r: r["total"], reverse=True)

    trend = None
    if len(per_semester) >= 2:
        trend = per_semester[-1]["gpa"] - per_semester[-2]["gpa"]

    overall_gpa, weighted, missing, credit_total = gpa_of(all_subjects)

    return {
        "per_semester": per_semester,
        "distribution": distribution,
        "overall_avg": statistics.mean(r["total"] for r in all_subjects),
        "overall_grade_avg": statistics.mean(r["grade"] for r in all_subjects),
        "overall_gpa": overall_gpa,
        "weighted": weighted,
        "no_credit": missing,
        "credit_total": credit_total,
        "subjects_count": len(all_subjects),
        "best": ranked[:3],
        "worst": [r for r in ranked[::-1][:3]],
        "failed": [r for r in all_subjects if r["grade"] == 2],
        "trend": trend,
    }


def _short(text, n=28):
    return text if len(text) <= n else text[: n - 1] + "…"


def render_chart(stats):
    """Statistikadan bitta rasm (PNG, bytes) yasaydi."""

    C_MAIN = "#2a6fdb"
    C_GRID = "#e3e6ea"
    COLORS = {5: "#2e9e5b", 4: "#2a6fdb", 3: "#e0a31a", 2: "#d64545"}

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11, 4.6),
        gridspec_kw={"width_ratios": [1.6, 1]},
    )
    fig.patch.set_facecolor("white")

    # ---- 1) Semestrlar bo'yicha o'rtacha ball
    names = [s["name"].replace("-semestr", "") for s in stats["per_semester"]]
    gpas = [s["gpa"] for s in stats["per_semester"]]

    bars = ax1.bar(names, gpas, color=C_MAIN, width=0.55)
    ax1.set_ylim(0, 5.6)
    ax1.set_yticks([0, 1, 2, 3, 4, 5])
    ax1.set_xlim(-0.6, len(names) - 0.4)
    title = "Semestrlar bo'yicha GPA" if stats.get("weighted") else \
        "Semestrlar bo'yicha o'rtacha baho"
    ax1.set_title(title, fontsize=12, fontweight="bold", loc="left")
    ax1.set_xlabel("Semestr")
    ax1.yaxis.grid(True, color=C_GRID)
    ax1.set_axisbelow(True)
    for b, v in zip(bars, gpas):
        ax1.text(b.get_x() + b.get_width() / 2, v + 0.08, f"{v:.2f}",
                 ha="center", fontsize=10, fontweight="bold")
    for level in (3, 4, 5):
        ax1.axhline(level, color="#9aa3ad", lw=0.8, ls="--")

    # ---- 2) Baholar taqsimoti
    dist = stats["distribution"]
    grades = [5, 4, 3, 2]
    counts = [dist[g] for g in grades]
    labels = ["5", "4", "3", "Yiqildi"]

    hb = ax2.barh(labels[::-1], counts[::-1],
                  color=[COLORS[g] for g in grades[::-1]], height=0.55)
    ax2.set_title("Baholar taqsimoti (fanlar soni)", fontsize=12,
                  fontweight="bold", loc="left")
    ax2.xaxis.grid(True, color=C_GRID)
    ax2.set_axisbelow(True)
    ax2.set_xlim(0, max(counts) * 1.2 + 1)
    for b, v in zip(hb, counts[::-1]):
        ax2.text(v + 0.1, b.get_y() + b.get_height() / 2, str(v),
                 va="center", fontsize=10, fontweight="bold")

    for ax in (ax1, ax2):
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    return buf.getvalue()


def build_text(stats):
    """Rasm ostiga yoziladigan matn (Telegram HTML)."""

    import html

    lines = [
        "📈 <b>Umumiy analitika</b>",
        "━━━━━━━━━━━━━━",
        "",
        (
            f"🎓 GPA (kredit bo'yicha): <b>{stats['overall_gpa']:.2f}</b> / 5"
            if stats["weighted"] else
            f"🎓 O'rtacha baho: <b>{stats['overall_gpa']:.2f}</b> / 5"
        ),
        f"📚 Baholangan fanlar: <b>{stats['subjects_count']}</b>",
    ]

    if stats["weighted"]:
        lines.append(f"🧮 Jami kreditlar: <b>{stats['credit_total']:g}</b>")
    else:
        lines.append("ℹ️ Kreditlar topilmadi — oddiy o'rtacha baho ko'rsatilmoqda.")

    if stats["weighted"] and stats["no_credit"]:
        lines.append(
            f"ℹ️ {stats['no_credit']} ta fan krediti topilmadi, hisobga olinmadi."
        )

    if stats["trend"] is not None:
        t = stats["trend"]
        arrow = "🔺" if t > 0.005 else ("🔻" if t < -0.005 else "➖")
        lines.append(
            f"{arrow} Oxirgi semestr oldingisiga nisbatan: "
            f"<b>{t:+.2f}</b> GPA"
        )

    lines += ["", "🏆 <b>Eng kuchli fanlar</b>"]
    for r in stats["best"]:
        lines.append(
            f"• {html.escape(_short(r['subject']))} — <b>{r['total']:.0f}</b>"
        )

    lines += ["", "⚠️ <b>Eng zaif fanlar</b>"]
    for r in stats["worst"]:
        lines.append(
            f"• {html.escape(_short(r['subject']))} — <b>{r['total']:.0f}</b>"
        )

    if stats["failed"]:
        lines += ["", f"❌ <b>Yiqilgan fanlar: {len(stats['failed'])}</b>"]
        for r in stats["failed"]:
            lines.append(
                f"• {html.escape(_short(r['subject']))} "
                f"({html.escape(r['semester'])})"
            )

    return "\n".join(lines)


# =========================
# KERAKLI YN BALLI VA XAVF SIGNALI
# =========================

def needed_yn(jn, on, target_grade):
    """Berilgan bahoga yetish uchun YN dan kerakli ball.
    Qaytaradi: (kerak_ball, holat)
      holat: "ok"        — allaqachon yetarli (kerak_ball = 0)
             "possible"  — YN dan kerak_ball olish kerak
             "impossible"— YN maksimumi bilan ham yetmaydi
    """
    threshold = GRADE_THRESHOLDS[target_grade]
    need = threshold - to_float(jn) - to_float(on)

    if need <= 0:
        return 0.0, "ok"
    if need > YN_MAX:
        return need, "impossible"
    return need, "possible"


def find_risks(items):
    """Bitta semestr fanlari ichidan xavf ostidagilarni topadi.
    Faqat YN hali topshirilmagan (yn == 0) fanlar tekshiriladi.

    Xavf darajasi:
      "lost"  — YN dan maksimum olsa ham 60 ga yetmaydi
      "risk"  — 60 ga yetish uchun YN ning 70% idan ko'pi kerak
    """
    risks = []

    for it in items or []:

        if to_float(it.get("yn")) > 0:
            continue                      # YN topshirilgan — xavf baholanmaydi

        jn = to_float(it.get("jn"))
        on = to_float(it.get("on"))

        if jn == 0 and on == 0:
            continue                      # hali hech narsa qo'yilmagan

        need, status = needed_yn(jn, on, 3)

        if status == "impossible":
            level = "lost"
        elif status == "possible" and need > YN_MAX * 0.7:
            level = "risk"
        else:
            continue

        risks.append({
            "subject": str(it.get("subject", "Fan")),
            "need": need,
            "level": level,
        })

    return sorted(risks, key=lambda r: r["need"], reverse=True)


def risks_text(risks):
    import html

    if not risks:
        return ""

    lines = ["", "🚨 <b>Xavf ostidagi fanlar</b>"]
    for r in risks:
        name = html.escape(_short(r["subject"]))
        if r["level"] == "lost":
            lines.append(
                f"• {name} — YN dan to'liq {YN_MAX} ball olsangiz ham "
                f"3 ga yetmaydi"
            )
        else:
            lines.append(
                f"• {name} — 3 uchun YN dan kamida "
                f"<b>{r['need']:.0f}</b> / {YN_MAX} kerak"
            )
    return "\n".join(lines)


# =========================
# BITTA SEMESTR ANALITIKASI
# =========================

def _semester_rows(items):
    rows = []
    for it in items or []:
        rows.append({
            "subject": str(it.get("subject", "Fan")),
            "jn": to_float(it.get("jn")),
            "on": to_float(it.get("on")),
            "yn": to_float(it.get("yn")),
            "total": to_float(it.get("total")),
        })
    return rows


def analyze_semester(items, prev_items=None, credits=None, prev_credits=None):
    """Bitta semestr statistikasi. Fan yo'q bo'lsa None.
    credits / prev_credits: {fan_nomi: kredit} (ixtiyoriy)."""

    rows = _semester_rows(items)
    if not rows:
        return None

    graded = [r for r in rows if r["total"] > 0]
    prev_graded = [r for r in _semester_rows(prev_items) if r["total"] > 0]

    def with_grade(lst, cmap):
        return [
            {"grade": grade_of(r["total"]),
             "credit": match_credit(r["subject"], cmap)}
            for r in lst
        ]

    gpa, weighted, no_credit, credit_total = gpa_of(with_grade(graded, credits))
    prev_gpa = gpa_of(with_grade(prev_graded, prev_credits))[0] if prev_graded else None

    avg = statistics.mean(r["total"] for r in graded) if graded else None
    grade_avg = (
        statistics.mean(grade_of(r["total"]) for r in graded)
        if graded else None
    )

    prev_avg = (
        statistics.mean(r["total"] for r in prev_graded)
        if prev_graded else None
    )

    ranked = sorted(graded, key=lambda r: r["total"], reverse=True)

    distribution = {5: 0, 4: 0, 3: 0, 2: 0}
    for r in graded:
        distribution[grade_of(r["total"])] += 1

    # Jarayondagi fanlar: YN hali yo'q, lekin JN/ON bor
    pending = [r for r in rows if r["yn"] <= 0 and r["total"] <= 0]
    collected = sum(r["jn"] + r["on"] for r in pending)
    collected_max = len(pending) * (JN_MAX + ON_MAX)

    return {
        "rows": rows,
        "count": len(rows),
        "graded_count": len(graded),
        "avg": avg,
        "grade_avg": grade_avg,
        "gpa": gpa,
        "weighted": weighted,
        "no_credit": no_credit if weighted else 0,
        "credit_total": credit_total,
        "diff": (gpa - prev_gpa) if (gpa is not None and prev_gpa is not None) else None,
        "best": ranked[:3],
        # "eng past" faqat "eng yuqori" ga kirmagan fanlardan (takrorlanmasin)
        "worst": ranked[3:][::-1][:3],
        "distribution": distribution,
        "failed": [r for r in graded if grade_of(r["total"]) == 2],
        "pending_count": len(pending),
        "collected": collected,
        "collected_max": collected_max,
        "risks": find_risks(items),
    }


def render_semester_chart(stats, title):
    """Har bir fan uchun JN / ON / YN ballari (stacklangan gorizontal bar)."""

    rows = stats["rows"]
    C = {"jn": "#2a6fdb", "on": "#2e9e5b", "yn": "#e0a31a"}
    C_GRID = "#e3e6ea"

    n = len(rows)
    fig, ax = plt.subplots(figsize=(10, max(3.2, 0.62 * n + 1.8)))
    fig.patch.set_facecolor("white")

    ys = list(range(n))[::-1]          # birinchi fan tepada

    xmax = 100
    for y, r in zip(ys, rows):

        left = 0
        parts = [("jn", r["jn"]), ("on", r["on"]), ("yn", r["yn"])]

        # Ma'lumotda JN/ON/YN yo'q-u, umumiy ball bor bo'lsa — bitta bar
        if r["total"] > 0 and sum(v for _, v in parts) == 0:
            ax.barh(y, r["total"], color="#2a6fdb", height=0.55)
            left = r["total"]
        else:
            for key, v in parts:
                if v > 0:
                    ax.barh(y, v, left=left, color=C[key], height=0.55)
                    left += v

        xmax = max(xmax, left + 8)

        label = f"{r['total']:g}" if r["total"] > 0 else (
            f"{left:g}" if left > 0 else "—"
        )
        ax.text(left + 1, y, label, va="center", fontsize=10,
                fontweight="bold")

    ax.set_yticks(ys)
    ax.set_yticklabels([_short(r["subject"], 34) for r in rows], fontsize=10)
    ax.set_xlim(0, xmax)
    ax.set_ylim(-0.6, n - 0.4)

    for threshold in (60, 70, 90):
        ax.axvline(threshold, color="#9aa3ad", lw=0.8, ls="--")
        ax.text(threshold, n - 0.35, str(threshold), fontsize=8,
                color="#6b7480", ha="center", va="bottom")

    ax.xaxis.grid(True, color=C_GRID)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    ax.set_title(title, fontsize=12, fontweight="bold", loc="left", pad=18)

    handles = [plt.Rectangle((0, 0), 1, 1, color=C[k]) for k in ("jn", "on", "yn")]
    ax.legend(handles, ["JN", "ON", "YN"], loc="lower right",
              frameon=False, ncol=3)

    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    return buf.getvalue()


def build_semester_text(stats, name):
    import html

    lines = [f"📈 <b>{html.escape(name)} analitikasi</b>", "━━━━━━━━━━━━━━", ""]

    lines.append(
        f"📚 Fanlar: <b>{stats['count']}</b> "
        f"(baholangan: <b>{stats['graded_count']}</b>)"
    )

    if stats["gpa"] is not None:
        if stats["weighted"]:
            lines.append(f"🎓 GPA (kredit bo'yicha): <b>{stats['gpa']:.2f}</b> / 5")
            lines.append(f"🧮 Kreditlar: <b>{stats['credit_total']:g}</b>")
            if stats["no_credit"]:
                lines.append(
                    f"ℹ️ {stats['no_credit']} ta fan krediti topilmadi, hisobga olinmadi."
                )
        else:
            lines.append(
                f"🎓 O'rtacha baho: <b>{stats['gpa']:.2f}</b> / 5 "
                f"(kreditlar topilmadi)"
            )
        if stats["diff"] is not None:
            d = stats["diff"]
            arrow = "🔺" if d > 0.005 else ("🔻" if d < -0.005 else "➖")
            lines.append(f"{arrow} Oldingi semestrga nisbatan: <b>{d:+.2f}</b> GPA")
    else:
        lines.append("ℹ️ Yakuniy ballar hali qo'yilmagan.")

    if stats["pending_count"]:
        lines.append(
            f"⏳ Jarayonda: <b>{stats['pending_count']}</b> fan — "
            f"JN+ON to'plangan: <b>{stats['collected']:g}</b> / "
            f"{stats['collected_max']:g}"
        )

    if stats["best"]:
        lines += ["", "🏆 <b>Eng yuqori ballar</b>"]
        for r in stats["best"]:
            lines.append(
                f"• {html.escape(_short(r['subject']))} — <b>{r['total']:.0f}</b>"
            )

    if stats["worst"]:
        lines += ["", "⚠️ <b>Eng past ballar</b>"]
        for r in stats["worst"]:
            lines.append(
                f"• {html.escape(_short(r['subject']))} — <b>{r['total']:.0f}</b>"
            )

    if stats["failed"]:
        lines += ["", f"❌ <b>Yiqilgan fanlar: {len(stats['failed'])}</b>"]
        for r in stats["failed"]:
            lines.append(f"• {html.escape(_short(r['subject']))}")

    return "\n".join(lines) + risks_text(stats["risks"])