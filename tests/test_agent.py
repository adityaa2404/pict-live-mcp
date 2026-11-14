from pict_mcp.agent.graph import grade_state, rewrite_query


def test_grading_and_retry_bounds():
    assert grade_state({"hits": [{"id": "1"}, {"id": "2"}, {"id": "3"}], "attempts": 1}) == "enough"
    assert grade_state({"hits": [{"id": "1"}], "attempts": 1}) == "retry"
    assert grade_state({"hits": [], "attempts": 1, "crawled": False}) == "crawl"
    assert grade_state({"hits": [], "attempts": 3, "crawled": True}) == "give_up"


def test_query_rewrite_sequence_is_bounded():
    assert rewrite_query("backend", "system design", 1) == "backend"
    assert rewrite_query("backend", "system design", 2) == "system design"
    assert rewrite_query("backend", "system design", 3) == ""
