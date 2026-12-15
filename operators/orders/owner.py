"""Identify corporate owners using the published identity rules."""


def is_corporate_owner(owner_identity_no) -> bool:
    """
    判断 owner_identity_no 是否为企业标识（对公批售），而非个人身份证。

    判定规则（按优先级）：
      1. 长度 != 18 → False
      2. 18 位 + 包含字母（非末尾 X，或 X 在非末位）→ 统一社会信用代码 → True
      3. 18 位纯数字，但不符合身份证日期格式（YYYYMMDD）→ 旧版企业注册号 → True
      4. 匹配身份证格式 → False

    用法:
        is_corporate_owner("91320100MA204QQ33M")       # True  (统一社会信用代码)
        is_corporate_owner("914501003307932183")        # True  (旧版企业注册号, 纯数字)
        is_corporate_owner("110101199001011234")        # False (身份证)
        is_corporate_owner("31010120000101567X")        # False (身份证, 末位X)
        is_corporate_owner(None)                        # False
    """
    import pandas as pd
    import re
    if owner_identity_no is None or (isinstance(owner_identity_no, float) and pd.isna(owner_identity_no)):
        return False
    s = str(owner_identity_no).strip().upper()
    if len(s) != 18:
        return False
    # 规则2: 含字母（非末尾X，或X在非末位）→ 统一社会信用代码
    for i, ch in enumerate(s):
        if ch.isalpha() and ch != 'X':
            return True
        if ch == 'X' and i < 17:
            return True
    # 规则3: 纯数字，非身份证日期格式 → 旧版企业注册号
    if s.isdigit():
        # 身份证日期格式: 第7-14位为 YYYYMMDD
        birth_str = s[6:14]
        try:
            import datetime
            datetime.datetime.strptime(birth_str, "%Y%m%d")
            return False  # 有效日期 → 身份证
        except ValueError:
            return True   # 无效日期 → 企业注册号
    return False
