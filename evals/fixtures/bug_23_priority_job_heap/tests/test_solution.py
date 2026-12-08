from src.solution import TaskQueue


def test_priority_fifo_and_retries():
    q = TaskQueue(max_retries=2)
    q.push("low", 1)
    q.push("high1", 10)
    q.push("high2", 10)
    assert q.pop()["id"] == "high1"
    assert q.pop()["id"] == "high2"

    t = {"id": "j1", "priority": 5, "attempts": 0}
    assert q.fail(t) == "requeued"
    t2 = q.pop()
    assert q.fail(t2) == "requeued"
    t3 = q.pop()
    assert q.fail(t3) == "dead"
