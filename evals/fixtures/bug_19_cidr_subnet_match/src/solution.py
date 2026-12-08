def is_ip_allowed(ip: str, cidrs: list[str]) -> bool:
    for cidr in cidrs:
        prefix = cidr.split("/")[0].rsplit(".", 1)[0]
        if ip.startswith(prefix):
            return True
    return False
