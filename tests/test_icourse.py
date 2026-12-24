import contextlib

import pytest

from src import icourse_api, pipeline
from src.common import DigestError
from src.config import Config


@pytest.mark.parametrize(
    "s",
    [
        "http://icourse.fudan.edu.cn/livingroom?course_id=1&sub_id=2",
        "https://icourse.fudan.edu.cn.evil.test/livingroom?course_id=1&sub_id=2",
        "https://icourse.fudan.edu.cn@else.test/livingroom?course_id=1&sub_id=2",
        "https://icourse.fudan.edu.cn/livingroom?course_id=1",
        "https://icourse.fudan.edu.cn/livingroom?course_id=1&sub_id=2&sub_id=3",
        "https://icourse.fudan.edu.cn/livingroom?course_id=1&sub_id=../..",
        "https://icourse.fudan.edu.cn/livingroom?course_id=1&sub_id=",
    ],
)
def test_exact_url(s):
    with pytest.raises(DigestError):
        icourse_api.parse_livingroom_url(s)


def test_parse_url_drops_unknown_fields():
    url = icourse_api.livingroom_url("f1", "s2", "333") + "&uuid=discard"
    assert icourse_api.parse_livingroom_url(url) == {
        "course_id": "f1",
        "sub_id": "s2",
        "tenant_code": "333",
    }


def test_catalogue():
    items = icourse_api.catalogue_items(
        {
            "result": {
                "data": [
                    {"sub_id": 1, "title": "One", "status": 6},
                    {"sub_id": 1, "title": "Two", "status": "6"},
                    {"sub_id": 2, "sub_title": "Two", "sub_status": "2"},
                    {"title": "missing"},
                ]
            }
        }
    )
    assert items == [
        {"sub_id": "1", "status": "6", "title": "One"},
        {"sub_id": "2", "title": "Two", "status": "2"},
    ]


def test_course_filters_and_limits(monkeypatch, tmp_path):
    class Campus:
        def catalogue(self, course):
            return [
                {"sub_id": str(i), "status": status, "title": "同名"}
                for i, status in enumerate(["2", "6", "6", "6"])
            ]

    @contextlib.contextmanager
    def connect(*a):
        yield Campus()

    selected = []

    def batch(runner, root, jobs):
        selected.extend(item[0] for item in jobs)
        return root / "index.html", 0

    monkeypatch.setattr(icourse_api, "connect", connect)
    monkeypatch.setattr(pipeline, "run_batch", batch)
    args = ["--course-id", "123", "--output-dir", str(tmp_path)]
    assert pipeline.main([*args, "--list"]) == 0
    assert not selected
    assert pipeline.main([*args, "--all", "--limit", "2"]) == 0
    assert [item.sub for item in selected] == ["1", "2"]
    assert selected[0].directory(tmp_path) != selected[1].directory(tmp_path)


def test_mismatched_metadata(monkeypatch):
    browser = icourse_api.ICourse(None, Config())
    monkeypatch.setattr(browser, "_open", lambda *a: {"sub_id": "1234"})
    with pytest.raises(DigestError, match="不匹配"):
        browser.metadata("1", "123")
