# novelist v0 设计文档

## 问题定义

AI 写长篇的失效模式都源于一个根因：**模型没有持久的故事状态**。人类作家脑子里有
完整故事，模型只有当前上下文窗口。由此派生：大纲失控、人设漂移、伏笔不回收、
时间线错乱。另有二类问题是表达层的：AI 腔、风格不明、设定不新。

v0 的解法对应为：

| 问题 | 机制 |
|------|------|
| 没有全局故事 | 故事圣经（bible/）：结构化、版本化、持续回写 |
| 人物混乱 | characters.yaml 活档案：位置/伤势/心境/知识/关系，每章 diff 回写 |
| 伏笔不回收 | foreshadowing.yaml 账本：规划时登记埋设/回收章节，写章前查账 |
| 大纲写不出 | 分层生成：立意→世界观→人物→总纲→卷纲→章纲，每层独立 prompt |
| AI 腔 | 风格指南 + 黑名单（LLM 审计 + 确定性扫描双保险）+ 带问题清单修订 |
| 风格不明确 | 场景级情绪/风格标签，按标签切换风格模块 |
| 设定不新 | 立意阶段反俗套自检 + 人工在三个检查点拍板 |

## 架构

### 分层管线

```
premise → bible → volume → writing(逐章: beats → draft → audit → writeback) → done
 检查点     检查点    检查点                    全自动
```

- 检查点（premise/bible/volume）：生成后停住，等 `approve` 或 `revise "意见"`；
- 写作循环：全自动逐章推进，`--max-chapters` 可限流；
- 章节级人工干预：`revise --chapter N "意见"`（v0 限最新一章，快照回滚后重写）。

### 状态机

state.yaml 记录 stage（premise/premise_pending/.../writing/done）与 chapter 进度，
每章写完落盘，支持断点续跑。批准与修订都作用在状态机上。

### 上下文工程

写第 N 章时组装的"上下文包"（context.py）：

- 本章信息（梗概/POV/情绪标签）+ 场景 beats
- 出场人物档案（含当前状态、说话示例——对话性格化的锚）
- 伏笔任务（本章该埋/该收）+ 进行中伏笔清单（防提前泄露）
- 最近 3 章滚动摘要 + 上一章结尾 500 字（行文衔接）

模型只看到写好这一章所需的东西。

### 质量门（每章）

1. 一致性检查（LLM）：时间线/状态/知识/设定/伏笔事故五类硬矛盾；
2. 文风审计（LLM）：对照风格指南逐条查；
3. 确定性扫描（代码）：黑名单词逐字计数 + AI 句式（顶针比喻、三连重复、
   明喻密度每千字 >4 即打回）——比 LLM 审计更硬，不受模型心情影响；
4. 任一不过 → 带问题清单让 writer 修订，最多 2 轮，仍不过则带病接受并记录在 audit.yaml。

### 状态回写（每章）

1. 快照人物档案与伏笔账本（供 revise 回滚）；
2. extract_state：从正文抽取状态变化，diff 回写人物档案；
3. 伏笔账本：到点标记已埋/已收；正文中临时埋的新伏笔自动入账；
4. 时间线追加；生成本章摘要（供后续章节的滚动摘要）。

## 关键文件格式

- **机器读的一律 YAML**：characters.yaml、foreshadowing.yaml、chapters.yaml、state.yaml；
- **人读的一律 Markdown**：premise.md、worldview.md、main_outline.md、outline.md、draft.md。

伏笔账本条目：`{id, desc, plant: {volume, chapter}, payoff: {volume, chapter}, kind, status, note}`，
status 流转：planned → planted → recovered（另有 abandoned 预留给人工）。

## prompt 资产

13 个模板在 novelist/prompts/，项目目录下 prompts/ 同名文件可覆盖。
模板用 `$变量` 占位（string.Template），分 `## system` / `## user` 两段。
prompt 是一等代码资产：迭代时 diff、留记录。

## 模型分工

- 按角色配置（planner/writer/auditor），OpenAI 兼容协议，key 走环境变量；
- 审计刻意与写作不同模型；
- mock provider 离线空跑整条管线，调试与测试不烧 API。

## v0 的已知边界（留给迭代）

1. 单卷、单 POV；多卷与多视角未实现；
2. revise --chapter 仅限最新一章（任意章节修订需要状态重放）；
3. 摘要只滚动最近 3 章，超长篇需要分层摘要（章→卷）；
4. 没有评估机制：改 prompt 后的质量对比目前靠人肉；
5. 文风审计标准依赖 style_guide.md 的质量，需要持续喂入人工拆解的技巧；
6. 模型输出 JSON 偶有非法，目前只有围栏剥离和重试，没有 schema 校验修复。
