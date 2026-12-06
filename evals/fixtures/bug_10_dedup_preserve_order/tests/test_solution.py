from src.solution import dedup_preserve_order


def test_preserves_first_seen_order():
    items = ["gpt-4o", "deepseek", "gpt-4o", "claude", "deepseek", "llama"]
    assert dedup_preserve_order(items) == ["gpt-4o", "deepseek", "claude", "llama"]


def test_handles_empty_and_preserves_types():
    assert dedup_preserve_order([]) == []
    assert dedup_preserve_order([3, 1, 2, 1, 3]) == [3, 1, 2]
