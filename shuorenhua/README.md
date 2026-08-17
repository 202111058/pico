# 说人话（shuorenhua）

Qoder 原生插件：检查和清理中英文文本里的 AI 套路（“去 AI 味 / 说人话 / 自然一点 / 别像模板”）。按场景（chat / status / docs / public-writing）控制力度，先保信息再谈风格，保留事实、术语、语域和责任主体。

## 来源（Provenance）

- **Source**: https://github.com/MrGeDiao/shuorenhua.git（上游 `SKILL.md` 位于仓库根目录，上游版本 2.2.1，MIT License，作者 MrGeDiao）
- **Logo**: 上游仓库未提供 logo，`assets/avatar.svg` 为本地生成的占位图形，非上游素材。

## 包含内容

- `skills/shuorenhua/SKILL.md`：主 skill（场景判断、Tier 严重度、改写档位、Edit scope、输出合同、两步回读）
- `skills/shuorenhua/references/`：11 份支撑文件（protected-spans、positive-style、operation-manual、structures、severity、scene-guardrails、scene-packs、phrases-zh、phrases-en、examples、boundary-cases）
- `skills/shuorenhua/evals/real-samples.md`：场景样本评测（SKILL.md 第 6 步与 Reference navigation 引用）
- `rules/shuorenhua-auto.md`：常驻 rule（本插件自行添加，非上游内容），让所有面向用户的中文写作输出默认套用说人话规则；不需要时删除该文件并去掉 manifest 中的 `rules` 声明即可

## 未包含（及原因）

- `evals/benchmark*.md`、`evals/results-v*.md`、`evals/run-*.md`：上游维护者的评测基建，SKILL.md 未引用
- `install/`：ChatGPT / Claude Code / Cursor / Codex 等其他平台的安装说明
- `automation/`：维护者本地工具（check_repo.py 等）
- `.claude-plugin/`、`.github/`、`CONTRIBUTING.md`、`CHANGELOG.md`、`LICENSE`：上游平台元数据与仓库治理文件，非 skill 运行所需
- `SKILL.md` 与 `references/` 内容未做改写，保持上游原样

## 使用

在对话中说“去 AI 味”“说人话”“自然一点”“别像模板”“先标问题”等触发；也可通过 `/shuorenhua` 调用。

## 验证

- 离线校验：`python3 .../create-plugin/scripts/validate_qoder_plugin.py <plugin-root>`（结果见交付说明）
