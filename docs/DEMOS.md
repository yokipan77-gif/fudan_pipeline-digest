# Try Pipeline Digest · 试用复习笔记

[**Download the 54-second tour**](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/pipeline-digest-54s.mp4) · [English lesson](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) · [中文示例](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/preview.html) · [Share a trial · 试用反馈](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml)

**Can you find the moment when the comparison flips?** Open the English HTML file in your browser, press `/` and type `weights`. Select **08:32**. What happens to the two pass rates when both tests get equal weight? Try answering the second **Quiz** question without looking back.

![The transcript search narrows 17 passages down to five. Selecting 08:32 reveals the surrounding explanation.](assets/find-a-passage.gif)

## Four things to try

These are silent screen recordings with English captions. Each link downloads an MP4. Processing time is condensed. Playback speed and time saved while studying will vary.

| Clip | Action | What to check |
| --- | --- | --- |
| [01 · Recording to notes · 13 s](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/01-recording.mp4) | Transcribe an English speech sample on a local NVIDIA GPU. Search for `country` and select the time. | The player seeks into the local audio track. Keep `audio.opus` or `audio.wav` beside the report. |
| [02 · Find a passage · 13 s](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/02-search.mp4) | Search the [fictional lecture](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) for `weights`. Open **08:32**, then choose **Back to matches**. | The original query and five matches are still there. |
| [03 · Check local AI · 13 s](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/03-local-ai.mp4) | Open the [Qwen3 4B report](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/qwen3-4b.en.html) and follow **≈ 01:02**. | The text supports a difference in pass rates. The model’s word “significantly” needs care because the lecture gives no significance test. |
| [04 · Build a review sheet · 15 s](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/04-review.mp4) | Reveal a quiz answer, jump back to its source, then bookmark **08:32** and **07:58**. | **Saved → Export review sheet** gives you just those two passages in chronological order. |

The first clip shows a run on the [Whisper speech test fixture](https://github.com/openai/whisper/blob/main/tests/jfk.flac). The source audio is omitted. The other clips use our [fictional statistics lesson](showcase/simpsons-paradox.en.json). Compare the [model output](showcase/qwen3-4b.en.md) with the transcript. These examples contain no student recordings.

## Try it on your computer

Download and open either HTML file above. No installation or account is required. To generate the English report from source, run this in the repository with Python 3.10 or newer.

```bash
python -m src.pipeline --demo --output-language en --open
```

The [English guide](README.en.md) covers your own recordings, subtitles, local models and cross-lecture search.

## 中文试用

[下载完整演示](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/pipeline-digest-54s.mp4)，或直接用浏览器打开[中文复习页](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/preview.html)。四段录屏分别展示本机 GPU 转写、查找原话、核对本机模型的归纳，以及从自测题回到原文制作复习单。视频使用英文字幕，已省略模型等待过程，全程静音。HTML 示例只含虚构的课堂节选，回听功能可用自己的授权音视频体验。

1. 搜索「权重」，点时间读前后文，再点「返回匹配项」。
2. 点原句旁的书签，打开「收藏」导出 `review.txt`。关闭隐私窗口或移动网页前请先导出。
3. 对照[原文](../src/sample/transcript.json)和[本机 AI 笔记](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/qwen3-4b.html)，检查带 `≈` 的近似定位是否有助于核对结论。

## What happened? · 这次试用顺利吗？

[Share one observation in English or Chinese](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml). Which step helped you study, or where did you stop? If you timed a task, include a rough estimate and what you normally do. A manual report is optional. The study pages send no usage data.

[反馈一个具体步骤](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml)就够了。哪个操作有帮助，哪个地方让你停了下来？如果做过计时，可自愿写下平时的做法和这次的用时。Issue 会公开，请勿附上个人信息、真实课件、字幕、笔记、日志或密钥。

[Report a bug](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=bug.yml) · [Suggest a feature](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=feature.yml) · [Help improve the project](../CONTRIBUTING.md)
