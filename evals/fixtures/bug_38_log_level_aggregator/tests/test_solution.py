from src.solution import summarize_logs


def test_log_aggregation_and_threshold():
    logs = [
        "debug cache miss",
        "INFO request started",
        "warn slow query",
        "ERROR timeout",
        "",
        "MALFORMED_LINE",
    ]
    assert summarize_logs(logs, min_level="WARN") == {"WARN": 1, "ERROR": 1}
    assert summarize_logs(logs, min_level="DEBUG") == {
        "DEBUG": 1,
        "INFO": 1,
        "WARN": 1,
        "ERROR": 1,
    }
