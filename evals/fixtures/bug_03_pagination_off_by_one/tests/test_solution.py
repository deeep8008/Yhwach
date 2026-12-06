import pytest
from src.solution import paginate


def test_first_and_middle_pages():
    data = [1, 2, 3, 4, 5]
    p1 = paginate(data, page=1, per_page=2)
    assert p1 == {"items": [1, 2], "page": 1, "total": 5, "has_next": True}
    p3 = paginate(data, page=3, per_page=2)
    assert p3 == {"items": [5], "page": 3, "total": 5, "has_next": False}


def test_exact_multiple_boundary_has_next_false():
    data = [10, 20, 30, 40]
    p2 = paginate(data, page=2, per_page=2)
    assert p2 == {"items": [30, 40], "page": 2, "total": 4, "has_next": False}


def test_invalid_page_raises():
    with pytest.raises(ValueError):
        paginate([1], page=0, per_page=2)
