"""状态机：记录管线当前位置，支撑 approve / revise / 断点续跑。

state.yaml 字段：
  stage: premise | premise_pending | bible | bible_pending
       | volume | volume_pending | writing | done
  chapter / substep: 写作循环内部位置（substep 目前仅作展示，重跑单位为整章）
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

import yaml

# 生成类阶段（run 执行）与其待批准状态的对应关系
PENDING_OF = {"premise": "premise_pending", "bible": "bible_pending", "volume": "volume_pending"}
# 批准后的下一阶段
NEXT_OF = {"premise_pending": "bible", "bible_pending": "volume", "volume_pending": "writing"}

PENDING_STAGES = set(PENDING_OF.values())


@dataclass
class State:
    stage: str = "premise"
    chapter: int = 1          # 下一个要写的章节号（1 起）
    revisions: int = 0        # 当前章已修订次数
    note: str = ""            # 最近一次修订意见（供审计/排查）

    @property
    def is_pending(self) -> bool:
        return self.stage in PENDING_STAGES


def state_path(root: Path) -> Path:
    return root / "state.yaml"


def load(root: Path) -> State:
    path = state_path(root)
    if not path.exists():
        return State()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return State(
        stage=raw.get("stage", "premise"),
        chapter=int(raw.get("chapter", 1)),
        revisions=int(raw.get("revisions", 0)),
        note=raw.get("note", ""),
    )


def save(root: Path, st: State) -> None:
    state_path(root).write_text(
        yaml.safe_dump(asdict(st), allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
