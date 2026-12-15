"""Normalize observed options and determine selected configurations."""
import pandas as pd
NEGATIVE_VALUE_CODES = {"N", "NO", "FALSE", "0"}
POSITIVE_VALUE_CODES = {"Y", "YES", "TRUE", "1"}
NEGATIVE_VALUE_NAMES = {"否", "无", "未选", "未装", "不选"}
SELECTED_ATTRIBUTE = "已选"


def is_penetrated(code, value):
    """判断一行配置记录是否表示"含该配置"。

    规则（value_code 优先）:
      - value_code 为显式负值（N/NO/FALSE/0）→ 未含；
      - value_code 为显式正值（Y/YES/TRUE/1）→ 含；
      - value_code 为档位值（Stand/Pro 等）→ 含（档位即已装）；
      - value_code 缺失时回退 value：value 为"否/无/未选"等 → 未含，否则含。
    """
    code = str(code or "").strip().upper()
    val = str(value or "").strip()
    if code in NEGATIVE_VALUE_CODES:
        return False
    if code in POSITIVE_VALUE_CODES:
        return True
    if code in {"STAND", "PRO", "PLUS", "MAX", "PREMIUM", "ULTRA"}:
        return True
    if val in NEGATIVE_VALUE_NAMES:
        return False
    return True


def build_value_code_map(config_df):
    """按 (Attribute, value_code) 归并显示名：同一属性下同 code 的多个 value 视为同一配置，取出现最多者。

    用于把 value 列归一化为规范配置名（如 标准/标准+Orin → 标准+Orin）。
    按 Attribute 区分，避免跨属性同 code 冲突（如 Stand 在不同属性下含义不同）。
    """
    if "value_code" not in config_df.columns:
        return {}
    coded = config_df[config_df["value_code"].notna()].copy()
    if not len(coded):
        return {}
    coded["value_code"] = coded["value_code"].astype(str).str.strip()
    coded["value"] = coded["value"].astype(str).str.strip()
    coded = coded[coded["value_code"].ne("") & coded["value"].ne("")]
    if not len(coded):
        return {}
    return coded.groupby(["Attribute", "value_code"])["value"].agg(lambda s: s.value_counts().idxmax()).to_dict()


def _keyword_variants(keyword):
    """返回 keyword 的匹配变体：含"寸"时补"英寸"写法（数据 value 用英寸）。"""
    variants = {keyword}
    if "寸" in keyword:
        variants.add(keyword.replace("寸", "英寸"))
    return sorted(variants)


def match_attribute_rows(config_in_scope, keyword):
    """匹配目标配置的配置行。

    覆盖两类记录:
      1. 独立属性行：Attribute 名称含 keyword（如"超远距高精度双激光雷达"匹配"激光雷达"）
         或 value 含 keyword（如"22英寸星冕镜面超奢轮辋"匹配"22寸"，尺寸做寸/英寸归一化）；
      2. "已选"聚合属性（LS8 独有）：Attribute="已选" 且 value 含 keyword
         （如"已选"=超远距高精度激光雷达，编码 LS8 标配激光雷达）。
    """
    variants = _keyword_variants(keyword)
    pat = "|".join(variants)
    indep = config_in_scope[
        (config_in_scope["Attribute"] != SELECTED_ATTRIBUTE)
        & (
            config_in_scope["Attribute"].astype(str).str.contains(pat, na=False)
            | config_in_scope["value"].astype(str).str.contains(pat, na=False)
        )
    ]
    if SELECTED_ATTRIBUTE not in set(config_in_scope["Attribute"]):
        return indep
    sel = config_in_scope[config_in_scope["Attribute"] == SELECTED_ATTRIBUTE]
    sel_match = sel[sel["value"].astype(str).str.contains(pat, na=False)]
    return pd.concat([indep, sel_match], ignore_index=True)
