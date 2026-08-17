---
trigger: always_on
description: 所有面向用户的中文写作输出，默认按 shuorenhua（说人话）skill 的规则清理 AI 味
---

# 中文输出去 AI 味（说人话）

凡是产出面向用户的中文文本——回复、文档、README、发布说明、总结、文案、issue/PR 描述——默认先调用 `shuorenhua` skill，按其场景判断（chat / status / docs / public-writing）和对应档位执行改写，再输出。

边界：

- 代码、命令、日志、报错、接口名、字段名、配置项本身不受影响；代码注释只做轻度清理，保留技术信息
- 用户要求逐字翻译、仿特定风格、保留原文措辞时，以用户要求优先，不套用本规则
- 纯英文文本仅在用户要求去 AI 味时套用
