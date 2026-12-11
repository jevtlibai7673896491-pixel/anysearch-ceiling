# 失败与配额处置表（S15）

| 现象 | 判定 | 处置 |
| --- | --- | --- |
| `401` / `Invalid API key` | 密钥失效，**不会**自动退回匿名 | 告知用户密钥无效；移除无效 key 或用 `--api_key` 传入有效 key；不重复重试 |
| `402` / 配额不足 | 匿名额度或账号额度耗尽 | 说明耗尽类型；**保留已检索到的 `work/pages` 原文**，改用内置 `general_search` / `web_fetch` 继续；询问是否配置新 key（https://anysearch.com/console/api-keys）；征得同意后才写 `.env` |
| 响应含 `auto_registered` + 新 key | 旧 key 耗尽，服务端给了新 key | **先征得用户确认再落盘** `.env`，然后重试原请求；未确认不落盘 |
| `429` | 限流 | 响应给出等待时间就等，否则停止密集重试，降级 batch 条数（5→2） |
| 超时 / 网络错误 | 传输层失败 | 单条重试 1 次；仍失败则在产出里标注该 query failed，不编造结果 |
| `Search failed: Invalid tag: …` | 子域/参数不合法 | 重新跑 `get_sub_domains` 修正 sub_domain；参数用 schema 内名称，未知参数丢弃 |
| 结果为空 | 确实没有匹配 | 明确说「未检索到」，最多换一次查询词；不臆造来源 |
| `extract` 返回 403 / 只给图片 | 反爬或正文是图片 | 走 S7：`web_fetch` → 浏览器打开；仍拿不到就进未确认项 |
| `extract` 报不支持格式 | PDF/Office/音视频/压缩包 | 走 S7 的 `web_fetch` 或 `pdf` 技能解析，不声称已读取原文 |
| 所有运行时都不可用 | Python/Node/Shell 均失败 | 报告最低要求（Python3.6+ 含 requests / Node12+ / bash+jq+curl），不假装能检索 |

**统一原则**

1. 任何失败都要留痕：`work/raw` 里保留原始错误行，结论里写清缺什么。
2. 换源必须告知：从 AnySearch 退到内置 `general_search` 或 `seed_*` 工具时，在产出中标注「已改用 XX 检索」，不静默替换。
3. 绝不用旧结果冒充本次结果；部分失败按条目粒度报告。
4. 密钥、`request_id` 原样保留在本地日志，不写进对用户可见的正文。
