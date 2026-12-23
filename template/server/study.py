"""数据层：题库、知识点、SQLite 学习状态、薄弱点归纳。

只使用 Python 标准库，保证生成的应用在 macOS / Windows / Linux 上
只要 Python 3.9+ 就能跑起来，不依赖任何第三方包。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BANK_PATH = DATA / "bank" / "questions.json"
TOPICS_PATH = DATA / "topics.json"
CONTENT = ROOT / "content"
INDEX_PATH = CONTENT / "index.json"
DB_PATH = DATA / "study.db"
PAGE_CACHE = DATA / "pages"
CONFIG_PATH = ROOT / "config.json"

GENERAL_TOPIC = {
    "label": "综合",
    "summary": "暂时没有归入具体知识点的题目。",
    "focus": "题干里的核心概念",
    "action": "先复述题干考的是什么，再回到笔记里找对应章节。",
    "keywords": {},
    "refs": [],
}


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


CFG = load_config()


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------- 数据库
@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY,
  question_id TEXT NOT NULL,
  selected_json TEXT NOT NULL,
  is_correct INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attempt_qid ON attempts(question_id, id);
CREATE TABLE IF NOT EXISTS wrong_book(
  question_id TEXT PRIMARY KEY,
  wrong_count INTEGER NOT NULL DEFAULT 1,
  first_wrong_at TEXT NOT NULL,
  last_wrong_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS favorites(
  question_id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS weaknesses(
  id INTEGER PRIMARY KEY,
  tag_id TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  summary TEXT NOT NULL,
  question_ids_json TEXT NOT NULL,
  severity REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'todo',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta(
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


def init_db() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    PAGE_CACHE.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.executescript(SCHEMA)


# ---------------------------------------------------------------- 题库
BANK: dict = {}
QUESTIONS: dict = {}
TOPICS: dict = {}


def load_topics() -> None:
    global TOPICS
    raw = {}
    if TOPICS_PATH.exists():
        try:
            payload = json.loads(TOPICS_PATH.read_text(encoding="utf-8"))
            raw = payload.get("topics", payload) if isinstance(payload, dict) else {}
        except Exception:
            raw = {}
    if not isinstance(raw, dict):
        raw = {}
    TOPICS = {}
    for tid, t in raw.items():
        if not isinstance(t, dict):
            t = {"label": str(t)}
        TOPICS[tid] = {**GENERAL_TOPIC, **t, "id": tid}
    TOPICS.setdefault("general", dict(GENERAL_TOPIC, id="general"))


def load_bank() -> None:
    global BANK, QUESTIONS
    if not BANK_PATH.exists():
        BANK = {"meta": {"total": 0, "needs_review": 0, "missing_numbers": []}, "questions": []}
        QUESTIONS = {}
        return
    try:
        BANK = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"题库文件解析失败：{BANK_PATH}\n{exc}")
    QUESTIONS = {q["id"]: q for q in BANK.get("questions", [])}


def topic(tag_id: str) -> dict:
    return TOPICS.get(tag_id) or TOPICS.get("general") or dict(GENERAL_TOPIC, id="general")


def tag_label(tag_id: str) -> str:
    return topic(tag_id).get("label") or tag_id


def public_topics() -> list:
    return [{"id": tid, "label": t.get("label") or tid} for tid, t in TOPICS.items()]


def question_public(q: dict) -> dict:
    d = {
        k: q.get(k)
        for k in (
            "id",
            "number",
            "type",
            "stem",
            "options",
            "explanation",
            "correct_rate",
            "source_pages",
            "needs_review",
            "tags",
            "primary_tag",
        )
    }
    d["answer"] = q.get("answer", [])
    d["topic_label"] = tag_label(q.get("primary_tag", "general"))
    d["tag_labels"] = [tag_label(t) for t in q.get("tags", [])]
    return d


# ---------------------------------------------------------------- 学习状态
def latest_attempt_map() -> dict:
    with db() as c:
        rows = c.execute(
            """SELECT a.* FROM attempts a
               JOIN (SELECT question_id, MAX(id) AS max_id FROM attempts GROUP BY question_id) x
                 ON a.id = x.max_id"""
        ).fetchall()
    out = {}
    for r in rows:
        d = dict(r)
        try:
            d["selected"] = json.loads(d.pop("selected_json"))
        except Exception:
            d["selected"] = []
        out[d["question_id"]] = d
    return out


def wrong_status_map() -> dict:
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM wrong_book")]
    return {r["question_id"]: r for r in rows}


def favorite_ids() -> set:
    with db() as c:
        return {r[0] for r in c.execute("SELECT question_id FROM favorites")}


# ---------------------------------------------------------------- 笔记
KNOWLEDGE: dict = {}


def load_knowledge() -> None:
    global KNOWLEDGE
    if not INDEX_PATH.exists():
        KNOWLEDGE = {"synced_at": None, "sources": []}
        return
    try:
        KNOWLEDGE = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except Exception:
        KNOWLEDGE = {"synced_at": None, "sources": []}


def doc_meta(doc_id: str) -> dict:
    for source in KNOWLEDGE.get("sources", []):
        for doc in source.get("docs", []):
            if doc.get("id") == doc_id:
                return dict(doc, source_name=source.get("name", ""), repo_url=source.get("repo_url", ""))
    raise KeyError(doc_id)


def doc_text(doc_id: str) -> str:
    meta = doc_meta(doc_id)
    path = (CONTENT / meta["file"]).resolve()
    if CONTENT.resolve() not in path.parents and path.parent != CONTENT.resolve():
        raise KeyError(doc_id)
    if not path.exists():
        raise KeyError(doc_id)
    return path.read_text(encoding="utf-8", errors="replace")


def extract_section(markdown: str, keywords: list, max_chars: int = 9000) -> str:
    lines = markdown.splitlines()
    heads = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
    chosen = None
    kws = [k.lower() for k in keywords if k]
    for i, level, title in heads:
        low = title.lower()
        if level >= 2 and any(k in low for k in kws):
            chosen = (i, level)
            break
    if chosen is None:
        for i, level, _ in heads:
            if level == 2:
                chosen = (i, level)
                break
    if chosen is None:
        return markdown[:max_chars]
    start, level = chosen
    end = len(lines)
    for i, lv, _ in heads:
        if i > start and lv <= level:
            end = i
            break
    text = "\n".join(lines[start:end]).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n\n…"
    return text


def weakness_knowledge(tag_id: str):
    refs = topic(tag_id).get("refs") or []
    for ref in refs:
        try:
            text = doc_text(ref.get("doc_id"))
            meta = doc_meta(ref.get("doc_id"))
            return {
                "doc_id": ref.get("doc_id"),
                "title": meta.get("title"),
                "source": meta.get("source_name"),
                "markdown": extract_section(text, ref.get("keywords", [])),
            }
        except Exception:
            continue
    return None


# ---------------------------------------------------------------- 薄弱点
def build_weakness_groups() -> list:
    active = [w for w in wrong_status_map().values() if w.get("status") == "active" and w["question_id"] in QUESTIONS]
    groups: dict = {}
    for w in active:
        q = QUESTIONS[w["question_id"]]
        tag = q.get("primary_tag") or "general"
        groups.setdefault(tag, []).append(dict(q, _wrong_count=w["wrong_count"], _last_wrong_at=w["last_wrong_at"]))
    total_wrong = sum(len(v) for v in groups.values()) or 1
    result = []
    for tag, qs in groups.items():
        t = topic(tag)
        total_in_topic = sum(1 for q in QUESTIONS.values() if tag in q.get("tags", []))
        ratio = len(qs) / total_wrong
        wrong_count = sum(q.get("_wrong_count", 1) for q in qs)
        result.append(
            {
                "tag_id": tag,
                "title": t.get("label") or tag,
                "summary": f"当前有 {len(qs)} 道错题集中在这里，占待攻克错题的 {ratio * 100:.0f}%。"
                f"重复失分点主要在{t.get('focus', '该知识点的核心概念')}。{t.get('action', '')}".strip(),
                "question_ids": [q["id"] for q in qs],
                "count": len(qs),
                "wrong_count": wrong_count,
                "topic_total": total_in_topic,
                "ratio": round(ratio * 100, 1),
                "severity": round(wrong_count * 10 + ratio * 30, 1),
                "questions": qs,
            }
        )
    result.sort(key=lambda x: (-x["severity"], x["title"]))
    return result


# ---------------------------------------------------------------- 可选 AI
_AI_STATE = {"checked": 0.0, "ok": False}


def ai_configured() -> bool:
    ai = CFG.get("ai") or {}
    return bool(ai.get("enabled") and ai.get("base_url"))


def ai_available(force: bool = False) -> bool:
    if not ai_configured():
        return False
    ai = CFG["ai"]
    if not force and time.monotonic() - _AI_STATE["checked"] < 20:
        return _AI_STATE["ok"]
    _AI_STATE["checked"] = time.monotonic()
    try:
        req = urllib.request.Request(
            ai["base_url"].rstrip("/") + "/models",
            headers={"Authorization": f"Bearer {ai.get('api_key', 'local')}"},
        )
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            _AI_STATE["ok"] = resp.status < 500
    except Exception:
        _AI_STATE["ok"] = False
    return _AI_STATE["ok"]


def _chat(system: str, user: str) -> str:
    ai = CFG["ai"]
    payload = json.dumps(
        {
            "model": ai.get("model", "local-model"),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.15,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        ai["base_url"].rstrip("/") + "/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {ai.get('api_key', 'local')}",
        },
    )
    with urllib.request.urlopen(req, timeout=int(ai.get("timeout_sec", 60))) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["choices"][0]["message"]["content"]


def refine_weaknesses(groups: list) -> dict:
    brief = [
        {"tag_id": g["tag_id"], "label": g["title"], "count": g["count"],
         "wrong_count": g["wrong_count"],
         "samples": [q.get("stem", "")[:80] for q in g["questions"][:3]]}
        for g in groups
    ]
    system = (
        "你是备考教练。根据每个知识点的错题样本，写一句 60-90 字的共性问题诊断和一句 30-50 字的下一步动作。"
        "只输出 JSON 对象：{\"<tag_id>\": {\"title\": \"...\", \"summary\": \"...\"}}，不要输出其他内容。"
    )
    text = _chat(system, json.dumps(brief, ensure_ascii=False))
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def ai_model_name() -> str:
    return (CFG.get("ai") or {}).get("model") or ""


def app_meta() -> dict:
    return {
        "app_id": CFG.get("app_id") or "",
        "app_name": CFG.get("app_name") or "备考小助手",
        "questions": len(QUESTIONS),
        "needs_review": (BANK.get("meta") or {}).get("needs_review", 0),
        "missing_numbers": len((BANK.get("meta") or {}).get("missing_numbers", []) or []),
        "bank_ready": bool(QUESTIONS),
        "ai": ai_available(),
        "ai_configured": ai_configured(),
        "model": ai_model_name(),
        "knowledge_docs": sum(len(s.get("docs", [])) for s in KNOWLEDGE.get("sources", [])),
        "knowledge_synced_at": KNOWLEDGE.get("synced_at"),
    }


init_db()
load_topics()
load_bank()
load_knowledge()
