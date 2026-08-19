"""端到端冒烟测试：mock 模式跑通整条管线。

运行：python tests/test_smoke.py
不消耗 API，全部走 mock provider。
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ["NOVELIST_PROVIDER"] = "mock"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402

from novelist import bible, pipeline, state  # noqa: E402


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print(f"  ✓ {msg}")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "demo"

        print("[1] 创建项目")
        pipeline.new_project(root, seed="测试种子", title="测试书")
        check((root / "project.yaml").exists(), "project.yaml 已生成")
        check((root / "style" / "style_guide.md").exists(), "风格指南已复制")
        check(state.load(root).stage == "premise", "初始状态为 premise")

        print("[2] 立意阶段")
        pipeline.advance(root)
        check(state.load(root).stage == "premise_pending", "停在立意检查点")
        check((root / "bible" / "premise.md").exists(), "premise.md 已生成")

        print("[3] 修订意见（立意）")
        msg = pipeline.revise(root, "候选二太俗，换一个")
        check("重新生成" in msg, "revise 正常返回")
        check(state.load(root).note == "候选二太俗，换一个", "意见已记录")

        print("[4] 故事圣经阶段")
        pipeline.approve(root)
        check(state.load(root).stage == "bible_pending", "停在圣经检查点")
        chars = yaml.safe_load((root / "bible" / "characters.yaml").read_text(encoding="utf-8"))
        check(len(chars["characters"]) == 3, "人物档案可解析（3 人）")
        ledger = yaml.safe_load((root / "bible" / "foreshadowing.yaml").read_text(encoding="utf-8"))
        check(len(ledger["foreshadowing"]) == 3, "伏笔账本可解析（3 条）")

        print("[5] 卷纲阶段")
        pipeline.approve(root)
        check(state.load(root).stage == "volume_pending", "停在卷纲检查点")
        chapters = yaml.safe_load((root / "volumes" / "vol_01" / "chapters.yaml").read_text(encoding="utf-8"))
        check(len(chapters["chapters"]) == 6, "章节规划 6 章")

        print("[6] 全自动写作")
        msg = pipeline.approve(root)
        st = state.load(root)
        check(st.stage == "done", f"全部写完（状态 {st.stage}）")
        for n in range(1, 7):
            chdir = bible.chapter_dir(root, n)
            check((chdir / "draft.md").exists(), f"第{n}章 draft.md")
            check((chdir / "summary.md").exists(), f"第{n}章 summary.md")
            check((chdir / "audit.yaml").exists(), f"第{n}章 audit.yaml")
            check((chdir / "beats.md").exists(), f"第{n}章 beats.md")
        ledger = bible.load_ledger(root)
        recovered = [i for i in ledger["foreshadowing"] if i["status"] == "recovered"]
        check(len(recovered) == 3, f"伏笔已全部回收（实际 {len(recovered)} 条）")
        timeline = (root / "bible" / "timeline.md").read_text(encoding="utf-8")
        check("第6章" in timeline, "时间线已累积到第6章")

        print("[7] 断点状态")
        check(state.load(root).chapter == 7, "chapter 计数正确")

        print("[8] 章节批注修订（最新章）")
        msg = pipeline.revise(root, "结尾再加一个钩子", chapter=6)
        check("已按意见修订" in msg, "revise --chapter 正常返回")
        draft = (bible.chapter_dir(root, 6) / "draft.md").read_text(encoding="utf-8")
        check("mock 修订" in draft, "修订已写入正文")

        print("[9] 旧章拒绝修订")
        msg = pipeline.revise(root, "想改旧章", chapter=3)
        check("只支持修订最新" in msg, "正确拒绝")

        print("[10] 黑名单确定性扫描")
        hits = pipeline._scan_blacklist("他不禁嘴角勾起一抹微笑，空气仿佛凝固。")
        check(len(hits) == 4, f"黑名单命中 4 处（实际 {len(hits)}）")
        ph = pipeline._scan_patterns("她的声音很快，快得像在念账本。")
        check(any("顶针" in h for h in ph), "顶针式比喻被检出")
        ph = pipeline._scan_patterns("没有呼吸，没有温度，没有红色。")
        check(any("三连" in h for h in ph), "三连重复句式被检出")
        ph = pipeline._scan_patterns("他笑了。" * 500 + "像" * 30)
        check(any("明喻密度" in h for h in ph), "明喻密度超标被检出")
        ph = pipeline._scan_patterns("偶像的头像很好看。" * 100)
        check(not any("明喻密度" in h for h in ph), "非比喻构词不误报")

    print("\n全部通过。")


if __name__ == "__main__":
    main()
