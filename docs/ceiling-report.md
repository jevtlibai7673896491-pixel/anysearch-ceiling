# 检索取证·天花板版

**一句话：原技能保证「每句有来源」；这一版保证「每个数字有口径、每个结论有反证、每个空白有登记」。**

安装后直接说「用 anysearch-ceiling 查……」即可。它保留原 `anysearch-integrated` 的全部 CLI 契约与 16 个环节，只换掉「做好了没有」的判断方式。

## 三处骨架替换

| 原骨架 | 新版 |
| --- | --- |
| 验收清单：字段齐全、来源完整、格式正确 | 差距账本：一手源密度｜矛盾暴露｜口径清晰｜覆盖边界｜可复核性 |
| 若失败，退回上一步 | 若某维停在 3，回 S11 换口径/跑反证，不在该维上抛光 |
| 完成后检查 | 完成后与 `work/obvious.md` 去署名并排盲测 |

## 四个新动作

1. **口径对质**（`work/gauges.json`）：同一数字至少两个口径，定义必须是 `时间|地域|对象|范围`；数值不同必须算出差值并归因。例：福州 450 vs 全国最低 400，差 50；财政 830 vs 724，差 106；合计 1280 vs 1124，差 156＝50＋106。
2. **反证三行**（`work/counter.json`）：每个主要判断必须跑一条**专门证伪**的查询，报告末尾写「反证 → 结果 → 因此」。这是签名，删掉它论证就出现缺口。
3. **空白账本**（`work/negatives.json`）：至少 3 类「搜过但没找到」，每条写清预期与含义；不把「没查到」写成「不存在」。
4. **原文锚点**（`work/evidence.json`）：每条 `stated` 结论带 `quote`（逐字原文）＋`anchor`（小节·第几句）＋`basis=page`；`verify` 会在 `work/pages` 里核对 quote 是否真的存在。

## 同任务对照：福州 2027 城乡居民医保

| 维度 | v0（原技能） | v2（天花板版） |
| --- | --- | --- |
| 一手源密度 | 3：有官方源，但靠检索摘要 | 4：17 条结论全部带原文锚点；被引用源 9/11 为一手（82%） |
| 矛盾暴露 | 2：400/450、60天/3个月只是并列 | **5（签名）**：4 组对质表＋3 条反证；差值全部互算 |
| 口径清晰 | 3：450 与 490 埋在同段 | 4：9/9 口径四段完整；年龄分叉进一句话判断 |
| 覆盖边界 | 1：0 条未确认，像「全知」 | 4：5 条空白，含「福州延长缴费期正式文件未找到」 |
| 可复核性 | 2：只有 [S#]，19 条来源里 12 条没被引用 | 4：17/17 可点回原文；来源清单只列被引用 |

盲测：v0 与 v2 去标题、去元信息、去来源清单后并排，v2 在「年龄分叉、400/450 归因、60天/3个月替换、空白登记」四项全胜（4:0）。

## 立即使用

已安装到用户技能目录：

```bash
/home/user/.doubao/agent_mode/workspace/.user_skills/anysearch-ceiling
```

在新会话中它会作为 `anysearch-ceiling` 出现。手动调用：

```bash
cd <任务目录>
python3 <skill_dir>/scripts/as_doctor.py          # 首次：写 runtime.conf、校验脚本
CMD=$(grep '^Command:' <skill_dir>/runtime.conf | cut -d' ' -f2-)
$CMD search "福州 2027 城乡居民医保 官方" --max_results 5
```

然后按 `SKILL.md` 的 S1→S16 走。最短的深度路径：

```bash
python3 scripts/as_evidence.py claim --text "……" --sources S1 --quote "原文" --anchor "小节·第2句" --basis page
python3 scripts/as_ceiling.py gauge add --metric "个人缴费" --value 450 --unit 元 --definition "2027|福州|个人|基本医保" --source S1
python3 scripts/as_ceiling.py counter add --key --claim "……" --query "……（证伪用）" --result conflict --note "……"
python3 scripts/as_ceiling.py negative add --query "……" --expected "……" --result not_found --implication "……"
python3 scripts/as_report.py --evidence work/evidence.json --gauges work/gauges.json --counter work/counter.json --negatives work/negatives.json --judgment "一句话判断" --out out/report.md
python3 scripts/as_ceiling.py check --report out/report.md
```

## 校验结果

- `ceiling_check.py ceiling-record.json`：**通过**。五维 4/5/4/4/4，签名维=矛盾暴露。
- `as_ceiling.py check`：**通过**。4 个口径、3 条反证、5 条空白、17 条结论。
- `as_evidence.py verify`：**通过**。17 条结论，0 error。
- `as_doctor.py`：**通过**。哈希 4/4，`doc` 自检 OK。

## 还剩什么没解决

1. **福州市 2027 延长缴费期的正式文件未找到**：只能写「省级口径 2027 年 1–2 月」，不能写「福州一定延到 2 月」。这是全文最弱一处。
2. **2027 年度福建省医保局通知正文以视频/图片呈现**：未提取到文字，省级延长口径靠媒体＋2026 年官方问答交叉。
3. **盲测没有外部评委**：同一模型按去署名协议执行，存在自评偏差；建议交付后用真实读者复测一次。
4. **大学生、医疗救助对象、计生家庭有单独标准**：本次只覆盖「未就业城乡居民」。

## 三行说明

- **改了什么**：加了 Ceiling contract、口径/反证/空白三本账、quote+anchor+basis、报告新结构；删掉未引用来源与解释性长文。
- **为什么这么改**：原技能的默认路径是「摘要→结论」，冲突只并列不互算；新版把冲突变成算术，把「没查到」变成交付的一部分。
- **还剩什么**：福州 2027 延长正式文件未找到；省级通知正文不可读；盲测缺外部评委；特殊群体未覆盖。

## 示例数据来源

- 福州市医保局《2027年度福州市城乡居民基本医保暨长护险开始缴费啦》：https://ybj.fuzhou.gov.cn/zwgk/ybdt/202610/t20261026_5385898.htm
- 梅州市 2027 年度居民医保通知（国家 400/724/1124 口径落地）：https://www.meizhou.gov.cn/zwgk/zfjg/sylbzj/zfxxgkml/bmwj/content/mpost_2957713.html
- 福建省医保局《错过集中参保期，还能参加城乡居民医保吗》（2026 年度延长缴费期）：https://ybj.fujian.gov.cn/bsfw/syldylbzfw/ybbnx/202603/t20260305_7105696.htm
- 福建省医保局《2024年度城乡居民医保9月1日起开始缴费》（三段缴费期）：https://ybj.fujian.gov.cn/xwzx/yw/202309/t20230912_6255561.htm
- 福建省医保局《忘记缴纳2024年度城乡居民医保了，现在还能补缴吗》（旧 60 天口径）：https://ybj.fujian.gov.cn/bsfw/syldylbzfw/ybbnx/202403/t20240306_6409968.htm
