from src.solution import AutocompleteTrie


def test_trie_suggest_ranking():
    trie = AutocompleteTrie()
    trie.insert("pytest", 5)
    trie.insert("python", 3)
    trie.insert("python", 4)  # cumulative 7
    trie.insert("pydantic", 5)
    assert trie.suggest("py", limit=3) == ["python", "pydantic", "pytest"]
    assert trie.suggest("zz", limit=3) == []
