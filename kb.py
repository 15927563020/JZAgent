"""知识库加载与中文 BM25 检索。"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from .paths import data_file

_CJK = re.compile(r"[\u4e00-\u9fff]+")
_ALNUM = re.compile(r"[a-z0-9]+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """中文按字二元组切分，英文/数字按词切分，适合规范条文的轻量检索。"""
    text = (text or "").lower()
    tokens: list[str] = []
    for m in _ALNUM.finditer(text):
        tokens.append(m.group())
    for m in _CJK.finditer(text):
        seg = m.group()
        if len(seg) == 1:
            tokens.append(seg)
        else:
            tokens.extend(seg[i:i + 2] for i in range(len(seg) - 1))
    return tokens


def normalize_code(text: str) -> str:
    return _NON_ALNUM.sub("", (text or "").lower())


class BM25Index:
    def __init__(self, docs: list[dict], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.doc_tokens: list[list[str]] = []
        self.doc_len: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = {}
        self.idf: dict[str, float] = {}
        self._build()

    def _doc_tokens(self, d: dict) -> list[str]:
        tokens = []
        tokens += tokenize(d.get("code", ""))
        tokens += tokenize(d.get("name", ""))
        tokens += tokenize(d.get("topic", "")) * 3
        tokens += tokenize(" ".join(d.get("tags", []))) * 3
        tokens += tokenize(d.get("text", ""))
        return tokens

    def _build(self) -> None:
        n = len(self.docs)
        temp: list[Counter] = []
        df: Counter = Counter()
        for d in self.docs:
            toks = self._doc_tokens(d)
            self.doc_tokens.append(toks)
            self.doc_len.append(max(len(toks), 1))
            tf = Counter(toks)
            temp.append(tf)
            for t in tf:
                df[t] += 1
        self.avgdl = sum(self.doc_len) / max(n, 1)
        for t, f in df.items():
            self.idf[t] = math.log(1 + (n - f + 0.5) / (f + 0.5))
        for i, tf in enumerate(temp):
            for t, c in tf.items():
                self.postings.setdefault(t, []).append((i, c))

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        q = (query or "").strip()
        if not q:
            return []
        q_tokens = tokenize(q)
        q_tf = Counter(q_tokens)
        scores: dict[int, float] = {}
        matched: dict[int, set[str]] = {}
        for t, qc in q_tf.items():
            if t not in self.postings:
                continue
            idf = self.idf.get(t, 0.0)
            for i, c in self.postings[t]:
                dl = self.doc_len[i]
                denom = c + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                scores[i] = scores.get(i, 0.0) + idf * (c * (self.k1 + 1) / denom) * min(qc, 3)
                matched.setdefault(i, set()).add(t)

        qn = normalize_code(q)
        q_low = q.lower()
        for i, d in enumerate(self.docs):
            code_norm = normalize_code(d.get("code", ""))
            core = normalize_code(d.get("code", "").split("-")[0])
            if core and len(core) >= 4 and core in qn:
                scores[i] = scores.get(i, 0.0) + 18.0
                matched.setdefault(i, set()).add("标准号")
            elif len(code_norm) >= 6 and code_norm in qn:
                scores[i] = scores.get(i, 0.0) + 18.0
                matched.setdefault(i, set()).add("标准号")
            hit_tags = [t for t in d.get("tags", []) if t and t.lower() in q_low]
            if hit_tags:
                scores[i] = scores.get(i, 0.0) + 2.2 * len(hit_tags)
                matched.setdefault(i, set()).update(hit_tags)
            topic = d.get("topic", "")
            if topic and (topic in q or (len(topic) >= 2 and topic in q)):
                scores[i] = scores.get(i, 0.0) + 5.0
                matched.setdefault(i, set()).add(topic)

        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], self.docs[kv[0]].get("id", "")))
        out = []
        for i, sc in ranked[: max(1, top_k)]:
            d = self.docs[i]
            out.append({
                "id": d.get("id"),
                "code": d.get("code"),
                "name": d.get("name"),
                "section": d.get("section"),
                "topic": d.get("topic"),
                "tags": d.get("tags", []),
                "text": d.get("text"),
                "score": round(float(sc), 3),
                "matched": sorted(matched.get(i, set())),
            })
        return out


class KnowledgeBase:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_file("kb_standards.json")
        self.entries: list[dict] = json.loads(self.path.read_text(encoding="utf-8"))
        self.index = BM25Index(self.entries)

    @property
    def stats(self) -> dict:
        codes = sorted({e["code"] for e in self.entries if e.get("code")})
        essence = sum(1 for e in self.entries if str(e.get("section", "")).startswith("Gong123"))
        return {"entries": len(self.entries), "standards": len(codes), "standards_list": codes,
                "essence": essence,
                "source": "jz-agent 精选规范条文要点库 + Gong123 市政资料精华索引",
                "updated": "2026-12-21"}


_catalogs_cache: dict | None = None


def load_catalogs() -> dict:
    global _catalogs_cache
    if _catalogs_cache is None:
        path = data_file("doc_catalogs.json")
        _catalogs_cache = json.loads(path.read_text(encoding="utf-8"))
    return _catalogs_cache
