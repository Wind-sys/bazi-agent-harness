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

常用参数：`--lon`（`--longitude` 别名，未收录城市/海外）、`--no-true-solar`、`--zi-sect 1|2`（晚子时换日）、`--years N`。`--calendar lunar` 会先把农历转公历再排盘；城市名支持子串匹配（如"乌鲁木齐市"）。

输出 JSON 顶层字段：`input` `trueSolarTime` `pillars` `dayMaster` `wuxing` `shensha` `dayun` `liunian` `interactions` `meta`。`interactions` 每条含 `kind` / `type` / `branches` / `positions` / `desc`。

## 评测

```bash
python3 evals/run_evals.py
```

覆盖立春交接、晚子时两种换日口径、真太阳时跨时区、农历输入、城市子串匹配、目标年超出大运表等 12 个边界用例，并校验输出结构完整性。

## 目录

- `SKILL.md` — 工作流编排、输入澄清、输出模板、安全护栏
- `scripts/bazi_calculator.py` — 确定性排盘工具
- `references/xiyongshen_rules.md` — 旺衰与喜用神判定流程
- `references/ten_gods_modern.md` — 十神现代职场/财富/关系映射
- `references/liunian_interactions.md` — 大运流年刑冲合害断事准则
- `evals/` — 边界用例与断言脚本

## 边界

仅供传统文化研究与自我复盘参考，不构成医疗、法律或投资建议；所有"凶象"输出均转为风险预警与应对策略。