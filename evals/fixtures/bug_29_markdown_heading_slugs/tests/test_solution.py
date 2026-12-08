from src.solution import generate_toc_slugs


def test_github_style_toc_slugs():
    headings = [
        "API v2 (Beta)!",
        "Setup & Usage",
        "Setup & Usage",
        "Setup & Usage",
    ]
    assert generate_toc_slugs(headings) == [
        "api-v2-beta",
        "setup-usage",
        "setup-usage-1",
        "setup-usage-2",
    ]
