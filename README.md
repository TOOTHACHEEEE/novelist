# novelist

AI 长篇小说写作框架 v0 —— 故事圣经 + 分层管线 + 质量门。

设计思想：把人类作家"脑子里的完整故事"外化成结构化资产（人物状态档案、伏笔账本、
时间线、风格指南），让模型在约束下写作，而不是指望模型自己记得住。

## 安装

```bash
pip install -e .          # 安装为 novelist 命令
# 或者直接用：python -m novelist ...
```

## 配置 API key

支持两个 provider（OpenAI 兼容协议），按角色分工，只有一个 key 也能跑（自动回落）：

```bash
export DEEPSEEK_API_KEY=...   # 对应 project.yaml 里 provider: deepseek
export KIMI_API_KEY=...       # 对应 provider: kimi（Moonshot 开放平台）
```

用代理/自定义端点（如学校网关）时，写用户级配置 `~/.config/novelist/config.yaml`
（**不进仓库**，优先级高于环境变量）：

```yaml
providers:
  deepseek:
    base_url: https://your-proxy.example.com/v1
    api_key: sk-...
    model: deepseek-chat        # 该端点下的调用名
    min_interval_seconds: 6     # 限流（如 10 请求/分钟）
```

模型角色分工（在项目的 project.yaml 里改）：

- `planner`：规划/大纲/状态抽取——建议用推理强的模型
- `writer`：正文写作——建议用文笔最好的模型
- `auditor`：一致性/文风审计——建议与 writer 不同的模型，避免自己改自己

## 快速开始

```bash
novelist new my_novel --seed "规则怪谈公寓：租客守则每晚更新，遵守会死，不遵守也会死"
cd my_novel
novelist run        # 生成立意候选，停在检查点
# 审阅 bible/premise.md，可修改文首 selected 选定立意
novelist approve    # 批准 → 生成故事圣经（世界观/人物/总纲/伏笔账本），停在检查点
novelist approve    # 批准 → 生成卷纲，停在检查点
novelist approve    # 批准 → 全自动逐章写作直到完本
novelist status     # 随时查看进度
```

## 人工干预

- **检查点批准**：立意、故事圣经、卷纲三个检查点，系统停下来等你；
- **修改意见**：`novelist revise "你的意见"` —— 按意见重新生成当前待批准的产物；
- **章节批注**：`novelist revise --chapter 3 "这段对话太正经了，加点吐槽"` ——
  重新生成该章（v0 仅限最新一章，因为后续章节继承了它的状态）；
- **直接改文件**：bible/、style/ 下的所有文件都是纯文本，随时可手改，后续生成会读到。

## 不想烧 API？mock 模式空跑管线

```bash
export NOVELIST_PROVIDER=mock
novelist new demo --seed "测试"
cd demo && novelist run && novelist approve && novelist approve && novelist approve
```

mock 模式产出占位文字，用于验证管线、文件结构、状态机，不消耗任何 API。

## 项目目录结构

```
my_novel/
├── project.yaml          # 项目配置（模型分工、篇幅）
├── state.yaml            # 管线状态机
├── bible/                # 故事圣经（核心资产）
│   ├── premise.md        # 立意（文首 selected 选定候选）
│   ├── worldview.md      # 世界观
│   ├── characters.yaml   # 人物档案（含活的状态追踪）
│   ├── main_outline.md   # 主线总纲
│   ├── foreshadowing.yaml# 伏笔账本（埋设/回收/状态）
│   └── timeline.md       # 时间线
├── style/
│   └── style_guide.md    # 风格指南 + AI腔黑名单（可定制）
├── volumes/vol_01/
│   ├── outline.md        # 卷纲（人读）
│   ├── chapters.yaml     # 章节规划（机器读）
│   └── chapters/ch_001/  # 每章一个目录
│       ├── beats.md      # 章纲（场景 beats）
│       ├── draft.md      # 正文
│       ├── audit.yaml    # 质量门结果
│       ├── summary.md    # 本章摘要（喂给后续章节）
│       └── snapshots/    # 回写前快照（供 revise 回滚）
└── prompts/              # 可选：放这里覆盖框架默认 prompt
```

## 管线工作流

```
① 立意候选 → ② 故事圣经 → ③ 卷纲 → ④ 章纲 → ⑤ 正文 → ⑥ 质量门 → ⑦ 状态回写 → 循环
   检查点       检查点        检查点   └─────────── 全自动 ───────────┘
```

详见 DESIGN.md。
