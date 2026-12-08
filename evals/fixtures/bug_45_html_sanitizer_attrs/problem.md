Fix the bug in `src/solution.py` (`strip_tags`) so `tests/test_solution.py` passes via pytest.
`<script>`/`<style>` inner text leaks and HTML entities like `&amp;`/`&lt;` are not unescaped cleanly.
