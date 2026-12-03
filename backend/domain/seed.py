SPECS = [
    ("GRAN-60", "灰岩面花岗岩砖 200×100×60", "granite", 200, 100, 60, "rough"),
    ("BAS-60", "灰岩面玄武岩砖 200×100×60", "basalt", 200, 100, 60, "rough"),
    ("BRK-60", "灰岩面烧结砖 200×100×60", "ceramic", 200, 100, 60, "rough"),
    ("GRAN-70", "灰岩面花岗岩砖 200×100×70", "granite", 200, 100, 70, "rough"),
]
YARDS = [
    ("CANAL", "北渠周转场", 3.5, 4.0),
    ("BRIDGE", "桥下临时库", 1.0, 0.8),
    ("MEADOW", "南埂回用场", 10.0, 3.0),
]
LOTS = [
    ("C-108", "CANAL", "GRAN-60", "A", 150, "龙沙路东段翻修"),
    ("B-207", "BRIDGE", "GRAN-60", "B", 110, "槐安坊人行带"),
    ("B-221", "BRIDGE", "BAS-60", "A", 160, "北渠慢行段"),
    ("B-224", "BRIDGE", "BRK-60", "A", 220, "堤背回收段"),
    ("B-226", "BRIDGE", "GRAN-70", "A", 130, "拱桥下沿砖面"),
    ("M-310", "MEADOW", "GRAN-60", "A", 260, "南埂旧站台"),
]
REQUESTS = [
    ("WALK-031", "桥北两段坡道收边", "GRAN-60", "walkway", "B", 90, 0.0, 0.0, 6.0),
    ("VEH-032", "桥北巡护车出入口", "GRAN-60", "vehicle", "A", 145, 0.0, 0.0, 6.0),
]


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO paving_specs(code,label,material,length_mm,width_mm,depth_mm,finish)
            VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, SPECS)
        cursor.executemany("""
            INSERT INTO stock_yards(code,label,east_km,north_km)
            VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, YARDS)
        cursor.executemany("""
            INSERT INTO salvage_lots(code,yard_code,spec_code,grade,available_units,source_work)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, LOTS)
        cursor.execute("""
            INSERT INTO substitution_rules(requested_spec,offered_spec,site_use,state,preference,rationale)
            VALUES ('GRAN-60','BAS-60','walkway','approved',1,'慢行段表面等级和几何尺寸复核完成')
            ON CONFLICT DO NOTHING
        """)
        cursor.executemany("""
            INSERT INTO work_requisitions(
                code,site_name,spec_code,site_use,min_grade,needed_units,east_km,north_km,radius_km)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, REQUESTS)
