"""召回通道权重版次与切换。

权重口径见 README「召回口径」：融合分 ``Σ w_c/(20+r_c)``，三条通道
完全规格 / 批准替代 / 距离的默认权重为 1.2 / 0.9 / 0.8。

版次一旦用于排队中的搜料，其权重会被复制进任务载荷或对照快照，
之后切换 active 版次不会影响已经排队的搜料。
"""

import math
import secrets

from psycopg.types.json import Jsonb

from core.errors import DomainError

CHANNELS = ("exact", "substitution", "nearby")
CHANNEL_LABELS = {
    "exact": "完全规格",
    "substitution": "批准替代",
    "nearby": "距离",
}

# 初始线上口径，同时作为新旧对照的旧版锚点（迁移中落库为 LEGACY）。
LEGACY_WEIGHTS = {"exact": 1.2, "substitution": 0.9, "nearby": 0.8}
WEIGHT_MIN = 0.0
WEIGHT_MAX = 1000.0


def normalize_weights(raw) -> dict:
    """校验并规范化三套通道权重，返回键顺序固定的 float 字典。"""
    if not isinstance(raw, dict):
        raise DomainError(400, "权重必须是包含 exact/substitution/nearby 的对象")
    aliases = {
        "exact": ("exact", "exact_weight", "w_exact", "weight_exact", "完全规格"),
        "substitution": (
            "substitution", "substitute", "substitution_weight", "w_substitution",
            "weight_substitution", "替代", "批准替代",
        ),
        "nearby": ("nearby", "distance", "nearby_weight", "w_nearby", "weight_nearby", "距离"),
    }
    normalized = {}
    for channel in CHANNELS:
        value = None
        for key in aliases[channel]:
            if key in raw and raw[key] is not None:
                value = raw[key]
                break
        if value is None and channel in raw:
            value = raw[channel]
        if value is None:
            raise DomainError(400, f"缺少通道权重 {channel}（{CHANNEL_LABELS[channel]}）")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise DomainError(400, f"通道 {channel} 的权重必须是数字")
        number = float(value)
        if not math.isfinite(number) or not (WEIGHT_MIN <= number <= WEIGHT_MAX):
            raise DomainError(400, f"通道 {channel} 的权重必须在 {WEIGHT_MIN:g}~{WEIGHT_MAX:g} 之间")
        normalized[channel] = number
    return normalized


def version_ref_key(ref) -> str:
    return str(ref).strip()


def resolve_version(conn, ref):
    """按数字 id 或版次 code 解析权重版次。"""
    key = version_ref_key(ref)
    if not key:
        raise DomainError(400, "必须指定权重版次")
    if key.isdigit():
        row = conn.execute(
            "SELECT * FROM recall_weight_versions WHERE id=%s", (int(key),)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM recall_weight_versions WHERE code=%s", (key,)
        ).fetchone()
    if row is None:
        raise DomainError(404, f"权重版次不存在：{key}")
    return row


def list_versions(conn):
    rows = conn.execute(
        "SELECT * FROM recall_weight_versions ORDER BY is_baseline DESC, id"
    ).fetchall()
    return [serialize_version(row) for row in rows]


def get_version_detail(conn, ref):
    return serialize_version(resolve_version(conn, ref))


def active_version(conn):
    return conn.execute(
        "SELECT * FROM recall_weight_versions WHERE status='active' ORDER BY id LIMIT 1"
    ).fetchone()


def baseline_version(conn):
    row = conn.execute(
        "SELECT * FROM recall_weight_versions WHERE is_baseline=true ORDER BY id LIMIT 1"
    ).fetchone()
    if row is None:
        row = active_version(conn)
    return row


def serialize_version(row) -> dict:
    if row is None:
        return None
    data = dict(row)
    data["active"] = data.get("status") == "active"
    return data


def legacy_descriptor():
    """迁移未执行或库中无版次时的内置旧版兜底。"""
    return {
        "id": None,
        "code": "LEGACY",
        "label": "旧版权重 · 完全规格 1.2 / 批准替代 0.9 / 距离 0.8",
        "weights": dict(LEGACY_WEIGHTS),
        "status": "active",
        "is_baseline": True,
        "active": True,
    }


def pin_for_recall(conn) -> dict:
    """搜料排队时钉住当前生效版次；之后切换不影响该任务。"""
    row = active_version(conn)
    if row is None:
        return {
            "weight_version_id": None,
            "weight_version_code": "LEGACY",
            "weight_version_label": legacy_descriptor()["label"],
            "weights": dict(LEGACY_WEIGHTS),
        }
    return {
        "weight_version_id": row["id"],
        "weight_version_code": row["code"],
        "weight_version_label": row["label"],
        "weights": dict(row["weights"]),
    }


def generate_code(conn) -> str:
    for _ in range(10):
        code = f"TRIAL-{secrets.token_hex(4).upper()}"
        exists = conn.execute(
            "SELECT 1 FROM recall_weight_versions WHERE code=%s", (code,)
        ).fetchone()
        if exists is None:
            return code
    raise DomainError(500, "权重版次编码生成失败")


def create_version(conn, values: dict, actor: str | None) -> dict:
    """创建新权重版次；values['activate'] 为真时在同一事务内切换。"""
    raw_weights = values.get("weights") or values.get("channels")
    if raw_weights is None:
        flat = {
            channel: values.get(channel)
            for channel in CHANNELS
            if values.get(channel) is not None
        }
        raw_weights = flat or values
    weights = normalize_weights(raw_weights)
    code = (values.get("code") or values.get("version_code") or "").strip()
    if not code:
        code = generate_code(conn)
    label = (values.get("label") or values.get("name") or values.get("title") or "").strip()
    if not label:
        label = f"试调权重版次 {code}"
    note = values.get("note")
    activate = bool(values.get("activate"))
    row = conn.execute(
        """
        INSERT INTO recall_weight_versions(code,label,weights,status,is_baseline,note,created_by)
        VALUES (%s,%s,%s,'draft',false,%s,%s)
        RETURNING *
        """,
        (code, label, Jsonb(weights), note, actor),
    ).fetchone()
    result = {"version": serialize_version(row), "switched": False, "previous": None}
    if activate:
        result.update(activate_version(conn, row["id"], actor))
    return result


def update_version(conn, ref, values: dict) -> dict:
    """修改草稿版次的权重/名称/备注；已 active/retired 的版次保持不可变。"""
    target = resolve_version(conn, ref)
    if target["status"] != "draft":
        raise DomainError(409, "已切换或归档的权重版次不可修改，请新建版次")
    updates = []
    params = []
    raw_weights = values.get("weights") or values.get("channels")
    if raw_weights is not None:
        weights = normalize_weights(raw_weights)
        updates.append("weights=%s")
        params.append(Jsonb(weights))
    elif any(values.get(channel) is not None for channel in CHANNELS):
        weights = normalize_weights({channel: values.get(channel) for channel in CHANNELS})
        updates.append("weights=%s")
        params.append(Jsonb(weights))
    label = values.get("label") or values.get("name") or values.get("title")
    if label is not None and str(label).strip():
        updates.append("label=%s")
        params.append(str(label).strip())
    if values.get("note") is not None:
        updates.append("note=%s")
        params.append(values.get("note"))
    if not updates:
        return {"version": serialize_version(target)}
    params.append(target["id"])
    row = conn.execute(
        f"UPDATE recall_weight_versions SET {', '.join(updates)} WHERE id=%s RETURNING *",
        params,
    ).fetchone()
    return {"version": serialize_version(row)}


def activate_version(conn, ref, actor: str | None = None) -> dict:
    """切换 active 版次。事务由调用方持有，失败回滚即保留旧版。"""
    target = resolve_version(conn, ref)
    # 落库权重再次校验，防止脏数据绕过建版校验。
    normalize_weights(dict(target["weights"]))
    previous = conn.execute(
        "SELECT * FROM recall_weight_versions WHERE status='active' ORDER BY id LIMIT 1 FOR UPDATE"
    ).fetchone()
    if previous is not None and previous["id"] == target["id"]:
        return {"version": serialize_version(target), "switched": False,
                "previous": serialize_version(previous)}
    conn.execute(
        "UPDATE recall_weight_versions SET status='retired' "
        "WHERE status='active' AND id <> %s",
        (target["id"],),
    )
    row = conn.execute(
        """
        UPDATE recall_weight_versions
        SET status='active', activated_at=now()
        WHERE id=%s RETURNING *
        """,
        (target["id"],),
    ).fetchone()
    return {
        "version": serialize_version(row),
        "switched": True,
        "previous": serialize_version(previous) if previous is not None else None,
        "actor": actor,
    }
