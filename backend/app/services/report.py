"""Звіти подорожі: PDF (план, графіки, план/факт) і CSV із витратами."""

import csv
import io
import math
import re
from datetime import date, timedelta
from decimal import Decimal
from html import escape
from pathlib import Path

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, Line, Polygon, PolyLine, Rect, String
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.planner import source_text

# у стандартних шрифтах PDF немає кирилиці, тому шрифт лежить у проєкті
FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT, BOLD = "DejaVuSans", "DejaVuSans-Bold"
for font in (FONT, BOLD):
    pdfmetrics.registerFont(TTFont(font, FONTS / f"{font}.ttf"))
pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=BOLD, italic=FONT, boldItalic=BOLD)

# назви та кольори ті самі, що на сайті (frontend/js/labels.js)
CATEGORIES = {
    "transport": ("Транспорт", "#084F56"),
    "accommodation": ("Житло", "#0B7A84"),
    "food": ("Харчування", "#45AEB4"),
    "activity": ("Розваги", "#A9DADC"),
    "other": ("Інше", "#8A9AA3"),
}
VARIANTS = {"economy": "економний", "balanced": "збалансований", "comfort": "комфортний"}
FOOD = {
    "economy": "Економне харчування",
    "standard": "Стандартне харчування",
    "premium": "Преміум-харчування",
}
KINDS = {"train": "поїзд", "bus": "автобус", "plane": "літак"}

ACCENT, INK, MUTE = HexColor("#0B7A84"), HexColor("#14232B"), HexColor("#51626B")
HISTORY = HexColor("#C77700")  # реальні минулі ціни, як на сайті
SOFT, GRID, RED = HexColor("#E8F5F6"), HexColor("#D5DEE2"), HexColor("#B3261E")
WIDTH = A4[0] - 32 * mm

TEXT = ParagraphStyle("text", fontName=FONT, fontSize=9, leading=13, textColor=INK)
NUMBER = ParagraphStyle("number", TEXT, alignment=TA_RIGHT)
SMALL = ParagraphStyle("small", TEXT, fontSize=8, leading=11, textColor=MUTE)
TITLE = ParagraphStyle("title", TEXT, fontName=BOLD, fontSize=18, leading=23)
HEADING = ParagraphStyle(
    "heading", TEXT, fontName=BOLD, fontSize=12, leading=16, spaceBefore=12, spaceAfter=6
)


def day(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def money(value) -> str:
    """12 345,50 грн; копійки показуються, лише якщо вони є."""
    text = f"{Decimal(value):,.2f}".replace(",", "\u00a0").replace(".", ",")
    return text.removesuffix(",00") + "\u00a0грн"


def item_name(category: str, name: str) -> str:
    if category == "food":
        return FOOD.get(name, name)
    if category == "transport":
        name = re.sub(r"\((train|bus|plane)\b", lambda m: "(" + KINDS[m[1]], name)
        return name.replace("через Варшава", "через Варшаву")
    return name


def p(text: str, style=TEXT) -> Paragraph:
    # назви вводять користувачі, а Paragraph читає розмітку
    return Paragraph(escape(text), style)


def bold(text: str, style=TEXT) -> Paragraph:
    return Paragraph(f"<b>{escape(text)}</b>", style)


def sourced(amount, live, strong: bool = False) -> Paragraph:
    """Сума, а під нею джерело: реальна чи тестова."""
    text = f"<b>{money(amount)}</b>" if strong else money(amount)
    source = source_text(amount, live, money)
    return Paragraph(f'{text}<br/><font size="7" color="#51626B">{source}</font>', NUMBER)


def table(rows: list[list], widths: list[float], last_bold: bool = False) -> Table:
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), SOFT),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if last_bold:
        style.append(("LINEABOVE", (0, -1), (-1, -1), 1, ACCENT))
    return Table(rows, [WIDTH * w for w in widths], repeatRows=1, style=TableStyle(style))


def text_at(x: float, y: float, text: str, anchor: str = "start", size: float = 8):
    return String(x, y, text, fontName=FONT, fontSize=size, fillColor=MUTE, textAnchor=anchor)


def budget_chart(sums: dict[str, Decimal], live: dict[str, Decimal]) -> Drawing:
    drawing = Drawing(WIDTH, 130)
    total = sum(sums.values())
    parts = [(key, value) for key, value in sums.items() if value > 0]
    if not parts:
        drawing.add(text_at(0, 60, "Усі складові плану безкоштовні."))
        return drawing
    pie = Pie()
    pie.x, pie.y, pie.width, pie.height = 10, 5, 120, 120
    pie.data = [float(value) for _, value in parts]
    pie.innerRadiusFraction = 0.6
    pie.slices.strokeColor = white
    for i, (key, value) in enumerate(parts):
        name, color = CATEGORIES[key]
        pie.slices[i].fillColor = HexColor(color)
        y = 104 - i * 28
        drawing.add(Rect(170, y, 10, 10, fillColor=HexColor(color), strokeColor=None))
        share = round(value / total * 100)
        drawing.add(text_at(188, y + 1, f"{name}: {money(value)} ({share}%)", size=9))
        drawing.add(text_at(188, y - 9, source_text(value, live[key], money), size=7))
    drawing.add(pie)
    return drawing


def round_step(top: float, parts: int = 4) -> float:
    """Зручний крок шкали: 1, 2, 2,5 або 5 на степінь десяти."""
    raw = max(top, 1) / parts
    power = 10 ** math.floor(math.log10(raw))
    return next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)


def plan_fact_chart(planned: dict, spent: dict) -> Drawing:
    drawing = Drawing(WIDTH, 170)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 60, 25, WIDTH - 70, 115
    chart.data = [[float(side[key]) for key in CATEGORIES] for side in (planned, spent)]
    chart.categoryAxis.categoryNames = [name for name, _ in CATEGORIES.values()]
    top = max(max(row) for row in chart.data)
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueStep = round_step(top)
    chart.valueAxis.valueMax = chart.valueAxis.valueStep * 4
    chart.valueAxis.labelTextFormat = lambda value: money(round(value))
    chart.valueAxis.visibleGrid = True
    chart.valueAxis.gridStrokeColor = GRID
    chart.valueAxis.strokeColor = chart.categoryAxis.strokeColor = GRID
    for axis in (chart.valueAxis, chart.categoryAxis):
        axis.labels.fontName, axis.labels.fontSize = FONT, 7.5
        axis.labels.fillColor = MUTE
    chart.bars.strokeColor = None
    for i, (name, color) in enumerate((("План", "#A9DADC"), ("Факт", "#0B7A84"))):
        chart.bars[i].fillColor = HexColor(color)
        x = 60 + i * 60
        drawing.add(Rect(x, 155, 9, 9, fillColor=HexColor(color), strokeColor=None))
        drawing.add(text_at(x + 14, 156, name))
    drawing.add(chart)
    return drawing


def price_chart(points: list[dict], history: list[dict]) -> Drawing:
    """Прогноз за днем бронювання зі смугою розкиду та реальна історія, якщо є.

    Без історії точки стоять через однакові проміжки, з нею за датами.
    """
    left, bottom, width, height = 60, 22, WIDTH - 85, 95
    drawing = Drawing(WIDTH, 130)
    past = [q["price"] for q in history]
    low = min([q["lower"] for q in points] + past)
    high = max([q["upper"] for q in points] + past)
    span = (high - low) or 1

    if history:
        start = history[0]["date"]
        places = [(q["booking_date"] - start).days for q in points]
    else:
        places = list(range(len(points)))
    last = places[-1] or 1

    def x_of(place: float) -> float:
        return left + width * place / last

    def y_of(price: float) -> float:
        return bottom + (price - low) / span * height

    def line(field: str) -> list[tuple[float, float]]:
        return [(x_of(x), y_of(q[field])) for x, q in zip(places, points)]

    def flat(pairs) -> list[float]:
        return [value for pair in pairs for value in pair]

    for i in range(5):
        y = bottom + height * i / 4
        drawing.add(Line(left, y, left + width, y, strokeColor=GRID, strokeWidth=0.5))
        drawing.add(text_at(left - 6, y - 3, money(round(low + span * i / 4)), "end", 7.5))
    if len(points) > 1:
        band = flat(line("lower") + line("upper")[::-1])
        drawing.add(Polygon(band, fillColor=HexColor("#CFE8EA"), strokeColor=None))
        drawing.add(PolyLine(flat(line("price")), strokeColor=ACCENT, strokeWidth=2))
    for x, y in line("price"):
        drawing.add(Rect(x - 2, y - 2, 4, 4, fillColor=ACCENT, strokeColor=None))
    if history:
        real = [(x_of((q["date"] - start).days), y_of(q["price"])) for q in history]
        drawing.add(PolyLine(flat(real), strokeColor=HISTORY, strokeWidth=1.5))
        ticks = [round(last * i / 6) for i in range(7)] if last >= 6 else [0, last]
        labels = [(x_of(n), start + timedelta(days=n)) for n in ticks]
    else:
        labels = [(x_of(x), q["booking_date"]) for x, q in zip(places, points)]
    for x, moment in labels:
        drawing.add(text_at(x, bottom - 14, moment.strftime("%d.%m"), "middle", 7.5))
    return drawing


def plan_table(items: list, total: Decimal, live: Decimal, budget: Decimal) -> Table:
    rows = [[bold("Складова"), bold("Ціна", NUMBER), bold("К-сть", NUMBER), bold("Сума", NUMBER)]]
    for item in items:
        note = f"<br/>{escape(item.price_note)}" if item.price_note else ""
        name = Paragraph(
            f"{escape(item_name(item.category, item.name))}<br/>"
            f'<font size="7.5" color="#51626B">{CATEGORIES[item.category][0]}{note}</font>',
            TEXT,
        )
        rows.append(
            [name, p(money(item.unit_price), NUMBER), p(str(item.quantity), NUMBER), sourced(item.total, item.live_total)]
        )
    rest = budget - total
    rows += [
        [bold("Разом"), "", "", sourced(total, live, strong=True)],
        [p("Бюджет"), "", "", p(money(budget), NUMBER)],
        [p("Залишок" if rest >= 0 else "Не вистачає"), "", "", p(money(abs(rest)), NUMBER)],
    ]
    return table(rows, [0.5, 0.2, 0.1, 0.2])


def difference(plan: Decimal, fact: Decimal) -> str:
    sign = "+" if fact > plan else "−" if fact < plan else ""
    return sign + money(abs(fact - plan))


def plan_fact_table(planned: dict, live: dict, spent: dict) -> Table:
    over = ParagraphStyle("over", NUMBER, textColor=RED)
    rows = [[bold("Категорія"), bold("План", NUMBER), bold("Факт", NUMBER), bold("Факт − план", NUMBER)]]
    for key, (name, _) in CATEGORIES.items():
        plan, fact = planned[key], spent[key]
        style = over if fact > plan else NUMBER
        rows.append(
            [p(name), sourced(plan, live[key]) if plan else p(money(plan), NUMBER), p(money(fact), NUMBER), p(difference(plan, fact), style)]
        )
    plan, fact = sum(planned.values()), sum(spent.values())
    rows.append(
        [bold("Разом"), sourced(plan, sum(live.values()), strong=True), bold(money(fact), NUMBER), bold(difference(plan, fact), NUMBER)]
    )
    return table(rows, [0.31, 0.23, 0.23, 0.23], last_bold=True)


def sum_by_category(rows, value) -> dict[str, Decimal]:
    sums = dict.fromkeys(CATEGORIES, Decimal(0))
    for row in rows:
        sums[row.category] += value(row)
    return sums


def footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(MUTE)
    canvas.drawString(16 * mm, 9 * mm, "«Реальна»: ціна з Google Flights або Google Hotels. «Тестова»: вигадані дані.")
    canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, str(document.page))
    canvas.restoreState()


def trip_pdf(trip, items: list, curve: list[dict], today: date) -> bytes:
    """items: складові плану; curve: ряди price_curve або [], якщо поїздка минула."""
    planned = sum_by_category(items, lambda item: item.total)
    spent = sum_by_category(trip.expenses, lambda expense: expense.amount)
    live = sum_by_category(items, lambda item: item.live_total)
    total = sum(planned.values())
    variant = f" ({VARIANTS[trip.plan_variant]} варіант)" if trip.plan_variant else ""

    story = [
        p(trip.title, TITLE),
        p(
            f"{trip.destination_name} · {day(trip.start_date)} – {day(trip.end_date)} · "
            f"людей: {trip.people} · звіт від {day(today)}",
            SMALL,
        ),
        p(f"План{variant}", HEADING),
        plan_table(items, total, sum(live.values()), trip.budget),
        KeepTogether([p("Бюджет за категоріями", HEADING), budget_chart(planned, live)]),
        KeepTogether(
            [p("План / факт", HEADING), plan_fact_table(planned, live, spent), Spacer(1, 10)]
            + [plan_fact_chart(planned, spent)]
            + ([] if trip.expenses else [p("Фактичних витрат ще не записано.", SMALL)])
        ),
    ]
    for i, series in enumerate(curve):
        name = item_name(series["category"], series["name"])
        points = series["points"]
        history = series["history"] if len(series["history"]) > 1 else []
        now = round(points[0]["price"])
        source = source_text(now, round(now * series["live_share"]), money)
        block = [bold(f"{name} · {series['unit']}")]
        if len(points) == 1:  # за 3 дні до поїздки й менше порівнювати нічого
            block.append(p("До поїздки замало днів, щоб порівняти дні бронювання."))
        if len(points) > 1 or history:
            block.append(price_chart(points, history))
        block.append(p(f"Забронювати зараз: ≈ {money(now)} ({source})."))
        if i == 0:
            block.insert(0, p("Прогноз ціни за днем бронювання", HEADING))
        mape = str(series["mape"]).replace(".", ",")
        details = f"Середня похибка моделі на тестових даних {mape}%."
        if series["calibrated"]:
            details += " Рівень прогнозу за реальною ціною, форма кривої з тестової історії."
        if history:
            details += (
                " Помаранчева лінія: реальна історія найдешевшого перельоту з Google "
                "Flights разом із дорогою зі Львова за тестовою ціною."
            )
        block.append(p(details, SMALL))
        story.append(KeepTogether([*block, Spacer(1, 8)]))
    if curve:
        band = "Смуга показує можливий розкид. " if any(len(s["points"]) > 1 for s in curve) else ""
        story.append(p(f"{band}Прогноз навчено на тестовій історії цін, не реальній.", SMALL))

    out = io.BytesIO()
    SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=15 * mm,
        bottomMargin=17 * mm,
        title=trip.title,
        author="Планувальник подорожей",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def safe_cell(text: str) -> str:
    """Excel виконує текст, що починається з цих знаків, як формулу."""
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def expenses_csv(expenses) -> bytes:
    """CSV для Excel з українськими налаштуваннями.

    BOM повідомляє Excel, що це UTF-8; роздільник «;» і десяткова кома
    відповідають українському формату.
    """
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Дата", "Категорія", "Опис", "Сума, грн"])
    for expense in expenses:
        writer.writerow(
            [
                day(expense.spent_on),
                CATEGORIES[expense.category][0],
                safe_cell(expense.note or ""),
                f"{expense.amount:.2f}".replace(".", ","),
            ]
        )
    return out.getvalue().encode("utf-8-sig")
