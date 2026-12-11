# 干跑用例（P7 验收记录）

三组用例逐个走完整条链路。前两组在真实环境执行过（匿名访问，2026-11-28），第三组为能力缺失的降级演练。

## 用例一：典型（真实执行）

输入：「AnySearch skill 支持哪些垂直领域？顺便看下 AAPL 股价和特斯拉财报」。

| 步骤 | 实际走法 | 结果 |
| --- | --- | --- |
| S1 | 拆成 3 个意图：能力盘点、AAPL 行情、TSLA 财报 | plan.json 3 条 intent |
| S2 | q1 general（无强触发词）｜q2 vertical finance.quote｜q3 vertical finance.fundamental | 路由判定正确 |
| S3 | `get_sub_domains --domains finance` 落盘 6 个子域 schema | 含 finance.quote 的 type/market/symbol 必填项 |
| S4 | 缺参数时 `errors` 拦截（首次 q3 未给 params 报 error，补齐后 0 error） | 质量门按预期生效 |
| S5 | 一个 batch 跑 4 条（q3 hybrid 自动补通用查询） | 7 条去重记录，0 失败项 |
| S6 | 分级：institution 1（github.com）、media 1、social 1、unknown 4 | 官网/交易所类源因未在本次结果出现暂缺 |
| S7/S8 | `extract https://anysearch.com/docs` 取回正文 | 含 `**Source**:` 与正文 |
| S9 | import 2 条 + add 官网 1 条 + 2 条 claim | 账本 3 来源 / 2 结论 / 1 未确认 |
| S10 | verify：媒体-only 结论给 warning，无 error | 通过 |
| S12 | `as_report.py` 渲染 | 21 行报告，正文带 [S#]，含来源清单与未确认项 |
| S14 | `verify --report` | 引用全部可解析 |

## 用例二：边界（真实执行）

输入：「AnySearch skill 支持哪些垂直领域 官方文档」（故意带「官方文档」这种易误判词）。

- 第一版关键词表把这个词判成 `code.doc`，产生一次错误的垂直检索 → 已把「官方文档」「文档」这类宽词剔除，改为「API 文档 / SDK 文档 / 接口文档」，并在 `as_route.py` 加了「弱词需命中 ≥2」的阈值。
- 复跑后正确落到 `general`，未浪费垂直配额。
- 边界结论：**宽泛词不进词表**；判不准时走 hybrid，而不是硬塞一个子域。

## 用例三：缺主责（演练）

输入：「匿名配额耗尽后继续查同一批对象」。

| 触发 | 预期走法 | 验证 |
| --- | --- | --- |
| S5 返回 `402` | S15 处置表第 2 行：说明耗尽、询问是否配置 key，不自动重试 | 表内已有对应条目 |
| 用户同意换源 | 退内置 `general_search` / `seed_*`，产出标注「已改用 XX 检索」 | 矩阵 S5 兜底列写明 |
| 全部运行时缺失 | `as_doctor.py` 报最低依赖，流程中止并说明 | doctor 的 error 分支覆盖 |

## 离线回归

`python3 scripts/as_selftest.py` 不联网跑通 S2→S14 的脚本接线，8 项断言全部通过（路由、命令组装、去重、官网分级、账本校验、报告渲染、引用解析）。
