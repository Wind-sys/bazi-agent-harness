#!/usr/bin/env python3
"""确定性八字排盘工具：真太阳时校准 + 四柱排盘 + 大运流年 + 刑冲合害。

所有历法、干支与地支关系统一在此计算，输出 JSON 供模型推理，避免心算错误。

用法:
    python3 scripts/bazi_calculator.py \
        --birth "1996-04-30 20:35" --calendar solar \
        --gender female --city "北京" --target-year 2026
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta

try:
    from lunar_python import Lunar, Solar
except ImportError:  # pragma: no cover
    sys.exit("缺少依赖 lunar-python，请先执行: pip install -r scripts/requirements.txt")

# 常用城市经度（东经为正）。未收录城市可用 --lon 直接指定。
CITY_LONGITUDE = {
    "北京": 116.41, "上海": 121.47, "天津": 117.20, "重庆": 106.55,
    "广州": 113.26, "深圳": 114.06, "杭州": 120.15, "南京": 118.78,
    "苏州": 120.59, "武汉": 114.31, "成都": 104.07, "西安": 108.94,
    "郑州": 113.63, "洛阳": 112.45, "周口": 114.70, "郸城": 115.21,
    "济南": 117.00, "青岛": 120.38, "沈阳": 123.43, "哈尔滨": 126.53,
    "长春": 125.32, "石家庄": 114.51, "太原": 112.55, "合肥": 117.27,
    "福州": 119.30, "厦门": 118.09, "南昌": 115.89, "长沙": 112.94,
    "昆明": 102.83, "贵阳": 106.63, "南宁": 108.37, "海口": 110.20,
    "兰州": 103.83, "西宁": 101.78, "银川": 106.23, "呼和浩特": 111.75,
    "乌鲁木齐": 87.62, "拉萨": 91.11, "香港": 114.17, "澳门": 113.55,
    "台北": 121.56, "东京": 139.69, "首尔": 126.98, "新加坡": 103.82,
    "纽约": -74.01, "洛杉矶": -118.24, "旧金山": -122.42, "伦敦": -0.13,
    "巴黎": 2.35, "悉尼": 151.21, "奥克兰": 174.76,
}

GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
GAN_WUXING = dict(zip(GAN, ["木", "木", "火", "火", "土", "土", "金", "金", "水", "水"]))
ZHI_WUXING = dict(zip(ZHI, ["水", "土", "木", "木", "土", "火", "火", "土", "金", "金", "土", "水"]))
ZHI_CANGGAN = {
    "子": ["癸"], "丑": ["己", "癸", "辛"], "寅": ["甲", "丙", "戊"],
    "卯": ["乙"], "辰": ["戊", "乙", "癸"], "巳": ["丙", "戊", "庚"],
    "午": ["丁", "己"], "未": ["己", "丁", "乙"], "申": ["庚", "壬", "戊"],
    "酉": ["辛"], "戌": ["戊", "辛", "丁"], "亥": ["壬", "甲"],
}
CHANGSHENG = ["长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养"]
# 阳干顺行、阴干逆行；以日干对照各地支
YANG_GAN = {"甲", "丙", "戊", "庚", "壬"}
CHANGSHENG_START = {"甲": "亥", "乙": "午", "丙": "寅", "丁": "酉", "戊": "寅",
                    "己": "酉", "庚": "巳", "辛": "子", "壬": "申", "癸": "卯"}

GAN_WUHE = [("甲", "己"), ("乙", "庚"), ("丙", "辛"), ("丁", "壬"), ("戊", "癸")]
# (地支, 地支, 合化五行)
ZHI_LIUHE = [("子", "丑", "土"), ("寅", "亥", "木"), ("卯", "戌", "火"),
             ("辰", "酉", "金"), ("巳", "申", "水"), ("午", "未", "火土")]
ZHI_SANHE = [("申", "子", "辰", "水局"), ("亥", "卯", "未", "木局"),
             ("寅", "午", "戌", "火局"), ("巳", "酉", "丑", "金局")]
ZHI_SANHUI = [("寅", "卯", "辰", "木方"), ("巳", "午", "未", "火方"),
              ("申", "酉", "戌", "西方"), ("亥", "子", "丑", "水方")]
ZHI_LIUCHONG = [("子", "午"), ("丑", "未"), ("寅", "申"), ("卯", "酉"), ("辰", "戌"), ("巳", "亥")]
ZHI_LIUHAI = [("子", "未"), ("丑", "午"), ("寅", "巳"), ("卯", "辰"), ("申", "亥"), ("酉", "戌")]
# (地支组合, 刑名)
ZHI_XING = [(("子", "卯"), "无礼之刑"), (("寅", "巳", "申"), "恃势之刑"),
            (("丑", "戌", "未"), "恃势之刑")]
ZHI_ZIXING = {"辰", "午", "酉", "亥"}
ZHI_BULIU = [("子", "酉"), ("丑", "辰"), ("寅", "亥"), ("卯", "午"), ("巳", "申"), ("未", "戌")]

PILLAR_KEYS = ["year", "month", "day", "time"]
PILLAR_LABELS = {"year": "年柱", "month": "月柱", "day": "日柱", "time": "时柱"}


def _nth_sunday(year, month, n):
    d = datetime(year, month, 1)
    first = d.weekday()  # 周一=0
    day = 1 + (6 - first) % 7 + 7 * (n - 1)
    return datetime(year, month, day, 2, 0, 0)


def china_dst_shift(dt, tz_name):
    """中国 1986–1991 年夏令时：1986 年 5/4–9/13，其余年份 4 月与 9 月的第二个星期日。

    仅对中国时区生效；海外出生不适用。
    """
    if tz_name and tz_name not in {"Asia/Shanghai", "Asia/Chongqing", "Asia/Harbin", "Asia/Urumqi"}:
        return 0
    if not 1986 <= dt.year <= 1991:
        return 0
    if dt.year == 1986:
        start, end = datetime(1986, 5, 4, 2), datetime(1986, 9, 13, 2)
    else:
        start = _nth_sunday(dt.year, 4, 2)
        end = _nth_sunday(dt.year, 9, 2)
    return 60 if start <= dt < end else 0


def zone_meridian(dt, tz_name):
    """返回 (标准经线度数, 说明)。未给时区时按东经 120 度；已扣除夏令时偏移。"""
    if not tz_name:
        return 120.0, "未指定时区，按东经 120 度标准时"
    try:
        from zoneinfo import ZoneInfo
        aware = dt.replace(tzinfo=ZoneInfo(tz_name))
        offset = aware.utcoffset()
        dst = aware.dst() or timedelta(0)
        minutes = (offset - dst).total_seconds() / 60
    except Exception as exc:  # 时区名错误或 tzdata 缺失
        return 120.0, f"时区 {tz_name} 不可用（{exc}），按东经 120 度标准时"
    sign = "+" if minutes >= 0 else "-"
    return minutes / 4.0, f"时区 {tz_name} 标准时 UTC{sign}{abs(minutes) / 60:g}，标准经线 {minutes / 4.0:g}°"


def adjust_true_solar_time(dt, longitude, meridian=120.0):
    """经度时差 + 均时差（近似）修正为真太阳时。"""
    delta_minutes = (longitude - meridian) * 4.0
    # 均时差近似式（分钟），精度约 ±1 分钟，足够择时用途
    n = dt.timetuple().tm_yday
    b = 2 * 3.141592653589793 * (n - 81) / 364.0
    eot = 9.87 * (2 * b) - 7.53 * b - 1.5
    return dt + timedelta(minutes=delta_minutes + eot), round(delta_minutes, 2), round(eot, 2)


def ten_god(day_gan, other_gan):
    """以日干为我，计算天干十神。"""
    me, other = GAN_WUXING[day_gan], GAN_WUXING[other_gan]
    same_yin_yang = (day_gan in YANG_GAN) == (other_gan in YANG_GAN)
    if me == other:
        return "比肩" if same_yin_yang else "劫财"
    sheng = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    ke = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
    if sheng[me] == other:
        return "食神" if same_yin_yang else "伤官"
    if ke[me] == other:
        return "偏财" if same_yin_yang else "正财"
    if ke[other] == me:
        return "七杀" if same_yin_yang else "正官"
    return "偏印" if same_yin_yang else "正印"


def changsheng(day_gan, zhi):
    start = CHANGSHENG_START[day_gan]
    idx = CHANGSHENG.index("长生")
    step = (ZHI.index(zhi) - ZHI.index(start)) % 12
    if day_gan not in YANG_GAN:
        step = (-step) % 12
    return CHANGSHENG[(idx + step) % 12]


def _hit(kind, branches, labels, desc, **extra):
    hit = {"kind": kind, "type": "".join(branches), "branches": list(branches),
           "positions": list(labels), "desc": desc}
    hit.update(extra)
    return hit


POSITION_WEIGHT = {"month": 3.0, "day": 2.5, "大运": 2.0, "流年": 2.0,
                   "流月": 1.5, "time": 1.5, "year": 1.0}


def _annotate(hits):
    """给每条关系补位置权重与旺方判定：月令一侧优先，权重高者为主导方。"""
    for h in hits:
        s1, s2 = h["positions"][0], h["positions"][1]
        w1 = POSITION_WEIGHT.get(s1, 1.0) + (2.0 if s1 == "month" else 0.0)
        w2 = POSITION_WEIGHT.get(s2, 1.0) + (2.0 if s2 == "month" else 0.0)
        h["weight"] = round(w1 + w2, 1)
        h["sideStrength"] = {s1: w1, s2: w2}
        h["dominant"] = s1 if w1 > w2 else (s2 if w2 > w1 else "均势")
    return hits


def interactions(labeled):
    """labeled: [(来源标签, 干或支), ...]，标签取 year/month/day/time/大运/流年。

    返回所有天干五合与地支六冲、六合、三合、三会、相刑、相害、相破、自刑，
    每条附 branches / positions / desc，供模型直接引用，无需心算。
    """
    gan_labeled = [(s, g) for s, g in labeled if g in GAN]
    zhi_labeled = [(s, z) for s, z in labeled if z in ZHI]
    hits = []
    for i in range(len(gan_labeled)):
        for j in range(i + 1, len(gan_labeled)):
            (s1, g1), (s2, g2) = gan_labeled[i], gan_labeled[j]
            for a, b in GAN_WUHE:
                if {g1, g2} == {a, b}:
                    hits.append(_hit("天干五合", [g1, g2], [s1, s2],
                                     f"{s1}({g1})与{s2}({g2})天干五合，主合作、绑定或资源牵引"))
    for i in range(len(zhi_labeled)):
        for j in range(i + 1, len(zhi_labeled)):
            (s1, z1), (s2, z2) = zhi_labeled[i], zhi_labeled[j]
            if s1 == s2:
                continue  # 同柱重复无实义
            pair = {z1, z2}
            for a, b in ZHI_LIUCHONG:
                if pair == {a, b}:
                    hits.append(_hit("六冲", [z1, z2], [s1, s2],
                                     f"{s1}({z1})与{s2}({z2})相冲，主变动、位置或状态调整"))
            for a, b, elem in ZHI_LIUHE:
                if pair == {a, b}:
                    hits.append(_hit("六合", [z1, z2], [s1, s2],
                                     f"{s1}({z1})与{s2}({z2})六合化{elem}，主合作、合绊或关系牵引",
                                     element=elem))
            for a, b in ZHI_LIUHAI:
                if pair == {a, b}:
                    hits.append(_hit("相害", [z1, z2], [s1, s2],
                                     f"{s1}({z1})与{s2}({z2})相害，主暗中损耗、误会或细节受阻"))
            for a, b in ZHI_BULIU:
                if pair == {a, b}:
                    hits.append(_hit("相破", [z1, z2], [s1, s2],
                                     f"{s1}({z1})与{s2}({z2})相破，主计划零碎、小破损"))
            for group, name in ZHI_XING:
                if pair == set(group):
                    hits.append(_hit("相刑", [z1, z2], [s1, s2],
                                     f"{s1}({z1})与{s2}({z2})构成{name}，主摩擦与规则/情绪拉扯",
                                     subtype=name))
            if z1 == z2 and z1 in ZHI_ZIXING:
                hits.append(_hit("自刑", [z1, z2], [s1, s2],
                                 f"{s1}({z1})与{s2}({z2})自刑，主自我较劲、内耗或重复旧模式"))
    all_zhi = {z for _, z in zhi_labeled}
    for group, size, kind, suffix in ((ZHI_SANHE, 3, "三合", "局"), (ZHI_SANHUI, 3, "三会", "方")):
        for combo in group:
            members, name = combo[:size], combo[size]
            if set(members).issubset(all_zhi):
                matched = [f"{s}({z})" for s, z in zhi_labeled if z in members]
                hits.append(_hit(kind, members, [s for s, z in zhi_labeled if z in members],
                                 f"凑齐{name}（{''.join(members)}），涉及：{'、'.join(matched)}",
                                 name=name))
    all_zhi = {z for _, z in zhi_labeled}
    for combo in ZHI_SANHE:
        members, name = combo[:3], combo[3]
        present = [z for z in members if z in all_zhi]
        if len(present) == 3:
            continue  # 全三合已在上面输出
        if len(present) == 2:
            peak = {"水局": "子", "木局": "卯", "火局": "午", "金局": "酉"}[name]
            if peak in present:
                matched = [f"{s}({z})" for s, z in zhi_labeled if z in present]
                hits.append(_hit("半合", present, [s for s, z in zhi_labeled if z in present],
                                 f"{''.join(present)}半合{name}（含旺神{peak}），涉及：{'、'.join(matched)}",
                                 name=name))
    return _annotate(sorted(hits, key=lambda h: (h["kind"], h["positions"])))


MONTH_ORDER = ["寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑"]
TIAOHOU_TABLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "references", "tiaohou_table.md")


def load_tiaohou(path=TIAOHOU_TABLE):
    """从 references/tiaohou_table.md 解析调候表（唯一数据源，便于校勘）。"""
    table = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells[0] in ("日干", "---") or set(cells[0]) <= {"-"}:
                continue
            if cells[0] in GAN and len(cells) == 13:
                table[cells[0]] = cells[1:]
    missing = [g for g in GAN if g not in table]
    if missing:
        sys.exit(f"调候表缺少日干 {missing}，请检查 {path}")
    return table


TIAOHOU = load_tiaohou()

JIE_NAMES = ["小寒", "立春", "惊蛰", "清明", "立夏", "芒种",
             "小暑", "立秋", "白露", "寒露", "立冬", "大雪"]


def liunian_months(year, day_gan, base_labeled):
    """按节气输出目标年 12 个流月：起止时刻、干支、十神，及与 base 的关系。"""
    table = Lunar.fromYmdHms(year, 6, 15, 12, 0, 0).getJieQiTable()
    starts = [(name, table[name]) for name in JIE_NAMES]
    months = []
    for i, (name, solar) in enumerate(starts):
        end = starts[i + 1][1] if i + 1 < len(starts) else table[JIE_NAMES[0]].next(1)
        gz = solar.getLunar().getEightChar().getMonth()
        labeled = base_labeled + [("流月", gz[0]), ("流月", gz[1])]
        hits = [h for h in interactions(labeled) if "流月" in h["positions"]]
        months.append({
            "jie": name,
            "start": solar.toYmdHms(),
            "end": end.toYmdHms() if i + 1 < len(starts) else f"{year + 1}-01-05 前后",
            "ganZhi": gz, "ganShiShen": ten_god(day_gan, gz[0]),
            "interactions": hits,
        })
    return months


def special_flags(pillars, current, target_gz):
    """输出岁运并临、伏吟、空亡填实、月令逢冲等标记，供 references 直接取用断法。"""
    flags = []
    if current and current["ganZhi"] == target_gz:
        flags.append({"flag": "岁运并临", "detail": f"大运{target_gz}与流年{target_gz}相同"})
    for key in PILLAR_KEYS:
        if pillars[key]["ganZhi"] == target_gz:
            flags.append({"flag": "伏吟", "detail": f"流年{target_gz}与{PILLAR_LABELS[key]}相同"})
    if current and current["zhi"] == target_gz[1]:
        flags.append({"flag": "运伏吟", "detail": f"流年支与当前大运支同为{target_gz[1]}"})
    for key in PILLAR_KEYS:
        kong = pillars[key]["xunKong"]
        if target_gz[1] in kong:
            flags.append({"flag": "空亡填实", "detail": f"流年支{target_gz[1]}填{PILLAR_LABELS[key]}空亡{kong}"})
    for a, b in ZHI_LIUCHONG:
        if pillars["month"]["zhi"] == a and target_gz[1] == b:
            flags.append({"flag": "冲提纲", "detail": f"流年{target_gz[1]}冲月令{a}"})
    return flags


def shensha(day_gan, pillars):
    """神煞：天乙贵人、天德、月德、文昌、禄、羊刃、桃花、驿马、华盖。

    桃花/驿马/华盖兼看年支与日支；天德月德以天干落柱计。
    """
    gui = {"甲": ["丑", "未"], "乙": ["子", "申"], "丙": ["亥", "酉"], "丁": ["亥", "酉"],
           "戊": ["丑", "未"], "己": ["子", "申"], "庚": ["丑", "未"], "辛": ["寅", "午"],
           "壬": ["卯", "巳"], "癸": ["卯", "巳"]}
    wenchang = {"甲": "巳", "乙": "午", "丙": "申", "丁": "酉", "戊": "申",
                "己": "酉", "庚": "亥", "辛": "子", "壬": "寅", "癸": "卯"}
    lu = {"甲": "寅", "乙": "卯", "丙": "巳", "丁": "午", "戊": "巳",
          "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子"}
    yangren = {"甲": "卯", "乙": "寅", "丙": "午", "丁": "巳", "戊": "午",
               "己": "巳", "庚": "酉", "辛": "申", "壬": "子", "癸": "亥"}
    taohua = {"申": "酉", "子": "酉", "辰": "酉", "亥": "子", "午": "卯", "卯": "子", "寅": "卯", "未": "卯", "巳": "午", "酉": "午", "丑": "午", "戌": "午"}
    yima = {"申": "寅", "子": "寅", "辰": "寅", "亥": "巳", "午": "申", "卯": "巳", "寅": "申", "未": "巳", "巳": "亥", "酉": "亥", "丑": "亥", "戌": "亥"}
    huagai = {"申": "辰", "子": "辰", "辰": "辰", "亥": "戌", "午": "戌", "卯": "戌", "寅": "戌", "未": "戌", "巳": "丑", "酉": "丑", "丑": "丑", "戌": "丑"}
    yuede = {"寅": "丙", "午": "丙", "戌": "丙", "申": "壬", "子": "壬", "辰": "壬",
             "亥": "甲", "卯": "甲", "未": "甲", "巳": "庚", "酉": "庚", "丑": "庚"}
    tiande = dict(zip(MONTH_ORDER, ["丁", "申", "壬", "辛", "亥", "甲", "癸", "寅", "丙", "乙", "巳", "庚"]))
    month_zhi = pillars["month"]["zhi"]

    def where(target_zhi):
        return [PILLAR_LABELS[k] for k in PILLAR_KEYS if pillars[k]["zhi"] == target_zhi]

    def where_gan(target_gan):
        return [PILLAR_LABELS[k] for k in PILLAR_KEYS if pillars[k]["gan"] == target_gan]

    result = {"天乙贵人": [], "天德贵人": [], "月德贵人": [], "文昌": [],
              "禄": [], "羊刃": [], "桃花": [], "驿马": [], "华盖": []}
    result["天乙贵人"] = where_many(pillars, gui[day_gan])
    result["天德贵人"] = where_gan(tiande[month_zhi])
    result["月德贵人"] = where_gan(yuede[month_zhi])
    result["文昌"] = where(wenchang[day_gan])
    result["禄"] = where(lu[day_gan])
    result["羊刃"] = where(yangren[day_gan])
    for key in ("year", "day"):  # 年支、日支双轨起桃花/驿马/华盖
        for label, table in (("桃花", taohua), ("驿马", yima), ("华盖", huagai)):
            for pos in where(table[pillars[key]["zhi"]]):
                if pos not in result[label]:
                    result[label].append(pos)
    return result


def where_many(pillars, targets):
    out = []
    for t in targets:
        for k in PILLAR_KEYS:
            pos = PILLAR_LABELS[k]
            if pillars[k]["zhi"] == t and pos not in out:
                out.append(pos)
    return out


def build_pillars(dt, sect):
    lunar = Solar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second).getLunar()
    ec = lunar.getEightChar()
    ec.setSect(sect)
    day_gan = ec.getDayGan()
    pillars = {}
    for key in PILLAR_KEYS:
        gan = getattr(ec, f"get{key.capitalize()}Gan")()
        zhi = getattr(ec, f"get{key.capitalize()}Zhi")()
        pillars[key] = {
            "label": PILLAR_LABELS[key],
            "gan": gan, "zhi": zhi, "ganZhi": gan + zhi,
            "ganWuxing": GAN_WUXING[gan], "zhiWuxing": ZHI_WUXING[zhi],
            "shiShenGan": getattr(ec, f"get{key.capitalize()}ShiShenGan")(),
            "cangGan": [{"gan": g, "shiShen": ten_god(day_gan, g)} for g in ZHI_CANGGAN[zhi]],
            "diShi": getattr(ec, f"get{key.capitalize()}DiShi")(),
            "naYin": getattr(ec, f"get{key.capitalize()}NaYin")(),
            "xunKong": getattr(ec, f"get{key.capitalize()}XunKong")(),
        }
    return ec, pillars


def wuxing_summary(pillars):
    """加权五行统计：天干 1.0；地支藏干本气 0.6 / 中气 0.3 / 余气 0.1；月令 ×3。

    地支五行不单独再计一次，避免本气被重复统计。
    """
    cang_weight = [0.6, 0.3, 0.1]
    counts = {"木": 0, "火": 0, "土": 0, "金": 0, "水": 0}
    for key, p in pillars.items():
        counts[p["ganWuxing"]] += 1.0
        month_mult = 3.0 if key == "month" else 1.0
        for i, cg in enumerate(p["cangGan"]):
            w = cang_weight[i] if i < len(cang_weight) else 0.1
            counts[GAN_WUXING[cg["gan"]]] += w * month_mult
    total = sum(counts.values()) or 1
    day = pillars["day"]["gan"]
    me = GAN_WUXING[day]
    sheng = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
    yin = next(k for k, v in sheng.items() if v == me)  # 生我者为印
    same = counts[me] + counts[yin]
    return ({"weightedScore": {k: round(v, 2) for k, v in counts.items()},
             "percent": {k: f"{v / total * 100:.1f}%" for k, v in counts.items()},
             "missing": [k for k, v in counts.items() if v == 0],
             "dayMasterElement": me, "resourceElement": yin,
             "sameSideScore": round(same, 2),
             "sameSidePercent": f"{same / total * 100:.1f}%",
             "bias": "偏旺" if same / total > 0.4 else ("偏弱" if same / total < 0.25 else "中和")})


def resolve_longitude(city, lon):
    """返回 (经度, 说明)。城市支持子串匹配，如 "乌鲁木齐市" 命中 "乌鲁木齐"。"""
    if lon is not None:
        return lon, f"自定义经度 {lon}°"
    if city:
        for name, val in CITY_LONGITUDE.items():
            if name in city:
                return val, f"城市 {name} ({val}°E)"
        return None, f"未收录城市 {city}，按标准钟表时间排盘"
    return None, "未提供出生地经度，按标准钟表时间排盘"


def to_solar(dt, calendar):
    """农历输入先转公历，避免把农历日期直接喂给排盘。"""
    if calendar == "lunar":
        lunar = Lunar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0)
        s = lunar.getSolar()
        return datetime(s.getYear(), s.getMonth(), s.getDay(), s.getHour(), s.getMinute())
    return dt


def main():
    ap = argparse.ArgumentParser(description="确定性八字排盘")
    ap.add_argument("--birth", required=True, help='出生时间 "YYYY-MM-DD HH:MM"')
    ap.add_argument("--calendar", choices=["solar", "lunar"], default="solar")
    ap.add_argument("--gender", choices=["male", "female", "m", "f", "男", "女"], required=True)
    ap.add_argument("--city", help="出生城市，用于真太阳时换算")
    ap.add_argument("--longitude", "--lon", dest="longitude", type=float,
                    help="出生地经度（东经为正），优先于 --city")
    ap.add_argument("--no-true-solar", action="store_true", help="跳过真太阳时校正")
    ap.add_argument("--tz", help="出生地 IANA 时区，如 Asia/Shanghai / America/New_York")
    ap.add_argument("--zi-sect", type=int, choices=[1, 2], default=2, help="晚子时换日: 2=当日起算(默认), 1=次日起算")
    ap.add_argument("--target-year", type=int, default=datetime.now().year)
    ap.add_argument("--years", type=int, default=3, help="目标流年前后推演年数")
    args = ap.parse_args()

    dt = to_solar(datetime.strptime(args.birth, "%Y-%m-%d %H:%M"), args.calendar)
    longitude, loc_desc = resolve_longitude(args.city, args.longitude)
    male = args.gender in {"male", "m", "男"}

    correction = {"applied": not args.no_true_solar and longitude is not None,
                  "city": args.city, "longitude": longitude, "location": loc_desc,
                  "timezone": args.tz}
    dst = china_dst_shift(dt, args.tz)
    if dst:
        dt += timedelta(minutes=dst)
        correction["chinaDstShiftMinutes"] = dst
        correction["dstNote"] = "出生时刻处于 1986–1991 年中国夏令时区间，已回拨 1 小时"
    if correction["applied"]:
        meridian, tz_desc = zone_meridian(dt, args.tz)
        correction["standardMeridian"] = meridian
        correction["timezoneNote"] = tz_desc
        dt, dlon, eot = adjust_true_solar_time(dt, longitude, meridian)
        correction.update({"longitudeDeltaMinutes": dlon, "equationOfTimeMinutes": eot,
                           "trueSolarTime": dt.strftime("%Y-%m-%d %H:%M")})
    else:
        correction["note"] = "未做真太阳时校正，按标准时排盘"

    ec, pillars = build_pillars(dt, args.zi_sect)
    day_gan = pillars["day"]["gan"]
    wuxing = wuxing_summary(pillars)

    yun = ec.getYun(1 if male else 0)
    dayun = []
    for dy in yun.getDaYun():
        gz = dy.getGanZhi()
        if not gz:
            continue
        liunian = [{"year": ln.getYear(), "ganZhi": ln.getGanZhi(), "age": ln.getAge()} for ln in dy.getLiuNian()]
        dayun.append({
            "index": dy.getIndex(), "ganZhi": gz, "gan": gz[0], "zhi": gz[1],
            "startYear": dy.getStartYear(), "endYear": dy.getEndYear(),
            "startAge": dy.getStartAge(), "endAge": dy.getEndAge(),
            "ganShiShen": ten_god(day_gan, gz[0]),
            "liunian": [ln for ln in liunian if abs(ln["year"] - args.target_year) <= args.years],
        })

    current = next((d for d in dayun if d["startYear"] <= args.target_year <= d["endYear"]), None)
    # 流年干支以立春为界精确判定，目标年超出大运表也适用
    probe = Solar.fromYmdHms(args.target_year, 6, 15, 12, 0, 0).getLunar()
    target_gz = probe.getYearInGanZhiExact()

    labeled = [(key, pillars[key]["ganZhi"][0]) for key in PILLAR_KEYS]
    labeled += [(key, pillars[key]["ganZhi"][1]) for key in PILLAR_KEYS]
    if current:
        labeled += [("大运", current["gan"]), ("大运", current["zhi"])]
    labeled += [("流年", target_gz[0]), ("流年", target_gz[1])]
    months = liunian_months(args.target_year, day_gan, labeled)

    result = {
        "input": {"birth": args.birth, "calendar": args.calendar,
                  "gender": "男" if male else "女", "city": args.city,
                  "location": loc_desc, "targetYear": args.target_year},
        "trueSolarTime": correction,
        "pillars": pillars,
        "dayMaster": {"gan": day_gan, "wuxing": GAN_WUXING[day_gan],
                      "diShi": pillars["day"]["diShi"]},
        "wuxing": wuxing,
        "shensha": shensha(day_gan, pillars),
        "flags": special_flags(pillars, current, target_gz),
        "tiaohou": {"source": "穷通宝鉴摘要", "dayGan": day_gan,
                    "monthZhi": pillars["month"]["zhi"],
                    "yongShen": TIAOHOU[day_gan][MONTH_ORDER.index(pillars["month"]["zhi"])]},
        "dayun": {"start": {"year": yun.getStartYear(), "month": yun.getStartMonth(),
                            "day": yun.getStartDay(), "hour": yun.getStartHour()},
                  "startSolarYear": yun.getStartSolar().getYear(),
                  "forward": yun.isForward(), "list": dayun[:8], "current": current},
        "liunian": {"target": {"year": args.target_year, "ganZhi": target_gz,
                               "ganShiShen": ten_god(day_gan, target_gz[0])},
                    "months": months},
        "interactions": {"natal": interactions(labeled[:8]),
                         "withDayunAndLiunian": interactions(labeled)},
        "meta": {"sect": args.zi_sect, "trueSolarApplied": correction["applied"]},
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()