"""novelist 命令行入口。

用法：
  novelist new DIR [--seed 题材种子] [--title 书名]   创建项目
  novelist run [--project DIR] [--max-chapters N]     推进管线（到检查点或写完）
  novelist status [--project DIR]                     查看当前状态
  novelist approve [--project DIR]                    批准当前产物并继续
  novelist revise [--project DIR] [--chapter N] 意见   按意见重新生成
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import pipeline
from .llm import LLMError


def _project_path(args) -> Path:
    return Path(args.project).resolve() if args.project else Path.cwd()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="novelist", description="AI 长篇小说写作框架 v0")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_new = sub.add_parser("new", help="创建小说项目")
    p_new.add_argument("directory")
    p_new.add_argument("--seed", default="", help="题材种子（一句话脑洞）")
    p_new.add_argument("--title", default="未命名")

    p_run = sub.add_parser("run", help="推进管线")
    p_run.add_argument("--project", default=None)
    p_run.add_argument("--max-chapters", type=int, default=None,
                       help="写作阶段单次最多写几章（默认不限）")

    p_status = sub.add_parser("status", help="查看状态")
    p_status.add_argument("--project", default=None)

    p_approve = sub.add_parser("approve", help="批准当前产物并继续")
    p_approve.add_argument("--project", default=None)

    p_revise = sub.add_parser("revise", help="按意见重新生成")
    p_revise.add_argument("note", help="修改意见")
    p_revise.add_argument("--project", default=None)
    p_revise.add_argument("--chapter", type=int, default=None,
                          help="修订指定章节（仅限最新一章）")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "new":
            print(pipeline.new_project(Path(args.directory), seed=args.seed, title=args.title))
        elif args.cmd == "run":
            print(pipeline.advance(_project_path(args), max_chapters=args.max_chapters))
        elif args.cmd == "status":
            print(pipeline.status(_project_path(args)))
        elif args.cmd == "approve":
            print(pipeline.approve(_project_path(args)))
        elif args.cmd == "revise":
            print(pipeline.revise(_project_path(args), args.note, chapter=args.chapter))
    except (FileNotFoundError, FileExistsError, LLMError, RuntimeError, ValueError, KeyError) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
