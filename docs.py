"""工作流三：施工资料整编——组卷目录生成与资料完整性核查。"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from . import __version__
from .docx_kit import (ACCENT_FILL, GRAY, add_table, bullet_line, heading, new_document, para, page_break,
                       set_cell_shading, spacer)
from .kb import load_catalogs
from .util import now_stamp, now_text, safe_slug, today_cn, unique_path

_PUNCT = re.compile(r"[\s\u3000\d\.、,，;；:：\-_—（）()\[\]【】《》<>〈〉“”\"'·]+")


def list_doc_types() -> list[str]:
    return list(load_catalogs()["types"].keys())


def _get_type(doc_type: str) -> dict:
    types = load_catalogs()["types"]
    if doc_type not in types:
        raise ValueError(f"不支持的工程类型：{doc_type}，可选：{'、'.join(types.keys())}")
    return types[doc_type]


def normalize_name(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"^[\(（]?\d+[\)）]?[\.、\s]+", "", s)
    return _PUNCT.sub("", s)


def _bigrams(s: str) -> set[str]:
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def name_similarity(a: str, b: str) -> float:
    """两个资料名称的相似度（0~1）：精确/包含优先，其次字二元组 Dice 系数。"""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    short, long_ = (na, nb) if len(na) <= len(nb) else (nb, na)
    if len(short) >= 4 and short in long_:
        return 0.95
    ga, gb = _bigrams(na), _bigrams(nb)
    if not ga or not gb:
        return 0.0
    return round(2 * len(ga & gb) / (len(ga) + len(gb)), 3)


def _flat_items(doc_type: str) -> list[dict]:
    t = _get_type(doc_type)
    out = []
    for v in t["volumes"]:
        for it in v["items"]:
            out.append({**it, "vol_code": v["code"], "vol_name": v["name"]})
    return out


def _split_lines(text_or_list) -> list[str]:
    if isinstance(text_or_list, str):
        raw = re.split(r"[\r\n]+", text_or_list)
    else:
        raw = list(text_or_list or [])
    out = []
    for line in raw:
        s = str(line).strip().strip('"').strip("'")
        if s:
            out.append(s)
    return out


# --------------------------------------------------------------------------- 组卷目录
def generate_catalog(project_name: str, doc_type: str, compiler: str = "", reviewer: str = "",
                     out_dir: Path | str | None = None, include_optional: bool = True) -> dict:
    project_name = (project_name or "").strip() or "未命名工程"
    t = _get_type(doc_type)
    volumes = t["volumes"]
    all_items = _flat_items(doc_type)
    req_n = sum(1 for it in all_items if it["required"])
    opt_n = len(all_items) - req_n
    compiler = (compiler or "").strip() or "（编制人）"
    reviewer = (reviewer or "").strip() or "（审核人）"
    date_text = today_cn()

    doc = new_document(
        title=f"{project_name} 施工资料组卷目录",
        subject=f"{doc_type}施工资料整编",
        author="jz-agent",
        keywords=f"施工资料,组卷目录,{doc_type}",
        header_text=f"{project_name} · 施工资料组卷目录",
    )
    spacer(doc, 6)
    para(doc, "施工资料组卷目录", size=24, cn="黑体", bold=True, align="center", indent=False, space_before=14)
    spacer(doc, 6)
    para(doc, project_name, size=16, align="center", indent=False, color=GRAY, space_after=10)
    add_table(doc, [], [
        ["工程名称", project_name],
        ["工程类型", f"{doc_type}（{t['system']}）"],
        ["资料卷数", f"共 {len(volumes)} 卷 / {len(all_items)} 项（必收 {req_n} 项，按需 {opt_n} 项）"],
        ["编制人", compiler],
        ["审核人", reviewer],
        ["编制日期", date_text],
    ], widths=[3.0, 12.0], font_size=10, aligns=["center", "left"], zebra=False)
    spacer(doc, 8)
    para(doc, "说明：本目录依据《建筑工程资料管理规程》（JGJ/T 185）及市政基础设施工程施工资料分类要求整编，"
              "资料应与施工进度同步形成、同步编号；具体工程应以施工合同、设计文件、现行验收标准及工程所在地城建档案主管部门要求为准。"
              "表中“备注”标注“按需”的为条件性资料，发生时必须收集齐全。", size=10.5)
    page_break(doc)

    total_rows = 0
    for vi, v in enumerate(volumes):
        heading(doc, f"{v['name']}（{v['code']}）", 2, page_break_before=(vi > 0))
        rows = []
        for i, it in enumerate(v["items"], 1):
            if not include_optional and not it["required"]:
                continue
            note = it.get("note") or ("必收" if it["required"] else "按需")
            rows.append([str(i), it["no"], it["name"], it["stage"], "1", "", note])
        total_rows += len(rows)
        add_table(doc, ["序号", "资料编号", "资料名称", "形成阶段", "份数", "页数", "备注"], rows,
                  widths=[1.0, 1.9, 7.1, 1.6, 1.1, 1.3, 1.6], font_size=9,
                  aligns=["center", "center", "left", "center", "center", "center", "center"])
        spacer(doc, 6)

    spacer(doc, 10)
    para(doc, "组卷责任签认", size=12, bold=True, cn="黑体", indent=False, space_before=8, space_after=4)
    add_table(doc, [], [
        ["编制人（签字）", "", "日期", ""],
        ["审核人（签字）", "", "日期", ""],
        ["技术负责人（签字）", "", "日期", ""],
    ], widths=[3.6, 4.2, 1.8, 4.2], font_size=10, aligns=["center", "left", "center", "left"], zebra=False)

    out_dir = Path(out_dir) if out_dir else Path.cwd()
    base = f"施工资料组卷目录_{safe_slug(project_name)}_{safe_slug(doc_type, 8)}_{now_stamp()}"
    docx_path = unique_path(out_dir, base, ".docx")
    doc.save(str(docx_path))
    csv_path = docx_path.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["卷号", "卷名", "序号", "资料编号", "资料名称", "形成阶段", "是否必收", "备注"])
        for v in volumes:
            for i, it in enumerate(v["items"], 1):
                w.writerow([v["code"], v["name"], i, it["no"], it["name"], it["stage"],
                            "是" if it["required"] else "否", it.get("note", "")])

    return {
        "ok": True,
        "workflow": "docs.catalog",
        "path": str(docx_path),
        "csv_path": str(csv_path),
        "filename": docx_path.name,
        "project_name": project_name,
        "doc_type": doc_type,
        "stats": {"volumes": len(volumes), "items": len(all_items), "required": req_n, "optional": opt_n,
                  "rows_in_doc": total_rows, "pages_estimate": max(1, round(total_rows / 26 + 1))},
        "generated_at": now_text(),
        "engine": f"jz-agent v{__version__}",
    }


# --------------------------------------------------------------------------- 完整性核查
def audit_docs(project_name: str, doc_type: str, have_items, out_dir: Path | str | None = None,
               threshold: float = 0.6) -> dict:
    project_name = (project_name or "").strip() or "未命名工程"
    t = _get_type(doc_type)
    items = _flat_items(doc_type)
    provided = _split_lines(have_items)
    if not provided:
        raise ValueError("请至少填写一项已收集的资料名称")

    candidates = list(range(len(items)))
    matched: list[dict] = []
    used: set[int] = set()
    for raw in provided:
        best_idx, best_score = None, 0.0
        for idx in candidates:
            if idx in used:
                continue
            score = name_similarity(raw, items[idx]["name"])
            if score > best_score:
                best_idx, best_score = idx, score
        if best_idx is not None and best_score >= threshold:
            used.add(best_idx)
            it = items[best_idx]
            matched.append({"input": raw, "no": it["no"], "name": it["name"], "volume": it["vol_name"],
                            "vol_code": it["vol_code"], "required": it["required"], "score": best_score})
        else:
            matched.append({"input": raw, "no": "", "name": "", "volume": "", "vol_code": "",
                            "required": None, "score": best_score})

    ok_matches = [m for m in matched if m["name"]]
    unmatched_inputs = [m for m in matched if not m["name"]]
    matched_ids = {m["no"] for m in ok_matches}
    missing_all = [it for it in items if it["required"] and it["no"] not in matched_ids]
    missing_optional = [it for it in items if (not it["required"]) and it["no"] not in matched_ids]
    total_req = sum(1 for it in items if it["required"])
    got_req = sum(1 for m in ok_matches if m["required"])
    total_opt = len(items) - total_req
    got_opt = len(ok_matches) - got_req
    rate = round(got_req / total_req * 100, 1) if total_req else 0.0

    vol_stats = []
    for v in t["volumes"]:
        v_items = [it for it in items if it["vol_code"] == v["code"]]
        v_req = [it for it in v_items if it["required"]]
        v_got = [it for it in v_req if it["no"] in matched_ids]
        v_missing = len(v_req) - len(v_got)
        vol_stats.append({
            "vol_code": v["code"], "vol_name": v["name"], "required": len(v_req), "got": len(v_got),
            "missing": v_missing, "rate": round(len(v_got) / len(v_req) * 100, 1) if v_req else 100.0,
        })

    if rate >= 100:
        verdict = "必收资料已全部提供，资料齐全。建议继续核对签字盖章、原件份数、编号连续性及按卷装订情况。"
    elif rate >= 80:
        verdict = f"资料基本齐全，尚有 {len(missing_all)} 项必收资料缺失，建议在对应分部工程验收前补齐。"
    elif rate >= 50:
        verdict = f"资料完整性不足，尚有 {len(missing_all)} 项必收资料缺失，需制定补交计划并明确责任人。"
    else:
        verdict = f"资料缺失较多（缺 {len(missing_all)} 项必收资料），存在竣工档案验收风险，建议立即组织专项整编。"

    generated_at = now_text()
    doc = new_document(
        title=f"{project_name} 施工资料完整性核查报告",
        subject=f"{doc_type}施工资料整编",
        author="jz-agent",
        keywords=f"施工资料,完整性核查,{doc_type}",
        header_text=f"{project_name} · 施工资料完整性核查报告",
    )
    para(doc, "施工资料完整性核查报告", size=22, cn="黑体", bold=True, align="center", indent=False, space_before=6, space_after=6)
    para(doc, project_name, size=14, align="center", indent=False, color=GRAY, space_after=8)

    add_table(doc, ["核查项目", "内容"], [
        ["工程名称", project_name],
        ["工程类型", f"{doc_type}（{t['system']}）"],
        ["应提供必收资料", f"{total_req} 项"],
        ["实际匹配必收资料", f"{got_req} 项"],
        ["必收资料完整率", f"{rate}%"],
        ["缺失必收资料", f"{len(missing_all)} 项"],
        ["按需资料已提供", f"{got_opt}/{total_opt} 项"],
        ["未匹配条目", f"{len(unmatched_inputs)} 条"],
        ["核查日期", generated_at],
    ], widths=[4.2, 11.0], font_size=10, aligns=["center", "left"], zebra=True)
    spacer(doc, 4)
    para(doc, "核查结论：" + verdict, size=11, bold=True, cn="黑体", indent=False, space_before=4, space_after=4)

    heading(doc, "一、分卷完整性统计", 2)
    rows = [[s["vol_code"], s["vol_name"], str(s["required"]), str(s["got"]), str(s["missing"]), f"{s['rate']}%"]
            for s in vol_stats]
    add_table(doc, ["卷号", "卷名", "必收项数", "已提供", "缺失", "完整率"], rows,
              widths=[1.6, 6.4, 2.2, 2.0, 1.6, 1.8], font_size=9.5,
              aligns=["center", "left", "center", "center", "center", "center"])
    spacer(doc, 4)
    para(doc, "完整率进度", size=11, bold=True, cn="黑体", indent=False, space_before=6, space_after=3)
    done = int(round(rate / 5))
    para(doc, "■" * done + "□" * (20 - done) + f"  {rate}%", size=11, indent=False, color=GRAY)

    heading(doc, "二、缺失必收资料清单", 2)
    if missing_all:
        rows = [[str(i), it["vol_code"], it["no"], it["name"], it["stage"],
                 it.get("note") or "缺失，需补齐"] for i, it in enumerate(missing_all, 1)]
        add_table(doc, ["序号", "卷号", "资料编号", "资料名称", "形成阶段", "处理建议"], rows,
                  widths=[1.0, 1.1, 1.8, 6.3, 1.6, 3.8], font_size=9,
                  aligns=["center", "center", "center", "left", "center", "left"])
    else:
        para(doc, "无缺失必收资料。")

    heading(doc, "三、已匹配资料清单", 2)
    if ok_matches:
        rows = []
        for i, m in enumerate(sorted(ok_matches, key=lambda x: x["no"]), 1):
            rows.append([str(i), m["input"], m["no"], m["name"], f"{int(round(m['score'] * 100))}%",
                         "是" if m["required"] else "按需"])
        add_table(doc, ["序号", "已收集资料名称", "匹配编号", "对应目录资料", "相似度", "类别"], rows,
                  widths=[1.0, 4.6, 1.7, 5.4, 1.5, 1.4], font_size=9,
                  aligns=["center", "left", "center", "left", "center", "center"])
    else:
        para(doc, "暂无可匹配的目录内资料。")

    if unmatched_inputs:
        heading(doc, "四、未匹配条目（需人工核对）", 2)
        rows = [[str(i), m["input"], "目录中未找到名称相符的资料，请核对名称或确认是否属于其他工程/专业目录"]
                for i, m in enumerate(unmatched_inputs, 1)]
        add_table(doc, ["序号", "填写的资料名称", "说明"], rows, widths=[1.0, 7.0, 7.6], font_size=9,
                  aligns=["center", "left", "left"])

    heading(doc, "五、整编建议", 2)
    tips = [
        "资料应与施工进度同步形成，做到“随施工、随记录、随签认、随收集”，避免竣工前集中补做。",
        "每卷按“卷内目录—资料原件—备考表”顺序组卷，卷内资料编号连续、与目录一致，签字盖章手续完备。",
        "优先补齐缺失的必收资料；涉及检测报告、功能性试验记录的，核对报告结论与对应检验批、分项工程验收记录是否闭合。",
        "按需类资料（如桩基检测、预应力记录、顶管记录等）一旦发生，应与必收资料同等管理并纳入相应卷册。",
    ]
    for i, tip in enumerate(tips, 1):
        para(doc, f"（{i}）{tip}", size=10.5)

    spacer(doc, 10)
    add_table(doc, [], [
        ["核查人（签字）", "", "复核人（签字）", "", "日期", ""],
    ], widths=[2.6, 2.8, 2.6, 2.8, 1.4, 2.4], font_size=9.5,
        aligns=["center", "left", "center", "left", "center", "left"], zebra=False)

    out_dir = Path(out_dir) if out_dir else Path.cwd()
    base = f"施工资料核查报告_{safe_slug(project_name)}_{safe_slug(doc_type, 8)}_{now_stamp()}"
    docx_path = unique_path(out_dir, base, ".docx")
    doc.save(str(docx_path))
    csv_path = docx_path.with_name(docx_path.stem + "_缺失清单.csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["序号", "卷号", "资料编号", "资料名称", "形成阶段", "处理建议"])
        for i, it in enumerate(missing_all, 1):
            w.writerow([i, it["vol_code"], it["no"], it["name"], it["stage"], it.get("note") or "缺失，需补齐"])

    return {
        "ok": True,
        "workflow": "docs.audit",
        "path": str(docx_path),
        "csv_path": str(csv_path),
        "filename": docx_path.name,
        "project_name": project_name,
        "doc_type": doc_type,
        "verdict": verdict,
        "summary": {
            "required_total": total_req, "required_matched": got_req, "required_missing": len(missing_all),
            "optional_total": total_opt, "optional_matched": got_opt, "rate": rate,
            "provided_lines": len(provided), "unmatched_lines": len(unmatched_inputs),
        },
        "volume_stats": vol_stats,
        "missing_required": [{"no": it["no"], "name": it["name"], "volume": it["vol_code"], "stage": it["stage"]}
                             for it in missing_all],
        "matched": [{"input": m["input"], "no": m["no"], "name": m["name"], "score": m["score"],
                     "required": m["required"]} for m in sorted(ok_matches, key=lambda x: x["no"])],
        "unmatched": [m["input"] for m in unmatched_inputs],
        "generated_at": generated_at,
        "engine": f"jz-agent v{__version__}",
    }
