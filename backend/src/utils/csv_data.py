import csv
import hashlib
import io
import json
import math


def parse_csv(contents, columns, unit_rule=None):
    keys = [field["key"] for field in columns]
    try:
        reader = csv.DictReader(io.StringIO(contents.lstrip("\ufeff"), newline=""), strict=True)
        if reader.fieldnames != keys:
            raise ValueError(f"CSV 表头应按此顺序填写：{', '.join(keys)}")
        rows = []
        seen = set()
        for line, record in enumerate(reader, start=2):
            if len(rows) == 5000:
                raise ValueError("每份数据最多 5,000 条。")
            if None in record or None in record.values():
                raise ValueError(f"第 {line} 行列数与表头不符。")
            converted = _convert(record, columns, unit_rule, line)
            sample = converted["sample_id"]
            if sample in seen:
                raise ValueError(f"第 {line} 行样本编号重复：{sample}")
            seen.add(sample)
            rows.append(converted)
    except csv.Error as exc:
        raise ValueError(f"CSV 格式错误：{exc}") from exc
    if not rows:
        raise ValueError("CSV 至少需要一条记录。")
    return rows


def _convert(record, columns, unit_rule, line):
    """Coerce one record; duration fields are range-checked in their own unit."""
    fields = {field["key"]: field for field in columns}
    unit = None
    if unit_rule:
        unit_field = fields.get(unit_rule["key"])
        if unit_field is not None:
            unit = coerce(record[unit_field["key"]].strip(), unit_field, line)
    converted = {}
    for field in columns:
        scale = unit_rule["factors"][unit] if unit_rule and unit and field["key"] in unit_rule["fields"] else 1
        converted[field["key"]] = coerce(record[field["key"]].strip(), field, line, scale)
    return converted


def coerce(value, field, line, scale=1):
    label = f"第 {line} 行「{field['label']}」"
    if not value:
        if field.get("optional"):
            return None
        raise ValueError(f"{label}不能为空。")
    if field["type"] == "text":
        if len(value) > 120:
            raise ValueError(f"{label}最多 120 字符。")
        if field.get("choices") and value not in field["choices"]:
            raise ValueError(f"{label}应为 {' / '.join(field['choices'])}。")
        return value
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(f"{label}应为数字。") from exc
    if not math.isfinite(number) or number < field.get("min", -math.inf)*scale or number > field.get("max", math.inf)*scale:
        raise ValueError(f"{label}超出允许范围。")
    return 0.0 if number == 0 else number


def digest(rows):
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def spreadsheet_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def render_csv(rows, keys, protect=False, integer_keys=()):
    target = io.StringIO(newline="")
    writer = csv.DictWriter(target, keys)
    writer.writeheader()
    for row in rows:
        values = {}
        for key in keys:
            value = row[key]
            if key in integer_keys and isinstance(value, float) and value.is_integer():
                value = int(value)
            values[key] = spreadsheet_safe(value) if protect else value
        writer.writerow(values)
    return target.getvalue()


def integer_columns(columns):
    return [field["key"] for field in columns if field.get("type") == "number" and field.get("integer")]
