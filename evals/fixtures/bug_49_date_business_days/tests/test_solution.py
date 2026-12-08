from datetime import date
from src.solution import add_business_days


def test_add_business_days():
    # Friday 2026-01-02 -> +1 biz day = Monday 2026-01-05
    assert add_business_days(date(2026, 1, 2), 1) == date(2026, 1, 5)
    # Skip holiday Monday 2026-01-05 -> Tuesday 2026-01-06
    assert add_business_days(date(2026, 1, 2), 1, holidays={date(2026, 1, 5)}) == date(2026, 1, 6)
    # Negative business days: Monday 2026-01-05 - 1 = Friday 2026-01-02
    assert add_business_days(date(2026, 1, 5), -1) == date(2026, 1, 2)
    assert add_business_days(date(2026, 1, 5), 0) == date(2026, 1, 5)
