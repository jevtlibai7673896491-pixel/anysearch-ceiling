# 集成报告：anysearch → anysearch-integrated

- 生成时间：2026-11-28 12:40（UTC+8）
- 目标技能：anysearch-ai/anysearch-skill v3.1.1（https://github.com/anysearch-ai/anysearch-skill，Apache-2.0）
- 增强技能：`~/.doubao/agent_mode/workspace/.user_skills/anysearch-integrated`
- 中文名：检索调研增强

## 结论

- 步骤总数：15；覆盖 15/15（100%）
- 主责分布：[native] 11｜[local] 1｜[plugin] 1｜[model] 2（13%，均为判断型）
- 新增能力：
  1. **确定性检索前处理**——意图拆解后由脚本判定 general/vertical/hybrid、按 schema 校验必填参数，把「模型凭感觉调 CLI」变成可复核的命令（`as_route.py` / `as_query_build.py`）。
  2. **来源分级与证据账本**——结果去重后按 official/institution/media/social 分级，每条结论必须挂来源编号，`verify` 会拦住无来源结论（`as_parse.py` / `as_evidence.py`）。
  3. **带引用的报告渲染与交付前复核**——报告只包含账本里的句子，文末固定给来源清单与未确认项，`verify --report` 检查引用可解析（`as_report.py`）。

## 采用清单

| 技能/工具 | 层级 | 负责步骤 | 增强增量 |
| --- | --- | --- | --- |
| anysearch CLI（原技能自带） | native | S3 S5 S8 | 原能力保留；调用参数改由脚本生成，避免手写参数出错 |
| `scripts/as_route.py` | native | S2 | 更稳：路由从临场判断变成可审计的关键词表 + 强/弱词阈值 |
| `scripts/as_query_build.py` | native | S4 | 更稳：必填参数缺失直接拦成 error，schema 外参数自动丢弃 |
| `scripts/as_parse.py` | native | S6 | 更快/更全：批量输出自动解析、URL 去重、来源分级 |
| `scripts/as_evidence.py` | native | S9 S10 S14 | 更准：无来源结论无法进入交付；未确认项强制写原因 |
| `scripts/as_report.py` | native | S12 | 更稳：报告结构与引用编号固定，不靠临场排版 |
| `scripts/as_doctor.py` | native | 入口 | 更快：运行时探测、哈希校验、连通探测一次完成并写 runtime.conf |
| `web_fetch`（内置） | plugin | S7 | 更全：补齐 extract 不支持的 PDF/反爬/图片正文场景 |
| `seed_finance_search` / `seed_finance_lookup` / `seed_legal_search` / `seed_medical_search` / `seed_scholar_search` | plugin | S5 S11 兜底 | 更稳：垂直域有第二个专业检索源，配额耗尽或口径冲突时可对照 |
| `general_search`（内置） | plugin | S15 兜底 | 更稳：AnySearch 不可用且用户同意时仍有退路 |
| `lark-doc` / `word` | local | S13 | 更全：报告可直接落成飞书文档或 Word，不必停在 Markdown |

## 放弃清单

| 候选 | 原因 |
| --- | --- |
| skills.sh 上的 research-assistant / research-doc / skill-source-citations 等 | 安装量 5–9，低于质量门（≥1K 优先，100–1K 需注明风险），能力也不及本地脚本确定性强 |
| 用生态技能替代 `extract` 做正文提取 | 原技能自带 extract 已覆盖 HTML/JSON/Markdown，外部技能只是重复能力 |
| 把 `seed_finance_lookup` 提为主责 | 触发窄、只覆盖行情/财务单类数据，作为 S5/S11 的对照源更合适 |

## 未覆盖与风险

- **匿名配额**：默认匿名可用，限额低于带 key 模式；高并发调研需在 `.env` 配置 `ANYSEARCH_API_KEY`（https://anysearch.com/console/api-keys）。
- **`extract` 格式限制**：PDF/Office/音视频不支持，必须走 S7 的 `web_fetch` 或 `pdf` 技能，报告里不得声称已读原文。
- **飞书文档依赖登录态**：`lark-doc` 不可用时自动降级为 Word → 本地 Markdown，交付说明会写明降级。
- **关键词表覆盖有限**：`references/domain-keywords.json` 只覆盖 18 个域的常见说法，新领域需补词；漏判时靠 hybrid 与模型显式覆盖兜住。
- **来源分级是启发式**：按域名规则判定，白名单之外的官方站点会被标成 unknown，需人工在 `references/source-tiers.json` 补域名。

## 使用方式

```
$anysearch-integrated 帮我查一下「2026 年国家图书馆读者卡办证条件」，要带来源的调研
```

预期产物：`work/evidence.json` 账本 + `out/report.md` 带引用报告（默认再落一份飞书文档），每条结论后跟 `[S#]`，文末有来源清单与未确认项。
