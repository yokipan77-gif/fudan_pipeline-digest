# Pipeline Digest

[简体中文](../README.md) · [Download the example](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) · [Four short demos](DEMOS.md) · [Quick start](#quick-start) · [Releases](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases) · [MIT license](../LICENSE)

**Turn lecture recordings into searchable offline notes.** Remember the lecturer saying “equal weights” but forget where? Type the phrase, select a timestamp and replay that part of the recording. Bookmark the explanation and export a short review sheet for your next study session.

Pipeline Digest started as a study tool for Fudan University's icourse platform. **You can use your own videos, audio files or subtitles without a Fudan account.** Speech recognition runs on your computer with faster-whisper, using an NVIDIA GPU or a CPU. For AI summaries, you can run a local model or connect to a cloud service.

## Try the English example

**How can method A beat method B on both tests, yet lose overall?**

1. [Download one HTML file](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/simpsons-paradox.en.html) and open it in a browser. This fictional lesson runs offline, with no install or account. It contains [17 transcript excerpts](showcase/simpsons-paradox.en.json) and no audio.
2. Press `/` and type `weights`. You should see five matches. Select **08:32** to read the surrounding lines. Use **Back to matches** to keep searching.
3. Select the bookmark beside that passage. Open **Saved** and choose **Export review sheet** to get a text file with just the passages you picked.
4. Try the second question under **Quiz**. Reveal the answer and select its timestamp to check it against the transcript.

[![Searching the transcript and opening a match in context](assets/find-a-passage.gif)](DEMOS.md)

[Still image of the five results](assets/readme-en.png) · [Download the 54-second tour](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/pipeline-digest-54s.mp4)

[Did you find the answer? Tell us where you got stuck or what you would use again.](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml) A sentence is enough. Feedback is public, so please use the fictional lesson.

<details>
<summary>Why does the comparison flip?</summary>

In group A, 100 of 110 students took the harder test. In group B, 100 of 110 took the easier one. That difference gives B a higher overall pass rate, even though A leads on each test. With a 50/50 mix, the pass rates are 60% for A and 50% for B. This is Simpson's paradox.

</details>

**Language settings.** Use `--language en` for English speech or `--language auto` for detection. Use `--output-language en` for English reports, AI instructions, the batch index and cross-lecture search. Both options default to Chinese. Original speech, captions, excerpts and quoted answers keep their original language. The desktop controls, terminal messages and some error details are in Chinese.

## Quick start

### Start with a transcript

Python 3.10+ is enough for this example. It runs offline after cloning, with no extra packages, model downloads or API keys.

```bash
git clone https://github.com/yokipan77-gif/fudan_pipeline-digest.git
cd fudan_pipeline-digest
python -m src.pipeline --demo --output-language en --open
```

For your own SRT or WebVTT captions, run `python -m src.pipeline --input lecture.srt --output-language en --open`. The [English example](showcase/simpsons-paradox.en.json) is also valid input.

### Transcribe a recording

From the repository root, run `python -m venv .venv` to create a virtual environment. Python 3.12 is recommended. Activate the environment with the command for your shell.

| Shell | Activation command |
| --- | --- |
| macOS or Linux (Bash or Zsh) | `source .venv/bin/activate` |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |

Install the speech recognition tools, check your setup, then replace `lecture.mp4` with your recording.

```bash
python -m pip install ".[asr]"
fudan-digest --doctor
fudan-digest --input "lecture.mp4" --language en --output-language en --model small --open
```

The first run may download model weights. To work offline, point `--model` at a local CTranslate2 model directory and add `--local-files-only`. For NVIDIA acceleration, see the [faster-whisper GPU setup](https://github.com/SYSTRAN/faster-whisper#gpu). The optional `.[cuda]` extra installs the CUDA 12 cuBLAS and cuDNN 9 libraries.

**Windows desktop.** With Python and Tk installed, run `install.cmd` for media support, then double-click `start.cmd`. You can open `start.cmd` directly for subtitles.

## Choose a summary mode

| Mode | What you get | Where the text goes |
| --- | --- | --- |
| `extractive` (default) | Original passages with timestamps and, where possible, fill-in-the-blank questions | Stays on your computer |
| `transcript` | Searchable transcript and subtitles | Stays on your computer |
| `local` | AI summaries, concepts and review questions | A model service on your computer |
| `ai` | AI notes from DeepSeek or a compatible provider | The configured cloud service, which may charge for requests |

To try a local model, start an OpenAI-compatible service. The defaults match an Ollama server at `http://127.0.0.1:11434/v1` with `qwen3:4b` installed. Check whether your service forwards requests elsewhere.

```bash
fudan-digest --input docs/showcase/simpsons-paradox.en.json --mode local --output-language en --llm-model qwen3:4b --open
```

For cloud summaries, set `DEEPSEEK_API_KEY` for DeepSeek or `DIGEST_API_KEY` for a custom HTTPS provider. Copy [config.example.json](../config.example.json) to `config.json` to change models or endpoints. Cloud mode sends transcript text and section notes. Verify that you have permission to share that content.

<details>
<summary>How do AI notes link back to the lecture?</summary>

The model identifies the sentences that support each point. Pipeline Digest looks up their timestamps in the transcript. A `≈` marks a suggested match for a paraphrase. Check important claims against the recording.

[Open the actual Qwen3 4B report](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.1.0/qwen3-4b.en.html) or [read it on GitHub](showcase/qwen3-4b.en.md). At **≈ 01:02** the model describes B’s pass rate as “significantly higher.” The lecturer provided percentages, with no statistical test. The difference is visible in the example. Statistical significance has not been established.

This run used the same fictional transcript with `window_seconds` set to `160`. The four section requests and one final request used a local llama.cpp service running Qwen3 4B Q4_K_M with reasoning disabled. [Inspect the saved output](showcase/qwen3-4b.en.json). Model versions and settings can change the result.

</details>

## Review a whole course

- **Batch processing.** Run `fudan-digest --folder "lectures" --language en --output-language en --model small` to process a folder of recordings or subtitles. Open `index.html` for the results.
- **Cross-lecture search.** Run `fudan-digest --library "COURSE_DIR" --output-language en --open` on the folder containing the lesson directories. Select a result to jump to the matching line.
- **Resume interrupted work.** Repeat the same command to reuse completed steps. Use `--resume "LESSON_DIR" --mode extractive --output-language en` to continue from an existing transcript or audio file, or `--render "LESSON_DIR"` to rebuild the report after editing the notes. Choose the same mode as before to reuse its work. Rendering and migration keep the existing note language. Use `--migrate "V1_LESSON_DIR"` to copy older notes into a new folder.
- **Keep your files.** Open `summary.html` in a browser. Keep `audio.opus` or `audio.wav` beside it for playback. The output folder also contains Markdown, plain text, SRT, WebVTT and JSON.

Bookmarks and quiz progress live in browser storage where available. They can disappear if you move the HTML file, switch browsers or use private mode. **Export review sheet** saves a separate `review.txt` in chronological order.

## Online recordings and privacy

For an authorized Fudan icourse replay, install `python -m pip install ".[asr,browser]"` and pass the full playback page URL in quotes to `fudan-digest`. Sign in through the separate browser window. For other sites, `--url` accepts direct HTTPS media files. Ordinary webpages, streaming playlists and DRM-protected media are unsupported.

Only process material you have permission to download and transcribe. Lesson reports and `library.html` contain full transcripts. Keep them private and use fictional examples when [reporting an issue](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new/choose).

## Get involved

[Share a trial](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=trial.yml) · [Report a bug](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=bug.yml) · [Suggest an improvement](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new?template=feature.yml) · [Find a small contribution](../CONTRIBUTING.md)

The reports contain no analytics. Maintainers can take [manual GitHub snapshots](ENGAGEMENT.md) to compare aggregate visits, release downloads and voluntary reports.

Pipeline Digest is an independent open-source project by **复旦yoki**. It is unaffiliated with Fudan University.

Further reading in Chinese · [Tests and limitations](../TEST.md) · [Architecture](ARCHITECTURE.md) · [Upgrade from v1](MIGRATION.md) · [Privacy](../SECURITY.md)
