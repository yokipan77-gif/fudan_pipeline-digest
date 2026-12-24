from pathlib import Path

import pytest

from src.common import write_json


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Never inherit a contributor's config, output paths or credentials."""
    monkeypatch.chdir(tmp_path)
    for name in ("DEEPSEEK_API_KEY", "DIGEST_API_KEY", "DIGEST_LOCAL_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def sample():
    return Path(__file__).resolve().parents[1] / "src" / "sample"


@pytest.fixture
def transcript(tmp_path):
    path = tmp_path / "transcript.json"
    write_json(
        path,
        {
            "duration": 1000,
            "segments": [
                {"start": 0, "end": 2, "text": "A 组有 100 人，其中 30 人做基础题。"},
                {"start": 30, "end": 35, "text": "总通过率是各层通过率的加权平均。"},
                {"start": 490, "end": 501, "text": "第二部分。比较前应该先固定权重。"},
                {"start": 980, "end": 999, "text": "第三部分。注意不能推出因果关系。"},
            ],
        },
    )
    return path
