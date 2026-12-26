# GitHub 进展记录 · Maintainer guide

Pipeline Digest 的复习页不会回传浏览、搜索或答题行为。维护者可以从源码目录单独运行此工具，记录公开反馈和有权查看的 GitHub 指标。它不随笔记处理启动，不发帖，不安排定时任务。

**For maintainers.** Run the command below from the checkout with Python 3.10+ and an authenticated [GitHub CLI](https://cli.github.com/). It requests aggregate statistics from GitHub and writes private snapshots locally. The notebook itself sends no analytics.

```bash
python -m scripts.engagement
```

默认读取 `yokipan77-gif/fudan_pipeline-digest`。可用 `--repo OWNER/REPO` 指定其他仓库，`--out PATH` 更换目录。默认输出 `output/outreach/engagement-<UTC>.md` 和同名 JSON，Git 已忽略此目录。报告供本地复盘，使用其他目录时也请避免提交原始快照。

工具使用 `gh api` 的 GET 请求。GitHub 流量数据通常需要仓库推送权限，细粒度令牌还需仓库管理信息的读取权限。缺少某项数据时报告显示“不可用”，JSON 计数为 `null`。全部接口失败时工具会退出，不生成空报告。先检查 `gh auth status`、网络和权限，无需向他人提供令牌。详见 [GitHub 流量接口](https://docs.github.com/en/rest/metrics/traffic)。

## 区分几种统计口径

| 指标 | 建议读法 |
| --- | --- |
| 浏览与完整克隆 | GitHub 提供过去 14 天的 UTC 数据。仅当返回连续 14 天、每天都有次数且与总数一致时，报告才并列前后各 7 天的次数。去重值只采用 GitHub 给出的整段统计。 |
| 主要来源 | GitHub 只列出部分来源，更新可能晚于浏览量。仅显示已知公共站点，隐藏其他名称。详见 [GitHub 流量图说明](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/viewing-traffic-to-a-repository)。 |
| Star、Fork | 记录采集时的仓库数值。比较两次快照可以看到净变化。 |
| 发布附件 | 按 [GitHub Releases](https://docs.github.com/en/rest/releases/releases) 列出非草稿版本的各附件累计下载。仅比较相同附件 ID 的两次读数。换版、重新上传或计数下降时重新建立基线。 |
| 主动反馈 | 在全部可见的打开及已关闭条目中，先按 [GitHub Issues 接口](https://docs.github.com/en/rest/issues/issues) 的 `pull_request` 字段分出 PR。再对账号类型为 `User`、仓库关系非 `OWNER`、标题以 `[Trial] ` 开头的 Issue 计数。剩余条目归到其他 Issue。 |

快照不保存账户资料、Issue 正文、标题、URL、来源路径或认证信息。试用反馈按条目计数，标题变动会影响结果。请人工查看用户是否完成任务并排除重复报告。下载和克隆可包含维护者测试、自动化和重复操作，无法据此判断安装成功、独立用户或留存。

## 每周复盘

1. 发布或分享前留一次快照。事先确认受众、范围和社区规则，征得必要许可。每次只问一个可验证的问题，例如“搜索 `weights` 后，能否在 `08:32` 找到两组通过率？”。
2. 用本地表格记录 UTC 日期、社区、版本、演示任务、有效讨论数、自报成功与受阻数、重复出现的问题和下一步。只记汇总，未知留空。无需保存姓名、私信或教学材料。
3. 每周固定时间再运行一次。查看互不重叠日期的浏览和克隆次数、同一附件的下载增量，以及新增反馈和贡献。滚动窗口有重叠，禁止把多次快照或每日去重值相加。来源可能缺失，避免把访客变化直接归因于某次分享。
4. 选一个反复出现的阻碍，用虚构课程复现。修复后在相同任务上重新确认。若无人回复，记录“尚无反馈”，保留待验证的问题。

可将结论压缩为一行，标明日期、分享范围、观察到的试用结果、最大障碍和下次验证计划。若需要量化节省的时间，请收集自愿报告的同类复习任务耗时和样本数。演示视频时长不能用作性能数据。
