"""Checkout of the invented shop Halden Goods."""
from datetime import date, timedelta

GRACE = {"7": 16}      # zone 7: the islands


# rule: RET-2101
def last_day(delivered: date, zone: str) -> date:
    return delivered + timedelta(days=GRACE.get(zone, 14))


def may_send_back(delivered: date, zone: str, today: date) -> bool:
    return today <= last_day(delivered, zone)


# rule: PRI-0310
def surcharge(basket_cents: int, month: int) -> int:
    if month == 8:
        return 0
    return 490 if basket_cents < 4000 else 0


def label(name: str, zone: str) -> str:
    return f"{name.upper()} / {zone}"
