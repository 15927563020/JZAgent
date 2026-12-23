"""本地 Web 服务：为桌面窗口与浏览器工作台提供 API。"""
from __future__ import annotations

import json
import mimetypes
import time
from pathlib import Path
from urllib.parse import quote

import bottle
from bottle import Bottle, HTTPError, request, response

from . import __display_name__, __version__
from .bid import PROJECT_TYPES, generate_bid, list_project_types
from .config import ConfigStore
from .docs import audit_docs, generate_catalog, list_doc_types
from .kb import KnowledgeBase
from .paths import AppPaths, setup_logging, web_dir
from .qa import answer_question
from .util import now_text

EXAMPLES = [
    "检验批质量验收合格需要满足哪些条件？",
    "混凝土试块留置组数有什么要求？",
    "施工现场临时用电三级配电两级保护是什么？",
    "给排水管道闭水试验的试验水头和允许渗水量怎么确定？",
    "超过一定规模的危大工程有哪些，需要什么程序？",
    "钢筋保护层厚度和结构实体检验怎么组织？",
    "城镇道路水泥稳定碎石基层养护有什么要求？",
    "工程资料归档组卷有哪些要求？",
]

_ALLOWED_SUFFIX = {".docx", ".csv"}


def _safe_json() -> dict:
    try:
        data = request.json
    except Exception:
        data = None
    if data is None:
        try:
            raw = request.body.read().decode("utf-8")
            data = json.loads(raw) if raw.strip() else {}
        except Exception:
            data = {}
    return data if isinstance(data, dict) else {}


def create_app(paths: AppPaths | None = None) -> Bottle:
    paths = paths or AppPaths()
    setup_logging(paths)
    kb = KnowledgeBase()
    config = ConfigStore(paths.config_file)
    web = web_dir()
    app = Bottle()
    app.jz_state = {"last_ping": 0.0}

    @app.hook("after_request")
    def _headers():
        response.set_header("X-Content-Type-Options", "nosniff")
        response.set_header("Cache-Control", "no-store")

    @app.get("/")
    def index():
        response.content_type = "text/html; charset=utf-8"
        return (web / "index.html").read_text(encoding="utf-8")

    @app.get("/favicon.ico")
    def favicon():
        ico = web / "favicon.ico"
        if ico.exists():
            response.content_type = "image/x-icon"
            return ico.read_bytes()
        response.status = 204
        return ""

    @app.get("/static/<name:path>")
    def static(name):
        target = (web / name).resolve()
        try:
            target.relative_to(web.resolve())
        except ValueError:
            raise HTTPError(403, "forbidden")
        if not target.is_file():
            raise HTTPError(404, "not found")
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        response.content_type = ctype
        return target.read_bytes()

    @app.get("/api/health")
    def health():
        return {
            "ok": True, "name": "jz-agent", "display_name": __display_name__, "version": __version__,
            "time": now_text(), "data_dir": str(paths.root), "outputs_dir": str(paths.outputs),
            "kb": {"entries": len(kb.entries), "standards": kb.stats["standards"]},
            "project_types": PROJECT_TYPES, "doc_types": list_doc_types(),
            "workflows": ["规范问答", "技术标终稿", "施工资料整编"],
        }

    @app.post("/api/ping")
    def ping():
        app.jz_state["last_ping"] = time.time()
        return {"ok": True, "ts": int(time.time())}

    @app.get("/api/kb/stats")
    def kb_stats():
        s = dict(kb.stats)
        s["examples"] = EXAMPLES
        return {"ok": True, **s}

    @app.post("/api/qa")
    def qa():
        data = _safe_json()
        q = str(data.get("question") or "").strip()
        if not q:
            response.status = 400
            return {"ok": False, "error": "请输入问题"}
        if len(q) > 500:
            response.status = 400
            return {"ok": False, "error": "问题过长，请控制在 500 字以内"}
        cfg = config.load()
        top_k = data.get("top_k") or cfg["qa"]["top_k"]
        try:
            top_k = int(top_k)
        except Exception:
            top_k = 5
        use_llm = data.get("use_llm")
        llm_cfg = cfg["llm"] if use_llm is not False else None
        result = answer_question(kb, q, top_k=top_k, llm_cfg=llm_cfg)
        return {"ok": True, **result}

    @app.post("/api/bid")
    def bid():
        data = _safe_json()
        params = data.get("params") if isinstance(data.get("params"), dict) else data
        try:
            result = generate_bid(params, paths.outputs)
        except ValueError as exc:
            response.status = 400
            return {"ok": False, "error": str(exc)}
        return result

    @app.get("/api/docs/types")
    def docs_types():
        return {"ok": True, "types": list_doc_types()}

    @app.post("/api/docs/catalog")
    def docs_catalog():
        data = _safe_json()
        try:
            result = generate_catalog(
                project_name=str(data.get("project_name") or "").strip(),
                doc_type=str(data.get("doc_type") or "").strip() or list_doc_types()[0],
                compiler=str(data.get("compiler") or ""),
                reviewer=str(data.get("reviewer") or ""),
                out_dir=paths.outputs,
            )
        except ValueError as exc:
            response.status = 400
            return {"ok": False, "error": str(exc)}
        return result

    @app.post("/api/docs/audit")
    def docs_audit():
        data = _safe_json()
        have = data.get("have")
        if isinstance(have, list):
            have = "\n".join(str(x) for x in have)
        try:
            result = audit_docs(
                project_name=str(data.get("project_name") or "").strip(),
                doc_type=str(data.get("doc_type") or "").strip() or list_doc_types()[0],
                have_items=str(have or ""),
                out_dir=paths.outputs,
            )
        except ValueError as exc:
            response.status = 400
            return {"ok": False, "error": str(exc)}
        return result

    @app.get("/api/config")
    def get_config():
        return {"ok": True, "config": config.public()}

    @app.post("/api/config")
    def set_config():
        data = _safe_json()
        llm = data.get("llm") if isinstance(data.get("llm"), dict) else {}
        patch = {"llm": {}}
        if "enabled" in data:
            patch["llm"]["enabled"] = bool(data.get("enabled"))
        if "enabled" in llm:
            patch["llm"]["enabled"] = bool(llm.get("enabled"))
        for key in ("base_url", "model"):
            if llm.get(key):
                patch["llm"][key] = str(llm[key]).strip()
        if "timeout" in llm:
            try:
                patch["llm"]["timeout"] = max(5, min(120, int(llm["timeout"])))
            except Exception:
                pass
        if llm.get("clear_key"):
            patch["llm"]["api_key"] = ""
        elif str(llm.get("api_key") or "").strip():
            patch["llm"]["api_key"] = str(llm["api_key"]).strip()
        if "top_k" in data:
            try:
                patch.setdefault("qa", {})["top_k"] = max(1, min(8, int(data["top_k"])))
            except Exception:
                pass
        config.save(patch)
        return {"ok": True, "config": config.public()}

    @app.get("/api/outputs")
    def outputs():
        files = []
        for f in sorted(paths.outputs.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)[:80]:
            if f.is_file() and f.suffix.lower() in _ALLOWED_SUFFIX:
                st = f.stat()
                files.append({"name": f.name, "size": st.st_size,
                              "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
        return {"ok": True, "files": files}

    @app.get("/api/download/<name>")
    def download(name):
        safe_name = Path(name).name
        if safe_name != name or Path(safe_name).suffix.lower() not in _ALLOWED_SUFFIX:
            raise HTTPError(400, "bad filename")
        target = (paths.outputs / safe_name).resolve()
        try:
            target.relative_to(paths.outputs.resolve())
        except ValueError:
            raise HTTPError(403, "forbidden")
        if not target.is_file():
            raise HTTPError(404, "file not found")
        display = request.query.get("as") or safe_name
        ext = target.suffix.lower()
        ctype = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                 if ext == ".docx" else "text/csv; charset=utf-8")
        response.content_type = ctype
        response.set_header(
            "Content-Disposition",
            f"attachment; filename=\"jzagent_{int(time.time())}{ext}\"; filename*=UTF-8''{quote(display)}",
        )
        return target.read_bytes()

    @app.error(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            response.content_type = "application/json; charset=utf-8"
            return json.dumps({"ok": False, "error": "接口不存在"}, ensure_ascii=False)
        return "Not Found"

    @app.error(500)
    def server_error(err):
        response.content_type = "application/json; charset=utf-8"
        msg = getattr(err, "exception", None)
        detail = str(getattr(err, "body", "") or "")[:300]
        return json.dumps({"ok": False, "error": f"服务内部错误：{detail or msg}"}, ensure_ascii=False)

    return app


def run_server(app: Bottle, host: str = "127.0.0.1", port: int = 18765) -> None:
    bottle.run(app, host=host, port=port, quiet=True, debug=False)


if __name__ == "__main__":
    run_server(create_app(), port=18765)
