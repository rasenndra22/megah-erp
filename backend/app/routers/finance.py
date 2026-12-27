from datetime import date, datetime, time, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from ..deps import Db
from ..models import Account, Journal, JournalItem

router = APIRouter(prefix="/api/finance", tags=["Record to Report"])


@router.get("/journals")
def journals(s: Db):
    rows = s.scalars(select(Journal).order_by(Journal.posted_at.desc(), Journal.id.desc()).limit(150))
    return [{"id": j.id, "number": j.number, "posted_at": j.posted_at, "area": j.business_area,
             "ref": j.ref_number, "description": j.description,
             "items": [{"account": i.account_code, "name": i.account.name, "debit": float(i.debit),
                        "credit": float(i.credit)} for i in j.items]} for j in rows]


@router.get("/statements")
def statements(s: Db, start: date | None = None, end: date | None = None):
    """Laba rugi untuk rentang tanggal, neraca per tanggal akhir."""
    def totals(since: date | None) -> dict[str, float]:
        query = select(JournalItem.account_code, func.sum(JournalItem.debit), func.sum(JournalItem.credit)).join(Journal)
        if since:
            query = query.where(Journal.posted_at >= datetime.combine(since, time()))
        if end:
            query = query.where(Journal.posted_at < datetime.combine(end + timedelta(days=1), time()))
        return {code: float(d - c) for code, d, c in s.execute(query.group_by(JournalItem.account_code))}

    accounts = s.scalars(select(Account).order_by(Account.code)).all()
    period, balance = totals(start), totals(None)

    def rows(kind: str, source: dict, sign: int) -> list[dict]:
        return [{"code": a.code, "name": a.name, "amount": sign * source.get(a.code, 0.0) or 0.0}
                for a in accounts if a.account_type == kind]

    def total(items: list[dict]) -> float:
        return sum(x["amount"] for x in items)

    revenue, expense = rows("PENDAPATAN", period, -1), rows("BEBAN", period, 1)
    earned = total(rows("PENDAPATAN", balance, -1)) - total(rows("BEBAN", balance, 1))
    assets, liabilities = rows("ASET", balance, 1), rows("LIABILITAS", balance, -1)
    equity = rows("EKUITAS", balance, -1) + [{"code": "", "name": "Laba berjalan", "amount": earned}]
    return {"revenue": revenue, "expense": expense, "profit": total(revenue) - total(expense),
            "assets": assets, "liabilities": liabilities, "equity": equity,
            "total_assets": total(assets), "total_liabilities_equity": total(liabilities) + total(equity)}
