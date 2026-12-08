from datetime import date, timedelta


def add_business_days(start: date, days: int, holidays: set[date] | None = None) -> date:
    return start + timedelta(days=days)
