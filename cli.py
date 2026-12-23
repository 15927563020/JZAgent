"""命令行入口：规范问答、技术标终稿、施工资料整编及无界面服务模式。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .bid import PROJECT_TYPES, generate_bid
from .config import ConfigStore
from .docs import audit_docs, generate_catalog, list_doc_types
from .kb import KnowledgeBase
from .paths import AppPaths, setup_logging
from .qa import answer_question
from .server import create_app, run_server


def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _print_json(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jz-agent", description="jz-agent 建筑市政智能助手命令行")
    parser.add_argument("--version", action="version", version=f"jz-agent {__version__}")
    parser.add_argument("--data-dir", dest="data_dir", default=None, help="数据目录（默认 %%LOCALAPPDATA%%\\JZAgent）")
    parser.add_argument("--serve", action="store_true", help="仅启动本地 Web 服务（不打开桌面窗口）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18765)
    sub = parser.add_subparsers(dest="cmd")

    p_qa = sub.add_parser("qa", help="规范问答")
    p_qa.add_argument("question", help="施工规范问题")
    p_qa.add_argument("--top-k", type=int, default=5)
    p_qa.add_argument("--json", action="store_true")

    p_bid = sub.add_parser("bid", help="生成技术标终稿（.docx）")
    p_bid.add_argument("--input", "-i", default=None, help="参数 JSON 文件")
    p_bid.add_argument("--project", default=None, help="工程名称")
    p_bid.add_argument("--type", dest="project_type", default=None, choices=PROJECT_TYPES, help="工程类型")
    p_bid.add_argument("--location", default=None)
    p_bid.add_argument("--client", default=None, help="建设单位/招标人")
    p_bid.add_argument("--bidder", default=None, help="投标人")
    p_bid.add_argument("--supervisor", default=None, help="监理单位")
    p_bid.add_argument("--designer", default=None, help="设计单位")
    p_bid.add_argument("--scale", default=None, help="建设规模及内容")
    p_bid.add_argument("--duration", type=int, default=None, help="工期（日历天）")
    p_bid.add_argument("--start-date", default=None, help="计划开工日期 YYYY-MM-DD")
    p_bid.add_argument("--quality", default=None, help="质量目标")
    p_bid.add_argument("--manager", default=None)
    p_bid.add_argument("--tech-leader", default=None)
    p_bid.add_argument("--out", default=None, help="输出目录")
    p_bid.add_argument("--json", action="store_true")

    p_docs = sub.add_parser("docs", help="施工资料整编")
    dsub = p_docs.add_subparsers(dest="docs_cmd")
    p_types = dsub.add_parser("types", help="列出支持的工程类型")
    p_types.add_argument("--json", action="store_true")

    p_cat = dsub.add_parser("catalog", help="生成施工资料组卷目录")
    p_cat.add_argument("--type", dest="doc_type", required=True, help="工程类型")
    p_cat.add_argument("--project", required=True, help="工程名称")
    p_cat.add_argument("--compiler", default="", help="编制人")
    p_cat.add_argument("--reviewer", default="", help="审核人")
    p_cat.add_argument("--out", default=None, help="输出目录")
    p_cat.add_argument("--json", action="store_true")

    p_aud = dsub.add_parser("audit", help="核查已收集资料的完整性")
    p_aud.add_argument("--type", dest="doc_type", required=True, help="工程类型")
    p_aud.add_argument("--project", required=True, help="工程名称")
    p_aud.add_argument("--have", default=None, help="已收集资料名称，多个用换行或分号分隔")
    p_aud.add_argument("--have-file", default=None, help="已收集资料清单文本文件（每行一项）")
    p_aud.add_argument("--out", default=None, help="输出目录")
    p_aud.add_argument("--json", action="store_true")

    p_kb = sub.add_parser("kb", help="知识库信息")
    ksub = p_kb.add_subparsers(dest="kb_cmd")
    p_kbs = ksub.add_parser("stats", help="知识库统计")
    p_kbs.add_argument("--json", action="store_true")
    return parser


def _load_have(args) -> str:
    lines: list[str] = []
    if args.have_file:
        p = Path(args.have_file)
        if not p.is_file():
            raise SystemExit(f"清单文件不存在：{p}")
        lines.extend(p.read_text(encoding="utf-8-sig").splitlines())
    if args.have:
        for seg in args.have.replace("，", "\n").replace(";", "\n").replace("；", "\n").splitlines():
            lines.append(seg)
    return "\n".join(x.strip() for x in lines if x and x.strip())


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    paths = AppPaths(args.data_dir)
    setup_logging(paths)

    if args.serve:
        app = create_app(paths)
        print(f"jz-agent v{__version__} 服务已启动：http://{args.host}:{args.port}  (Ctrl+C 结束)")
        run_server(app, args.host, args.port)
        return 0

    cmd = getattr(args, "cmd", None)
    if not cmd:
        parser.print_help()
        return 0

    if cmd == "qa":
        kb = KnowledgeBase()
        cfg = ConfigStore(paths.config_file).load()
        res = answer_question(kb, args.question, top_k=args.top_k, llm_cfg=cfg["llm"])
        if args.json:
            _print_json({"ok": True, **res})
        else:
            print(f"【规范问答】{res['question']}")
            print(f"置信度：{res['confidence']['level']}（相关度 {res['confidence']['score']}） | 模式：{res['mode']} | 耗时：{res['elapsed_ms']}ms")
            print(f"\n结论：{res['conclusion']}\n")
            print("规范依据：")
            for i, b in enumerate(res["basis"], 1):
                print(f"  [{i}] {b['code']}《{b['name']}》{b['section']} · {b['topic']}")
                print(f"      {b['text']}")
            print("\n实施要点：")
            for i, a in enumerate(res["actions"], 1):
                print(f"  {i}. {a}")
            print(f"\n说明：{res['note']}")
        return 0

    if cmd == "bid":
        params: dict = {}
        if args.input:
            p = Path(args.input)
            if not p.is_file():
                raise SystemExit(f"参数文件不存在：{p}")
            params.update(json.loads(p.read_text(encoding="utf-8-sig")))
        overrides = {
            "project_name": args.project, "project_type": args.project_type, "location": args.location,
            "client": args.client, "bidder": args.bidder, "supervisor": args.supervisor,
            "designer": args.designer, "scale": args.scale, "duration_days": args.duration,
            "start_date": args.start_date, "quality_target": args.quality, "manager": args.manager,
            "tech_leader": args.tech_leader,
        }
        for k, v in overrides.items():
            if v is not None:
                params[k] = v
        if not params.get("project_name"):
            raise SystemExit("缺少 --project（工程名称）参数")
        try:
            res = generate_bid(params, args.out or paths.outputs)
        except ValueError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(res)
        else:
            print(f"【技术标终稿】{res['project_name']}（{res['project_type']}，工期 {res['duration_days']} 天）")
            print(f"输出文件：{res['path']}")
            print(f"文档规模：{res['stats']['chapters']} 章 / 约 {res['stats']['chars']} 字 / {res['stats']['tables']} 张表 / 估算 {res['stats']['pages_estimate']} 页")
            print("章节目录：")
            for item in res["outline"]:
                print(f"  - {item}")
        return 0

    if cmd == "docs":
        dcmd = getattr(args, "docs_cmd", None)
        if dcmd == "types":
            types = list_doc_types()
            if args.json:
                _print_json({"ok": True, "types": types})
            else:
                print("支持的工程类型：" + "、".join(types))
            return 0
        if dcmd == "catalog":
            try:
                res = generate_catalog(args.project, args.doc_type, args.compiler, args.reviewer,
                                       args.out or paths.outputs)
            except ValueError as exc:
                print(f"错误：{exc}", file=sys.stderr)
                return 2
            if args.json:
                _print_json(res)
            else:
                s = res["stats"]
                print(f"【施工资料组卷目录】{res['project_name']}（{res['doc_type']}）")
                print(f"输出文件：{res['path']}")
                print(f"配套清单：{res['csv_path']}")
                print(f"目录规模：{s['volumes']} 卷 / {s['items']} 项（必收 {s['required']} 项，按需 {s['optional']} 项）")
            return 0
        if dcmd == "audit":
            have = _load_have(args)
            if not have:
                raise SystemExit("请通过 --have 或 --have-file 提供已收集的资料名称")
            try:
                res = audit_docs(args.project, args.doc_type, have, args.out or paths.outputs)
            except ValueError as exc:
                print(f"错误：{exc}", file=sys.stderr)
                return 2
            if args.json:
                _print_json(res)
            else:
                s = res["summary"]
                print(f"【施工资料完整性核查】{res['project_name']}（{res['doc_type']}）")
                print(f"必收资料 {s['required_total']} 项，已提供 {s['required_matched']} 项，缺失 {s['required_missing']} 项，完整率 {s['rate']}%")
                print(f"核查结论：{res['verdict']}")
                print(f"输出文件：{res['path']}")
                if res["missing_required"]:
                    print("缺失必收资料：")
                    for m in res["missing_required"]:
                        print(f"  - [{m['no']}] {m['name']}（{m['stage']}）")
                if res["unmatched"]:
                    print("未匹配条目（请人工核对）：" + "；".join(res["unmatched"]))
            return 0
        print("请指定子命令：types | catalog | audit", file=sys.stderr)
        return 2

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
