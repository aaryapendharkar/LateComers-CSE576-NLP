from __future__ import annotations

import re
import subprocess

WINDOW = 15
THRESHOLD = 0.6


def ocr_image(image_path: str) -> str:
    run = subprocess.run(["tesseract", str(image_path), "-", "--psm", "6"], capture_output=True, text=True, check=True)
    return run.stdout


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]{2,}", text.lower())


def hidden_score(text_layer: str, seen_text: str, window: int = WINDOW) -> float:
    layer, seen = _words(text_layer), _words(seen_text)
    pairs = set(zip(seen, seen[1:]))
    missing = [p not in pairs for p in zip(layer, layer[1:])]
    if len(missing) < window:
        return sum(missing) / window
    return max(sum(missing[i:i + window]) for i in range(len(missing) - window + 1)) / window


def has_hidden_text(text_layer: str, seen_text: str, threshold: float = THRESHOLD) -> bool:
    return hidden_score(text_layer, seen_text) >= threshold
