from src.solution import is_ip_allowed


def test_cidr_matching():
    rules = ["10.0.0.0/8", "192.168.1.128/25"]
    assert is_ip_allowed("10.25.4.1", rules) is True
    assert is_ip_allowed("192.168.1.200", rules) is True
    assert is_ip_allowed("192.168.1.10", rules) is False
    assert is_ip_allowed("not-an-ip", rules) is False
