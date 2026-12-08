from src.solution import strip_tags


def test_strip_tags_cleanly():
    raw = '<div>Hello <b>World</b> &amp; AI<script>alert(1)</script><style>body{}</style></div>'
    assert strip_tags(raw) == "Hello World & AI"
    assert strip_tags("<p>One</p><p>Two</p>") == "OneTwo"
