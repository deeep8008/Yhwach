from src.solution import satisfies_spec


def test_version_constraints():
    assert satisfies_spec("1.5.2", ">=1.2.0,<2.0.0") is True
    assert satisfies_spec("2.0.0", ">=1.2.0,<2.0.0") is False
    assert satisfies_spec("1.4.9", "~=1.4.2") is True
    assert satisfies_spec("1.5.0", "~=1.4.2") is False
    assert satisfies_spec("1.2.3", "==1.2.3,!=1.2.4") is True
    assert satisfies_spec("1.2.4", ">=1.2.0,!=1.2.4") is False
