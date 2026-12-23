"""备考小助手 — 本地服务（仅依赖 Python 标准库）。

启动：python3 server/app.py [--port 8770]
访问：http://127.0.0.1:<port>/
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import random
import socket
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import study  # noqa: E402  (需要在 sys.path 处理后才导入)

ROOT = study.ROOT
WEB = ROOT / "web"
RUNTIME = study.DATA / "runtime.json"
LOG_PATH = study.DATA / "server.log"
LOCK = threading.Lock()
MAX_BODY_BYTES = 1_000_000
CSP = (
    "default-src 'self'; img-src 'self' data:; font-src 'self'; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
    "object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def log(msg: str) -> None:
    try:
        with LOCK:
            if LOG_PATH.exists() and LOG_PATH.stat().st_size > 2_000_000:
                LOG_PATH.unlink()
            with LOG_PATH.open("a", encoding="utf-8") as fh:
                fh.write(f"[{study.now()}] {msg}\n")
    except Exception:
        pass


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail


# ------------------------------------------------------------------ handlers
def h_status(qs, body):
    return study.app_meta()


def h_topics(qs, body):
    return study.public_topics()


def h_catalog(qs, body):
    tag = (qs.get("tag") or ["all"])[0]
    mode = (qs.get("mode") or ["all"])[0]
    search = (qs.get("search") or [""])[0].strip()
    random_order = (qs.get("random_order") or ["false"])[0].lower() in ("1", "true", "yes")
    attempts = study.latest_attempt_map()
    wrongs = study.wrong_status_map()
    favs = study.favorite_ids()

    def matches(q):
        if tag != "all" and tag not in q.get("tags", []):
            return False
        if search:
            hay = (q.get("stem", "") + " " + " ".join(o.get("text", "") for o in q.get("options", []))).lower()
            if search.lower() not in hay:
                return False
        return True

    items, full = [], []
    for q in study.BANK.get("questions", []):
        if not matches(q):
            continue
        qid = q["id"]
        a = attempts.get(qid)
        w = wrongs.get(qid)
        full.append((qid, a, w))
        if mode == "unseen" and a:
            continue
        if mode == "wrong" and not (w and w.get("status") == "active"):
            continue
        if mode == "favorite" and qid not in favs:
            continue
        items.append(
            {
                "id": qid,
                "number": q.get("number"),
                "type": q.get("type"),
                "preview": (q.get("stem") or "")[:90],
                "primary_tag": q.get("primary_tag", "general"),
                "tag_label": study.tag_label(q.get("primary_tag", "general")),
                "tags": q.get("tags", []),
                "attempted": bool(a),
                "correct": None if not a else bool(a["is_correct"]),
                "favorite": qid in favs,
                "wrong": bool(w and w.get("status") == "active"),
                "needs_review": bool(q.get("needs_review")),
            }
        )
    if random_order:
        random.shuffle(items)
    counts = {
        "all": len(full),
        "unseen": sum(1 for _, a, _ in full if not a),
        "wrong": sum(1 for _, _, w in full if w and w.get("status") == "active"),
        "favorite": sum(1 for qid, _, _ in full if qid in favs),
    }
    return {"items": items, "total": len(items), "counts": counts}


def h_question(qs, body, qid):
    q = study.QUESTIONS.get(qid)
    if not q:
        raise ApiError(404, "题目不存在")
    out = study.question_public(q)
    a = study.latest_attempt_map().get(qid)
    out["last_attempt"] = (
        {"selected": a["selected"], "correct": bool(a["is_correct"]), "created_at": a["created_at"]} if a else None
    )
    w = study.wrong_status_map().get(qid, {})
    out["wrong_status"] = w.get("status")
    out["wrong_count"] = w.get("wrong_count", 0)
    out["favorite"] = qid in study.favorite_ids()
    return out


def h_answer(qs, body, qid):
    q = study.QUESTIONS.get(qid)
    if not q:
        raise ApiError(404, "题目不存在")
    raw = (body or {}).get("selected") or []
    if isinstance(raw, str):
        raw = [raw]
    valid = {o["key"] for o in q.get("options", [])}
    selected = sorted({str(x).upper() for x in raw if str(x).upper() in valid})
    if not selected:
        raise ApiError(400, "请先选择答案")
    correct = set(selected) == set(q.get("answer", []))
    created = study.now()
    auto_resolve = (study.CFG.get("study") or {}).get("auto_resolve_wrong", True)
    with study.db() as c:
        c.execute(
            "INSERT INTO attempts(question_id,selected_json,is_correct,created_at) VALUES(?,?,?,?)",
            (qid, json.dumps(selected, ensure_ascii=False), int(correct), created),
        )
        row = c.execute("SELECT * FROM wrong_book WHERE question_id=?", (qid,)).fetchone()
        if correct and auto_resolve and row:
            c.execute(
                "UPDATE wrong_book SET status='resolved',resolved_at=? WHERE question_id=?", (created, qid)
            )
        if not correct:
            if row:
                c.execute(
                    "UPDATE wrong_book SET wrong_count=wrong_count+1,last_wrong_at=?,status='active',"
                    "resolved_at=NULL WHERE question_id=?",
                    (created, qid),
                )
            else:
                c.execute(
                    "INSERT INTO wrong_book(question_id,wrong_count,first_wrong_at,last_wrong_at,status)"
                    " VALUES(?,?,?,?,'active')",
                    (qid, 1, created, created),
                )
    return {
        "correct": correct,
        "selected": selected,
        "answer": q.get("answer", []),
        "explanation": q.get("explanation", ""),
        "tags": q.get("tags", []),
        "tag_label": study.tag_label(q.get("primary_tag", "general")),
    }


def h_favorite(qs, body, qid):
    if qid not in study.QUESTIONS:
        raise ApiError(404, "题目不存在")
    with study.db() as c:
        row = c.execute("SELECT 1 FROM favorites WHERE question_id=?", (qid,)).fetchone()
        if row:
            c.execute("DELETE FROM favorites WHERE question_id=?", (qid,))
            return {"favorite": False}
        c.execute("INSERT INTO favorites(question_id,created_at) VALUES(?,?)", (qid, study.now()))
        return {"favorite": True}


def h_dashboard(qs, body):
    attempts = study.latest_attempt_map()
    wrongs = study.wrong_status_map()
    total = len(study.QUESTIONS)
    answered = len(attempts)
    correct = sum(1 for a in attempts.values() if a["is_correct"])
    return {
        "total": total,
        "answered": answered,
        "correct": correct,
        "accuracy": round(correct / answered * 100, 1) if answered else 0,
        "wrong_active": sum(1 for w in wrongs.values() if w.get("status") == "active"),
        "favorites": len(study.favorite_ids()),
        "remaining": max(0, total - answered),
    }


def h_wrong(qs, body):
    status = (qs.get("status") or ["active"])[0]
    wrongs = study.wrong_status_map()
    attempts = study.latest_attempt_map()
    items = []
    for qid, w in wrongs.items():
        if status != "all" and w.get("status") != status:
            continue
        q = study.QUESTIONS.get(qid)
        if not q:
            continue
        a = attempts.get(qid)
        items.append(
            {
                "id": qid,
                "number": q.get("number"),
                "stem": q.get("stem", ""),
                "type": q.get("type"),
                "primary_tag": q.get("primary_tag", "general"),
                "tag_label": study.tag_label(q.get("primary_tag", "general")),
                "wrong_count": w["wrong_count"],
                "status": w["status"],
                "last_wrong_at": w["last_wrong_at"],
                "selected": a["selected"] if a else [],
                "answer": q.get("answer", []),
            }
        )
    items.sort(key=lambda x: x["last_wrong_at"], reverse=True)
    return {"items": items, "total": len(items)}


def h_wrong_status(qs, body, qid):
    if qid not in study.QUESTIONS:
        raise ApiError(404, "题目不存在")
    status = (body or {}).get("status")
    if status not in ("active", "resolved"):
        raise ApiError(400, "状态无效")
    with study.db() as c:
        c.execute(
            "UPDATE wrong_book SET status=?,resolved_at=? WHERE question_id=?",
            (status, study.now() if status == "resolved" else None, qid),
        )
    return {"ok": True}


def h_weakness_list(qs, body):
    with study.db() as c:
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT * FROM weaknesses ORDER BY CASE status WHEN 'todo' THEN 0 ELSE 1 END, severity DESC, id"
            )
        ]
        meta = c.execute("SELECT value FROM meta WHERE key='weakness_analyzed_at'").fetchone()
    for r in rows:
        r["question_ids"] = json.loads(r.pop("question_ids_json") or "[]")
        r["tag_label"] = study.tag_label(r["tag_id"])
        t = study.topic(r["tag_id"])
        r["topic"] = {k: t.get(k) for k in ("label", "focus", "action")}
    return {
        "items": rows,
        "analyzed_at": meta[0] if meta else None,
        "todo": sum(1 for r in rows if r["status"] == "todo"),
    }


def h_weakness_analyze(qs, body):
    groups = study.build_weakness_groups()
    use_ai = bool((body or {}).get("use_ai"))
    ai_used = False
    if use_ai:
        if not study.ai_available(force=True):
            raise ApiError(503, "本地 AI 接口未连接")
        try:
            refined = study.refine_weaknesses(groups)
            for g in groups:
                r = refined.get(g["tag_id"]) or {}
                if r.get("title"):
                    g["title"] = r["title"]
                if r.get("summary"):
                    g["summary"] = r["summary"]
            ai_used = True
        except Exception as exc:
            raise ApiError(502, f"AI 归纳失败：{exc}")
    t = study.now()
    with study.db() as c:
        keep = [g["tag_id"] for g in groups]
        if keep:
            marks = ",".join("?" for _ in keep)
            c.execute(f"DELETE FROM weaknesses WHERE status='todo' AND tag_id NOT IN ({marks})", keep)
        else:
            c.execute("DELETE FROM weaknesses WHERE status='todo'")
        for g in groups:
            row = c.execute("SELECT id FROM weaknesses WHERE tag_id=?", (g["tag_id"],)).fetchone()
            payload = (
                g["title"],
                g["summary"],
                json.dumps(g["question_ids"], ensure_ascii=False),
                g["severity"],
            )
            if row:
                c.execute(
                    "UPDATE weaknesses SET title=?,summary=?,question_ids_json=?,severity=?,updated_at=?"
                    " WHERE tag_id=?",
                    payload + (t, g["tag_id"]),
                )
            else:
                c.execute(
                    "INSERT INTO weaknesses(tag_id,title,summary,question_ids_json,severity,status,created_at,"
                    "updated_at) VALUES(?,?,?,?,?,'todo',?,?)",
                    (g["tag_id"],) + payload + (t, t),
                )
        c.execute(
            "INSERT INTO meta(key,value) VALUES('weakness_analyzed_at',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (t,),
        )
    return {"count": len(groups), "ai_used": ai_used}


def h_weakness_detail(qs, body, wid):
    with study.db() as c:
        row = c.execute("SELECT * FROM weaknesses WHERE id=?", (wid,)).fetchone()
    if not row:
        raise ApiError(404, "薄弱点不存在")
    r = dict(row)
    qids = json.loads(r.get("question_ids_json") or "[]")
    attempts = study.latest_attempt_map()
    questions = []
    for qid in qids:
        q = study.QUESTIONS.get(qid)
        if not q:
            continue
        a = attempts.get(qid)
        questions.append(
            {
                "id": qid,
                "number": q.get("number"),
                "stem": q.get("stem", ""),
                "answer": q.get("answer", []),
                "selected": a["selected"] if a else [],
                "explanation": q.get("explanation", ""),
            }
        )
    t = study.topic(r["tag_id"])
    return {
        "id": r["id"],
        "tag_id": r["tag_id"],
        "title": r["title"],
        "summary": r["summary"],
        "status": r["status"],
        "severity": r["severity"],
        "topic": {k: t.get(k) for k in ("label", "focus", "action", "summary")},
        "knowledge": study.weakness_knowledge(r["tag_id"]),
        "questions": questions,
    }


def h_weakness_status(qs, body, wid):
    status = (body or {}).get("status")
    if status not in ("todo", "done"):
        raise ApiError(400, "状态无效")
    with study.db() as c:
        c.execute("UPDATE weaknesses SET status=?,updated_at=? WHERE id=?", (status, study.now(), wid))
    return {"ok": True}


def h_knowledge(qs, body):
    with study.db() as c:
        row = c.execute("SELECT value FROM meta WHERE key='weakness_analyzed_at'").fetchone()
    return dict(study.KNOWLEDGE, weakness_analyzed_at=row[0] if row else None)


def h_knowledge_doc(qs, body):
    doc_id = (qs.get("doc_id") or [""])[0]
    if not doc_id:
        raise ApiError(400, "缺少 doc_id")
    try:
        meta = study.doc_meta(doc_id)
        text = study.doc_text(doc_id)
    except KeyError:
        raise ApiError(404, "章节不存在")
    return {"meta": meta, "markdown": text}


def h_knowledge_sync(qs, body):
    raise ApiError(400, "本地笔记模式不支持在线更新，请用备考小助手重新导入资料。")


def h_source(qs, body, qid):
    q = study.QUESTIONS.get(qid)
    if not q:
        raise ApiError(404, "题目不存在")
    pages = q.get("source_pages") or []
    try:
        index = int((qs.get("index") or ["0"])[0])
    except ValueError:
        index = 0
    if index < 0 or index >= len(pages):
        raise ApiError(404, "原题截图不存在")
    page_no = int(pages[index])
    cache = study.PAGE_CACHE / f"{qid}-p{page_no}.png"
    if not cache.exists():
        raise ApiError(404, "原题截图未生成")
    return ("file", cache, "image/png")


def h_source_info(qs, body, qid):
    q = study.QUESTIONS.get(qid)
    if not q:
        raise ApiError(404, "题目不存在")
    pages = q.get("source_pages") or []
    return {"pages": pages, "count": len(pages)}


def h_reload(qs, body):
    study.load_topics()
    study.load_bank()
    study.load_knowledge()
    return {"ok": True, "questions": len(study.QUESTIONS)}


ROUTES = [
    ("GET", r"^/api/status$", h_status),
    ("GET", r"^/api/topics$", h_topics),
    ("GET", r"^/api/catalog$", h_catalog),
    ("GET", r"^/api/dashboard$", h_dashboard),
    ("GET", r"^/api/wrong$", h_wrong),
    ("GET", r"^/api/weaknesses$", h_weakness_list),
    ("POST", r"^/api/weaknesses/analyze$", h_weakness_analyze),
    ("GET", r"^/api/knowledge$", h_knowledge),
    ("GET", r"^/api/knowledge/doc$", h_knowledge_doc),
    ("POST", r"^/api/knowledge/sync$", h_knowledge_sync),
    ("POST", r"^/api/reload$", h_reload),
    ("GET", r"^/api/questions/([^/]+)/source-info$", h_source_info),
    ("GET", r"^/api/questions/([^/]+)/source$", h_source),
    ("GET", r"^/api/questions/([^/]+)$", h_question),
    ("POST", r"^/api/questions/([^/]+)/answer$", h_answer),
    ("POST", r"^/api/favorites/([^/]+)$", h_favorite),
    ("POST", r"^/api/wrong/([^/]+)/status$", h_wrong_status),
    ("GET", r"^/api/weaknesses/(\d+)$", h_weakness_detail),
    ("POST", r"^/api/weaknesses/(\d+)/status$", h_weakness_status),
]

import re  # noqa: E402

COMPILED = [(m, re.compile(p), fn) for m, p, fn in ROUTES]


class Handler(BaseHTTPRequestHandler):
    server_version = "ExamPrepLocal/2.1"
    protocol_version = "HTTP/1.1"
    timeout = 15

    def log_message(self, fmt, *args):  # 静默，避免刷屏
        pass

    # -- helpers -------------------------------------------------------
    def _send_security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)

    def _send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, content_type=None):
        try:
            data = path.read_bytes()
        except OSError:
            self._send_json({"detail": "文件不存在"}, 404)
            return
        ctype = content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif path.suffix in (".css",):
            ctype = "text/css; charset=utf-8"
        elif path.suffix in (".html",):
            ctype = "text/html; charset=utf-8"
        elif path.suffix == ".svg":
            ctype = "image/svg+xml"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    def _static(self, path_str):
        rel = unquote(path_str).lstrip("/") or "index.html"
        if rel in ("", "/"):
            rel = "index.html"
        target = (WEB / rel).resolve()
        if WEB.resolve() not in target.parents and target != WEB.resolve():
            self._send_json({"detail": "禁止访问"}, 403)
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            # 单页应用兜底
            target = WEB / "index.html"
        self._send_file(target)

    # -- verbs ---------------------------------------------------------
    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_HEAD(self):
        self._dispatch("GET", head_only=True)

    def _dispatch(self, method, head_only=False):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        body = None
        if method == "POST":
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                self._send_json({"detail": "Content-Length 不合法"}, 400)
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self._send_json({"detail": "请求体过大"}, 413)
                return
            try:
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            except Exception:
                self._send_json({"detail": "请求体不是合法 JSON"}, 400)
                return

        if not path.startswith("/api/"):
            if head_only:
                self.send_response(200)
                self.end_headers()
                return
            self._static(path)
            return

        for m, pattern, fn in COMPILED:
            match = pattern.match(path)
            if not match:
                continue
            if m != method:
                self._send_json({"detail": "方法不允许"}, 405)
                return
            args = [unquote(a) for a in match.groups()]
            try:
                result = fn(qs, body, *args) if args else fn(qs, body)
            except ApiError as exc:
                self._send_json({"detail": exc.detail}, exc.status)
                return
            except Exception:
                log("500 " + path + "\n" + traceback.format_exc())
                self._send_json({"detail": "服务内部错误，详见 data/server.log"}, 500)
                return
            if isinstance(result, tuple) and result and result[0] == "file":
                self._send_file(result[1], result[2])
            else:
                self._send_json(result)
            return

        self._send_json({"detail": "接口不存在"}, 404)


def pick_port(preferred: int, host: str = "127.0.0.1") -> int:
    for offset in range(0, 40):
        port = preferred + offset
        if port > 65535:
            break
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise SystemExit("找不到可用端口，请用 --port 指定")


def main(argv=None):
    ap = argparse.ArgumentParser(description="备考小助手本地服务")
    ap.add_argument("--port", type=int, default=int((study.CFG.get("port") or 8770)))
    ap.add_argument("--host", default=str(study.CFG.get("host") or "127.0.0.1"))
    ap.add_argument("--no-runtime-file", action="store_true")
    args = ap.parse_args(argv)

    port = pick_port(args.port, args.host)
    httpd = ThreadingHTTPServer((args.host, port), Handler)
    httpd.daemon_threads = True

    if not args.no_runtime_file:
        RUNTIME.parent.mkdir(parents=True, exist_ok=True)
        RUNTIME.write_text(
            json.dumps({"port": port, "pid": os.getpid(), "started_at": study.now()}, ensure_ascii=False),
            encoding="utf-8",
        )

    print(f"READY http://127.0.0.1:{port}/", flush=True)
    log(f"listen {args.host}:{port} pid={os.getpid()} questions={len(study.QUESTIONS)}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if not args.no_runtime_file and RUNTIME.exists():
            try:
                RUNTIME.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    main()
