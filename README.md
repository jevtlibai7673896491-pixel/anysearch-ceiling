# anysearch-ceiling（检索取证·天花板版）

这是 `anysearch-integrated` 的天花板增强版。原技能守地板（来源可解析、结论有编号、失败有留痕）；这一版加三件事：

1. **口径对质**：每个关键数字至少两个口径，定义写成 `时间|地域|对象|范围`，数值不同必须算出差值并归因。
2. **反证三行**：每个主要判断跑一条专门证伪的查询，报告末尾写「反证 → 结果 → 因此」。
3. **空白账本**：至少 3 类「搜过但没找到」，每条写清预期与含义。

## 安装

```bash
cp -r anysearch-ceiling ~/.doubao/agent_mode/workspace/.user_skills/
cd ~/.doubao/agent_mode/workspace/.user_skills/anysearch-ceiling
python3 scripts/as_doctor.py
```

`as_doctor.py` 会写 `runtime.conf`、校验 4 个 CLI 文件的 SHA256，并跑一次 `doc` 自检。安装后在新会话中技能名为 `anysearch-ceiling`。

## 快速开始

```bash
cd <任务目录>
CMD=$(grep '^Command:' <skill_dir>/runtime.conf | cut -d' ' -f2-)
$CMD search "查询词" --max_results 5
```

然后按 `SKILL.md` 的 S1→S16 执行。新增的三个账本：

- `work/gauges.json`：口径对质
- `work/counter.json`：反证
- `work/negatives.json`：空白

报告渲染：

```bash
python3 scripts/as_report.py --evidence work/evidence.json \
  --gauges work/gauges.json --counter work/counter.json --negatives work/negatives.json \
  --judgment "一句话判断" --out out/report.md
python3 scripts/as_ceiling.py check --report out/report.md
```

## 文件

- `SKILL.md`：契约、16 个环节、到顶判据
- `scripts/as_ceiling.py`：gauge / counter / negative / check / score
- `scripts/as_evidence.py`：claim 新增 `--quote --anchor --basis`，verify 会核对原文
- `scripts/as_report.py`：一句话判断 → 口径对质 → 结论 → 反证三行 → 没查到 → 来源（只列被引用）
- `references/capability-matrix.md`：S1–S16 主责、兜底、质量门
- `references/routing-rules.md`：口径与反证清单

## 已知边界

- 福州 2027 延长缴费期的正式文件未找到；只能写省级口径。
- 2027 年度福建省医保局通知正文以视频/图片呈现，未提取到文字。
- 盲测由同一模型执行，缺外部评委。
- 大学生、医疗救助对象、计生家庭有单独标准，不在「未就业城乡居民」结论内。
