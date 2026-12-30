import logging

import pytest
from fastapi.testclient import TestClient

from app import main
from app.sample_data import write_all
from app.sellers import Registry, load_sellers
from tests.conftest import FakeLLM
from tests.test_sellers import YAML

KEY = "test-key-123"


@pytest.fixture
def client(tmp_path, monkeypatch):
    write_all(tmp_path)
    cfg = tmp_path / "sellers.yaml"
    cfg.write_text(YAML, encoding="utf-8")
    monkeypatch.setenv("ANSWER_API_KEY", KEY)
    monkeypatch.setenv("SAMPLE_DATA_ON_START", "0")
    monkeypatch.delenv("TOY_PNID", raising=False)
    llm = FakeLLM("Wooden Train Set Rs. 4,800, stock thiyenawa.")
    main.app.state.registry = Registry(load_sellers(cfg, tmp_path), llm)
    with TestClient(main.app) as c:
        c.llm = llm
        yield c
    main.app.state.registry = None


def post(c, body, key=KEY):
    headers = {"X-API-Key": key} if key is not None else {}
    return c.post("/answer", json=body, headers=headers)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["sellers"] == ["clothing", "gift", "toy"]


@pytest.mark.parametrize("key", [None, "wrong"])
def test_answer_401_without_valid_key(client, key):
    r = post(client, {"phone_number_id": "TOY_PNID", "from": "94771234567", "text": "hi"}, key)
    assert r.status_code == 401 and not client.llm.calls


def test_answer_valid(client, caplog):
    caplog.set_level(logging.INFO)
    r = post(client, {"phone_number_id": "TOY_PNID", "from": "94771234567", "text": "wooden train set kiyada?"})
    assert r.status_code == 200 and r.json() == {"reply": "Wooden Train Set Rs. 4,800, stock thiyenawa.",
                                                 "route": "answer"}
    assert "94771234567" not in caplog.text and "567" in caplog.text


def test_greeting_no_llm(client):
    r = post(client, {"phone_number_id": "GIFT_PNID", "from": "1", "text": "hi"})
    assert r.json()["route"] == "greeting" and not client.llm.calls


def test_unknown_pnid_no_llm(client):
    r = post(client, {"phone_number_id": "000", "from": "1", "text": "train set?"})
    assert r.status_code == 200 and r.json()["route"] == "unknown_seller" and not client.llm.calls


def test_rejects_empty_and_large(client):
    assert post(client, {"phone_number_id": "TOY_PNID", "text": "  "}).status_code == 422
    assert post(client, {"phone_number_id": "TOY_PNID", "text": "x" * 3000}).status_code == 413


def test_internal_error_still_200(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(main.app.state.registry, "answer", boom)
    r = post(client, {"phone_number_id": "TOY_PNID", "from": "1", "text": "train set?"})
    assert r.status_code == 200 and r.json()["route"] == "error" and r.json()["reply"]


def test_mask():
    assert main.mask("94771234567") == "********567"
