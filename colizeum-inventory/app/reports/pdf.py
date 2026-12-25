"""PDF-отчёт инвентаризации (ReportLab, шрифт DejaVu Sans с кириллицей)."""
from functools import lru_cache
from html import escape as h
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.inventory import Result
from app.services.numbers import fmt_dt, fmt_money, fmt_qty

FONT_DIRS = ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF")
DARK, GREY = colors.HexColor("#1F2937"), colors.HexColor("#6B7280")
RED, GREEN = colors.HexColor("#FDE2E1"), colors.HexColor("#DDF3E4")


@lru_cache
def _fonts() -> None:
    for folder in map(Path, FONT_DIRS):
        if (folder / "DejaVuSans.ttf").exists():
            pdfmetrics.registerFont(TTFont("Body", folder / "DejaVuSans.ttf"))
            pdfmetrics.registerFont(TTFont("Bold", folder / "DejaVuSans-Bold.ttf"))
            pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold", italic="Body", boldItalic="Bold")
            return
    raise RuntimeError("Не найден шрифт DejaVu Sans: установите пакет fonts-dejavu-core")


def _style(name: str, size: float, **extra) -> ParagraphStyle:
    return ParagraphStyle(name, fontName="Body", fontSize=size, leading=size * 1.3, **extra)


def _table(r: Result, items, body: ParagraphStyle) -> Table:
    data = [["№", "Товар", "Ед.", "Расчёт", "Факт", "Разница", f"Сумма, {r.currency}"]]
    style = [
        ("FONT", (0, 0), (-1, -1), "Body", 8), ("FONT", (0, 0), (-1, 0), "Bold", 8),
        ("BACKGROUND", (0, 0), (-1, 0), DARK), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for row, i in enumerate(items, 1):
        counted = i.status == "counted"
        data.append([
            str(i.position), Paragraph(h(i.product_name), body), i.unit,
            fmt_qty(i.base_qty if counted else i.expected_qty), fmt_qty(i.actual_qty),
            fmt_qty(i.difference, sign=True) if counted else "не считали",
            fmt_money(i.difference_cost, "").strip() if counted and i.unit_cost is not None else "—",
        ])
        if i.difference:
            style.append(("BACKGROUND", (0, row), (-1, row), RED if i.difference < 0 else GREEN))
    return Table(data, colWidths=[10 * mm, 74 * mm, 12 * mm, 20 * mm, 20 * mm, 24 * mm, 26 * mm],
                 style=TableStyle(style), repeatRows=1)


def inventory_report(r: Result) -> bytes:
    _fonts()
    inv, buffer = r.inventory, BytesIO()
    title, text, small = _style("title", 17), _style("text", 9.5), _style("small", 8)
    section = _style("section", 11.5, spaceBefore=9, spaceAfter=4)
    note = _style("note", 8.5, textColor=colors.HexColor("#92400E"), spaceBefore=3)

    def footer(canvas, doc):
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(12 * mm, 8 * mm, f"Colizeum Inventory · инвентаризация №{inv.number}")
        canvas.drawRightString(A4[0] - 12 * mm, 8 * mm, f"стр. {doc.page}")

    summary = Table(
        [[Paragraph(f"<b>{h(str(value))}</b><br/><font size=7.5 color='#6B7280'>{label}</font>", text)
          for value, label in group] for group in (
            ((f"{len(r.counted)} из {len(r.items)}", "проверено позиций"), (r.matched, "совпадает"),
             (f"{r.percent:.1f}%", "позиций с расхождением")),
            ((f"{len(r.shortages)} поз. / {fmt_qty(r.shortage_qty)} ед.", "недостача"),
             (f"{len(r.surpluses)} поз. / {fmt_qty(r.surplus_qty)} ед.", "излишки"),
             (r.not_counted, "не посчитано")),
            ((fmt_money(r.shortage_cost, r.currency), "стоимость недостачи"),
             (fmt_money(r.surplus_cost, r.currency), "стоимость излишков"),
             (fmt_money(r.surplus_cost - r.shortage_cost, r.currency), "итоговая разница")))],
        colWidths=[62 * mm] * 3,
        style=TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                          ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                          ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story = [
        Paragraph(f"<b>Инвентаризация №{inv.number}</b>", title),
        Paragraph(f"{h(r.club_name)} · {h(inv.scope_name or 'полный пересчёт')}", text),
        Paragraph(f"Начата {fmt_dt(inv.started_at, r.timezone)} · закрыта {fmt_dt(inv.closed_at, r.timezone)} · "
                  f"{h(r.started_by)}", _style("meta", 8.5, textColor=GREY)),
        Spacer(1, 4 * mm), summary,
    ]
    story += [Paragraph(f"Внимание. {h(text_)}", note) for text_ in r.warnings]
    if inv.comment:
        story += [Paragraph("<b>Комментарий администратора</b>", section), Paragraph(h(inv.comment), text)]
    if r.shortages or r.surpluses:
        story += [Paragraph("<b>Расхождения</b>", section), _table(r, r.shortages + r.surpluses, small)]
    story += [Paragraph("<b>Все товары</b>", section), _table(r, r.items, small)]
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                      bottomMargin=15 * mm, title=f"Инвентаризация №{inv.number}", author="Colizeum Inventory",
                      ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
