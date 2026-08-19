"""mock provider：不调用真实 API，按 task 返回固定的占位内容。

用途：离线端到端调试整条管线（状态机、文件结构、YAML 解析）。
产出文字是占位符，不代表真实写作质量。
"""

from __future__ import annotations

import json


def generate(task: str, hints: dict) -> str:
    fn = _GENERATORS.get(task)
    if fn is None:
        raise KeyError(f"mock 不支持的 task：{task}")
    return fn(hints)


def _premise(hints: dict) -> str:
    return """---
selected: 1
---
# 立意候选

## 候选一：规则怪谈公寓
一句话钩子：租客守则每晚更新，遵守会死，不遵守也会死。
核心冲突：主角要在矛盾的规则中找出「写规则的人」。
长线引擎：每层楼一个规则副本，规则之间相互嵌套。
反俗套自检：规则怪谈常见，差异点在于「规则由上一任租客写成」，主角最终要写下自己的规则。

## 候选二：喜剧修仙社畜
一句话钩子：飞升名额实行 KPI 考核，末位淘汰打入轮回。
核心冲突：主角摸鱼修仙，却年年绩效第一。
长线引擎：天庭官僚体系 vs 散修联盟。
反俗套自检：职场修仙已有前作，差异点在于「考核指标本身是上古阴谋」。

## 候选三：末世图书馆
一句话钩子：焚毁一本书就能具现书中的能力，图书馆是最后的弹药库。
核心冲突：烧哪本书、留哪本书，是每次战斗的道德抉择。
长线引擎：烧书会抹除人类对对应知识的记忆。
反俗套自检：具现流常见，差异点在「知识记忆抹除」的代价机制。
"""


def _worldview(hints: dict) -> str:
    return """# 世界观

## 世界规则
规则怪谈公寓：每晚零点，每户门缝下出现当日《租客守则》。守则条目之间互相矛盾，
遵守错误的条目会死。规则有代价：每遵守一条正确规则，会失去一段记忆。

## 势力格局
- 管理办：自称公寓管理者，发布守则，真身不明。
- 老租客会：存活超过一年的租客组成的互助组织，掌握部分规律。
- 撕规者：主张撕毁守则的激进派，死亡率九成。

## 核心谜团
守则由「上一任通关者」写成；通关意味着成为新的管理办。
"""


def _characters(hints: dict) -> str:
    return json.dumps({
        "characters": [
            {
                "name": "陈默",
                "role": "主角",
                "identity": "新搬入的租客，前保险调查员",
                "appearance": "常年皱衬衫，眼下有青黑",
                "personality": {
                    "surface": "毒舌、摆烂、能躺不坐",
                    "inner": "观察欲极强，见不得别人死得不明不白",
                    "contradiction": "嘴上事不关己，身体总是先行动",
                },
                "speech_style": "短句，爱反问，吐槽时一本正经",
                "speech_samples": [
                    "守则让我别回头。行，那我先问问后面那位同不同意。",
                    "我一个卖保险的，最后给自己理赔了，这合理吗。",
                ],
                "motivation": "查清妹妹一年前在公寓失踪的真相",
                "arc": "从旁观到接管：最终成为写规则的人，并试图写下第一条不杀人的规则",
                "secrets": ["他其实见过管理办的真身，只是那段记忆被规则夺走了"],
                "state": {
                    "location": "404 室",
                    "condition": "健康",
                    "mood": "警惕",
                    "knows": ["守则每晚更新"],
                    "items": ["一册手抄的旧守则"],
                    "relationships": {},
                },
            },
            {
                "name": "林晚",
                "role": "核心配角",
                "identity": "老租客会成员，住在对门 403",
                "appearance": "总披着一件过大的男士外套",
                "personality": {
                    "surface": "热情、碎碎念、爱囤货",
                    "inner": "冷静到近乎冷酷，囤货是为了交易情报",
                    "contradiction": "救过很多人，却从不让任何人进她的房间",
                },
                "speech_style": "语速快，爱用菜市场式比喻",
                "speech_samples": [
                    "守则这东西跟白菜一样，隔夜的就得掂量掂量。",
                    "我这儿什么都有，就是没有免费的。",
                ],
                "motivation": "攒够「功德」换一张离开公寓的船票",
                "arc": "从独狼交易员到为陈默押上全部家当",
                "secrets": ["她的房间里锁着上一任租客留下的录像带"],
                "state": {
                    "location": "403 室",
                    "condition": "左腿旧伤",
                    "mood": "精明",
                    "knows": ["三条已验证的生存规律"],
                    "items": ["一屋子物资"],
                    "relationships": {"陈默": "观察中的新客户"},
                },
            },
            {
                "name": "管理办",
                "role": "对手",
                "identity": "公寓的管理者（自称）",
                "appearance": "只在纸条和广播里出现",
                "personality": {
                    "surface": "公事公办、礼貌",
                    "inner": "绝望的前任通关者",
                    "contradiction": "制定的规则在杀人，却在规则缝隙里藏生路",
                },
                "speech_style": "公文腔，落款永远是「祝您居住愉快」",
                "speech_samples": ["请全体租客于零点前返回各自房间。祝您居住愉快。"],
                "motivation": "维持公寓运转，等待能终结循环的人",
                "arc": "从规则执行者到主动暴露漏洞",
                "secrets": ["守则第零条从不印出来"],
                "state": {
                    "location": "顶楼办公室（推测）",
                    "condition": "未知",
                    "mood": "疲惫",
                    "knows": ["公寓的全部真相"],
                    "items": [],
                    "relationships": {},
                },
            },
        ]
    }, ensure_ascii=False, indent=2)


def _main_outline(hints: dict) -> str:
    return """# 主线总纲

## 整体结构（单卷短篇）
- 第 1-2 章（起）：陈默入住 404，第一夜守则杀人，他靠保险调查员的职业病活下来，结识林晚。
- 第 3-4 章（承）：楼层副本展开，陈默发现守则笔迹与妹妹的日记一致；老租客会与管理办各有图谋。
- 第 5 章（转）：陈默发现「遵守规则会失去记忆」，他自己早已来过一个轮回；撕规者全军覆没。
- 第 6 章（合）：陈默通关，成为新的「管理办」，写下第一条不杀人的规则；林晚带着录像带离开。

## 中期防塌
第 4 章安排一次反转：一直提供帮助的林晚被怀疑是管理办的代笔人。

## 结局方向
开放式：新守则第一条生效的夜里，门缝下又塞进一张纸条。
"""


def _extract_ledger(hints: dict) -> str:
    return json.dumps({
        "foreshadowing": [
            {
                "id": "F01", "desc": "守则笔迹与妹妹日记一致",
                "plant": {"volume": 1, "chapter": 3}, "payoff": {"volume": 1, "chapter": 6},
                "kind": "明线", "status": "planned", "note": "第 3 章只给笔迹特写，不解释",
            },
            {
                "id": "F02", "desc": "林晚房间里锁着的录像带",
                "plant": {"volume": 1, "chapter": 2}, "payoff": {"volume": 1, "chapter": 6},
                "kind": "暗线", "status": "planned", "note": "前期只写她不让任何人进房间",
            },
            {
                "id": "F03", "desc": "遵守正确规则会失去一段记忆",
                "plant": {"volume": 1, "chapter": 2}, "payoff": {"volume": 1, "chapter": 5},
                "kind": "明线", "status": "planned", "note": "先写陈默丢了一段无关紧要的记忆",
            },
        ]
    }, ensure_ascii=False, indent=2)


def _volume_outline(hints: dict) -> str:
    n = int(hints.get("n_chapters", 6))
    tags = ["悬疑", "紧张", "吐槽", "抒情", "反转", "燃"]
    chapters = [
        {
            "number": i,
            "title": f"第{i}章 占位章名",
            "synopsis": f"第 {i} 章的剧情梗概（mock 占位）：危机出现，陈默用调查员本能拆解规则。",
            "pov": "陈默",
            "emotion_tags": [tags[i % len(tags)]],
            "characters": ["陈默", "林晚"],
            "plant": ["F01"] if i == 3 else [],
            "payoff": ["F03"] if i == 5 else [],
            "word_target": int(hints.get("chapter_words", 2500)),
        }
        for i in range(1, n + 1)
    ]
    return json.dumps({
        "volume_title": "第一卷 入住",
        "synopsis": "陈默入住规则怪谈公寓，从求生存到追查妹妹失踪真相。",
        "chapters": chapters,
    }, ensure_ascii=False, indent=2)


def _chapter_beats(hints: dict) -> str:
    return json.dumps({
        "scenes": [
            {
                "seq": 1, "location": "404 室", "characters": ["陈默"],
                "purpose": "建立规则威胁",
                "beats": ["门缝塞进新守则", "陈默逐条比对旧守则", "发现其中两条互相矛盾"],
                "emotion": hints.get("emotion", "紧张"),
                "style_notes": "短句，环境细节先行",
            },
            {
                "seq": 2, "location": "楼道", "characters": ["陈默", "林晚"],
                "purpose": "引入盟友与信息差",
                "beats": ["对门开门扔出一袋物资", "林晚用白菜比喻守则", "陈默用反问套话"],
                "emotion": "吐槽",
                "style_notes": "对话驱动，注意两人语速差",
            },
        ],
        "chapter_hook": "本章结尾钩子（mock 占位）：新守则的落款笔迹让陈默愣住",
        "foreshadowing_action": hints.get("foreshadowing_action", "无"),
    }, ensure_ascii=False, indent=2)


def _draft_chapter(hints: dict) -> str:
    title = hints.get("title", "占位章节")
    return f"""{title}

门把手是凉的。陈默盯着门缝下那张纸，看了整整十秒，才弯腰捡起来。

纸上的字不多，六条守则，打印体，落款一如既往：祝您居住愉快。他把这张纸和昨晚那张并排铺在桌上，逐条对比。第三条变了。昨晚说「听见敲门声请开门查看」，今晚说「听见敲门声请勿开门」。

行，他心想，这公寓要么精神分裂，要么就是想看看租客到底信哪一版。

对门传来动静。林晚探出头，先扔过来一袋面包，再扔过来一句话：「守则这东西跟白菜一样，隔夜的就得掂量掂量。」

「那昨晚的白菜害死人了，你赔吗。」陈默接住面包，语气平得像在念保单条款。

林晚笑得意味深长，没接话。她退回屋里，关门，落锁，三道锁，一道比一道响。

陈默低头，看见新守则的落款处有一笔极轻的顿笔。他见过这笔顿笔——在妹妹的日记本上，每一页的页脚。

（mock 占位正文，仅用于验证管线，不代表真实写作质量。）
"""


def _check_pass(hints: dict) -> str:
    return json.dumps({"pass": True, "issues": []}, ensure_ascii=False)


def _revise_chapter(hints: dict) -> str:
    original = hints.get("original", "")
    note = hints.get("note", "")
    return original + f"\n\n<!-- mock 修订：已根据意见改写（{note}） -->"


def _extract_state(hints: dict) -> str:
    return json.dumps({
        "characters": [
            {
                "name": "陈默",
                "location": "404 室",
                "condition": "轻微擦伤",
                "mood": "疑虑加重",
                "knows_delta": ["守则存在互相矛盾的版本"],
                "relationships_delta": {"陈默": "初步接触，互相试探"},
                "items_delta": ["一袋面包"],
            }
        ],
        "timeline_events": [{"chapter": hints.get("chapter", 1), "desc": "陈默发现守则版本矛盾"}],
        "new_foreshadowing": [],
    }, ensure_ascii=False, indent=2)


def _summarize_chapter(hints: dict) -> str:
    return "本章摘要（mock 占位）：陈默比对守则发现矛盾，与林晚完成首次交易，章尾发现落款笔迹与妹妹日记一致。"


_GENERATORS = {
    "premise": _premise,
    "worldview": _worldview,
    "characters": _characters,
    "main_outline": _main_outline,
    "extract_ledger": _extract_ledger,
    "volume_outline": _volume_outline,
    "chapter_beats": _chapter_beats,
    "draft_chapter": _draft_chapter,
    "consistency_check": _check_pass,
    "style_audit": _check_pass,
    "revise_chapter": _revise_chapter,
    "extract_state": _extract_state,
    "summarize_chapter": _summarize_chapter,
}
