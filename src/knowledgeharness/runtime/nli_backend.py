"""A local judge for the gateway: a natural-language-inference cross-encoder run in-process on
the CPU (D33: small local models first; D7: no hosted model is called).

The backend reads the support judge's JSON prompt (`claim`, `passage`), cuts the passage into
sentence windows, scores each window against the claim as premise and hypothesis, and answers
with the best entailment score and that window's text. The window is a substring of the passage,
so the sentence the judge relies on is verbatim by construction. The weights are not in the
repository: `claims.public_sets.fetch_model` downloads a pinned revision and refuses a file
whose hash differs (the runtime package opens no connection itself).
The model libraries (onnxruntime, tokenizers, numpy) are the optional `judge` dependency group;
this module imports them only when a model is loaded.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from knowledgeharness.claims.judge import JudgeConfig
from knowledgeharness.runtime.gateway import Completion

_STOP = re.compile(r"(?<=[.!?])[\"'\u201d\u2019)\]]*\s+|\n+")


@dataclass(frozen=True)
class ModelInfo:
    name: str
    revision: str
    licence: str
    file: str
    sha256: str
    parameters_m: int
    extra_files: tuple[str, ...] = ("config.json", "tokenizer.json", "tokenizer_config.json")

    def details(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "revision": self.revision,
            "licence": self.licence,
            "file": self.file,
            "file_sha256": self.sha256,
            "parameters_millions": self.parameters_m,
        }

    def config(self, **kw: Any) -> JudgeConfig:
        return JudgeConfig(model=self.name, revision=self.revision, file_sha256=self.sha256, **kw)


DEFAULT_MODEL = ModelInfo(
    name="cross-encoder/nli-deberta-v3-base",
    revision="6c749ce3425cd33b46d187e45b92bbf96ee12ec7",
    licence="apache-2.0",
    file="onnx/model.onnx",
    sha256="369ebf04fce8206c83b8fd62e9dc860144f10351a7f885ed3076beb17b7c6dda",
    parameters_m=184,
)


def passage_windows(text: str, sizes: tuple[int, ...] = (1, 2), max_chars: int = 700) -> list[str]:
    """Windows of 1, 2, ... adjacent sentences cut from `text`, each a substring of it."""
    spans: list[tuple[int, int]] = []
    pos = 0
    for m in [*_STOP.finditer(text), None]:
        end = m.start() if m else len(text)
        nxt = m.end() if m else len(text)
        a, b = pos, end
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        while b - a > max_chars:  # a stretch with no stops: cut at the last space that fits
            cut = text.rfind(" ", a, a + max_chars)
            cut = cut if cut > a else a + max_chars
            spans.append((a, cut))
            a = cut
            while a < b and text[a].isspace():
                a += 1
        if b > a:
            spans.append((a, b))
        pos = nxt
    out: list[str] = []
    for n in sizes:
        for i in range(len(spans) - n + 1):
            a, b = spans[i][0], spans[i + n - 1][1]
            if n == 1 or b - a <= max_chars:
                out.append(text[a:b])
    return list(dict.fromkeys(out))


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class NliBackend:
    """The gateway's local backend for the support judge."""

    def __init__(
        self, model_dir: Path, info: ModelInfo = DEFAULT_MODEL, *, config: JudgeConfig | None = None
    ) -> None:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self._np = np
        self.info = info
        self.config = config or info.config()
        weights = model_dir / info.file
        if file_sha256(weights) != info.sha256:
            raise ValueError(f"{weights}: not the pinned weights {info.sha256}")
        cfg = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        labels = {int(k): v.lower() for k, v in cfg["id2label"].items()}
        self._entail = next(i for i, v in labels.items() if v == "entailment")
        self._contra = next(i for i, v in labels.items() if v == "contradiction")
        tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        tok.enable_truncation(max_length=self.config.max_tokens, strategy="only_first")
        tok.enable_padding(pad_id=int(cfg.get("pad_token_id", 0)), pad_token="[PAD]")
        self._tok = tok
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = os.cpu_count() or 1
        self._session = ort.InferenceSession(
            str(weights), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}

    def _probabilities(self, windows: list[str], claim: str) -> tuple[Any, int]:
        np = self._np
        order = sorted(range(len(windows)), key=lambda i: len(windows[i]))
        probs = np.zeros((len(windows), 3), dtype="float64")
        tokens = 0
        for start in range(0, len(order), 16):
            idx = order[start : start + 16]
            enc = self._tok.encode_batch([(windows[i], claim) for i in idx])
            feed = {
                "input_ids": np.array([e.ids for e in enc], dtype="int64"),
                "attention_mask": np.array([e.attention_mask for e in enc], dtype="int64"),
                "token_type_ids": np.array([e.type_ids for e in enc], dtype="int64"),
            }
            tokens += int(feed["attention_mask"].sum())
            logits = self._session.run(None, {k: v for k, v in feed.items() if k in self._inputs})[
                0
            ]
            e = np.exp(logits - logits.max(axis=1, keepdims=True))
            probs[idx] = e / e.sum(axis=1, keepdims=True)
        return probs, tokens

    def complete(self, prompt: str, *, max_output_tokens: int) -> Completion:
        body = json.loads(prompt)
        claim, passage = str(body["claim"]), str(body["passage"])
        windows = passage_windows(passage, self.config.windows)
        if not windows:
            return Completion(json.dumps({"score": 0.0, "sentence": ""}), 0, 0, 0.0, self._v())
        probs, tokens = self._probabilities(windows, claim)
        best = int(probs[:, self._entail].argmax())
        reply = {
            "score": round(float(probs[best, self._entail]), 6),
            "sentence": windows[best],
            "contradiction": round(float(probs[:, self._contra].max()), 6),
        }
        text = json.dumps(reply, ensure_ascii=False)
        return Completion(text, tokens, math.ceil(len(text) / 4), 0.0, self._v())

    def _v(self) -> str:
        return f"{self.info.name}@{self.info.revision[:12]}"
