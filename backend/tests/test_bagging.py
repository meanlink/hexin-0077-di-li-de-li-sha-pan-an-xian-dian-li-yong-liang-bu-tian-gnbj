import random

from domain.bagging import BAG_G, plan


def desks(estimates, early=(), far=()):
    return [
        {"desk_no": index, "estimate_g": grams,
         "early_lesson": index in early, "far_from_cabinet": index in far}
        for index, grams in enumerate(estimates, 1)
    ]


def test_shallow_class_naive_ceil_would_overstock_by_ten_percent():
    # 宽 100 毫米、深 3.5 毫米细粒每桌约 630 克：逐桌向上取整 20 桌多备一成多
    exact = 630 * 20
    naive = 7 * 20 * BAG_G
    assert (naive - exact) / exact > 0.10
    rows = plan(desks([630] * 20))
    assert sum(row["bags"] for row in rows) * BAG_G == exact  # 整班分袋与估算差为零
    for row in rows:
        assert abs(row["bags"] * BAG_G - 630) < BAG_G  # 每桌差不到一袋


def test_wide_trough_rounding_is_already_fine():
    # 宽 160 毫米、深 5 毫米每桌约 1440 克：逐桌取整只多 4% 上下，整班分袋仍然更准
    exact = 1440 * 20
    naive = 15 * 20 * BAG_G
    assert 0 < (naive - exact) / exact < 0.05
    rows = plan(desks([1440] * 20))
    assert sum(row["bags"] for row in rows) * BAG_G == exact


def test_extras_go_to_early_then_far_then_remainder():
    rows = plan(desks([150] * 20, early=(1, 2, 3), far=(18, 19, 20)))
    # 全班 30 袋，基数 20 袋，余 10 袋：早课 3 桌、远柜 3 桌优先，其余按尾数和桌号
    reasons = {row["desk_no"]: row["reason"] for row in rows}
    assert [reasons[desk] for desk in (1, 2, 3)] == ["early_lesson"] * 3
    assert [reasons[desk] for desk in (18, 19, 20)] == ["far_from_cabinet"] * 3
    assert [reasons[desk] for desk in (4, 5, 6, 7)] == ["largest_remainder"] * 4
    assert all(reasons[desk] == "base" for desk in range(8, 18))
    assert sum(row["bags"] for row in rows) == 30


def test_largest_fractions_win_without_priority_desks():
    rows = plan(desks([210, 220, 290, 410, 450]))
    boosted = {row["desk_no"] for row in rows if row["extra_bag"]}
    assert boosted == {3, 5}  # 尾数 0.9 与 0.5 最大
    assert sum(row["bags"] for row in rows) == 16  # 15.8 四舍五入


def test_exact_estimates_need_no_extra_bags():
    rows = plan(desks([300, 500, 700]))
    assert [row["bags"] for row in rows] == [3, 5, 7]
    assert all(row["reason"] == "base" and not row["extra_bag"] for row in rows)


def test_every_desk_within_one_bag_and_class_total_rounds_to_nearest():
    rng = random.Random(20261211)
    estimates = [rng.randint(150, 2600) for _ in range(20)]
    rows = plan(desks(estimates, early=(2, 5), far=(9,)))
    for row, grams in zip(rows, estimates):
        assert abs(row["bags"] * BAG_G - grams) < BAG_G
    exact = sum(estimates)
    assert abs(sum(row["bags"] for row in rows) * BAG_G - exact) <= BAG_G // 2


def test_plan_is_deterministic_so_retries_keep_posted_counts():
    estimates = [rng.choice([612, 630, 648, 1411, 1440]) for rng in [random.Random(7)] for _ in range(20)]
    first = plan(desks(estimates, early=(1, 2, 3), far=(18, 19, 20)))
    second = plan(desks(estimates, early=(1, 2, 3), far=(18, 19, 20)))
    assert first == second
