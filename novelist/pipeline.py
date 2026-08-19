"""管线核心：状态机驱动的工作流。

阶段：premise(立意) → bible(故事圣经) → volume(卷纲) → writing(逐章自动循环) → done
前三个阶段生成后进入 *_pending 状态，等待人工 approve / revise；
writing 阶段全自动，但支持对最新一章 revise --chapter。
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import yaml

from . import bible, context, prompts, state
from .config import ProjectConfig, load_project, PROJECT_YAML_TEMPLATE
from .llm import LLM, parse_json_block

MAX_REVISIONS = 2  # 每章最多自动修订轮数，超过则带病接受并记录

# 中文 AI 腔黑名单（确定性扫描，与 LLM 文风审计双保险）
BLACKLIST = [
    "不禁", "不由得", "不由自主地", "嘴角勾起", "勾起一抹", "嘴角上扬",
    "眼底闪过", "眼中闪过一丝", "轻声道", "淡淡道", "缓缓开口",
    "针落可闻", "空气仿佛凝固", "时间仿佛静止", "深邃的目光",
    "微微一愣", "心中一暖", "嘴角抽搐",
]

TASK_TEMPERATURE = {
    "premise": 0.9, "worldview": 0.8, "characters": 0.8, "main_outline": 0.8,
    "extract_ledger": 0.3, "volume_outline": 0.8, "chapter_beats": 0.7,
    "draft_chapter": 0.9, "revise_chapter": 0.7,
    "consistency_check": 0.2, "style_audit": 0.2, "extract_state": 0.2,
    "summarize_chapter": 0.3,
}


# ---------- 工具 ----------

def _llm(cfg: ProjectConfig, role: str) -> LLM:
    return LLM(cfg.models[role])


def _call(cfg: ProjectConfig, role: str, task: str, *, max_tokens: int = 4000,
          hints: dict | None = None, **variables) -> str:
    system, user = prompts.render(cfg.root, task, **variables)
    return _llm(cfg, role).complete(
        task, system, user,
        json_mode=False, max_tokens=max_tokens,
        temperature=TASK_TEMPERATURE.get(task, 0.7), hints=hints,
    )


def _call_json(cfg: ProjectConfig, role: str, task: str, *, max_tokens: int = 4000,
               hints: dict | None = None, **variables):
    """JSON 类任务：解析失败（截断/格式错误）自动重试一次。"""
    system, user = prompts.render(cfg.root, task, **variables)
    llm = _llm(cfg, role)
    last_err: Exception | None = None
    for _attempt in range(2):
        raw = llm.complete(
            task, system, user,
            json_mode=True, max_tokens=max_tokens,
            temperature=TASK_TEMPERATURE.get(task, 0.3), hints=hints,
        )
        try:
            return parse_json_block(raw)
        except Exception as e:  # noqa: BLE001 - 截断/非法 JSON 统一重试
            last_err = e
    raise LLMError(f"JSON 解析失败（task={task}）：{last_err}")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _note_suffix(note: str) -> str:
    return f"\n\n【人工修改意见，必须采纳】\n{note}" if note else ""


# ---------- 新建项目 ----------

def new_project(directory: Path, seed: str = "", title: str = "未命名") -> str:
    directory = directory.resolve()
    if (directory / "project.yaml").exists():
        raise FileExistsError(f"{directory} 已是 novelist 项目")
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "bible").mkdir(exist_ok=True)
    (directory / "volumes").mkdir(exist_ok=True)
    (directory / "style").mkdir(exist_ok=True)

    seed_block = "\n  ".join(seed.splitlines()) if seed else ""
    _write(directory / "project.yaml",
           PROJECT_YAML_TEMPLATE.format(title=title, seed=seed_block))

    guide_src = Path(__file__).parent / "assets" / "style_guide.md"
    shutil.copy2(guide_src, directory / "style" / "style_guide.md")

    state.save(directory, state.State())
    return (
        f"已创建项目：{directory}\n"
        f"下一步：\n"
        f"  1. 编辑 project.yaml 确认模型配置，设置 API key 环境变量\n"
        f"  2. （可选）编辑 style/style_guide.md 定制风格\n"
        f"  3. 运行 novelist run 生成立意"
    )


# ---------- 阶段：立意 ----------

def gen_premise(cfg: ProjectConfig, note: str = "") -> str:
    out = _call(cfg, "planner", "premise", max_tokens=3000,
                seed=cfg.seed or "（无种子，请自由发挥，优先有长线冲突引擎的网文题材）",
                note=_note_suffix(note))
    _write(bible.bible_dir(cfg.root) / "premise.md", out)
    return "已生成 bible/premise.md（立意候选），请审阅并选定（修改文首 selected 编号）"


def _selected_premise(root: Path) -> tuple[str, int]:
    text = _read(bible.bible_dir(root) / "premise.md")
    m = re.search(r"^---\s*\n(.*?)\n---", text, re.S)
    selected = 1
    if m:
        sm = re.search(r"selected:\s*(\d+)", m.group(1))
        if sm:
            selected = int(sm.group(1))
    return text, selected


# ---------- 阶段：故事圣经 ----------

def gen_bible(cfg: ProjectConfig, note: str = "") -> str:
    premise_text, selected = _selected_premise(cfg.root)
    premise = premise_text + f"\n\n（人工选定的立意：候选{selected}。若为单候选则直接使用。）"

    worldview = _call(cfg, "planner", "worldview", max_tokens=3000,
                      premise=premise, note=_note_suffix(note))
    _write(bible.bible_dir(cfg.root) / "worldview.md", worldview)

    chars = _call_json(cfg, "planner", "characters", max_tokens=4000,
                       premise=premise, worldview=worldview, note=_note_suffix(note))
    bible.save_characters(cfg.root, chars)
    names = "、".join(c.get("name", "?") for c in chars.get("characters", []))

    outline = _call(cfg, "planner", "main_outline", max_tokens=4000,
                    premise=premise, worldview=worldview,
                    characters=yaml.safe_dump(chars, allow_unicode=True),
                    note=_note_suffix(note))
    _write(bible.bible_dir(cfg.root) / "main_outline.md", outline)

    ledger = _call_json(cfg, "planner", "extract_ledger", max_tokens=3000,
                        outline=outline, characters=names,
                        n_chapters=str(cfg.target_chapters))
    bible.save_ledger(cfg.root, ledger)
    n_hooks = len(ledger.get("foreshadowing", []))

    _write(bible.timeline_path(cfg.root), "# 时间线\n\n")
    return (f"已生成故事圣经：worldview.md / characters.yaml（{names}）/ "
            f"main_outline.md / foreshadowing.yaml（{n_hooks} 条伏笔），请审阅")


# ---------- 阶段：卷纲 ----------

def gen_volume(cfg: ProjectConfig, note: str = "") -> str:
    data = _call_json(
        cfg, "planner", "volume_outline", max_tokens=4000,
        premise=_read(bible.bible_dir(cfg.root) / "premise.md"),
        outline=_read(bible.bible_dir(cfg.root) / "main_outline.md"),
        ledger=yaml.safe_dump(bible.load_ledger(cfg.root), allow_unicode=True),
        n_chapters=str(cfg.target_chapters), chapter_words=str(cfg.chapter_words),
        note=_note_suffix(note),
        hints={"n_chapters": cfg.target_chapters, "chapter_words": cfg.chapter_words},
    )
    vdir = bible.volume_dir(cfg.root, 1)
    _write(vdir / "chapters.yaml",
           yaml.safe_dump(data, allow_unicode=True, sort_keys=False))

    lines = [f"# {data.get('volume_title', '第一卷')}\n", data.get("synopsis", ""), "\n## 章节列表\n"]
    for ch in data.get("chapters", []):
        hooks = []
        if ch.get("plant"):
            hooks.append("埋 " + ",".join(ch["plant"]))
        if ch.get("payoff"):
            hooks.append("收 " + ",".join(ch["payoff"]))
        lines.append(
            f"- 第{ch['number']}章《{ch.get('title')}》（{'、'.join(ch.get('emotion_tags') or [])}）"
            f"{'｜' + '；'.join(hooks) if hooks else ''}\n  {ch.get('synopsis')}"
        )
    _write(vdir / "outline.md", "\n".join(lines))
    return f"已生成 volumes/vol_01/outline.md（{len(data.get('chapters', []))} 章规划），请审阅"


# ---------- 阶段：写作循环 ----------

def _load_chapters(cfg: ProjectConfig) -> list[dict]:
    data = yaml.safe_load(_read(bible.chapters_yaml_path(cfg.root))) or {}
    return data.get("chapters", [])


def _render_beats_md(beats: dict) -> str:
    lines = []
    for sc in beats.get("scenes", []):
        lines.append(f"### 场景{sc.get('seq')}：{sc.get('location')}（{sc.get('emotion')}）")
        lines.append(f"出场：{'、'.join(sc.get('characters') or [])}｜目的：{sc.get('purpose')}")
        for b in sc.get("beats", []):
            lines.append(f"- {b}")
        if sc.get("style_notes"):
            lines.append(f"写法提示：{sc['style_notes']}")
        lines.append("")
    lines.append(f"章尾钩子：{beats.get('chapter_hook', '无')}")
    if beats.get("foreshadowing_action"):
        lines.append(f"伏笔动作：{beats['foreshadowing_action']}")
    return "\n".join(lines)


def _scan_blacklist(text: str) -> list[str]:
    return [f"命中黑名单词「{w}」×{text.count(w)}" for w in BLACKLIST if w in text]


SIMILE_WORDS = ("像", "仿佛", "似的", "宛如", "如同", "好似")
# "像"的常见非比喻构词，统计时排除
SIMILE_EXCLUDE = ("偶像", "好像", "想象", "画像", "雕像", "群像", "头像", "录像", "影像")
SIMILE_MAX_PER_1000 = 4.0  # 明喻每千字配额，超出即打回修订


def _scan_patterns(text: str) -> list[str]:
    """AI 句式确定性扫描：顶针比喻、三连重复、明喻密度（比 LLM 审计更硬）。"""
    hits = []
    for m in re.finditer(r"([一-龥]{1,4})，\1得像", text):
        hits.append(f"命中顶针式比喻「{m.group(0)}」——黑名单句式，改为白描")
    for sent in re.split(r"[。！？；…\n]", text):
        for w in ("没有", "不是", "无法", "不再", "不能"):
            if sent.count(w) >= 3:
                hits.append(f"命中三连重复句式「{w}」：{sent.strip()[:40]}")
                break
    chars = max(len(re.sub(r"\s", "", text)), 1)
    n_simile = text.count("像") - sum(text.count(w) for w in SIMILE_EXCLUDE)
    n_simile += sum(text.count(w) for w in SIMILE_WORDS[1:])
    density = n_simile / (chars / 1000)
    if density > SIMILE_MAX_PER_1000:
        hits.append(
            f"明喻密度超标：约{n_simile}处/{chars}字（{density:.1f}/千字，上限{SIMILE_MAX_PER_1000:.0f}），"
            f"删减到只留最有力的一两处，其余改为白描或动作"
        )
    return hits


def _format_issues(issues: list[dict]) -> str:
    lines = []
    for i, it in enumerate(issues, 1):
        if isinstance(it, str):
            lines.append(f"{i}. {it}")
        else:
            lines.append(
                f"{i}. [{it.get('type', '?')}/{it.get('severity', '?')}] "
                f"{it.get('problem', '')}"
                + (f"（原文：{it['quote']}）" if it.get("quote") else "")
                + (f" 建议：{it['suggestion']}" if it.get("suggestion") else "")
            )
    return "\n".join(lines)


def _run_audits(cfg: ProjectConfig, text: str, entry: dict, chapter: int) -> tuple[list, dict]:
    """一致性检查 + 文风审计 + 确定性黑名单扫描，返回 (问题清单, 原始结果)。"""
    issues: list = []
    results: dict = {}

    consistency = _call_json(
        cfg, "auditor", "consistency_check", max_tokens=2500,
        chapter_text=text,
        characters_state=context.characters_brief(cfg.root, entry.get("characters")),
        ledger_active=context.foreshadowing_brief(cfg.root, chapter),
        timeline=_read(bible.timeline_path(cfg.root)),
        summaries="\n".join(bible.read_summaries(cfg.root, chapter)),
    )
    results["consistency"] = consistency
    issues += [{**i, "type": f"一致性/{i.get('type', '')}"} for i in consistency.get("issues", [])]

    style = _call_json(
        cfg, "auditor", "style_audit", max_tokens=2500,
        chapter_text=text,
        style_guide=_read(cfg.root / "style" / "style_guide.md"),
        emotion_tags="、".join(entry.get("emotion_tags") or []),
    )
    results["style"] = style
    issues += [{**i, "type": f"文风/{i.get('type', '')}"} for i in style.get("issues", [])]

    hits = _scan_blacklist(text) + _scan_patterns(text)
    results["blacklist"] = hits
    issues += [{"type": "文风/黑名单", "severity": "高", "problem": h,
                "suggestion": "删除或改写该表达"} for h in hits]
    return issues, results


def _write_chapter(cfg: ProjectConfig, entry: dict, note: str = "") -> str:
    """写一章：章纲 → 正文 → 质量门（审计+修订循环）→ 状态回写。"""
    root, n = cfg.root, entry["number"]
    chdir = bible.chapter_dir(root, n)
    ch_info = yaml.safe_dump(entry, allow_unicode=True, sort_keys=False)

    # 1. 章纲（beats）
    beats = _call_json(
        cfg, "planner", "chapter_beats", max_tokens=3000,
        chapter_info=ch_info,
        characters_brief=context.characters_brief(root, entry.get("characters")),
        foreshadowing_action=context.foreshadowing_brief(root, n),
        prev_summary="\n".join(bible.read_summaries(root, n)),
        note=_note_suffix(note),
        hints={"emotion": (entry.get("emotion_tags") or [""])[0]},
    )
    _write(chdir / "beats.yaml", yaml.safe_dump(beats, allow_unicode=True, sort_keys=False))
    beats_text = _render_beats_md(beats)
    _write(chdir / "beats.md", beats_text)

    # 2. 正文
    draft_context = context.build_draft_context(root, entry, beats_text)
    word_target = str(entry.get("word_target") or cfg.chapter_words)
    draft = _call(
        cfg, "writer", "draft_chapter",
        max_tokens=max(int(word_target) * 2, 4000),
        style_guide=_read(root / "style" / "style_guide.md"),
        emotion_tags="、".join(entry.get("emotion_tags") or []),
        word_target=word_target,
        context=draft_context,
        hints={"title": entry.get("title", f"第{n}章")},
    )

    # 3. 质量门：审计 → 带问题清单修订，最多 MAX_REVISIONS 轮
    issues, audit_results, final_status = [], {}, "clean"
    for attempt in range(MAX_REVISIONS + 1):
        issues, audit_results = _run_audits(cfg, draft, entry, n)
        if not issues:
            final_status = "clean"
            break
        final_status = "accepted_with_issues"
        if attempt < MAX_REVISIONS:
            draft = _call(
                cfg, "writer", "revise_chapter",
                max_tokens=max(int(word_target) * 2, 4000),
                original=draft, issues=_format_issues(issues), note=note,
                hints={"original": draft, "note": _format_issues(issues)},
            )
    _write(chdir / "draft.md", draft)
    _write(chdir / "audit.yaml", yaml.safe_dump(
        {"status": final_status, "remaining_issues": issues, "detail": audit_results},
        allow_unicode=True, sort_keys=False))

    # 4. 状态回写（先快照，供 revise --chapter 回滚）
    bible.snapshot_bible(root, n)
    changes = _call_json(
        cfg, "planner", "extract_state", max_tokens=2500,
        chapter_text=draft,
        characters_state=context.characters_brief(root, entry.get("characters")),
        chapter=str(n),
        hints={"chapter": n},
    )
    chars_data = bible.load_characters(root)
    log = bible.apply_state_updates(chars_data, changes.get("characters", []))
    bible.save_characters(root, chars_data)

    ledger = bible.load_ledger(root)
    log += bible.ledger_mark(ledger, n)
    log += bible.ledger_append_new(ledger, n, changes.get("new_foreshadowing") or [])
    bible.save_ledger(root, ledger)

    for ev in changes.get("timeline_events") or []:
        with bible.timeline_path(root).open("a", encoding="utf-8") as f:
            f.write(f"- 第{ev.get('chapter', n)}章：{ev.get('desc', '')}\n")

    summary = _call(cfg, "planner", "summarize_chapter", max_tokens=800,
                    chapter_text=draft)
    _write(chdir / "summary.md", summary)
    _write(chdir / "writeback.log", "\n".join(log) or "（无状态变化）")

    word_count = len(re.sub(r"\s", "", draft))
    return f"第{n}章完成（{word_count} 字，质量门：{final_status}）"


# ---------- 状态机推进 ----------

def advance(root: Path, max_chapters: int | None = None) -> str:
    cfg = load_project(root)
    st = state.load(root)
    if st.is_pending:
        return status(root)
    if st.stage == "premise":
        msg = gen_premise(cfg)
        st.stage = "premise_pending"
    elif st.stage == "bible":
        msg = gen_bible(cfg)
        st.stage = "bible_pending"
    elif st.stage == "volume":
        msg = gen_volume(cfg)
        st.stage = "volume_pending"
    elif st.stage == "writing":
        chapters = _load_chapters(cfg)
        total = len(chapters)
        if not chapters:
            raise RuntimeError("chapters.yaml 为空，请先完成卷纲阶段")
        done, written = [], 0
        while st.chapter <= total:
            if max_chapters is not None and written >= max_chapters:
                state.save(root, st)
                return f"已写 {written} 章（--max-chapters 限制），当前进度 {st.chapter - 1}/{total}"
            entry = chapters[st.chapter - 1]
            done.append(_write_chapter(cfg, entry))
            st.chapter += 1
            st.revisions = 0
            written += 1
            state.save(root, st)  # 每章落盘，支持断点续跑
        st.stage = "done"
        msg = "\n".join(done) + f"\n全部 {total} 章完成。"
    elif st.stage == "done":
        return "项目已完成。可用 novelist revise --chapter N \"意见\" 修改章节（仅限最新一章）。"
    else:
        raise RuntimeError(f"未知状态：{st.stage}")
    state.save(root, st)
    return msg + "\n\n" + _next_hint(st)


def approve(root: Path) -> str:
    st = state.load(root)
    if not st.is_pending:
        return "当前没有待批准的产物。" + ("\n" + status(root) if st.stage != "done" else "")
    st.stage = state.NEXT_OF[st.stage]
    st.note = ""
    state.save(root, st)
    return "已批准，继续推进。\n\n" + advance(root)


def revise(root: Path, note: str, chapter: int | None = None) -> str:
    cfg = load_project(root)
    st = state.load(root)
    if chapter is not None:
        return _revise_chapter(cfg, st, chapter, note)
    if not st.is_pending:
        return "当前不在待批准状态，无法修订阶段产物（章节修订请用 --chapter N）。"
    if st.stage == "premise_pending":
        msg = gen_premise(cfg, note)
    elif st.stage == "bible_pending":
        msg = gen_bible(cfg, note)
    elif st.stage == "volume_pending":
        msg = gen_volume(cfg, note)
    else:
        raise RuntimeError(f"不可修订的状态：{st.stage}")
    st.note = note
    state.save(root, st)
    return f"已按意见重新生成（意见：{note}）。\n{msg}"


def _revise_chapter(cfg: ProjectConfig, st: state.State, chapter: int, note: str) -> str:
    chapters = _load_chapters(cfg)
    latest = st.chapter - 1 if st.stage == "writing" else len(chapters)
    if chapter != latest or chapter < 1:
        return (f"v0 只支持修订最新写完的一章（当前为第 {latest} 章），"
                f"因为更早章节的状态已被后续章节继承。")
    entry = chapters[chapter - 1]
    chdir = bible.chapter_dir(cfg.root, chapter)
    if not (chdir / "draft.md").exists():
        return f"第 {chapter} 章还没有正文。"
    bible.restore_bible_snapshot(cfg.root, chapter)
    original = _read(chdir / "draft.md")
    word_target = str(entry.get("word_target") or cfg.chapter_words)
    draft = _call(
        cfg, "writer", "revise_chapter", max_tokens=max(int(word_target) * 2, 4000),
        original=original, issues="", note=note,
        hints={"original": original, "note": note},
    )
    issues, audit_results, final_status = [], {}, "clean"
    for attempt in range(MAX_REVISIONS + 1):
        issues, audit_results = _run_audits(cfg, draft, entry, chapter)
        if not issues:
            break
        final_status = "accepted_with_issues"
        if attempt < MAX_REVISIONS:
            draft = _call(
                cfg, "writer", "revise_chapter", max_tokens=max(int(word_target) * 2, 4000),
                original=draft, issues=_format_issues(issues), note=note,
                hints={"original": draft, "note": _format_issues(issues)},
            )
    _write(chdir / "draft.md", draft)
    _write(chdir / "audit.yaml", yaml.safe_dump(
        {"status": final_status, "remaining_issues": issues, "detail": audit_results},
        allow_unicode=True, sort_keys=False))
    # 重新回写状态（快照已回滚，apply 是幂等追加式的，重复条目会被去重）
    changes = _call_json(
        cfg, "planner", "extract_state", max_tokens=2500,
        chapter_text=draft,
        characters_state=context.characters_brief(cfg.root, entry.get("characters")),
        chapter=str(chapter), hints={"chapter": chapter},
    )
    chars_data = bible.load_characters(cfg.root)
    log = bible.apply_state_updates(chars_data, changes.get("characters", []))
    bible.save_characters(cfg.root, chars_data)
    summary = _call(cfg, "planner", "summarize_chapter", max_tokens=800, chapter_text=draft)
    _write(chdir / "summary.md", summary)
    _write(chdir / "writeback.log", "\n".join(log) or "（无状态变化）")
    return f"第{chapter}章已按意见修订（质量门：{final_status}）。意见：{note}"


def _next_hint(st: state.State) -> str:
    if st.is_pending:
        return "确认无误：novelist approve ｜ 有修改意见：novelist revise \"你的意见\""
    if st.stage == "done":
        return "查看产物：volumes/vol_01/chapters/"
    return "继续推进：novelist run"


# ---------- 状态展示 ----------

def status(root: Path) -> str:
    cfg = load_project(root)
    st = state.load(root)
    lines = [f"项目：{cfg.title}（{root}）", f"阶段：{st.stage}"]
    if st.is_pending:
        review = {
            "premise_pending": ["bible/premise.md（文首 selected 选定立意）"],
            "bible_pending": ["bible/worldview.md", "bible/characters.yaml",
                              "bible/main_outline.md", "bible/foreshadowing.yaml"],
            "volume_pending": ["volumes/vol_01/outline.md"],
        }[st.stage]
        lines.append("待你审阅：")
        lines += [f"  - {p}" for p in review]
    if st.stage in ("writing", "done"):
        chapters = _load_chapters(cfg)
        written = sum(1 for i in range(1, len(chapters) + 1)
                      if (bible.chapter_dir(root, i) / "draft.md").exists())
        ledger = bible.load_ledger(cfg.root)
        counts: dict[str, int] = {}
        for item in ledger.get("foreshadowing", []):
            counts[item.get("status", "?")] = counts.get(item.get("status", "?"), 0) + 1
        lines.append(f"章节进度：{written}/{len(chapters)}")
        if counts:
            lines.append("伏笔账本：" + "，".join(f"{k} {v} 条" for k, v in sorted(counts.items())))
    if st.note:
        lines.append(f"最近修订意见：{st.note}")
    lines.append(_next_hint(st))
    return "\n".join(lines)
