from report import summarize


def test_all_passed_summary():
    assert summarize([{"passed": True}, {"passed": True}]) == {
        "total": 2,
        "passed": 2,
        "failed": 0,
    }
