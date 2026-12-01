# bazi-fortune-analyzer

八字命盘解析与流年运势推演 Agent Skill。核心设计是**确定性计算与 LLM 推理分离**：历法与干支关系由脚本算准，意象解读交给模型。

```
用户输入（出生时间 / 性别 / 地点 / 关注维度）
   │
   ▼  scripts/bazi_calculator.py   真太阳时 · 四柱 · 大运流年 · 刑冲合害 → JSON
   │
   ▼  references/  按需加载（旺衰取用 → 十神映射 → 流年判例）
   │
   ▼  SKILL.md  四步工作流 + 四段式输出 + 防恐吓护栏
```

## 安装

```bash
pip install -r scripts/requirements.txt
```

## 使用

```bash
python3 scripts/bazi_calculator.py \
  --birth "1996-04-30 20:35" --calendar solar \
  --gender female --city "北京" --target-year 2026
```

常用参数：`--lon`（`--longitude` 别名）、`--tz`（IANA 时区，海外出生必填）、`--no-true-solar`、`--zi-sect 1|2`（晚子时换日）、`--years N`。`--calendar lunar` 会先把农历转公历再排盘；城市名支持子串匹配；1986–1991 年中国夏令时自动回拨 1 小时。

输出 JSON 顶层字段：`input` `trueSolarTime` `pillars` `dayMaster` `wuxing` `tiaohou` `shensha` `flags` `dayun` `liunian` `interactions` `meta`。

- `wuxing`：天干 1.0、藏干本气 0.6/中气 0.3/余气 0.1、月令 ×3 加权，附 `sameSidePercent` 与 `bias`。
- `tiaohou`：穷通宝鉴摘要的日干 × 月令调候用神。
- `liunian.months`：目标年 12 个流月的节气起止、干支、十神及其与原局/大运的关系。
- `interactions`：每条含 `kind` / `type` / `branches` / `positions` / `desc` / `weight` / `dominant`。
- `flags`：岁运并临、伏吟、运伏吟、空亡填实、冲提纲。

## 评测

```bash
python3 evals/run_evals.py
```

覆盖立春交接、晚子时两种换日口径、真太阳时跨时区、历史夏令时、农历输入、城市子串匹配、日柱黄金对照、目标年超出大运表等 16 个用例，并校验输出结构、12 个流月是否齐全。

## 目录

- `SKILL.md` — 工作流编排、输入澄清、输出模板、安全护栏
- `scripts/bazi_calculator.py` — 确定性排盘工具
- `references/xiyongshen_rules.md` — 旺衰与喜用神判定流程
- `references/ten_gods_modern.md` — 十神现代职场/财富/关系映射
- `references/liunian_interactions.md` — 大运流年刑冲合害断事准则
- `evals/` — 边界用例与断言脚本

- `references/tiaohou_table.md` — 调候用神表（10×12），脚本唯一数据源，校勘直接改表格

## 边界

仅供传统文化研究与自我复盘参考，不构成医疗、法律或投资建议；所有"凶象"输出均转为风险预警与应对策略。