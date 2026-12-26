"""Manual GitHub counters for maintainers. Runs only when explicitly invoked."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO = "yokipan77-gif/fudan_pipeline-digest"
# Keep only known public services. Some referrers identify private sites.
SITES = {
    "github.com",
    "google",
    "google.com",
    "bing",
    "reddit.com",
    "news.ycombinator.com",
    "discuss.python.org",
    "pypi.org",
    "discord.com",
    "stackoverflow.com",
    "x.com",
    "twitter.com",
    "linkedin.com",
    "zhihu.com",
    "bilibili.com",
    "chatgpt.com",
    "huggingface.co",
}
# Filter at the CLI boundary. No issue text or account information enters the snapshot.
ISSUES = """[.[] | if has("pull_request") then "pull_requests"
    elif (.user.type == "User" and .author_association != "OWNER" and (.title | startswith("[Trial] ")))
    then "trial_reports" else "other_issues" end]"""
RELEASES = (
    "[.[] | select(.draft == false) | {tag_name, assets: [.assets[] | {id, name, download_count}]}]"
)
ISSUE_KINDS = ("trial_reports", "other_issues", "pull_requests")


def api(repo: str, suffix: str, query: str, *, pages: bool = False):
    cmd = [
        "gh",
        "api",
        "--hostname",
        "github.com",
        "--method",
        "GET",
        f"repos/{repo}{suffix}",
        "--jq",
        query,
    ]
    if pages:
        cmd.append("--paginate")
    try:
        # A stalled page invalidates the whole counter. Retry the read from page one.
        for timeout in (15, 35):
            try:
                raw = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    check=True,
                    timeout=timeout,
                ).stdout
                break
            except subprocess.TimeoutExpired:
                continue
        else:
            return None
        if not pages:
            return json.loads(raw)
        # gh emits one compact JSON array per page when stdout is piped.
        groups = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if groups and all(isinstance(group, list) for group in groups):
            return [item for group in groups for item in group]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return None


def number(value):
    return value if type(value) is int and value >= 0 else None


def counts(row):
    return {k: number(row.get(k)) for k in ("count", "uniques")}


def traffic(payload):
    if not isinstance(payload, dict):
        return None
    daily = {}
    days = payload.get("days")
    for item in days if isinstance(days, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            day = datetime.strptime(str(item.get("timestamp")), "%Y-%m-%dT00:00:00Z").date()
        except ValueError:
            continue
        daily[day.isoformat()] = counts(item)
    return {**counts(payload), "daily_utc": dict(sorted(daily.items()))}


def weeks(row):
    """Compare only complete, consecutive buckets that agree with GitHub's total."""
    daily = row.get("daily_utc", {})
    days = list(daily)
    if len(days) != 14:
        return None
    if date.fromisoformat(days[-1]) - date.fromisoformat(days[0]) != timedelta(days=13):
        return None
    totals = [item["count"] for item in daily.values()]
    if None in totals or sum(totals) != row.get("count"):
        return None
    return f"{sum(totals[:7])} → {sum(totals[7:])}"


def sources(rows):
    if not isinstance(rows, list) or any(not isinstance(item, dict) for item in rows):
        return None
    output = []
    for item in rows:
        site = str(item.get("referrer", "")).lower()
        output.append({"site": site if site in SITES else "其他（已隐藏）", **counts(item)})
    return output


def public_name(value):
    if (
        isinstance(value, str)
        and re.fullmatch(r"[\w.+-]{1,128}", value)
        and not re.search(r"(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}", value)
    ):
        return value
    return "已隐藏"


def downloads(rows):
    if not isinstance(rows, list) or any(
        not isinstance(release, dict)
        or not isinstance(release.get("assets"), list)
        or any(not isinstance(asset, dict) for asset in release["assets"])
        for release in rows
    ):
        return None
    return [
        {
            "tag": public_name(release.get("tag_name")),
            "asset": public_name(asset.get("name")),
            "id": number(asset.get("id")),
            "downloads": number(asset.get("download_count")),
        }
        for release in rows
        for asset in release["assets"]
    ]


def collect(repo):
    stats = api(repo, "", "{stargazers_count,forks_count}")
    if not isinstance(stats, dict):
        stats = {}
    issues = api(repo, "/issues?state=all&per_page=100", ISSUES, pages=True)
    assets = api(repo, "/releases?per_page=100", RELEASES, pages=True)
    data = {
        "repository": repo,
        "stars": number(stats.get("stargazers_count")),
        "forks": number(stats.get("forks_count")),
        "issues": None,
        "assets": downloads(assets),
        "top_referrers": sources(
            api(repo, "/traffic/popular/referrers", "[.[] | {referrer,count,uniques}]")
        ),
    }
    if isinstance(issues, list) and all(k in ISSUE_KINDS for k in issues):
        data["issues"] = {k: issues.count(k) for k in ISSUE_KINDS}
    for kind in ("views", "clones"):
        data[kind] = traffic(api(repo, f"/traffic/{kind}", "{count,uniques,days:." + kind + "}"))
    return data


def show(n):
    return "不可用" if n is None else str(n)


def report(data):
    issues = data["issues"] or {}
    lines = [
        f"# GitHub 进展 · `{data['repository']}`",
        "",
        f"采集时间 {data['captured_utc']}（UTC）",
        "",
        "## 近 14 天的流量",
        "",
        "| 指标 | 总次数 | 窗口内去重 | 前 7 天 → 后 7 天（次数） | API 返回的日期（UTC） |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for kind, title in (("views", "浏览"), ("clones", "完整克隆")):
        row = data[kind] or {}
        dates = list(row.get("daily_utc", {}))
        period = f"{dates[0]} 至 {dates[-1]}（{len(dates)} 天）" if dates else "不可用"
        lines.append(
            f"| {title} | {show(row.get('count'))} | {show(row.get('uniques'))} | {show(weeks(row))} | {period} |"
        )
    lines += [
        "",
        "滚动窗口可能重叠。请按日期比较新增流量，勿累加每日去重数。",
        "",
        "### GitHub 列出的主要来源",
        "",
    ]
    for row in data["top_referrers"] or []:
        lines.append(f"- {row['site']} · 浏览 {show(row['count'])} · 去重 {show(row['uniques'])}")
    if not data["top_referrers"]:
        lines.append("暂无可见来源" if data["top_referrers"] == [] else "不可用")
    lines += [
        "",
        "## 当前仓库与全部可见反馈",
        "",
        f"- Star {show(data['stars'])} · Fork {show(data['forks'])}",
        f"- `[Trial]` 试用反馈 {show(issues.get('trial_reports'))} · 其他 Issue {show(issues.get('other_issues'))} · PR {show(issues.get('pull_requests'))}",
        "",
        "含已关闭条目。试用反馈按标题前缀统计，限非仓库所有者的普通账号。请人工核对重复和实际完成情况。",
        "",
        "## 各版本附件累计下载",
        "",
    ]
    if data["assets"]:
        lines += ["| 版本 | 附件 | ID | 累计下载 |", "| --- | --- | ---: | ---: |"]
        for item in data["assets"]:
            lines.append(
                f"| `{item['tag']}` | `{item['asset']}` | {show(item['id'])} | {show(item['downloads'])} |"
            )
    else:
        lines.append("暂无已发布附件" if data["assets"] == [] else "不可用")
    lines += [
        "",
        "仅比较同一附件 ID。下载、克隆可包含自动任务与重复操作，无法据此推算用户数、安装量或留存。",
        "",
        "不可用表示缺少数据。请检查 GitHub CLI 登录、网络与仓库权限。",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=REPO)
    parser.add_argument("--out", type=Path, default=Path("output/outreach"))
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*", args.repo):
        parser.error("Expected OWNER/REPO")
    data = collect(args.repo)
    if all(v is None for k, v in data.items() if k != "repository"):
        parser.error("GitHub 数据不可用。请检查 gh auth status、网络与仓库权限。")
    now = datetime.now(timezone.utc)
    data["captured_utc"] = now.isoformat(timespec="seconds")
    stem = now.strftime("engagement-%Y%m%dT%H%M%S%fZ")
    args.out.mkdir(parents=True, exist_ok=True)
    for ext, content in (
        ("md", report(data)),
        ("json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"),
    ):
        filename = f"{stem}.{ext}"
        with (args.out / filename).open("x", encoding="utf-8") as file:
            file.write(content)
        print(filename)


if __name__ == "__main__":
    main()
