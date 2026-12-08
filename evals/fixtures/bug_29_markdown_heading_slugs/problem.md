Fix the bug in `src/solution.py` (`generate_toc_slugs`) so `tests/test_solution.py` passes via pytest.
Duplicate headings need `-1`, `-2` suffixes and punctuation/spaces must normalize like GitHub slugs.
