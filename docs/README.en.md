# Pipeline Digest

[简体中文](../README.md) · [English example](#try-the-english-example) · [Quick start](#quick-start) · [Releases](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases) · [MIT license](../LICENSE)

**Turn a lecture recording into searchable offline notes.** Find a phrase, click its timestamp and listen to the explanation in context. You can also search across a whole course, export Markdown and subtitles, or quiz yourself on the material.

Pipeline Digest started as a study tool for Fudan University's icourse platform. **You can use your own videos, audio files or subtitles without a Fudan account.** Speech recognition runs on your computer with faster-whisper, using an NVIDIA GPU or a CPU. For AI summaries, you can run a local model or connect to a cloud service.

## Try the English example

**How can method A beat method B on both tests, yet lose overall?**

In this [fictional statistics lecture](showcase/simpsons-paradox.en.json), searching for `weights` finds five passages. At **06:21**, the lecturer explains why the comparison flips. At **08:32**, giving both tests equal weight changes the result again.

![Pipeline Digest showing five matches for “weights” in an English lecture on Simpson’s paradox. The selected passage at 08:32 compares pass rates of 60% and 50%.](assets/readme-en.png)

1. [Download the repository ZIP](https://github.com/yokipan77-gif/fudan_pipeline-digest/archive/refs/heads/main.zip) and unzip it. No installation is required.
2. Open `docs/showcase/simpsons-paradox.en.html` in a browser.
3. Press `/`, type `weights` and click `08:32`. Press `Esc` to clear the search.

The example uses a transcript only. Reports made from recordings also let you play the audio.

<details>
<summary>Why does the comparison flip?</summary>

In group A, 100 of 110 students took the harder test. In group B, 100 of 110 took the easier one. That difference gives B a higher overall pass rate, even though A leads on each test. With a 50/50 mix, the pass rates are 60% for A and 50% for B. This is Simpson's paradox.

</details>

**Language support in v2.0.0.** Use `--language en` for English speech or `--language auto` for detection. The default extractive mode keeps the original wording. The interface and AI summary prompts are in Chinese. The three report tabs are `笔记` (Notes), `逐字稿` (Transcript) and `自测` (Quiz).

## Quick start

### Start with a transcript

Python 3.10+ is enough for this example. It runs offline after cloning, with no extra packages, model downloads or API keys.

```bash
git clone https://github.com/yokipan77-gif/fudan_pipeline-digest.git
cd fudan_pipeline-digest
python -m src.pipeline --input docs/showcase/simpsons-paradox.en.json --mode extractive --title "Simpson's paradox" --open
```

To use your own captions, replace the JSON file with an SRT or WebVTT file and set your own title.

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
fudan-digest --input "lecture.mp4" --language en --model small --open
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
fudan-digest --input docs/showcase/simpsons-paradox.en.json --mode local --llm-model qwen3:4b --open
```

For cloud summaries, set `DEEPSEEK_API_KEY` for DeepSeek or `DIGEST_API_KEY` for a custom HTTPS provider. Copy [config.example.json](../config.example.json) to `config.json` to change models or endpoints. Cloud mode sends transcript text and section notes. Verify that you have permission to share that content.

<details>
<summary>How do AI notes link back to the lecture?</summary>

The model identifies the sentences that support each point. Pipeline Digest looks up their timestamps in the transcript. A `≈` marks a suggested match for a paraphrase. Check important claims against the recording.

For example, here is an English translation of a note from [a real Qwen3 4B run](showcase/qwen3-4b.md) on the [original Chinese transcript](../src/sample/transcript.json).

> **≈ 10:02** The results within each group alone cannot establish which study method improves performance. Students' prior knowledge and their own choices may still affect the outcome.

</details>

## Review a whole course

- **Batch processing.** Run `fudan-digest --folder "lectures" --language en --model small` to process a folder of recordings or subtitles. Open `index.html` for the results.
- **Cross-lecture search.** Run `fudan-digest --library "COURSE_DIR" --open` on the folder containing the lesson directories. Select a result to jump to the matching line.
- **Resume interrupted work.** Repeat the same command to reuse completed steps. Use `--resume "LESSON_DIR"` to continue from an existing transcript or audio file, or `--render "LESSON_DIR"` to rebuild the report after editing the notes. Use `--migrate "V1_LESSON_DIR"` to copy older notes into a new folder.
- **Keep your files.** Open `summary.html` in a browser. Keep `audio.opus` or `audio.wav` beside it for playback. The output folder also contains Markdown, plain text, SRT, WebVTT and JSON.

## Online recordings and privacy

For an authorized Fudan icourse replay, install `python -m pip install ".[asr,browser]"` and pass the full playback page URL in quotes to `fudan-digest`. Sign in through the separate browser window. For other sites, `--url` accepts direct HTTPS media files. Ordinary webpages, streaming playlists and DRM-protected media are unsupported.

Only process material you have permission to download and transcribe. Lesson reports and `library.html` contain full transcripts. Keep them private and use fictional examples when [reporting an issue](https://github.com/yokipan77-gif/fudan_pipeline-digest/issues/new/choose).

Pipeline Digest is an independent open-source project by **复旦yoki**. It is unaffiliated with Fudan University.

Further reading in Chinese · [Tests and limitations](../TEST.md) · [Architecture](ARCHITECTURE.md) · [Upgrade from v1](MIGRATION.md) · [Privacy](../SECURITY.md)
