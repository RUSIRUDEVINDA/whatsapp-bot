import pytest
from fastapi.testclient import TestClient

from app import main
from app.inventory import Inventory, Product
from app.orders import Orders, _md5
from app.sample_data import write_all
from app.sellers import Registry, load_sellers
from tests.conftest import FakeLLM
from tests.test_sellers import YAML

INV = Inventory((Product("Teddy Bear Large", price=2900, stock=2), Product("Wooden Train Set", price=4800, stock=5),
                 Product("RC Car", price=5500, stock=0)), ())


@pytest.fixture
def pay_env(monkeypatch):
    monkeypatch.setenv("PAYHERE_MERCHANT_ID", "121")
    monkeypatch.setenv("PAYHERE_MERCHANT_SECRET", "test-secret")


def place(orders, *messages):
    out = None
    for m in messages:
        out = orders.handle("toy", "94770000001", m, INV)
    return out


def test_order_flow_builds_total_from_sheet(pay_env):
    orders = Orders()
    reply, order = place(orders, "I want to order a teddy bear", "2", "Nimal, 12 Temple Road, Kandy", "yes")
    assert order["total"] == 5800 and order["qty"] == 2
    assert f"/pay/{order['id']}" in reply


def test_singlish_want_one_is_not_a_quantity():
    reply, order = place(Orders(), "teddy bear eka ganna one")
    assert order is None and "How many" in reply


def test_questions_and_browsing_are_left_to_the_assistant():
    orders = Orders()
    assert place(orders, "price of teddy bear?") is None
    assert place(orders, "Mata toys ganna one. Monawada thiyena toys") is None
    place(orders, "order teddy bear")
    assert place(orders, "do you deliver to Kandy?") is None


def test_stock_limits_and_cancel():
    orders = Orders()
    assert "out of stock" in place(orders, "order RC car")[0]
    assert "only 2 left" in place(orders, "order teddy bear", "5")[0]
    assert "cancelled" in place(orders, "cancel")[0]
    assert place(orders, "yes") is None


def notify(order, status="2", amount="5800.00", secret="test-secret"):
    d = {"merchant_id": "121", "order_id": order["id"], "payhere_amount": amount, "payhere_currency": "LKR",
         "status_code": status}
    d["md5sig"] = _md5("121" + order["id"] + amount + "LKR" + status + _md5(secret))
    return d


def test_payment_needs_a_valid_signature_and_amount_and_counts_once(pay_env):
    orders = Orders()
    _, order = place(orders, "order teddy bear", "2", "Nimal, 12 Temple Road", "yes")
    assert orders.confirm_payment(notify(order, secret="wrong")) is None
    assert orders.confirm_payment(notify(order, amount="1.00")) is None
    assert orders.confirm_payment(notify(order, status="0")) is None
    assert orders.confirm_payment(notify(order))["paid"]
    assert orders.confirm_payment(notify(order)) is None


def test_checkout_page_escapes_customer_text(pay_env):
    orders = Orders()
    _, order = place(orders, "order teddy bear", "1", '"><script>alert(1)</script> Kandy', "yes")
    assert "<script>alert" not in orders.checkout_page(order["id"])
    assert orders.checkout_page("OD-unknown") is None


class FakeVoice:
    def __init__(self):
        self.sent = []

    def transcribe(self, media_id):
        return "price of teddy bear?"

    def voice_note(self, pnid, text):
        return "555"

    def send_text(self, pnid, to, text):
        self.sent.append(("text", to, text))

    def send_voice(self, pnid, to, text):
        self.sent.append(("voice", to, text))


@pytest.fixture
def client(tmp_path, monkeypatch):
    write_all(tmp_path)
    cfg = tmp_path / "sellers.yaml"
    cfg.write_text(YAML, encoding="utf-8")
    monkeypatch.setenv("ANSWER_API_KEY", "k")
    monkeypatch.setenv("OWNER_WHATSAPP_NUMBER", "94770000009")
    monkeypatch.setenv("SAMPLE_DATA_ON_START", "0")
    monkeypatch.delenv("TOY_PNID", raising=False)
    main.app.state.registry = Registry(load_sellers(cfg, tmp_path), FakeLLM("Teddy Bear Large is here."))
    main.app.state.orders, main.app.state.voice = Orders(), FakeVoice()
    with TestClient(main.app) as c:
        yield c
    main.app.state.registry = main.app.state.orders = main.app.state.voice = None


def say(c, **body):
    return c.post("/answer", json={"phone_number_id": "TOY_PNID", "from": "94770000001", **body},
                  headers={"X-API-Key": "k"}).json()


def test_voice_message_gets_text_and_voice_reply(client):
    out = say(client, audio_id="123")
    assert out["reply"] and out["audio_id"] == "555"
    assert "audio_id" not in say(client, text="hello")


@pytest.mark.parametrize("test_run, alerts", [(False, 2), (True, 0)])
def test_owner_is_alerted_only_for_real_orders(client, test_run, alerts):
    for text in ("order teddy bear", "1", "Nimal, 12 Temple Road", "yes"):
        say(client, text=text, test=test_run)
    assert len(main.app.state.voice.sent) == alerts


def test_sheet_is_not_called_until_configured(monkeypatch):
    from app.sheet_sync import sync_order
    monkeypatch.delenv("SHEET_WEBHOOK_URL", raising=False)
    assert sync_order({"id": "OD1", "seller_id": "toy"}, "placed") is False
