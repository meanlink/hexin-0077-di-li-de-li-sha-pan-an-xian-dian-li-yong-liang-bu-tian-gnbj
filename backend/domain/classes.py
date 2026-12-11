"""整班估量与袋签：登记补填单、按班分袋出签、揭晓秤数、按桌按班对账。

每桌用量按槽体几何估算：岸段断面宽 × 三点平均槽深 × 桌面标准槽长 × 粒档容重。
小浅槽（如宽 100 毫米、深 3.5 毫米细粒约 6.3 袋）若逐桌向上取整，全班会多备
一成多；宽槽（如宽 160 毫米、深 5 毫米约 14.4 袋）取整影响不大。所以分袋按
整班口径取整，见 domain/bagging.py。
"""
from core.db import transaction
from core.errors import DomainError
from domain import bagging
from domain.inventory import bank, store

TROUGH_LENGTH_MM = 1200  # 桌面沙盘标准槽长
GRAIN_DENSITY_G_CM3 = {"fine": 1.50, "medium": 1.55, "coarse": 1.65}


def estimate_grams(width_mm, mean_depth_mm, grain_grade):
    """槽体容积 × 粒档容重，克数四舍五入到整克。"""
    volume_cm3 = float(width_mm) * float(mean_depth_mm) * TROUGH_LENGTH_MM / 1000
    return int(volume_cm3 * GRAIN_DENSITY_G_CM3[grain_grade] + 0.5)


def get_class(conn, code, lock=False):
    query = "SELECT * FROM lesson_classes WHERE code=%s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Lesson class not found")
    return row


def create_class(conn, code, desk_count):
    conn.execute(
        "INSERT INTO lesson_classes (code,desk_count) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING",
        (code, desk_count),
    )
    return get_class(conn, code)


def register_slip(conn, code, form, actor):
    klass = get_class(conn, code, lock=True)
    if form.desk_no > klass["desk_count"]:
        raise DomainError(409, "Desk number exceeds this class's desk count")
    bank(conn, form.bank_code)
    store(conn, form.store_code)
    conn.execute(
        """INSERT INTO desk_slips
           (class_code,desk_no,bank_code,store_code,depth_left_mm,depth_center_mm,depth_right_mm,
            early_lesson,far_from_cabinet,registered_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (class_code,desk_no) DO NOTHING""",
        (code, form.desk_no, form.bank_code, form.store_code,
         form.depth_left_mm, form.depth_center_mm, form.depth_right_mm,
         form.early_lesson, form.far_from_cabinet, actor),
    )
    return slip(conn, code, form.desk_no)


def slip(conn, code, desk_no):
    row = conn.execute(
        "SELECT * FROM desk_slips WHERE class_code=%s AND desk_no=%s", (code, desk_no),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Desk refill slip not found")
    return row


def slips(conn, code):
    get_class(conn, code)
    return conn.execute(
        "SELECT * FROM desk_slips WHERE class_code=%s ORDER BY desk_no", (code,),
    ).fetchall()


def _estimates(conn, code):
    """每桌独立估算克数：只用登记的岸段宽、三点槽深和粒档，不看试铺秤数。"""
    rows = conn.execute(
        """SELECT s.desk_no, s.early_lesson, s.far_from_cabinet,
                  b.section_width_mm, g.grain_grade,
                  (s.depth_left_mm + s.depth_center_mm + s.depth_right_mm) / 3 AS mean_depth
           FROM desk_slips s
           JOIN model_banks b ON b.code = s.bank_code
           JOIN grain_stores g ON g.code = s.store_code
           WHERE s.class_code=%s ORDER BY s.desk_no""",
        (code,),
    ).fetchall()
    return [
        {
            "desk_no": row["desk_no"],
            "estimate_g": estimate_grams(row["section_width_mm"], row["mean_depth"], row["grain_grade"]),
            "early_lesson": row["early_lesson"],
            "far_from_cabinet": row["far_from_cabinet"],
        }
        for row in rows
    ]


def save_label(conn, code, item):
    """单桌落签。已贴的桌 ON CONFLICT 保留原袋数，重试不重复出签。"""
    conn.execute(
        """INSERT INTO bag_labels (class_code,desk_no,estimate_g,bags,extra_bag,reason)
           VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (class_code,desk_no) DO NOTHING""",
        (code, item["desk_no"], item["estimate_g"], item["bags"], item["extra_bag"], item["reason"]),
    )


def labels(conn, code):
    get_class(conn, code)
    rows = conn.execute(
        """SELECT l.*, s.early_lesson, s.far_from_cabinet FROM bag_labels l
           JOIN desk_slips s ON s.class_code=l.class_code AND s.desk_no=l.desk_no
           WHERE l.class_code=%s ORDER BY l.desk_no""",
        (code,),
    ).fetchall()
    for row in rows:
        row["label"] = f"{code}-{row['desk_no']:02d}"
        row["grams"] = row["bags"] * bagging.BAG_G
        row["reason_text"] = bagging.REASONS[row["reason"]]
    return rows


def estimate_class(code):
    """发起整班估量并出齐袋签。同步执行；逐桌提交，中断后已贴的桌仍认原袋数。"""
    with transaction() as conn:
        klass = get_class(conn, code, lock=True)
        registered = conn.execute(
            "SELECT count(*) AS n FROM desk_slips WHERE class_code=%s", (code,),
        ).fetchone()["n"]
        if registered < klass["desk_count"]:
            raise DomainError(409, "Refill slips are not all registered for this class")
        done = conn.execute(
            "SELECT count(*) AS n FROM bag_labels WHERE class_code=%s", (code,),
        ).fetchone()["n"]
        if done < klass["desk_count"]:
            for item in bagging.plan(_estimates(conn, code)):
                save_label(conn, code, item)
                conn.commit()  # 逐桌落签各自提交
        result = labels(conn, code)
    return {
        "class_code": code,
        "labels": result,
        "total_bags": sum(row["bags"] for row in result),
        "total_grams": sum(row["grams"] for row in result),
    }


def record_weighing(conn, code, desk_no, actual_g, actor):
    klass = get_class(conn, code, lock=True)
    done = conn.execute(
        "SELECT count(*) AS n FROM bag_labels WHERE class_code=%s", (code,),
    ).fetchone()["n"]
    if done < klass["desk_count"]:
        raise DomainError(409, "Bag labels are not all printed; trial weights stay sealed")
    conn.execute(
        """INSERT INTO trial_weighings (class_code,desk_no,actual_g,weighed_by)
           VALUES (%s,%s,%s,%s) ON CONFLICT (class_code,desk_no) DO NOTHING""",
        (code, desk_no, actual_g, actor),
    )
    return conn.execute(
        "SELECT * FROM trial_weighings WHERE class_code=%s AND desk_no=%s", (code, desk_no),
    ).fetchone()


def reconcile(conn, code):
    """按桌点袋、按班合计，与揭晓的试铺秤数对账；并重算计划核对已贴袋签。"""
    klass = get_class(conn, code)
    posted = {row["desk_no"]: row for row in labels(conn, code)}
    weighed = {
        row["desk_no"]: row["actual_g"]
        for row in conn.execute(
            "SELECT desk_no, actual_g FROM trial_weighings WHERE class_code=%s", (code,),
        ).fetchall()
    }
    desks = []
    for desk_no in sorted(posted):
        row = posted[desk_no]
        actual = weighed.get(desk_no)
        diff = row["grams"] - actual if actual is not None else None
        desks.append({
            "desk_no": desk_no,
            "label": row["label"],
            "bags": row["bags"],
            "bag_grams": row["grams"],
            "estimate_g": row["estimate_g"],
            "actual_g": actual,
            "diff_g": diff,
            "within_bag": abs(diff) < bagging.BAG_G if diff is not None else None,
        })
    bag_grams = sum(row["bag_grams"] for row in desks)
    fully_weighed = len(weighed) >= klass["desk_count"] and len(posted) == klass["desk_count"]
    actual_total = sum(weighed[d] for d in posted if d in weighed) if fully_weighed else None
    diff = bag_grams - actual_total if actual_total is not None else None
    planned = {row["desk_no"]: row["bags"] for row in bagging.plan(_estimates(conn, code))} \
        if len(posted) == klass["desk_count"] else {}
    mismatches = [
        {"desk_no": desk_no, "labeled_bags": posted[desk_no]["bags"], "planned_bags": bags}
        for desk_no, bags in sorted(planned.items())
        if desk_no not in posted or posted[desk_no]["bags"] != bags
    ]
    return {
        "class_code": code,
        "desk_count": klass["desk_count"],
        "labels_posted": len(posted),
        "desks_weighed": len(weighed),
        "desks": desks,
        "class_total": {
            "bags": sum(row["bags"] for row in desks),
            "bag_grams": bag_grams,
            "actual_g": actual_total,
            "diff_g": diff,
            "diff_pct": round(abs(diff) / actual_total * 100, 2) if diff is not None else None,
            "within_4pct": abs(diff) <= actual_total * 0.04 if diff is not None else None,
        },
        "audit": {
            "consistent": not mismatches and len(posted) == klass["desk_count"],
            "mismatches": mismatches,
        },
    }
