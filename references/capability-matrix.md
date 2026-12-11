# 能力矩阵：anysearch → anysearch-integrated

列顺序固定，`scripts/validate_integration.py` 按此解析。路径均相对任务工作目录。

| 步骤 | 目标 | 输入 | 输出 | 能力类型 | 主责 | 兜底 | 质量门 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | 拆检索意图并抽取实体与参数，同时封存显然版本 | 用户原话 + 附件 | work/plan.json + work/obvious.md | 判断 | [model] 按 references/routing-rules.md 拆解 | [native] references/routing-rules.md 的默认假设清单 | plan.json 可解析，≥1 条 intent，每条含 id 与 question；obvious.md 非空 |
| S2 | 判定 general/vertical/hybrid 与目标域 | work/plan.json | work/route.json | 确定 | [native] scripts/as_route.py | [model] 在 plan.json 写 domain/sub_domain 覆盖并注明理由 | 每条 intent 有 path，path 非 general 时 domain 非空 |
| S3 | 发现子域并落盘 schema | work/route.json | work/subdomains/<domain>.md | 检索 | [native] scripts/anysearch_cli.py get_sub_domains | [model] 读 scripts/shared/doc_spec.md 手写 schema 后存档 | 每个待发现域有对应 .md，且含至少一个 `### domain.sub` 块 |
| S4 | 组装命令并校验必填参数 | work/plan.json + work/route.json + 子域缓存 | work/commands.json | 确定 | [native] scripts/as_query_build.py | [model] 按 `<cmd> ... --help` 手工构造单条命令 | commands.json 的 errors 为空；vertical 项的 sub_domain_params 含全部 required |
| S5 | 执行单/批量检索 | work/commands.json | work/raw/*.md | 检索 | [native] scripts/anysearch_cli.py batch_search | [plugin] 内置 general_search 与 seed_finance_search / seed_legal_search / seed_medical_search / seed_scholar_search | 每个 intent 在 raw 中有结果块或显式 failed 行，不允许静默缺失 |
| S6 | 解析结果、URL 去重、来源分级 | work/raw/*.md + work/plan.json | work/records.json | 确定 | [native] scripts/as_parse.py | [model] 按 records.json 字段手工整理 | ≥5 条去重记录（或明确记录 0 结果），每条含 url 与 tier |
| S7 | 非 HTML 与反爬页面的正文获取 | 待读 URL 清单 | work/pages/<id>.md | 检索 | [plugin] web_fetch | [local] browser-use-automation 打开页面取正文 | 正文落盘 ≥200 字，或记录失败原因与 URL 状态码 |
| S8 | HTML/JSON/Markdown 正文提取 | 待读 URL 清单 | work/pages/<id>.md | 检索 | [native] scripts/anysearch_cli.py extract | [plugin] web_fetch | 文件存在且含 `**Source**:` 行与正文段落；关键数字必须有原文 |
| S9 | 来源与结论登记入账（带 quote/anchor/basis） | work/records.json + work/pages | work/evidence.json | 确定 | [native] scripts/as_evidence.py import/add/claim | [model] 手工编辑 evidence.json 同结构字段 | 每条 stated 至少 1 个来源编号；quote 能在 work/pages 找到；basis=page |
| S10 | 主张-证据机械校验 | work/evidence.json | 校验报告（stdout） | 确定 | [native] scripts/as_evidence.py verify | [model] 逐条人工核对并记录豁免理由 | 无 error；quote 全部可定位；未确认项均有 reason |
| S11 | 口径对质：同一数字的多口径与差值归因 | work/evidence.json | work/gauges.json | 判断 | [native] scripts/as_ceiling.py gauge | [model] 手工编辑同结构 JSON | 每个关键指标 ≥2 口径或 single 声明；差值有可命名原因 |
| S12 | 反证：用一条专门证伪的查询打自己 | work/evidence.json | work/counter.json | 判断 | [native] scripts/as_ceiling.py counter | [plugin] 内置 general_search 跑反证查询 | 至少 1 条 key 反证；conflict 必须改写结论或补 gauge |
| S13 | 覆盖边界：登记搜过但没找到的东西 | work/raw + work/pages | work/negatives.json | 判断 | [native] scripts/as_ceiling.py negative | [model] 按检索日志补录 | ≥3 条空白，每条含预期与含义 |
| S14 | 渲染带判断、对质表与反证三行的报告 | work/evidence.json + 三本账 | out/report.md | 确定 | [native] scripts/as_report.py | [model] 按固定结构手工成文 | 含一句话判断、口径对质、反证三行、没查到；来源清单只列被引用 |
| S15 | 复核、盲测与五维账本 | out/report.md + 三本账 | out/ceiling.md | 判断 | [native] scripts/as_ceiling.py check/score | [model] 与 work/obvious.md 并排盲测 | check 返回 0；五维 ≥4 且一维 =5；删除比例 ≥25% |
| S16 | 失败、配额与降级处置 | 报错输出 | 处置记录 + 用户告知 | 确定 | [native] references/error-playbook.md 的处置表 | [plugin] 内置 general_search（用户同意后） | 401/402/429/超时/空结果各落到表中一条，不静默换源 |
