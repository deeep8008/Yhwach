from src.solution import sort_versions


def test_sorts_numeric_semver_parts_correctly():
    raw = ["1.10.0", "1.2.0", "1.2.10", "1.2.2", "2.0.0", "0.9.1"]
    assert sort_versions(raw) == ["0.9.1", "1.2.0", "1.2.2", "1.2.10", "1.10.0", "2.0.0"]


def test_handles_v_prefix_and_two_part_versions():
    raw = ["v1.10", "v1.2.0", "1.3"]
    assert sort_versions(raw) == ["v1.2.0", "1.3", "v1.10"]
