from core.errors import DomainError

MEASUREMENTS = ("length_mm", "width_mm", "depth_mm", "finish")


def rules(conn):
    return conn.execute("""
        SELECT * FROM substitution_rules ORDER BY requested_spec, site_use, preference, offered_spec
    """).fetchall()


def review(conn, change):
    requested, offered = change["requested_spec"], change["offered_spec"]
    if requested == offered:
        raise DomainError(409, "同规格无需签发替代规则")
    specs = conn.execute("""
        SELECT code,length_mm,width_mm,depth_mm,finish FROM paving_specs WHERE code IN (%s,%s)
    """, (requested, offered)).fetchall()
    indexed = {spec["code"]: spec for spec in specs}
    if len(indexed) != 2:
        raise DomainError(404, "替代规则引用了未知规格")
    if any(indexed[requested][col] != indexed[offered][col] for col in MEASUREMENTS):
        raise DomainError(409, "替代规格的长宽厚和表面型式必须一致")
    return conn.execute("""
        INSERT INTO substitution_rules(requested_spec,offered_spec,site_use,state,preference,rationale)
        VALUES (%(requested_spec)s,%(offered_spec)s,%(site_use)s,%(state)s,%(preference)s,%(rationale)s)
        ON CONFLICT (requested_spec,offered_spec,site_use) DO UPDATE
        SET state=EXCLUDED.state, preference=EXCLUDED.preference, rationale=EXCLUDED.rationale
        RETURNING *
    """, change).fetchone()


def approved_for(conn, requisition):
    rows = conn.execute("""
        SELECT offered_spec,preference FROM substitution_rules
        WHERE requested_spec=%s AND site_use=%s AND state='approved'
    """, (requisition["spec_code"], requisition["site_use"])).fetchall()
    return {rule["offered_spec"]: rule["preference"] for rule in rows}


def verify_current(conn, requisition, lot):
    if requisition["spec_code"] == lot["spec_code"]:
        return
    row = conn.execute("""
        SELECT state FROM substitution_rules
        WHERE requested_spec=%s AND offered_spec=%s AND site_use=%s FOR SHARE
    """, (requisition["spec_code"], lot["spec_code"], requisition["site_use"])).fetchone()
    if row is None or row["state"] != "approved":
        raise DomainError(409, "该用途的替代规则已失效，请重新召回")
