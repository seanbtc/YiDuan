from __future__ import annotations

from yiduan import review


def _add(store, **kw):
    base = {
        "question": "q", "template": "free", "ben_gua": "乾为天", "change_gua": "火天大有",
        "moving_line": 5, "moving_line_title": "九五", "source": "cli",
    }
    base.update(kw)
    return store.add(base)


def test_review_descriptive(store):
    _add(store, question="q1", template="open_timing", ai_status="ok", tendency="宜守", user_mark="yes")
    _add(store, question="q2", template="open_timing", ai_status="ok", tendency="利", user_mark="no")
    _add(store, question="q3", template="discipline", ai_status="disabled", tendency=None)
    _add(store, question="q4", template="free", ai_status="ok", tendency="宜守", repeated_of="r-old",
         notes_hit=[{"note_id": "n-1", "text": "x"}])
    data = review.build_review(store)
    assert data["total"] == 4
    assert data["by_template"] == {"open_timing": 2, "discipline": 1, "free": 1}
    assert data["by_tendency"] == {"宜守": 2, "利": 1, "未解读": 1}
    assert data["by_helpful"] == {"yes": 1, "no": 1, "未标记": 2}
    assert data["repeated"] == 1 and data["notes_hit"] == 1
    assert data["top_ben_gua"][0] == ("乾为天", 4)
    text = review.format_review(data)
    assert "复盘" in text and "共 4 条" in text and "描述统计" in text
    assert "胜率" not in text and "准确率" not in text


def test_review_empty(store):
    data = review.build_review(store, since_days=14)
    assert data["total"] == 0
    assert "暂无记录" in review.format_review(data)
