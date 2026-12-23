"""工作流一：规范问答。离线抽取式回答为主，可选调用 OpenAI 兼容大模型润色。"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .kb import KnowledgeBase

ACTION_RULES: list[tuple[tuple[str, ...], str]] = [
    (("检验批", "分项工程", "分部工程", "单位工程", "质量验收"),
     "按“检验批→分项工程→分部工程→单位工程”逐级验收；验收前完成施工单位自检，备齐质量控制资料、检验检测报告和验收记录。"),
    (("试块", "试件", "标准养护", "同条件养护", "见证取样"),
     "建立试块/试件留置台账，注明部位、强度等级、留置日期与养护方式；按规定见证取样、及时送检，试验报告归入施工资料。"),
    (("危大工程", "专项施工方案", "专家论证", "超过一定规模"),
     "对照危大工程范围清单逐项判定；专项施工方案经施工单位技术负责人审核、总监理工程师审查后实施，超过一定规模的须组织专家论证并按论证意见修改。"),
    (("临时用电", "漏电保护器", "TN-S", "三级配电", "重复接地"),
     "临时用电组织设计或安全用电措施先行审批；按 TN-S 系统布设三级配电、两级保护，定期检测漏电保护器和重复接地电阻并留存记录。"),
    (("闭水试验", "严密性试验", "水压试验", "试验水头", "灌水试验", "通球试验"),
     "试验前完成管道安装、检查井及支墩混凝土强度验收；编制试验方案，分段试验并做好封堵、排气与安全防护，试验记录经监理签认后归档。"),
    (("隐蔽工程",),
     "隐蔽前完成自检并书面通知监理，验收合格、签认记录（必要时留存影像资料）后方可进入下道工序。"),
    (("基坑", "监测", "报警值"),
     "按设计和规范布设监测点，明确监测频率、报警值与响应流程；达到报警值时立即停工撤人、启动应急预案并通报建设、设计、监理等相关单位。"),
    (("归档", "组卷", "工程文件", "工程资料", "电子档案"),
     "按单位工程、分部、专业、阶段分类组卷；原件优先、签字盖章手续完备，同步编制卷内目录和备考表；电子文件保留版本与电子签章信息。"),
    (("绿色施工", "扬尘", "噪声"),
     "落实围挡、洒水降尘、裸土覆盖、车辆冲洗、噪声监测等“四节一环保”措施，相关检查与监测记录纳入绿色施工资料。"),
    (("钢筋保护层", "结构实体检验", "实体检验"),
     "结构实体检验前编制检验方案并报监理审批，按有代表性的部位随机抽样，由监理见证、项目技术负责人组织实施，必要时委托有资质检测机构完成。"),
    (("材料", "进场", "合格证", "复试"),
     "材料进场执行验收登记，核查合格证、出厂检验报告并按批次见证复试；未经验收或复试不合格的材料不得使用，并做好标识与清退记录。"),
]

GENERIC_ACTIONS = [
    "施工前完成图纸会审和书面技术交底，明确责任人、验收标准与检验频率。",
    "涉及材料、试块的按规定见证取样送检，检测报告与隐蔽验收记录同步归档。",
]

NOTE = "以上为 jz-agent 知识库检索形成的要点答复，条文以正式发布文本及设计文件为准，不替代专项论证与审批程序。"


STRONG_THRESHOLD = 6.0


def _confidence(score: float) -> tuple[str, str]:
    if score >= 15.0:
        return "高", "高"
    if score >= STRONG_THRESHOLD:
        return "中", "中"
    return "低", "低"


def _llm_answer(question: str, hits: list[dict], llm_cfg: dict) -> str:
    base = (llm_cfg.get("base_url") or "").rstrip("/")
    key = llm_cfg.get("api_key") or ""
    model = llm_cfg.get("model") or "deepseek-chat"
    if not base or not key:
        raise RuntimeError("未配置大模型接口")
    ctx = "\n".join(
        f"[{i + 1}] {h['code']}《{h['name']}》{h['section']}（{h['topic']}）：{h['text']}"
        for i, h in enumerate(hits)
    )
    prompt = (
        "你是建筑市政工程技术助手。请仅依据下列规范条文要点回答施工的问题，"
        "先给结论，再列实施要点，引用时标注 [编号]；条文未覆盖的内容请明确说明，不得编造条款号或数值。\n\n"
        f"规范条文：\n{ctx}\n\n问题：{question}"
    )
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "你是严谨的建筑与市政工程施工规范问答助手，回答使用简体中文。"},
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    timeout = float(llm_cfg.get("timeout") or 40)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def answer_question(kb: KnowledgeBase, question: str, top_k: int = 5, llm_cfg: dict | None = None) -> dict:
    t0 = time.perf_counter()
    question = (question or "").strip()
    if not question:
        raise ValueError("请输入问题")
    top_k = max(1, min(int(top_k or 5), 8))
    hits = kb.index.search(question, top_k=top_k)
    top_score = hits[0]["score"] if hits else 0.0
    level, _ = _confidence(top_score)
    strong = top_score >= STRONG_THRESHOLD

    basis_src = hits if strong else []
    basis = [
        {k: h[k] for k in ("id", "code", "name", "section", "topic", "text", "score", "matched")}
        for h in basis_src
    ]

    mode = "extractive"
    llm_text = ""
    if strong and llm_cfg and llm_cfg.get("enabled") and llm_cfg.get("api_key"):
        try:
            llm_text = _llm_answer(question, hits[:5], llm_cfg)
            mode = "llm"
        except Exception as exc:  # 网络/密钥异常时无损回退离线回答
            mode = "llm_fallback"
            llm_text = f"（大模型调用失败，已回退离线检索结果：{type(exc).__name__}）"

    if strong:
        conclusion = hits[0]["text"]
        if mode == "llm":
            conclusion = llm_text
        actions: list[str] = []
        for words, tip in ACTION_RULES:
            if tip in actions:
                continue
            blob = " ".join(f"{h['topic']} {' '.join(h['tags'])} {h['text']}" for h in hits[:3])
            if any(w in blob or w in question for w in words):
                actions.append(tip)
            if len(actions) >= 3:
                break
        for tip in GENERIC_ACTIONS:
            if len(actions) >= 3:
                break
            if tip not in actions:
                actions.append(tip)
    else:
        conclusion = "知识库中未检索到与该问题直接对应的规范条文。建议补充标准编号、分项工程名称或关键术语后重试。"
        actions = list(GENERIC_ACTIONS)
        if hits:
            actions.append("可尝试从以下关联度较低的主题入手：" + "；".join(f"{h['code']} {h['topic']}" for h in hits[:2]) + "。")

    return {
        "question": question,
        "mode": mode,
        "confidence": {"level": level, "score": round(float(top_score), 2)},
        "conclusion": conclusion,
        "basis": basis,
        "actions": actions,
        "note": NOTE,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
        "kb": {"entries": len(kb.entries), "standards": kb.stats["standards"]},
    }
