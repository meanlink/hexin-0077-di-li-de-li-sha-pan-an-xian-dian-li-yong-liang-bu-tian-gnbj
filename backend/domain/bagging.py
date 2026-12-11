"""整班分袋：每桌估算克数折成整袋，余袋按优先级补给早课桌和远柜桌。

逐桌向上取整会让浅槽小班多备一成多，所以按整班口径分袋：
每桌先取估算袋数的整数部分，全班目标袋数取总估算的四舍五入，
余袋按 先开课桌 → 离柜远桌 → 估算尾数大 的顺序逐桌补一袋。
每桌袋重与估算差不到一袋，全班袋重与全班估算差不超过半袋。
"""

BAG_G = 100

REASONS = {
    "base": "按估算基数分袋",
    "early_lesson": "先开课桌，少一袋要停课等料，优先多备一袋",
    "far_from_cabinet": "离料柜远，补一袋要穿过两间教室，优先多备一袋",
    "largest_remainder": "估算尾数较大，多备一袋",
}


def _tier(slip):
    if slip["early_lesson"]:
        return 0
    if slip["far_from_cabinet"]:
        return 1
    return 2


def plan(estimates):
    """estimates: [{desk_no, estimate_g, early_lesson, far_from_cabinet}, ...]

    返回每桌 {desk_no, estimate_g, bags, extra_bag, reason}，顺序与输入一致。
    全程整数运算，同一登记内容重算结果相同，重试不会改出别的签。
    """
    base = {row["desk_no"]: row["estimate_g"] // BAG_G for row in estimates}
    target = (sum(row["estimate_g"] for row in estimates) + BAG_G // 2) // BAG_G
    extras = target - sum(base.values())
    candidates = [row for row in estimates if row["estimate_g"] % BAG_G > 0]
    candidates.sort(key=lambda row: (_tier(row), -(row["estimate_g"] % BAG_G), row["desk_no"]))
    boosted = {}
    for row in candidates[:extras]:
        if row["early_lesson"]:
            reason = "early_lesson"
        elif row["far_from_cabinet"]:
            reason = "far_from_cabinet"
        else:
            reason = "largest_remainder"
        boosted[row["desk_no"]] = reason
    return [
        {
            "desk_no": row["desk_no"],
            "estimate_g": row["estimate_g"],
            "bags": base[row["desk_no"]] + (1 if row["desk_no"] in boosted else 0),
            "extra_bag": row["desk_no"] in boosted,
            "reason": boosted.get(row["desk_no"], "base"),
        }
        for row in estimates
    ]
