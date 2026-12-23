#!/usr/bin/env python3
"""把整理好的题目 JSON 校验、去重、打标，写入 data/bank/questions.json。

输入：一个或多个 .json / .jsonl 文件（或目录）。每个文件可以是：
  · 题目数组            [ {...}, {...} ]
  · {"questions": [...]}
  · JSONL（每行一题）

单题最小字段：
  {"stem": "题干", "options": ["A选项","B选项"], "answer": "A"}
可选：number / type / explanation / source_pages / tags / correct_rate

用法：
  python3 build_bank.py <题目文件或目录> --project <项目目录>
  python3 build_bank.py qa.json --project . --topics data/topics.json --stats
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from common import ensure_dir

KEY_LETTERS = "ABCDEFGH"



def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return s or ""


def load_questions(path: Path) -> list:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in (".jsonl", ".ndjson"):
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # 允许把多个 JSON 块拼在一起的文件
        dec = json.JSONDecoder()
        out, idx = [], 0
        while idx < len(text):
            while idx < len(text) and text[idx] in " \n\r\t,":
                idx += 1
            if idx >= len(text):
                break
            obj, idx = dec.raw_decode(text, idx)
            out.append(obj)
        return out
    if isinstance(data, dict):
        for key in ("questions", "items", "data"):
            if isinstance(data.get(key), list):
                return data[key]
        return [data]
    return data if isinstance(data, list) else []


def norm_options(raw) -> list:
    if raw is None:
        return []
    out = []
    if isinstance(raw, dict):
        for key, text in raw.items():
            out.append({"key": str(key).strip().upper()[:2], "text": str(text).strip()})
    elif isinstance(raw, list):
        for i, item in enumerate(raw):
            if isinstance(item, dict):
                key = str(item.get("key") or item.get("label") or KEY_LETTERS[i]).strip().upper()[:2]
                text = str(item.get("text") or item.get("content") or "").strip()
            else:
                text = str(item).strip()
                key = KEY_LETTERS[i]
                m = re.match(r"^([A-Ha-h])[\.\、\):：]\s*(.+)$", text)
                if m:
                    key, text = m.group(1).upper(), m.group(2).strip()
            if text:
                out.append({"key": key, "text": text})
    # 去掉重复 key，保留首次出现
    seen, uniq = set(), []
    for opt in out:
        if opt["key"] in seen:
            continue
        seen.add(opt["key"])
        uniq.append(opt)
    return uniq


def norm_answer(raw, options: list) -> list:
    valid = {o["key"] for o in options}
    picked: list = []
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        for item in raw:
            picked.extend(re.findall(r"[A-Ha-h]", str(item)))
    else:
        picked = re.findall(r"[A-Ha-h]", str(raw))
    return sorted({p.upper() for p in picked if p.upper() in valid})


def infer_type(answer: list, raw_type) -> str:
    if raw_type in ("single", "multiple"):
        return raw_type
    return "multiple" if len(answer) > 1 else "single"


def norm_stem(stem: str) -> str:
    s = re.sub(r"^\s*(?:第?\s*\d+\s*[题\.、\)]|\d+[\.、\)])\s*", "", stem)
    return re.sub(r"\s+", "", s).lower()


def iter_raw_tags(raw: dict) -> list[str]:
    tags = raw.get("tags") or []
    if isinstance(tags, str):
        tags = re.split(r"[,，、;；]", tags)
    if not isinstance(tags, (list, tuple, set)):
        return []
    return [str(tag).strip() for tag in tags if str(tag).strip()]


def build_topics(questions: list, topics_path: Path) -> tuple[dict, dict]:
    """返回 (topics, label→id)。topics 结构 {id: {...}}"""
    topics: dict = {}
    if topics_path.exists():
        try:
            payload = json.loads(topics_path.read_text(encoding="utf-8"))
            topics = payload.get("topics", payload) if isinstance(payload, dict) else {}
        except Exception:
            topics = {}
    if not isinstance(topics, dict):
        topics = {}

    label_to_id = {}
    for tid, t in topics.items():
        if isinstance(t, dict):
            t.setdefault("label", tid)
        else:
            topics[tid] = {"label": str(t)}
        label_to_id[str(topics[tid]["label"]).strip().lower()] = tid

    # 为题目里出现、但 topics 里没有的标签补一条
    auto = 0
    for q in questions:
        if not isinstance(q, dict):
            continue
        for tag in iter_raw_tags(q):
            key = tag.lower()
            if tag in topics or key in label_to_id:
                continue
            tid = slugify(tag)
            if not tid or tid in topics:
                auto += 1
                tid = f"tag{auto}"
            topics[tid] = {
                "label": tag,
                "summary": f"{tag} 相关题目。",
                "focus": f"{tag} 的核心概念与常见陷阱",
                "action": "先回看笔记里对应章节，再重做一遍错题。",
                "keywords": {},
                "refs": [],
            }
            label_to_id[key] = tid

    return topics, label_to_id


def topic_of(tag: str, topics: dict, label_to_id: dict) -> str | None:
    if tag in topics:
        return tag
    return label_to_id.get(str(tag).strip().lower())


def score_tags(stem: str, options: list, topics: dict) -> dict:
    hay = (stem + " " + " ".join(o["text"] for o in options)).lower()
    scores = {}
    for tid, t in topics.items():
        total = 0.0
        for kw, weight in (t.get("keywords") or {}).items():
            if kw and kw.lower() in hay:
                total += float(weight)
        if total:
            scores[tid] = round(total, 2)
    return scores


def main(argv=None):
    ap = argparse.ArgumentParser(description="校验并生成题库")
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--project", required=True, help="生成的项目目录")
    ap.add_argument("--topics", default=None, help="topics.json 路径（默认用项目内 data/topics.json）")
    ap.add_argument("--source", default=None, help="题库来源描述，写进 meta")
    ap.add_argument("--title", default=None, help="题库标题")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    bank_dir = project / "data" / "bank"
    ensure_dir(bank_dir)
    topics_path = Path(args.topics).expanduser() if args.topics else project / "data" / "topics.json"

    files: list[Path] = []
    for item in args.inputs:
        p = Path(item).expanduser()
        if p.is_dir():
            files.extend(sorted(list(p.glob("*.json")) + list(p.glob("*.jsonl"))))
        elif p.exists():
            files.append(p)
        else:
            print(f"跳过不存在的路径：{item}", file=sys.stderr)
    if not files:
        raise SystemExit("没有找到题目文件（.json / .jsonl）")

    raw_questions: list = []
    for f in files:
        try:
            items = load_questions(f)
        except Exception as exc:
            print(f"读取失败 {f.name}：{exc}", file=sys.stderr)
            continue
        print(f"读取 {f.name}: {len(items)} 题")
        raw_questions.extend(items)

    topics, label_to_id = build_topics(raw_questions, topics_path)

    clean, issues, seen = [], [], {}
    max_number = 0
    for idx, raw in enumerate(raw_questions, 1):
        if not isinstance(raw, dict):
            issues.append(f"第 {idx} 条不是对象，已跳过")
            continue
        stem = str(raw.get("stem") or raw.get("question") or "").strip()
        options = norm_options(raw.get("options") or raw.get("choices"))
        answer = norm_answer(raw.get("answer") or raw.get("answers"), options)
        if len(stem) < 4:
            issues.append(f"第 {idx} 条题干过短，已跳过：{stem[:20]}")
            continue
        if len(options) < 2:
            issues.append(f"第 {idx} 条选项不足 2 个，已跳过：{stem[:20]}")
            continue
        if not answer:
            issues.append(f"第 {idx} 条没有可用答案，已跳过：{stem[:20]}")
            continue
        key = hashlib.sha256(norm_stem(stem).encode("utf-8")).hexdigest()
        if key in seen:
            issues.append(f"与第 {seen[key]} 条重复，已去重：{stem[:20]}")
            continue
        seen[key] = idx

        tags_in = []
        for tag in iter_raw_tags(raw):
            tid = topic_of(tag, topics, label_to_id)
            if tid and tid not in tags_in:
                tags_in.append(tid)
        scores = score_tags(stem, options, topics)
        for tid in sorted(scores, key=lambda k: -scores[k]):
            if tid not in tags_in:
                tags_in.append(tid)
        if not tags_in:
            tags_in = [next(iter(topics))] if topics else ["general"]
            scores = {tags_in[0]: 1.0}

        primary = tags_in[0]
        if len(tags_in) > 1:
            primary = max(tags_in, key=lambda t: scores.get(t, 0))

        number = raw.get("number")
        if not isinstance(number, int) or number <= 0:
            number = idx
        max_number = max(max_number, number)

        clean.append(
            {
                "id": f"q{len(clean) + 1:04d}",
                "number": number,
                "type": infer_type(answer, raw.get("type")),
                "stem": stem,
                "options": options,
                "answer": answer,
                "explanation": str(raw.get("explanation") or raw.get("analysis") or "").strip(),
                "correct_rate": raw.get("correct_rate"),
                "source_pages": [int(p) for p in (raw.get("source_pages") or []) if str(p).isdigit()],
                "needs_review": bool(raw.get("needs_review")),
                "primary_tag": primary,
                "tags": tags_in[:6],
                "tag_scores": {t: scores.get(t, 0) for t in tags_in[:6]},
            }
        )

    numbers = {q["number"] for q in clean}
    missing = [n for n in range(1, max_number + 1) if n not in numbers] if max_number < 5000 else []

    bank = {
        "meta": {
            "title": args.title or "本地题库",
            "source": args.source or "、".join(f.name for f in files),
            "total": len(clean),
            "needs_review": sum(1 for q in clean if q["needs_review"]),
            "missing_numbers": missing,
            "built_at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
        },
        "questions": clean,
    }
    out_bank = bank_dir / "questions.json"
    out_bank.write_text(json.dumps(bank, ensure_ascii=False, indent=1), encoding="utf-8")

    ensure_dir(topics_path.parent)
    topics_path.write_text(
        json.dumps({"version": 1, "topics": topics}, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"\n题库已写入 {out_bank}")
    print(f"共 {len(clean)} 题；知识点 {len(topics)} 个；需复核 {bank['meta']['needs_review']} 题")
    if issues:
        print(f"跳过 / 去重 {len(issues)} 条：")
        for line in issues[:15]:
            print("  ·", line)
        if len(issues) > 15:
            print(f"  … 另外 {len(issues) - 15} 条")
    if args.stats:
        print("\n按知识点：")
        for tid, count in Counter(q["primary_tag"] for q in clean).most_common():
            label = topics.get(tid, {}).get("label", tid)
            print(f"  {label:<20} {count}")
        print("\n按题型：", dict(Counter(q["type"] for q in clean)))
        no_expl = sum(1 for q in clean if not q["explanation"])
        print(f"无解析：{no_expl} 题")
    return 0


if __name__ == "__main__":
    sys.exit(main())
