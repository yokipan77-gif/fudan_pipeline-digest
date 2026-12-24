# Pipeline Digest

[中文](../README.md) · [Release](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/tag/v2.0.0) · [Download the offline example](https://github.com/yokipan77-gif/fudan_pipeline-digest/releases/download/v2.0.0/preview.html)

Turn an authorized Fudan icourse recording, media file, direct HTTPS media link, SRT, WebVTT or timestamped JSON transcript into searchable lecture notes. The CLI runs on Python 3.10+. The interface and summary prompts are in Chinese. English speech recognition is available with `--language en`.

## Try it without a GPU or API key

```bash
git clone https://github.com/yokipan77-gif/fudan_pipeline-digest.git
cd fudan_pipeline-digest
python -m src.pipeline --demo --open
python -m src.pipeline --input lecture.srt --open
```

The demo uses a fictional statistics lesson with curated notes. The first two paths require only Python. On Windows, `start.cmd` launches a Tk desktop interface. Run `install.cmd` first for media processing.

## Transcribe and summarize

Install the optional dependencies in a virtual environment. `asr` includes faster-whisper and imageio-ffmpeg. `browser` uses Playwright with an installed Chrome or Edge browser.

```bash
python -m pip install ".[asr,browser]"
fudan-digest --doctor
fudan-digest --input lecture.mp4 --language auto --model small
fudan-digest --folder lectures --device cpu --model small
```

NVIDIA users can add `python -m pip install ".[cuda]"` for CUDA 12 runtime libraries. See the [faster-whisper GPU instructions](https://github.com/SYSTRAN/faster-whisper#gpu) for Linux environment variables. Explicit `--device cuda` fails if the GPU is unusable. The default `auto` selects the available device. Weight downloads may need network access. Point `--model` at a local CTranslate2 directory and use `--local-files-only` to prevent downloads.

| Mode | Behavior |
| --- | --- |
| `extractive` | Select source sentences locally. This is the default. |
| `transcript` | Skip summarization. |
| `local` | Send text to an OpenAI-compatible loopback server, by default `http://127.0.0.1:11434/v1` with `qwen3:4b`. Check that the server itself runs locally. |
| `ai` | Send transcript text and notes to the configured cloud provider. DeepSeek reads `DEEPSEEK_API_KEY`. A custom HTTPS provider uses `DIGEST_API_KEY`. Charges may apply. |

Use `--mode local` or `--mode ai` explicitly, or edit a local copy of [config.example.json](../config.example.json) named `config.json`. Do not commit credentials.

For icourse, supply the full authorized HTTPS livingroom URL in quotes. Sign in through the separate window the tool opens. The program does not export a cookie jar. Verify access and permission to store recordings and transmit any text before processing. Arbitrary web pages, DRM and streaming playlists are unsupported.

## Review and recover

Open `summary.html` and press `/` to search the transcript. Keep the sibling audio file for time-linked playback. A `≈` time is an approximate match. Check the source before relying on model answers. The course index and batch status are in `index.html` and `batch.json`. Batch failures return a non-zero exit code.

Repeat a command to reuse matching work. `--resume DIR` continues from an existing transcript or audio track. `--render DIR` rebuilds HTML and Markdown without contacting a model. `--migrate DIR` copies a v1 lesson to a separate v2 folder.

To search across lectures, run `fudan-digest --library COURSE_DIR --open` on the parent directory of your lesson folders. The new `library.html` includes full transcripts. Keep it private. Selecting a result jumps directly to the relevant line in the original report.

See [a real Qwen3 4B run on the fictional example](showcase/qwen3-4b.md), [validation](../TEST.md), [architecture](ARCHITECTURE.md) and [security](../SECURITY.md). This is an independent project by 复旦yoki, released under the [MIT license](../LICENSE).
