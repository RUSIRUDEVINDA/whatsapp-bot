import os

import pytest
from openpyxl import Workbook

from app.assistant import Assistant
from app.inventory import InventoryStore

HEADER = ["Name", "Category", "Size", "Colour", "Price", "Stock", "Description", "Aliases"]
PRODUCTS = [
    ["Classic Shirt", "Shirt", "M", "Blue", 3500, 5, "", "kamisaya"],
    ["Classic Shirt", "Shirt", "L", "Blue", 3500, 0, "", ""],
    ["Classic Shirt", "Shirt", "M", "White", 3500, 2, "", ""],
    ["Slim Jeans", "Pants", "32", "Black", 6900, 4, "", ""],
    ["Cotton Chinos", "Pants", "32", "Beige", 5900, 3, "", ""],
    ["Wooden Train Set", "Toy", "", "", 4200, 6, "", ""],
    ["Teddy Bear Large", "Toy", "Large", "Brown", 2900, 1, "", ""],
]
FAQS = [
    ["Do you deliver island wide?", "Yes, island wide delivery takes 2-4 days. Delivery fee is Rs. 350."],
    ["What are your opening hours?", "We are open 9am to 6pm, Monday to Saturday."],
    ["What payment methods do you accept?", "Cash on delivery and bank transfer."],
]


def make_xlsx(path, products=PRODUCTS, faqs=FAQS, header=HEADER):
    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(header)
    for r in products:
        ws.append(r)
    fs = wb.create_sheet("FAQ")
    fs.append(["Question", "Answer"])
    for r in faqs:
        fs.append(r)
    wb.save(path)


class FakeLLM:
    def __init__(self, reply="Yes, we have it."):
        self.reply, self.calls = reply, []

    def __call__(self, system, user):
        self.calls.append((system, user))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def xlsx(tmp_path):
    p = tmp_path / "inv.xlsx"
    make_xlsx(p)
    return p


@pytest.fixture
def build(xlsx):
    def _build(mode="auto", reply="Yes, we have it."):
        llm = FakeLLM(reply)
        return Assistant(InventoryStore(xlsx), llm, "Test Shop", mode), llm
    return _build


def bump_mtime(path):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
