import time

import pytest

from core.db import transaction
from domain import classes
from tests.conftest import new_code


def label_rows(client, auth, code):
    response = client.get(f"/classes/{code}/bag-labels", headers=auth["viewer"])
    assert response.status_code == 200, response.text
    return response.json()


def test_seeded_classes_are_registered(client, auth):
    response = client.get("/classes/CLS-01/slips", headers=auth["viewer"])
    assert response.status_code == 200
    assert len(response.json()) == 20


def test_full_flow_labels_then_reveal_then_reconcile(client, auth, make_class):
    code = make_class()  # 每桌估算 630 克
    response = client.post(f"/classes/{code}/bag-labels", headers=auth["operator"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["labels"]) == 20
    assert body["total_bags"] == 126  # 整班 126 袋，而不是逐桌取整的 140 袋
    extras = {row["desk_no"]: row["reason"] for row in body["labels"] if row["extra_bag"]}
    assert extras == {1: "early_lesson", 2: "early_lesson", 3: "early_lesson",
                      18: "far_from_cabinet", 19: "far_from_cabinet", 20: "far_from_cabinet"}
    first = body["labels"][0]
    assert first["label"].endswith("-01") and first["extra_bag"] and "先开课" in first["reason_text"]
    # 按班查到每张补填单的袋签
    assert {row["desk_no"] for row in label_rows(client, auth, code)} == set(range(1, 21))
    # 贴齐袋签后揭晓秤数：每桌秤数在估算附近
    for row in body["labels"]:
        actual = round(row["estimate_g"] * (1 + ((row["desk_no"] * 13) % 7 - 3) / 1000))
        response = client.post(f"/classes/{code}/weighings",
                               json={"desk_no": row["desk_no"], "actual_g": actual},
                               headers=auth["operator"])
        assert response.status_code == 201, response.text
    report = client.get(f"/classes/{code}/reconcile", headers=auth["viewer"]).json()
    assert all(desk["within_bag"] for desk in report["desks"])  # 每桌差不到一袋
    assert report["class_total"]["within_4pct"] and report["class_total"]["diff_pct"] <= 4
    assert report["audit"]["consistent"] and report["audit"]["mismatches"] == []


def test_estimate_is_idempotent_and_never_duplicates_labels(client, auth, make_class):
    code = make_class()
    first = client.post(f"/classes/{code}/bag-labels", headers=auth["operator"]).json()
    second = client.post(f"/classes/{code}/bag-labels", headers=auth["operator"]).json()
    kept = [(row["desk_no"], row["bags"], row["created_at"]) for row in first["labels"]]
    assert kept == [(row["desk_no"], row["bags"], row["created_at"]) for row in second["labels"]]
    with transaction() as conn:
        count = conn.execute(
            "SELECT count(*) AS n FROM bag_labels WHERE class_code=%s", (code,),
        ).fetchone()["n"]
    assert count == 20


def test_recovery_after_interruption_keeps_posted_labels(client, auth, make_class, monkeypatch):
    code = make_class()
    original = classes.save_label
    calls = {"n": 0}

    def power_cut(conn, class_code, item):
        calls["n"] += 1
        if calls["n"] == 8:
            raise RuntimeError("simulated power cut while labeling")
        original(conn, class_code, item)

    monkeypatch.setattr(classes, "save_label", power_cut)
    with pytest.raises(RuntimeError, match="power cut"):
        client.post(f"/classes/{code}/bag-labels", headers=auth["operator"])
    monkeypatch.setattr(classes, "save_label", original)

    with transaction() as conn:
        partial = classes.labels(conn, code)
    assert len(partial) == 7  # 贴到一半中断，已贴的 7 桌留在账上
    # 签未贴齐，秤数暂不揭晓
    sealed = client.post(f"/classes/{code}/weighings", json={"desk_no": 1, "actual_g": 630},
                         headers=auth["operator"])
    assert sealed.status_code == 409

    again = client.post(f"/classes/{code}/bag-labels", headers=auth["operator"])
    assert again.status_code == 200, again.text
    recovered = again.json()["labels"]
    assert len(recovered) == 20
    posted = {row["desk_no"]: row for row in partial}
    for row in recovered:
        if row["desk_no"] in posted:  # 已贴的桌仍认原袋数、原签未重出
            assert row["bags"] == posted[row["desk_no"]]["bags"]
            assert row["created_at"] == posted[row["desk_no"]]["created_at"].isoformat()
    with transaction() as conn:
        count = conn.execute(
            "SELECT count(*) AS n FROM bag_labels WHERE class_code=%s", (code,),
        ).fetchone()["n"]
    assert count == 20  # 重试不重复出签
    report = client.get(f"/classes/{code}/reconcile", headers=auth["viewer"]).json()
    assert report["audit"]["consistent"]  # 按桌点袋与班签对账相符


def test_weighings_stay_sealed_before_any_label(client, auth, make_class):
    code = make_class()
    response = client.post(f"/classes/{code}/weighings", json={"desk_no": 1, "actual_g": 630},
                           headers=auth["operator"])
    assert response.status_code == 409


def test_early_and_far_flags_never_share_a_desk(client, auth):
    code = new_code()
    client.post("/classes", json={"code": code, "desk_count": 2}, headers=auth["operator"])
    response = client.post(f"/classes/{code}/slips", json={
        "desk_no": 1, "bank_code": "BANK-S10", "store_code": "STORE-FINE",
        "depth_left_mm": 3.4, "depth_center_mm": 3.5, "depth_right_mm": 3.6,
        "early_lesson": True, "far_from_cabinet": True,
    }, headers=auth["operator"])
    assert response.status_code == 422


def test_estimate_waits_for_all_slips(client, auth, make_class):
    code = make_class(skip={20})  # 只登记了 19 桌
    response = client.post(f"/classes/{code}/bag-labels", headers=auth["operator"])
    assert response.status_code == 409


def test_reconcile_flags_a_tampered_label(client, auth, make_class):
    code = make_class()
    client.post(f"/classes/{code}/bag-labels", headers=auth["operator"])
    with transaction() as conn:
        conn.execute(
            "UPDATE bag_labels SET bags=bags+1 WHERE class_code=%s AND desk_no=5 RETURNING bags",
            (code,),
        ).fetchone()
    report = client.get(f"/classes/{code}/reconcile", headers=auth["admin"]).json()
    assert not report["audit"]["consistent"]
    assert report["audit"]["mismatches"] == [
        {"desk_no": 5, "labeled_bags": 7, "planned_bags": 6},
    ]


def test_twelve_classes_finish_estimation_within_500ms_p95(client, auth, make_class):
    samples = []
    for _ in range(12):  # 连续 12 个班，每班 20 桌
        code = make_class()
        start = time.perf_counter()
        response = client.post(f"/classes/{code}/bag-labels", headers=auth["operator"])
        assert response.status_code == 200, response.text
        assert len(label_rows(client, auth, code)) == 20  # 查齐袋签
        samples.append((time.perf_counter() - start) * 1000)
    samples.sort()
    p95 = samples[int(len(samples) * 0.95) - 1]
    assert p95 < 500, f"p95 {p95:.0f}ms 超过 500ms：{[round(s) for s in samples]}"
