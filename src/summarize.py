"""Time/length bounded map-reduce, locally anchored citations and checkpoint reuse."""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from .common import DigestError, cached, fingerprint, log, timestamp, write_json
from .config import Config, load_config
from .llm import (
    PROMPTS,
    Chat,
    validate_map,
    validate_merge,
    validate_reduce,
)
from .transcript import load_transcript


def _compact(value) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


@dataclass
class Chunk:
    start: float
    end: float
    rows: list[dict]

    @property
    def text(self) -> str:
        return _compact([{"id": i, "text": row["text"]} for i, row in enumerate(self.rows, 1)])


def _make_chunks(
    segments: list[dict], window_seconds: float = 480, max_chars: int = 4800
) -> list[Chunk]:
    """Split even a single oversized caption. Every fragment keeps its original start time."""
    chunks: list[Chunk] = []
    rows: list[dict] = []
    size = 2

    def flush():
        if rows:
            chunks.append(Chunk(rows[0]["start"], max(r["end"] for r in rows), rows.copy()))
            rows.clear()

    for seg in segments:
        remaining = seg["text"].strip()
        while remaining:
            length = min(len(remaining), max_chars - 32)
            while len(_compact(remaining[:length])) > max_chars - 32:
                length //= 2
            text, remaining = remaining[:length], remaining[length:]
            cost = 25 + len(_compact(text))
            if rows and (seg["start"] - rows[0]["start"] >= window_seconds or size + cost > max_chars):
                flush()
                size = 2
            rows.append({**seg, "text": text})
            size += cost
    flush()
    return chunks


def _features(text: str) -> set[str]:
    pieces = re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", text.lower())
    return {
        token
        for piece in pieces
        for token in (
            [piece]
            if piece.isascii() or len(piece) < 2
            else [piece[i : i + 2] for i in range(len(piece) - 1)]
        )
    }


def _align_sources(note: dict, chunk: Chunk) -> None:
    """Re-anchor literal quotes. Mark all paraphrases as suggestions."""
    features = [_features(row["text"]) for row in chunk.rows]
    methods = []
    for j, point in enumerate(note["summary_bullets"]):
        proposed = note["source_ids"][j] - 1
        phrase = point.rstrip("。.!！？?")
        exact = [i for i, row in enumerate(chunk.rows) if phrase and phrase in row["text"]]
        if exact:
            match = proposed if proposed in exact else exact[0]
            methods.append("literal")
        else:
            terms = _features(point)
            scores = [2 * len(pair & terms) / max(1, len(pair) + len(terms)) for pair in features]
            best = scores.index(max(scores))
            match = best if scores[best] > scores[proposed] + 0.15 else proposed
            methods.append("suggested")
        note["source_ids"][j] = match + 1
    note["source_methods"] = methods


def extract(chunk: Chunk) -> dict:
    """Select representative original sentences. Penalize repetition instead of inventing text."""
    features = [_features(s["text"]) for s in chunk.rows]
    counts = Counter(term for row in features for term in row)
    covered: set[str] = set()
    remaining = set(range(len(features)))
    selected = []
    for _ in range(min(4, max(1, math.ceil(len(features) / 4)))):

        def score(i):
            terms = features[i]
            useful = sum(math.log1p(counts[t]) for t in terms - covered)
            return (useful / max(len(terms), 1) ** 0.7, -i)

        best = max(remaining, key=score)
        if selected and score(best)[0] <= 0:
            break
        selected.append(best)
        covered.update(features[best])
        remaining.remove(best)
    first = chunk.rows[selected[0]]["text"]
    title = re.split(r"[。！？；.!?]", first)[0] or first
    return {
        "section_title": title[:22] + ("…" if len(title) > 22 else ""),
        "summary_bullets": [chunk.rows[i]["text"] for i in sorted(selected)],
        "source_ids": [i + 1 for i in sorted(selected)],
        "concepts": [],
        "examples": [],
        "open_questions": [],
    }


def _groups(records: list, budget: int) -> list[list]:
    groups: list[list] = []
    group: list = []
    size = 2
    for record in records:
        cost = len(_compact(record)) + 1
        if cost + 2 > budget:
            raise DigestError("单份分段笔记超过 reduce_chars，请调大该值或减小 chunk_chars。")
        if group and size + cost > budget:
            groups.append(group)
            group, size = [], 2
        group.append(record)
        size += cost
    if group:
        groups.append(group)
    return groups


def _reduce(notes: list[dict], cfg: Config, chat: Chat, directory: Path, force: bool) -> dict:
    _, merge_prompt, reduce_prompt = PROMPTS[cfg["output_language"]]
    records = [
        {key: note[key] for key in ("section_title", "summary_bullets", "concepts", "examples")}
        for note in notes
    ]
    # Limit intermediate digest size and check for progress at each level.
    level = 0
    while len(_compact(records)) > cfg["reduce_chars"]:
        groups = _groups(records, cfg["reduce_chars"])
        compressed = []
        for i, group in enumerate(groups):
            key = fingerprint([merge_prompt, cfg.endpoint, cfg.model, cfg["json_mode"], group])
            path = directory / ".checkpoints" / "reduce" / f"{level}-{i}.json"
            old = {} if force else cached(path)
            if old.get("key") == key and isinstance(old.get("digest"), str) and old["digest"]:
                compressed.append({"digest": old["digest"]})
                continue
            log(f"[总结] 合并长课 · 第 {level + 1} 层 {i + 1}/{len(groups)}")
            item = chat.generate(merge_prompt, _compact(group), validate_merge)
            write_json(path, {"key": key, **item})
            compressed.append(item)
        if len(_compact(compressed)) >= len(_compact(records)):
            raise DigestError("合并笔记未能缩短输入，请调大 reduce_chars。")
        records = compressed
        level += 1
    log("[总结] 正在生成全课提要与自测题…")
    return chat.generate(reduce_prompt, _compact(records), validate_reduce)


def _map_chunks(
    chunks: list[Chunk], cfg: Config, chat: Chat | None, directory: Path, identity: list, force: bool
) -> list[dict]:
    path = directory / "section_notes.json"
    old = [] if force else cached(path, list)
    by_key = {}
    for note in old:
        if not isinstance(note, dict) or not isinstance(note.get("_key"), str):
            continue
        body = {k: v for k, v in note.items() if k != "_checksum"}
        if note.get("_checksum") == fingerprint(body):
            by_key[note["_key"]] = note

    keys = [
        fingerprint([identity, [(r["start"], r["end"], r["text"]) for r in chunk.rows]])
        for chunk in chunks
    ]
    if chat and not force:
        for key in keys:
            if key in by_key:
                continue
            backup = cached(directory / ".checkpoints" / "notes" / f"{key}.json")
            checksum = backup.pop("_checksum", None)
            if backup.get("_key") == key and checksum == fingerprint(backup):
                by_key[key] = {**backup, "_checksum": checksum}
    notes = [by_key.get(key) for key in keys]
    missing = [i for i, note in enumerate(notes) if note is None]
    log(f"[总结] 共 {len(chunks)} 段 · 复用 {len(chunks) - len(missing)} 段")
    if not missing:
        if old != notes:
            write_json(path, notes)
        return notes

    map_prompt, _, _ = PROMPTS[cfg["output_language"]]

    def process(i: int) -> dict:
        chunk = chunks[i]
        if chat:
            note = chat.generate(map_prompt, chunk.text, lambda obj: validate_map(obj, len(chunk.rows)))
        else:
            note = extract(chunk)
        _align_sources(note, chunk)
        note["source_starts"] = [chunk.rows[j - 1]["start"] for j in note["source_ids"]]
        note.update(_key=keys[i], _chunk_start=chunk.start, _chunk_end=chunk.end)
        note["_checksum"] = fingerprint(note)
        return note

    # Only the coordinator writes. Even if one response fails, retain any completed siblings.
    workers = cfg["summary_workers"] if chat else 1
    error = None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(process, i): i for i in missing}
        try:
            for future in as_completed(futures):
                if future.cancelled():
                    continue
                index = futures[future]
                try:
                    notes[index] = future.result()
                except Exception as exc:
                    error = error or exc
                    for pending in futures:
                        pending.cancel()
                    continue
                if chat:
                    write_json(
                        directory / ".checkpoints" / "notes" / f"{keys[index]}.json", notes[index]
                    )
                    write_json(path, [note for note in notes if note is not None])
                log(f"[总结] 完成 {index + 1}/{len(chunks)} · {timestamp(chunks[index].start)}")
        finally:
            for pending in futures:
                pending.cancel()
    if error is not None:
        raise error
    if not chat:
        write_json(path, notes)
    return notes


def _study_cards(
    questions: list[dict], notes: list[dict], segments: list[dict], language: str = "zh"
) -> list[dict]:
    """Only display short answers that occur in a source line. Fall back to cloze cards."""
    cards: list[dict] = []
    seen = set()
    number = re.compile(r"(?<![\d.])\d+(?:\.\d+)?%?")
    numbers = {n for row in segments for n in number.findall(row["text"])}
    for item in questions[:10]:
        answer, question = item["answer"], item["question"]
        if (
            not question.endswith(("?", "？"))
            or len(answer) < 2
            or question in seen
            or answer in {"正确", "错误", "不对", "是的", "不是", "True", "False"}
            or not set(number.findall(question)).issubset(numbers)
        ):
            continue
        row = next((s for s in segments if answer in s["text"]), None)
        if row:
            cards.append({**item, "quote": row["text"], "start": row["start"], "kind": "excerpt"})
            seen.add(question)
        if len(cards) == 5:
            return cards

    # Preserve the exact words, units and timestamps. Do not use a generated
    # alternative answer when the model has introduced conflicting facts.
    by_start = {row["start"]: row["text"] for row in segments}
    terms = [term for n in notes for term in n["concepts"] if 2 <= len(term) <= 20]
    for note in notes:
        if len(cards) >= 3:
            break
        for start in note["source_starts"]:
            line = by_start.get(start, "")
            if not 8 <= len(line) <= 200 or any(c["quote"] == line for c in cards):
                continue
            words = [term for term in terms if term in line] + number.findall(line)
            if not words:
                clauses = re.split(r"[，。！？：；,;!?]", line)
                words = [
                    c.strip() for c in clauses[1:] if 2 <= len(c.strip()) <= min(32, len(line) * 0.7)
                ]
            if not words:
                continue
            answer = words[0]
            masked = line.replace(answer, "____", 1)
            cards.append(
                {
                    "question": f"Fill in the blank. {masked}"
                    if language == "en"
                    else f"补全原句　{masked}",
                    "answer": answer,
                    "quote": line,
                    "start": start,
                    "kind": "cloze",
                }
            )
            break
    return cards


def summarize_transcript(
    transcript_json_path: Path,
    *,
    cfg: Config | None = None,
    meta: dict | None = None,
    output_dir: Path | None = None,
    force: bool = False,
) -> dict:
    cfg = cfg or load_config()
    directory = Path(output_dir or transcript_json_path.parent)
    transcript = load_transcript(transcript_json_path)
    mode = cfg["mode"]
    ai = mode in ("ai", "local")
    language = cfg["output_language"]
    map_prompt, merge_prompt, reduce_prompt = PROMPTS[language]
    identity = [mode, 2]
    if language != "zh":
        identity.append(language)
    if ai:
        identity.extend([cfg.model, cfg.endpoint, cfg["json_mode"], map_prompt])
    transcript_id = fingerprint([transcript["segments"], transcript["duration"]])
    key = fingerprint(
        [
            identity,
            "cards-v1",
            transcript_id,
            cfg["window_seconds"],
            cfg["chunk_chars"],
            cfg["reduce_chars"],
            reduce_prompt if ai else "",
            merge_prompt if ai else "",
        ]
    )
    path = directory / "summary.json"
    old = {} if force else cached(path)
    # Changing mode or temporarily editing captions must not erase an expensive
    # prior result. Never derive a path from untrusted fields of a checkpoint.
    snapshot = directory / ".checkpoints" / "summaries" / f"{key}.json"
    restore = ai and not force and old.get("_key") != key
    if restore:
        old = cached(snapshot)
    if (
        old.get("_key") == key
        and isinstance(old.get("final"), dict)
        and "_error" not in old["final"]
        and old.get("_checksum") == fingerprint({k: v for k, v in old.items() if k != "_checksum"})
    ):
        log("[总结] 内容与设置未变，复用已有结果。")
        if restore or (meta is not None and old.get("meta") != meta):
            if meta is not None:
                old["meta"] = meta
            del old["_checksum"]
            old["_checksum"] = fingerprint(old)
            write_json(path, old)
            write_json(directory / "section_notes.json", old["section_notes"])
        return old

    chat = Chat(cfg) if ai else None
    notes = []
    final = {}
    if mode != "transcript":
        chunks = _make_chunks(transcript["segments"], cfg["window_seconds"], cfg["chunk_chars"])
        notes = _map_chunks(chunks, cfg, chat, directory, identity, force)
        if chat:
            final = _reduce(notes, cfg, chat, directory, force)
        final["self_check_questions"] = _study_cards(
            final.get("self_check_questions", []), notes, transcript["segments"], language
        )
        final["chapter_outline"] = [
            {
                "ts": timestamp(n["_chunk_start"]),
                "start": n["_chunk_start"],
                "title": n["section_title"],
                "abstract": n["summary_bullets"][0],
            }
            for n in notes
        ]
    output = {
        "schema_version": 2,
        "meta": meta or {},
        "transcript_path": transcript_json_path.name,
        "transcript_id": transcript_id,
        "mode": mode,
        "output_language": language,
        "generation": {"model": cfg.model, "requests": chat.calls, "reported_tokens": chat.tokens}
        if chat
        else {},
        "section_notes": notes,
        "final": final,
        "_key": key,
    }
    output["_checksum"] = fingerprint(output)
    if ai:
        write_json(snapshot, output)
    if mode == "transcript":
        write_json(directory / "section_notes.json", [])
    write_json(path, output)
    return output


if __name__ == "__main__":
    summarize_transcript(Path(sys.argv[1]))
