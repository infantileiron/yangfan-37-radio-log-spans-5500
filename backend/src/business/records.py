from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN

FEATURES = ("raw", "clear", "overlap", "spill", "reels")
DURATIONS = ("raw", "clear", "overlap", "usable")
DEFAULT_UNIT = "分钟"
UNIT_FACTORS = {"分钟": Decimal(1), "秒": Decimal(60)}
# 纸本分钟通常记到小数点后六位，秒制记录除以 60 后只会比它差不足 1e-6。
# 统一量化到 0.0001 分钟，两种写法换算后落在同一格上，再进入拟合。
QUANTUM = Decimal("0.0001")


def minutes(row, key):
    """Return a duration field in canonical minutes, rounded onto the shared grid."""
    value = row.get(key)
    if value is None:
        return None
    unit = row.get("unit", DEFAULT_UNIT)
    if unit not in UNIT_FACTORS:
        raise ValueError(f"未知记录单位：{unit}。")
    try:
        return float((Decimal(str(value)) / UNIT_FACTORS[unit]).quantize(QUANTUM, rounding=ROUND_HALF_EVEN))
    except InvalidOperation as exc:
        raise ValueError(f"「{key}」不是有效数字。") from exc


def canonical(row):
    converted = dict(row)
    converted["unit"] = row.get("unit", DEFAULT_UNIT)
    for key in DURATIONS:
        converted[key] = minutes(row, key)
    return converted


def prepare(rows):
    rows = [canonical(row) for row in rows]
    grouped = [[row for row in rows if row["split"] == group] for group in ("训练","校准","留出","待处理")]
    if min(len(group) for group in grouped[:3]) < 15 or not grouped[3]:
        raise ValueError("需要各至少 15 个训练、校准和留出节目，以及待处理节目。")
    for row in rows:
        if not 0 <= row["overlap"] <= row["clear"] <= row["raw"] or not float(row["reels"]).is_integer():
            raise ValueError("须满足重复分钟 ≤ 可辨分钟 ≤ 原始分钟，录音盘数为整数。")
        known = row["split"] != "待处理"
        if known and (row["usable"] is None or row["usable"] > row["clear"]):
            raise ValueError("历史可归档分钟必填且不可超过可辨分钟。")
        if not known and row["usable"] is not None:
            raise ValueError("待处理节目应留空实测归档分钟。")
    # 逐档决定不能随记录在批次中的先后顺序变化：拟合、校准和预测都只看排序后的样本。
    grouped = [sorted(group, key=lambda row: row["sample_id"]) for group in grouped]
    return grouped


def matrix(rows):
    return [[row[key] for key in FEATURES] for row in rows]
