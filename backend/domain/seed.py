from domain.training import samples

CLASS_COUNT = 12
DESKS_PER_CLASS = 20
EARLY_DESKS = (1, 2, 3)
FAR_DESKS = (18, 19, 20)


def seed(conn):
    conn.execute(
        """INSERT INTO model_banks (code,map_sheet,section_width_mm,finish_limit_mm)
           VALUES ('BANK-M07','Riverside lesson replica',230,1.8),
                  ('BANK-M16','Brook lesson replica',160,1.5),
                  ('BANK-S10','Shallow rill lesson replica',100,1.2)
           ON CONFLICT (code) DO NOTHING""",
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO grain_stores (code,grain_grade,available_g,control_reserve_g)
               VALUES (%s,%s,%s,%s) ON CONFLICT (code) DO NOTHING""",
            [("STORE-FINE", "fine", 1000, 220), ("STORE-COARSE", "coarse", 1400, 300),
             ("STORE-MEDIUM", "medium", 1200, 260)],
        )
        cursor.executemany(
            """INSERT INTO model_fill_examples (ref,width_mm,average_depth_mm,grain_grade,material_g)
               VALUES (%s,%s,%s,%s,%s) ON CONFLICT (ref) DO NOTHING""", list(samples()),
        )
        seed_classes(cursor)


def seed_classes(cursor):
    """十二个班各二十桌：窄浅槽细粒班、中槽细粒班、宽槽中粒班。"""
    layouts = [
        ("BANK-S10", "STORE-FINE", 3.5),   # CLS-01..04 小浅槽细粒
        ("BANK-M16", "STORE-FINE", 5.0),   # CLS-05..08 中槽细粒
        ("BANK-M07", "STORE-MEDIUM", 6.0), # CLS-09..12 宽槽中粒
    ]
    for index in range(1, CLASS_COUNT + 1):
        code = f"CLS-{index:02d}"
        cursor.execute(
            "INSERT INTO lesson_classes (code,desk_count) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING",
            (code, DESKS_PER_CLASS),
        )
        bank_code, store_code, depth = layouts[(index - 1) // 4]
        for desk in range(1, DESKS_PER_CLASS + 1):
            jitter = ((desk * 7 + index) % 3 - 1) * 0.1
            cursor.execute(
                """INSERT INTO desk_slips
                   (class_code,desk_no,bank_code,store_code,depth_left_mm,depth_center_mm,
                    depth_right_mm,early_lesson,far_from_cabinet,registered_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'operator')
                   ON CONFLICT (class_code,desk_no) DO NOTHING""",
                (code, desk, bank_code, store_code,
                 round(depth + jitter - 0.1, 2), round(depth + jitter, 2),
                 round(depth + jitter + 0.1, 2),
                 desk in EARLY_DESKS, desk in FAR_DESKS),
            )
