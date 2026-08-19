"""故事圣经读写：characters.yaml / foreshadowing.yaml / 章节产物路径。

设计原则：机器要读的一律 YAML/JSON，人要读的一律 Markdown。
人物档案和伏笔账本是"活"的——每写完一章由管线回写。
"""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml


# ---------- 路径 ----------

def bible_dir(root: Path) -> Path:
    return root / "bible"


def characters_path(root: Path) -> Path:
    return bible_dir(root) / "characters.yaml"


def ledger_path(root: Path) -> Path:
    return bible_dir(root) / "foreshadowing.yaml"


def timeline_path(root: Path) -> Path:
    return bible_dir(root) / "timeline.md"


def volume_dir(root: Path, volume: int = 1) -> Path:
    return root / "volumes" / f"vol_{volume:02d}"


def chapters_yaml_path(root: Path, volume: int = 1) -> Path:
    return volume_dir(root, volume) / "chapters.yaml"


def chapter_dir(root: Path, chapter: int, volume: int = 1) -> Path:
    return volume_dir(root, volume) / "chapters" / f"ch_{chapter:03d}"


# ---------- 人物档案 ----------

def load_characters(root: Path) -> dict:
    path = characters_path(root)
    if not path.exists():
        return {"characters": []}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"characters": []}


def save_characters(root: Path, data: dict) -> None:
    characters_path(root).write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def find_character(data: dict, name: str) -> dict | None:
    for c in data.get("characters", []):
        if c.get("name") == name:
            return c
    return None


def apply_state_updates(data: dict, updates: list[dict]) -> list[str]:
    """把 extract_state 抽取的状态变更写回人物档案，返回变更日志。"""
    log: list[str] = []
    for upd in updates:
        name = upd.get("name")
        char = find_character(data, name)
        if char is None:
            log.append(f"未找到人物 {name}，跳过其状态更新")
            continue
        st = char.setdefault("state", {})
        for key in ("location", "condition", "mood"):
            if upd.get(key):
                old = st.get(key)
                st[key] = upd[key]
                if old != upd[key]:
                    log.append(f"{name}.{key}: {old} -> {upd[key]}")
        for item in upd.get("knows_delta") or []:
            st.setdefault("knows", [])
            if item not in st["knows"]:
                st["knows"].append(item)
                log.append(f"{name} 新获知：{item}")
        for item in upd.get("items_delta") or []:
            st.setdefault("items", [])
            if item not in st["items"]:
                st["items"].append(item)
                log.append(f"{name} 新持有：{item}")
        for other, rel in (upd.get("relationships_delta") or {}).items():
            st.setdefault("relationships", {})
            if st["relationships"].get(other) != rel:
                st["relationships"][other] = rel
                log.append(f"{name} 与 {other} 的关系：{rel}")
    return log


# ---------- 伏笔账本 ----------

def load_ledger(root: Path) -> dict:
    path = ledger_path(root)
    if not path.exists():
        return {"foreshadowing": []}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"foreshadowing": []}


def save_ledger(root: Path, data: dict) -> None:
    ledger_path(root).write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def ledger_due(ledger: dict, chapter: int) -> dict:
    """本章的伏笔任务：该埋的、该收的、以及所有进行中（已埋未收）的。"""
    to_plant, to_payoff, active = [], [], []
    for item in ledger.get("foreshadowing", []):
        status = item.get("status", "planned")
        plant_ch = (item.get("plant") or {}).get("chapter")
        payoff_ch = (item.get("payoff") or {}).get("chapter")
        if status == "planned" and plant_ch == chapter:
            to_plant.append(item)
        if status == "planted":
            active.append(item)
            if payoff_ch == chapter:
                to_payoff.append(item)
        elif status == "planned" and payoff_ch == chapter:
            # 埋设被漏掉的伏笔，到回收期时报警提示
            to_payoff.append({**item, "note": (item.get("note") or "") + "（警告：该伏笔未正式埋设）"})
    return {"to_plant": to_plant, "to_payoff": to_payoff, "active": active}


def ledger_mark(ledger: dict, chapter: int) -> list[str]:
    """章节写完后更新账本状态：到埋设点的记为已埋，到回收点的记为已收。"""
    log: list[str] = []
    for item in ledger.get("foreshadowing", []):
        plant_ch = (item.get("plant") or {}).get("chapter")
        payoff_ch = (item.get("payoff") or {}).get("chapter")
        if item.get("status") == "planned" and plant_ch is not None and chapter >= plant_ch:
            item["status"] = "planted"
            log.append(f"{item['id']} 标记为已埋设")
        if item.get("status") == "planted" and payoff_ch is not None and chapter >= payoff_ch:
            item["status"] = "recovered"
            log.append(f"{item['id']} 标记为已回收")
    return log


def ledger_append_new(ledger: dict, chapter: int, new_items: list[dict]) -> list[str]:
    """把写作过程中临时埋下的新伏笔登记入账。"""
    log: list[str] = []
    existing = ledger.setdefault("foreshadowing", [])
    nums = [int(i["id"][1:]) for i in existing if str(i.get("id", "")).startswith("F") and str(i["id"][1:]).isdigit()]
    next_num = max(nums, default=0) + 1
    for item in new_items:
        fid = f"F{next_num:02d}"
        next_num += 1
        existing.append({
            "id": fid,
            "desc": item.get("desc", "（未描述）"),
            "plant": {"volume": 1, "chapter": chapter},
            "payoff": {"volume": 1, "chapter": item.get("suggested_payoff_chapter")},
            "kind": item.get("kind", "暗线"),
            "status": "planted",
            "note": "写作中临时埋设，自动入账",
        })
        log.append(f"新伏笔 {fid} 入账：{item.get('desc', '')}")
    return log


# ---------- 章节产物 ----------

def read_summaries(root: Path, upto_chapter: int, volume: int = 1, limit: int = 3) -> list[str]:
    """最近 limit 章的摘要（滚动摘要，喂给下一章的上下文）。"""
    result = []
    for n in range(max(1, upto_chapter - limit), upto_chapter):
        path = chapter_dir(root, n, volume) / "summary.md"
        if path.exists():
            result.append(f"第{n}章：{path.read_text(encoding='utf-8').strip()}")
    return result


def prev_chapter_tail(root: Path, chapter: int, volume: int = 1, chars: int = 500) -> str:
    """上一章正文的结尾片段，保证行文衔接。"""
    if chapter <= 1:
        return ""
    path = chapter_dir(root, chapter - 1, volume) / "draft.md"
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8").strip()
    return text[-chars:]


def snapshot_bible(root: Path, chapter: int, volume: int = 1) -> None:
    """回写前快照人物档案和伏笔账本，供 revise --chapter 回滚。"""
    snap = chapter_dir(root, chapter, volume) / "snapshots"
    snap.mkdir(parents=True, exist_ok=True)
    for src, name in ((characters_path(root), "characters.before.yaml"),
                      (ledger_path(root), "foreshadowing.before.yaml")):
        if src.exists():
            shutil.copy2(src, snap / name)


def restore_bible_snapshot(root: Path, chapter: int, volume: int = 1) -> bool:
    snap = chapter_dir(root, chapter, volume) / "snapshots"
    ok = False
    for name, dst in (("characters.before.yaml", characters_path(root)),
                      ("foreshadowing.before.yaml", ledger_path(root))):
        src = snap / name
        if src.exists():
            shutil.copy2(src, dst)
            ok = True
    return ok
