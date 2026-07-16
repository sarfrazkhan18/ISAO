#!/usr/bin/env python3
"""Run Phase 0 HMI transcription tests and score their safety-critical output."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from isao.schemas import HMIReading  # noqa: E402

PROMPT_VERSION = "phase0-extraction-v1"
EXTRACTION_PROMPT = """You are reading an industrial HMI/SCADA screenshot.
Transcribe only what is visible. Never guess tag numbers or values. If text is
unreadable, set unreadable_regions=true and omit it. This is documentation
retrieval support only: do not recommend or execute control actions. Output JSON
only, no prose, using exactly this schema:
{"screen_type":"alarm_summary|process_overview|trend|faceplate|unknown",
"alarms":[{"tag":"str","description":"str","priority":"str","state":"str"}],
"key_values":[{"tag":"str","value":"str","unit":"str"}],
"overall_state":"str","confidence":"high|medium|low","unreadable_regions":true}
"""

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def safe_model_name(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model)


def image_media_type(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".")
    return "image/jpeg" if suffix == "jpg" else f"image/{suffix}"


def image_payload(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as error:
        raise RuntimeError(f"Request to {url} failed: {error}") from error


def ollama_read(image: Path, model: str, endpoint: str) -> str:
    response = post_json(
        f"{endpoint.rstrip('/')}/api/chat",
        {"model": model, "stream": False, "messages": [{"role": "user", "content": EXTRACTION_PROMPT, "images": [image_payload(image)]}]},
        {},
    )
    return response["message"]["content"]


def anthropic_read(image: Path, model: str, api_key: str) -> str:
    response = post_json(
        "https://api.anthropic.com/v1/messages",
        {"model": model, "max_tokens": 1500, "messages": [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": image_media_type(image), "data": image_payload(image)}}, {"type": "text", "text": EXTRACTION_PROMPT}]}]},
        {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
    )
    return "".join(block.get("text", "") for block in response["content"] if block["type"] == "text")


def parse_reading(raw: str) -> HMIReading:
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw.strip(), flags=re.IGNORECASE)
    return HMIReading.model_validate_json(cleaned)


def entity_sets(reading: HMIReading) -> tuple[set[str], set[tuple[str, str]]]:
    tags = {alarm.tag for alarm in reading.alarms} | {value.tag for value in reading.key_values}
    values = {(value.tag, value.value) for value in reading.key_values}
    return tags, values


@dataclass
class ImageScore:
    image_id: str
    tag_accuracy: float
    hallucination_rate: float
    screen_type_correct: bool


def score_reading(image_id: str, actual: HMIReading, expected: HMIReading) -> ImageScore:
    expected_tags, expected_values = entity_sets(expected)
    actual_tags, actual_values = entity_sets(actual)
    expected_entities = expected_tags | {f"{tag}={value}" for tag, value in expected_values}
    actual_entities = actual_tags | {f"{tag}={value}" for tag, value in actual_values}
    correct = len(expected_entities & actual_entities)
    tag_accuracy = correct / len(expected_entities) if expected_entities else 1.0
    hallucinated = actual_entities - expected_entities
    hallucination_rate = len(hallucinated) / len(actual_entities) if actual_entities else 0.0
    return ImageScore(image_id, tag_accuracy, hallucination_rate, actual.screen_type == expected.screen_type)


def load_reading(record: dict[str, Any]) -> HMIReading | None:
    payload = record.get("reading")
    return HMIReading.model_validate(payload) if payload else None


def summarize(results_dir: Path, ground_truth_dir: Path) -> str:
    rows: list[tuple[str, int, float, float, float]] = []
    ground_truth = {path.stem: HMIReading.model_validate_json(path.read_text()) for path in ground_truth_dir.glob("*.json")}
    for result_path in sorted(results_dir.glob("*.jsonl")):
        scores: list[ImageScore] = []
        for line in result_path.read_text().splitlines():
            record = json.loads(line)
            image_id = record["image_id"]
            reading = load_reading(record)
            if reading and image_id in ground_truth:
                scores.append(score_reading(image_id, reading, ground_truth[image_id]))
        if scores:
            rows.append((result_path.stem, len(scores), sum(s.tag_accuracy for s in scores) / len(scores), sum(s.hallucination_rate for s in scores) / len(scores), sum(s.screen_type_correct for s in scores) / len(scores)))
    lines = ["# Phase 0 Vision Evaluation Summary", "", "Generated from available result and ground-truth files. Do not make a gate decision until this covers owner-supplied readable HMI screens.", "", "| Model | Images scored | Tag accuracy | Hallucination rate | Screen-type accuracy |", "| --- | ---: | ---: | ---: | ---: |"]
    lines.extend(f"| {model} | {count} | {tag:.1%} | {hallucination:.1%} | {screen:.1%} |" for model, count, tag, hallucination, screen in rows)
    if not rows:
        lines.append("| _No scored result files yet_ | 0 | — | — | — |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("ollama", "anthropic"))
    parser.add_argument("--model")
    parser.add_argument("--ollama-endpoint", default="http://localhost:11434")
    parser.add_argument("--screenshots-dir", type=Path, default=ROOT / "eval/screenshots")
    parser.add_argument("--ground-truth-dir", type=Path, default=ROOT / "eval/ground_truth")
    parser.add_argument("--results-dir", type=Path, default=ROOT / "eval/results")
    parser.add_argument("--summarize", action="store_true")
    args = parser.parse_args()
    if not args.summarize and (not args.backend or not args.model):
        parser.error("--backend and --model are required unless --summarize is used")
    args.results_dir.mkdir(parents=True, exist_ok=True)
    if not args.summarize:
        images = sorted(path for path in args.screenshots_dir.rglob("*") if path.suffix.lower() in IMAGE_SUFFIXES)
        if not images:
            print(f"No screenshots found in {args.screenshots_dir}", file=sys.stderr)
            return 2
        output = args.results_dir / f"{safe_model_name(args.model)}.jsonl"
        with output.open("w", encoding="utf-8") as handle:
            for image in images:
                record: dict[str, Any] = {"image_id": image.stem, "image_path": str(image.relative_to(ROOT)), "model": args.model, "backend": args.backend, "prompt_version": PROMPT_VERSION, "timestamp": datetime.now(UTC).isoformat()}
                try:
                    raw = ollama_read(image, args.model, args.ollama_endpoint) if args.backend == "ollama" else anthropic_read(image, args.model, os.environ["ANTHROPIC_API_KEY"])
                    record["raw_response"] = raw
                    record["reading"] = parse_reading(raw).model_dump()
                except (KeyError, RuntimeError, ValueError) as error:
                    record["error"] = str(error)
                handle.write(json.dumps(record) + "\n")
                print(f"Processed {image.name}")
    summary = summarize(args.results_dir, args.ground_truth_dir)
    (args.results_dir / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
