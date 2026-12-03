from core.errors import DomainError


def catalog(conn):
    specs = conn.execute("SELECT * FROM paving_specs ORDER BY code").fetchall()
    yards = conn.execute("SELECT * FROM stock_yards ORDER BY code").fetchall()
    return {"specifications": specs, "yards": yards}


def listed_lots(conn):
    return conn.execute("""
        SELECT lot.*, yard.label AS yard_name
        FROM salvage_lots lot JOIN stock_yards yard ON yard.code=lot.yard_code
        ORDER BY lot.code
    """).fetchall()


def lot_at_yard(conn, code, *, lock=False):
    lock_clause = " FOR UPDATE OF lot" if lock else ""
    lot = conn.execute("""
        SELECT lot.*, yard.east_km, yard.north_km
        FROM salvage_lots lot JOIN stock_yards yard ON yard.code=lot.yard_code
        WHERE lot.code=%s
    """ + lock_clause, (code,)).fetchone()
    if lot is None:
        raise DomainError(404, "余料批次不存在")
    return lot


def receive(conn, intake):
    return conn.execute("""
        INSERT INTO salvage_lots(code,yard_code,spec_code,grade,available_units,source_work)
        VALUES (%(code)s,%(yard_code)s,%(spec_code)s,%(grade)s,%(available_units)s,%(source_work)s)
        RETURNING *
    """, intake).fetchone()


def recount(conn, code, expected_available_units, observed_units, note):
    current = lot_at_yard(conn, code, lock=True)
    if current["available_units"] != expected_available_units:
        raise DomainError(409, "余料账存已变化，请重新核对现场未锁定余量")
    return conn.execute("""
        UPDATE salvage_lots SET available_units=%s, last_count_note=%s
        WHERE code=%s RETURNING *
    """, (observed_units, note, code)).fetchone()
