import os
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql://postgres@127.0.0.1:18006/hexin")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/0")
os.environ.setdefault("PROJECT_ID", "hexin-0077")
os.environ.setdefault("JWT_SECRET", "local-demo-change-this-jwt-key-at-deployment")
os.environ.setdefault("SEED_DEMO", "true")

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def auth(client):
    tokens = {}
    for role in ("admin", "operator", "viewer"):
        response = client.post("/auth/login", json={"username": role, "password": f"{role}-hexin-demo"})
        assert response.status_code == 200, response.text
        tokens[role] = {"Authorization": f"Bearer {response.json()['access_token']}"}
    return tokens


def new_code():
    return f"TST-{uuid.uuid4().hex[:8].upper()}"


@pytest.fixture()
def make_class(client, auth):
    """登记一个班和它的全部补填单；默认 100mm × 3.5mm 细粒小浅槽。"""
    def build(desks=20, bank="BANK-S10", store="STORE-FINE", depth=3.5,
              early=(1, 2, 3), far=(18, 19, 20), skip=()):
        code = new_code()
        response = client.post("/classes", json={"code": code, "desk_count": desks},
                               headers=auth["operator"])
        assert response.status_code == 201, response.text
        for desk in range(1, desks + 1):
            if desk in skip:
                continue
            payload = {
                "desk_no": desk, "bank_code": bank, "store_code": store,
                "depth_left_mm": round(depth - 0.1, 2), "depth_center_mm": depth,
                "depth_right_mm": round(depth + 0.1, 2),
                "early_lesson": desk in early, "far_from_cabinet": desk in far,
            }
            response = client.post(f"/classes/{code}/slips", json=payload, headers=auth["operator"])
            assert response.status_code == 201, response.text
        return code
    return build
