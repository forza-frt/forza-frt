"""Текстовые отчёты для Telegram (HTML)."""
from html import escape as h

from app.services.inventory import Result
from app.services.numbers import fmt_dt, fmt_money, fmt_qty

STATUS = {"in_progress": "⏳ не завершена", "completed": "✅ завершена", "cancelled": "🚫 отменена"}


def _rows(items, currency: str, limit: int) -> list[str]:
    lines = [
        f"• {h(i.product_name)}: {fmt_qty(i.base_qty)} → {fmt_qty(i.actual_qty)} "
        f"(<b>{fmt_qty(i.difference, sign=True)}</b>, {fmt_money(i.difference_cost, currency)})"
        for i in items[:limit]
    ]
    if len(items) > limit:
        lines.append(f"…и ещё {len(items) - limit} — в Excel/PDF")
    return lines


def inventory_report(r: Result, limit: int = 10) -> str:
    inv, cur = r.inventory, r.currency
    lines = [
        f"📋 <b>Инвентаризация №{inv.number}</b> · {h(r.club_name)}",
        f"{h(inv.scope_name) if inv.scope_name else 'Полный пересчёт'} · {STATUS[inv.status]}",
        f"📅 {fmt_dt(inv.closed_at or inv.started_at, r.timezone)} · {h(r.started_by)}",
        "",
        f"Проверено: <b>{len(r.counted)}</b> из {len(r.items)}",
    ]
    if r.not_counted:
        lines.append(f"Не посчитано: {r.not_counted} (остаток не менялся)")
    lines += [
        f"✅ Совпадает: <b>{r.matched}</b>",
        f"🔻 Недостача: <b>{len(r.shortages)}</b> поз., {fmt_qty(r.shortage_qty)} ед., "
        f"<b>{fmt_money(r.shortage_cost, cur)}</b>",
        f"🔺 Излишки: <b>{len(r.surpluses)}</b> поз., {fmt_qty(r.surplus_qty)} ед., "
        f"<b>{fmt_money(r.surplus_cost, cur)}</b>",
        f"📊 Позиций с расхождением: {r.percent:.1f}%",
    ]
    if r.shortages:
        lines += ["", "<b>Недостачи</b>", *_rows(r.shortages, cur, limit)]
    if r.surpluses:
        lines += ["", "<b>Излишки</b>", *_rows(r.surpluses, cur, limit)]
    if inv.comment:
        lines += ["", f"💬 {h(inv.comment[:500])}"]
    if r.warnings:
        lines += [""] + [f"⚠️ {note}" for note in r.warnings]
    return "\n".join(lines)
