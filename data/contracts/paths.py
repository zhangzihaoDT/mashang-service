"""Resolve a registered source without scanning datasets."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SHARED_DATA_PATH_MD = PROJECT_ROOT / "data/contracts/data_path.md"


def resolve_data_path(description_keyword: str, *, registry=SHARED_DATA_PATH_MD, root=PROJECT_ROOT) -> Path | None:
    """从 data/contracts/data_path.md 中按描述关键词查找对应的数据路径。

    data_path.md 是数据源的唯一登记处，每行格式：{描述}：{路径}。
    仓库内路径按 PROJECT_ROOT 解析；外部 original 路径保持绝对。
    """
    if not registry.exists():
        return None
    for line in registry.read_text(encoding="utf-8").splitlines():
        if "：" not in line:
            continue
        desc, path_raw = line.split("：", 1)
        if description_keyword in desc:
            # data_path.md 是 markdown，路径中的下划线会被转义（\_ → _）
            path = path_raw.strip().replace("\\_", "_").replace("\\", "")
            p = Path(path)
            if not p.is_absolute():
                p = root / p
            if p.exists():
                return p
    return None
