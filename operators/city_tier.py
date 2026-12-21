"""城市分级字典与城市分级订单分布算子。

标准：第一财经 2025 年版完整榜单，覆盖中国内地 337 个地级及以上城市。
发布日期：2025-05-28；校准日期：2026-12-21。
官方来源：https://www.yicai.com/news/102638963.html
完整名单交叉核验：https://www.maigoo.com/news/733623.html
                  https://post.smzdm.com/p/awd6rn0g/
2026 年版已停止发布城市综合排名与分级，故以 2025 年完整榜单为基准。

原始分级：一线 4、新一线 15、二线 30、三线 70、四线 90、五线 128。
业务口径：一线、新一线、二线、三线及以下；未匹配城市单独标为未知。
城市字段须为地级及以上行政单元；只接受榜单简称或行政区全称，不模糊推断区县归属。
字典直接内嵌本文件，无需外部数据文件。
"""
from __future__ import annotations

import datetime
from collections import Counter
from functools import lru_cache

import pandas as pd


CITY_TIER_STANDARD = "yicai_city_tier_2025"
OFFICIAL_TIER_ORDER = ("一线", "新一线", "二线", "三线", "四线", "五线")
REPORT_TIER_ORDER = ("一线", "新一线", "二线", "三线及以下")
EXPECTED_COUNTS = dict(zip(OFFICIAL_TIER_ORDER, (4, 15, 30, 70, 90, 128)))
UNKNOWN_TIER = "未知"

# 337 个城市，按榜单档位和顺序排列，左侧为榜单简称，右侧为行政区全称。
CITY_TIER_GROUPS: dict[str, tuple[tuple[str, str], ...]] = {
    "一线": (
        ("上海", "上海市"),
        ("北京", "北京市"),
        ("深圳", "深圳市"),
        ("广州", "广州市"),
    ),
    "新一线": (
        ("成都", "成都市"),
        ("杭州", "杭州市"),
        ("重庆", "重庆市"),
        ("武汉", "武汉市"),
        ("苏州", "苏州市"),
        ("西安", "西安市"),
        ("南京", "南京市"),
        ("长沙", "长沙市"),
        ("郑州", "郑州市"),
        ("天津", "天津市"),
        ("合肥", "合肥市"),
        ("青岛", "青岛市"),
        ("东莞", "东莞市"),
        ("宁波", "宁波市"),
        ("佛山", "佛山市"),
    ),
    "二线": (
        ("济南", "济南市"),
        ("无锡", "无锡市"),
        ("沈阳", "沈阳市"),
        ("昆明", "昆明市"),
        ("福州", "福州市"),
        ("厦门", "厦门市"),
        ("温州", "温州市"),
        ("石家庄", "石家庄市"),
        ("大连", "大连市"),
        ("哈尔滨", "哈尔滨市"),
        ("金华", "金华市"),
        ("泉州", "泉州市"),
        ("南宁", "南宁市"),
        ("长春", "长春市"),
        ("常州", "常州市"),
        ("南昌", "南昌市"),
        ("南通", "南通市"),
        ("贵阳", "贵阳市"),
        ("嘉兴", "嘉兴市"),
        ("徐州", "徐州市"),
        ("惠州", "惠州市"),
        ("太原", "太原市"),
        ("烟台", "烟台市"),
        ("临沂", "临沂市"),
        ("保定", "保定市"),
        ("台州", "台州市"),
        ("绍兴", "绍兴市"),
        ("珠海", "珠海市"),
        ("洛阳", "洛阳市"),
        ("潍坊", "潍坊市"),
    ),
    "三线": (
        ("乌鲁木齐", "乌鲁木齐市"),
        ("兰州", "兰州市"),
        ("中山", "中山市"),
        ("盐城", "盐城市"),
        ("海口", "海口市"),
        ("扬州", "扬州市"),
        ("济宁", "济宁市"),
        ("湖州", "湖州市"),
        ("赣州", "赣州市"),
        ("邯郸", "邯郸市"),
        ("南阳", "南阳市"),
        ("唐山", "唐山市"),
        ("芜湖", "芜湖市"),
        ("阜阳", "阜阳市"),
        ("廊坊", "廊坊市"),
        ("汕头", "汕头市"),
        ("泰州", "泰州市"),
        ("呼和浩特", "呼和浩特市"),
        ("镇江", "镇江市"),
        ("江门", "江门市"),
        ("菏泽", "菏泽市"),
        ("连云港", "连云港市"),
        ("沧州", "沧州市"),
        ("淄博", "淄博市"),
        ("新乡", "新乡市"),
        ("周口", "周口市"),
        ("襄阳", "襄阳市"),
        ("淮安", "淮安市"),
        ("商丘", "商丘市"),
        ("桂林", "桂林市"),
        ("咸阳", "咸阳市"),
        ("上饶", "上饶市"),
        ("银川", "银川市"),
        ("宿迁", "宿迁市"),
        ("漳州", "漳州市"),
        ("遵义", "遵义市"),
        ("滁州", "滁州市"),
        ("绵阳", "绵阳市"),
        ("宜昌", "宜昌市"),
        ("威海", "威海市"),
        ("湛江", "湛江市"),
        ("九江", "九江市"),
        ("邢台", "邢台市"),
        ("揭阳", "揭阳市"),
        ("三亚", "三亚市"),
        ("衡阳", "衡阳市"),
        ("信阳", "信阳市"),
        ("泰安", "泰安市"),
        ("荆州", "荆州市"),
        ("肇庆", "肇庆市"),
        ("蚌埠", "蚌埠市"),
        ("安阳", "安阳市"),
        ("安庆", "安庆市"),
        ("德州", "德州市"),
        ("株洲", "株洲市"),
        ("莆田", "莆田市"),
        ("聊城", "聊城市"),
        ("驻马店", "驻马店市"),
        ("岳阳", "岳阳市"),
        ("亳州", "亳州市"),
        ("柳州", "柳州市"),
        ("宜春", "宜春市"),
        ("宿州", "宿州市"),
        ("黄冈", "黄冈市"),
        ("六安", "六安市"),
        ("常德", "常德市"),
        ("宁德", "宁德市"),
        ("茂名", "茂名市"),
        ("马鞍山", "马鞍山市"),
        ("衢州", "衢州市"),
    ),
    "四线": (
        ("枣庄", "枣庄市"),
        ("宜宾", "宜宾市"),
        ("榆林", "榆林市"),
        ("开封", "开封市"),
        ("邵阳", "邵阳市"),
        ("运城", "运城市"),
        ("清远", "清远市"),
        ("吉安", "吉安市"),
        ("日照", "日照市"),
        ("许昌", "许昌市"),
        ("包头", "包头市"),
        ("郴州", "郴州市"),
        ("滨州", "滨州市"),
        ("丽水", "丽水市"),
        ("宣城", "宣城市"),
        ("淮南", "淮南市"),
        ("平顶山", "平顶山市"),
        ("东营", "东营市"),
        ("南充", "南充市"),
        ("秦皇岛", "秦皇岛市"),
        ("黄石", "黄石市"),
        ("鞍山", "鞍山市"),
        ("晋中", "晋中市"),
        ("曲靖", "曲靖市"),
        ("孝感", "孝感市"),
        ("抚州", "抚州市"),
        ("宝鸡", "宝鸡市"),
        ("渭南", "渭南市"),
        ("舟山", "舟山市"),
        ("德阳", "德阳市"),
        ("衡水", "衡水市"),
        ("吉林", "吉林市"),
        ("西宁", "西宁市"),
        ("龙岩", "龙岩市"),
        ("焦作", "焦作市"),
        ("十堰", "十堰市"),
        ("濮阳", "濮阳市"),
        ("潮州", "潮州市"),
        ("大庆", "大庆市"),
        ("湘潭", "湘潭市"),
        ("鄂尔多斯", "鄂尔多斯市"),
        ("泸州", "泸州市"),
        ("长治", "长治市"),
        ("怀化", "怀化市"),
        ("玉林", "玉林市"),
        ("大同", "大同市"),
        ("梅州", "梅州市"),
        ("南平", "南平市"),
        ("黄山", "黄山市"),
        ("临汾", "临汾市"),
        ("赤峰", "赤峰市"),
        ("恩施", "恩施土家族苗族自治州"),
        ("齐齐哈尔", "齐齐哈尔市"),
        ("张家口", "张家口市"),
        ("阳江", "阳江市"),
        ("达州", "达州市"),
        ("乐山", "乐山市"),
        ("益阳", "益阳市"),
        ("汕尾", "汕尾市"),
        ("大理", "大理白族自治州"),
        ("永州", "永州市"),
        ("红河", "红河哈尼族彝族自治州"),
        ("北海", "北海市"),
        ("河源", "河源市"),
        ("锦州", "锦州市"),
        ("毕节", "毕节市"),
        ("景德镇", "景德镇市"),
        ("晋城", "晋城市"),
        ("凉山", "凉山彝族自治州"),
        ("韶关", "韶关市"),
        ("三明", "三明市"),
        ("黔东南", "黔东南苗族侗族自治州"),
        ("眉山", "眉山市"),
        ("承德", "承德市"),
        ("铜陵", "铜陵市"),
        ("荆门", "荆门市"),
        ("黔南", "黔南布依族苗族自治州"),
        ("淮北", "淮北市"),
        ("铜仁", "铜仁市"),
        ("咸宁", "咸宁市"),
        ("营口", "营口市"),
        ("娄底", "娄底市"),
        ("汉中", "汉中市"),
        ("玉溪", "玉溪市"),
        ("喀什", "喀什地区"),
        ("遂宁", "遂宁市"),
        ("拉萨", "拉萨市"),
        ("百色", "百色市"),
        ("天水", "天水市"),
        ("吕梁", "吕梁市"),
    ),
    "五线": (
        ("忻州", "忻州市"),
        ("盘锦", "盘锦市"),
        ("伊犁", "伊犁哈萨克自治州"),
        ("丹东", "丹东市"),
        ("延边", "延边朝鲜族自治州"),
        ("酒泉", "酒泉市"),
        ("阿克苏", "阿克苏地区"),
        ("梧州", "梧州市"),
        ("牡丹江", "牡丹江市"),
        ("池州", "池州市"),
        ("葫芦岛", "葫芦岛市"),
        ("佳木斯", "佳木斯市"),
        ("通化", "通化市"),
        ("朝阳", "朝阳市"),
        ("六盘水", "六盘水市"),
        ("延安", "延安市"),
        ("内江", "内江市"),
        ("自贡", "自贡市"),
        ("漯河", "漯河市"),
        ("新余", "新余市"),
        ("西双版纳", "西双版纳傣族自治州"),
        ("湘西", "湘西土家族苗族自治州"),
        ("黔西南", "黔西南布依族苗族自治州"),
        ("张家界", "张家界市"),
        ("昭通", "昭通市"),
        ("丽江", "丽江市"),
        ("贵港", "贵港市"),
        ("嘉峪关", "嘉峪关市"),
        ("云浮", "云浮市"),
        ("钦州", "钦州市"),
        ("庆阳", "庆阳市"),
        ("昌吉", "昌吉回族自治州"),
        ("随州", "随州市"),
        ("安顺", "安顺市"),
        ("河池", "河池市"),
        ("萍乡", "萍乡市"),
        ("文山", "文山壮族苗族自治州"),
        ("通辽", "通辽市"),
        ("辽阳", "辽阳市"),
        ("鹰潭", "鹰潭市"),
        ("鹤壁", "鹤壁市"),
        ("白银", "白银市"),
        ("呼伦贝尔", "呼伦贝尔市"),
        ("鄂州", "鄂州市"),
        ("陇南", "陇南市"),
        ("抚顺", "抚顺市"),
        ("普洱", "普洱市"),
        ("广安", "广安市"),
        ("广元", "广元市"),
        ("三门峡", "三门峡市"),
        ("楚雄", "楚雄彝族自治州"),
        ("贺州", "贺州市"),
        ("绥化", "绥化市"),
        ("阜新", "阜新市"),
        ("本溪", "本溪市"),
        ("铁岭", "铁岭市"),
        ("张掖", "张掖市"),
        ("雅安", "雅安市"),
        ("定西", "定西市"),
        ("巴音郭楞", "巴音郭楞蒙古自治州"),
        ("保山", "保山市"),
        ("德宏", "德宏傣族景颇族自治州"),
        ("松原", "松原市"),
        ("克拉玛依", "克拉玛依市"),
        ("巴中", "巴中市"),
        ("朔州", "朔州市"),
        ("攀枝花", "攀枝花市"),
        ("安康", "安康市"),
        ("资阳", "资阳市"),
        ("四平", "四平市"),
        ("金昌", "金昌市"),
        ("阳泉", "阳泉市"),
        ("商洛", "商洛市"),
        ("平凉", "平凉市"),
        ("防城港", "防城港市"),
        ("甘南", "甘南藏族自治州"),
        ("白山", "白山市"),
        ("乌兰察布", "乌兰察布市"),
        ("临夏", "临夏回族自治州"),
        ("吴忠", "吴忠市"),
        ("辽源", "辽源市"),
        ("来宾", "来宾市"),
        ("武威", "武威市"),
        ("海西", "海西蒙古族藏族自治州"),
        ("锡林郭勒", "锡林郭勒盟"),
        ("哈密", "哈密市"),
        ("崇左", "崇左市"),
        ("儋州", "儋州市"),
        ("临沧", "临沧市"),
        ("白城", "白城市"),
        ("甘孜", "甘孜藏族自治州"),
        ("鸡西", "鸡西市"),
        ("中卫", "中卫市"),
        ("乌海", "乌海市"),
        ("巴彦淖尔", "巴彦淖尔市"),
        ("和田", "和田地区"),
        ("铜川", "铜川市"),
        ("阿坝", "阿坝藏族羌族自治州"),
        ("兴安", "兴安盟"),
        ("七台河", "七台河市"),
        ("石嘴山", "石嘴山市"),
        ("伊春", "伊春市"),
        ("博尔塔拉", "博尔塔拉蒙古自治州"),
        ("阿勒泰", "阿勒泰地区"),
        ("双鸭山", "双鸭山市"),
        ("黑河", "黑河市"),
        ("林芝", "林芝市"),
        ("鹤岗", "鹤岗市"),
        ("固原", "固原市"),
        ("塔城", "塔城地区"),
        ("吐鲁番", "吐鲁番市"),
        ("海东", "海东市"),
        ("大兴安岭", "大兴安岭地区"),
        ("阿拉善", "阿拉善盟"),
        ("迪庆", "迪庆藏族自治州"),
        ("昌都", "昌都市"),
        ("怒江", "怒江傈僳族自治州"),
        ("山南", "山南市"),
        ("日喀则", "日喀则市"),
        ("克孜勒苏", "克孜勒苏柯尔克孜自治州"),
        ("阿里", "阿里地区"),
        ("那曲", "那曲市"),
        ("海南", "海南藏族自治州"),
        ("黄南", "黄南藏族自治州"),
        ("果洛", "果洛藏族自治州"),
        ("玉树", "玉树藏族自治州"),
        ("海北", "海北藏族自治州"),
        ("三沙", "三沙市"),
    ),
}


@lru_cache(maxsize=1)
def _load_city_registry() -> tuple[dict[str, dict], dict[str, str]]:
    """校验内嵌数据的档位数量及名称唯一性，失败即显式报错。"""
    if tuple(CITY_TIER_GROUPS) != OFFICIAL_TIER_ORDER:
        raise ValueError("城市分级档位不匹配")
    cities: dict[str, dict] = {}
    aliases: dict[str, str] = {}
    for tier, entries in CITY_TIER_GROUPS.items():
        if len(entries) != EXPECTED_COUNTS[tier]:
            raise ValueError(f"城市分级数量不正确: {tier}")
        for city, full_name in entries:
            if city in cities:
                raise ValueError(f"重复城市: {city}")
            cities[city] = {
                "full_name": full_name,
                "tier": tier,
                "report_tier": _aggregate_tier(tier),
            }
            for alias in (city, full_name):
                if not alias or (alias in aliases and aliases[alias] != city):
                    raise ValueError(f"城市名称冲突: {alias!r}")
                aliases[alias] = city
    if len(cities) != 337 or Counter(r["tier"] for r in cities.values()) != EXPECTED_COUNTS:
        raise ValueError("城市分级字典不完整")
    return cities, aliases


def _aggregate_tier(tier: str) -> str:
    return "三线及以下" if tier in ("三线", "四线", "五线") else tier


def _normalize_city(value: object) -> str | None:
    """精确匹配榜单简称、全称；不使用自动后缀截断或模糊匹配。"""
    if not isinstance(value, str):
        return None
    _, aliases = _load_city_registry()
    return aliases.get(value.strip())


def _default_city_tier_mapping() -> dict[str, str]:
    """返回 337 个城市简称到官方六档分级的映射。"""
    cities, _ = _load_city_registry()
    return {name: row["tier"] for name, row in cities.items()}


def classify_city(value: object, *, aggregate: bool = False) -> str:
    """查询一个地级及以上城市分级；未匹配返回「未知」。"""
    city = _normalize_city(value)
    if city is None:
        return UNKNOWN_TIER
    cities, _ = _load_city_registry()
    return cities[city]["report_tier" if aggregate else "tier"]


def run_city_tier_distribution_operator(
    df: pd.DataFrame,
    start: str,
    end: str,
    series: str | None,
    city_field: str,
    time_field: str = "lock_time",
    *,
    granularity: str = "report",
) -> dict:
    if granularity not in ("report", "official"):
        return {"type": "city_tier_distribution", "error": "invalid_granularity", "message": "granularity 必须是 report 或 official。"}
    if df is None or df.empty:
        return {"type": "city_tier_distribution", "error": "no_data", "message": "无可用数据。"}
    if time_field not in df.columns:
        return {"type": "city_tier_distribution", "error": "missing_time_field", "message": f"缺少时间字段: {time_field}"}
    if city_field not in df.columns:
        return {"type": "city_tier_distribution", "error": "missing_city_field", "message": f"缺少城市字段: {city_field}"}

    try:
        start_day = datetime.date.fromisoformat(str(start)[:10])
        end_day = datetime.date.fromisoformat(str(end)[:10])
    except Exception:
        return {"type": "city_tier_distribution", "error": "invalid_time_window", "message": "时间窗口格式错误。"}
    if end_day <= start_day:
        return {"type": "city_tier_distribution", "error": "invalid_time_window", "message": "时间窗口不合法。"}

    work = df.copy()
    work[time_field] = pd.to_datetime(work[time_field], errors="coerce")
    work = work[work[time_field].notna()]
    if series and "series" in work.columns:
        work = work[work["series"] == series]
    if work.empty:
        return {"type": "city_tier_distribution", "error": "no_data", "message": "筛选后无数据。"}

    start_ts = pd.Timestamp(start_day)
    end_ts = pd.Timestamp(end_day)
    work = work[(work[time_field] >= start_ts) & (work[time_field] < end_ts)]
    if work.empty:
        return {"type": "city_tier_distribution", "error": "no_data", "message": "时间窗口内无数据。"}

    mapping = _default_city_tier_mapping()
    city_norm = work[city_field].apply(_normalize_city)
    tier = city_norm.map(mapping)
    if granularity == "report":
        tier = tier.map(_aggregate_tier, na_action="ignore")
    tier = tier.fillna(UNKNOWN_TIER)

    total = int(len(work))
    rows: list[dict] = []
    order = (*(REPORT_TIER_ORDER if granularity == "report" else OFFICIAL_TIER_ORDER), UNKNOWN_TIER)
    for label in order:
        cnt = int((tier == label).sum())
        share = 0.0 if total <= 0 else (cnt / float(total))
        rows.append({"tier": label, "count": cnt, "share": share})

    unknown_count = int(tier.eq(UNKNOWN_TIER).sum())
    return {
        "type": "city_tier_distribution",
        "tier_standard": CITY_TIER_STANDARD,
        "granularity": granularity,
        "matched_count": total - unknown_count,
        "unknown_count": unknown_count,
        "match_rate": (total - unknown_count) / total,
        "series": series,
        "time_field": time_field,
        "date_start": start_day.isoformat(),
        "date_end": end_day.isoformat(),
        "city_field": city_field,
        "total": total,
        "rows": rows,
    }

