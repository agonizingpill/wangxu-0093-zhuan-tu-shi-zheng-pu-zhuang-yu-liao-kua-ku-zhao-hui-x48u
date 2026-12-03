from core.errors import DomainError


def get_work(conn, code, *, lock=False):
    lock_clause = " FOR UPDATE" if lock else ""
    result = conn.execute("SELECT * FROM work_requisitions WHERE code=%s" + lock_clause, (code,)).fetchone()
    if result is None:
        raise DomainError(404, "工程需料单不存在")
    return result


def require_open(row):
    if row["state"] != "open":
        raise DomainError(409, "此需料单已锁定调拨批次")


def list_work(conn):
    return conn.execute("SELECT * FROM work_requisitions ORDER BY code").fetchall()


def create_work(conn, values):
    return conn.execute("""
        INSERT INTO work_requisitions(
            code,site_name,spec_code,site_use,min_grade,needed_units,east_km,north_km,radius_km)
        VALUES (
            %(code)s,%(site_name)s,%(spec_code)s,%(site_use)s,%(min_grade)s,%(needed_units)s,
            %(east_km)s,%(north_km)s,%(radius_km)s)
        RETURNING *
    """, values).fetchone()
