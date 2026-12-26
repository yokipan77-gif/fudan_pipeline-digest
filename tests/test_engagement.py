"""No GitHub credentials, network, or real reports."""

import json
import subprocess

import pytest

from scripts import engagement as stats


def test_snapshot_keeps_only_aggregates(monkeypatch, tmp_path):
    def run(cmd, **opts):
        assert cmd[:6] == ["gh", "api", "--hostname", "github.com", "--method", "GET"]
        assert cmd[7] == "--jq" and opts["check"]
        assert opts["stderr"] == subprocess.DEVNULL
        path = cmd[6].removeprefix("repos/" + stats.REPO)
        if path.startswith("/issues?"):
            assert "--paginate" in cmd and "state=all" in path and "[Trial] " in cmd[8]
            # Two pages of categories, never issue bodies or account details.
            raw = '["trial_reports","pull_requests"]\n["other_issues","other_issues"]\n'
        elif path.startswith("/releases?"):
            assert "--paginate" in cmd and "draft == false" in cmd[8]
            raw = "\n".join(
                json.dumps(
                    [
                        {
                            "tag_name": f"v{i}",
                            "assets": [
                                {
                                    "id": i,
                                    "name": "demo.html",
                                    "download_count": i - 1,
                                    "body": "PRIVATE",
                                }
                            ],
                        }
                    ]
                )
                for i in (1, 2)
            )
        elif path.endswith("referrers"):
            raw = '[{"referrer":"github.com","count":2},{"referrer":"PRIVATE/path?query","count":1}]'
        elif path.endswith("views"):
            raw = '{"count":2,"uniques":1,"days":[{"timestamp":"2026-01-01T00:00:00Z","count":2}]}'
        elif path.endswith("clones"):
            raise subprocess.CalledProcessError(1, cmd, stderr="PRIVATE")
        else:
            assert path == ""
            raw = '{"stargazers_count":1,"forks_count":0,"owner":"PRIVATE"}'
        return subprocess.CompletedProcess(cmd, 0, raw.encode())

    monkeypatch.setattr(stats.subprocess, "run", run)
    stats.main(["--out", str(tmp_path)])
    (path,) = tmp_path.glob("engagement-*.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    md = path.with_suffix(".md").read_text(encoding="utf-8")
    assert data["issues"] == {"trial_reports": 1, "other_issues": 2, "pull_requests": 1}
    assert [row["downloads"] for row in data["assets"]] == [0, 1]
    assert data["forks"] == 0 and data["clones"] is None
    assert data["views"]["uniques"] == 1
    assert "不可用" in md and "github.com" in md
    assert "PRIVATE" not in md + json.dumps(data)


def test_weeks_require_complete_window():
    days = [{"timestamp": f"2026-01-{i:02d}T00:00:00Z", "count": i, "uniques": 1} for i in range(1, 15)]

    def compare(n):
        return stats.weeks(stats.traffic({"count": n, "days": days}))

    assert compare(105) == "28 → 77"
    assert compare(104) is None
    days[0]["timestamp"] = "2025-12-31T00:00:00Z"
    assert compare(105) is None
    days.pop()
    assert compare(91) is None


@pytest.mark.parametrize("raw", [b"", b"{", b"[]\nnot another page", b"null"])
def test_incomplete_pages_are_unavailable(monkeypatch, raw):
    monkeypatch.setattr(
        stats.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess([], 0, raw)
    )
    assert stats.api("owner/project", "/issues", stats.ISSUES, pages=True) is None


def test_timeout_retries_all_pages_without_partial_counts(monkeypatch):
    timeouts = []

    def run(cmd, **opts):
        timeouts.append(opts["timeout"])
        if len(timeouts) == 1:
            raise subprocess.TimeoutExpired(cmd, opts["timeout"], output=b'["not counted"]')
        return subprocess.CompletedProcess(cmd, 0, b'["trial_reports"]')

    monkeypatch.setattr(stats.subprocess, "run", run)
    assert stats.api("owner/project", "/issues", stats.ISSUES, pages=True) == ["trial_reports"]
    assert len(timeouts) == 2


def test_cli_missing_and_invalid_target(monkeypatch, tmp_path, capsys):
    def missing(*args, **kwargs):
        raise FileNotFoundError("PRIVATE")

    monkeypatch.setattr(stats.subprocess, "run", missing)
    with pytest.raises(SystemExit):
        stats.main(["--out", str(tmp_path)])
    assert "PRIVATE" not in capsys.readouterr().err
    monkeypatch.setattr(stats, "collect", lambda repo: pytest.fail("invalid repo reached API"))
    with pytest.raises(SystemExit):
        stats.main(["--repo", "../issues?foo", "--out", str(tmp_path)])
    assert not list(tmp_path.iterdir())


def test_missing_counters_and_unsafe_names():
    assert stats.counts({"count": -1, "uniques": True}) == {"count": None, "uniques": None}
    assert stats.downloads([{}]) is None
    assert stats.public_name("user/files") == "已隐藏"
    assert stats.public_name("ghp_" + "x" * 30) == "已隐藏"
    assert stats.public_name("sample.html") == "sample.html"
