from src.solution import RunningMedian


def test_running_median():
    rm = RunningMedian()
    assert rm.median() is None
    rm.add(10)
    assert rm.median() == 10.0
    rm.add(5)
    assert rm.median() == 7.5
    rm.add(20)
    assert rm.median() == 10.0
    rm.add(1)
    assert rm.median() == 7.5
