"""Generated demo inventories for the three pilot shops. Not real seller data."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

HEADER = ["Name", "Category", "Size", "Colour", "Details", "Price", "Stock", "Aliases"]
FAQ_HEADER = ["Question", "Answer"]

SHOPS: dict[str, dict] = {
    "toy_shop.xlsx": {
        "products": [
            ["Wooden Train Set", "Toy", "", "", "20-piece wooden train with tracks, age 3+", 4800, 6, "train, coochchiya"],
            ["Teddy Bear Large", "Toy", "Large", "Brown", "60 cm soft teddy", 2900, 2, "teddy, bear"],
            ["Building Blocks 100 pcs", "Toy", "", "", "100 colourful blocks, age 4+", 3500, 8, "lego, blocks"],
            ["Remote Control Car", "Toy", "", "Red", "Rechargeable RC car", 5500, 0, "rc car, car"],
            ["Doll House", "Toy", "", "Pink", "Two-floor doll house with furniture", 7800, None, "doll"],
        ],
        "faqs": [
            ["Do you deliver island wide?", "Yes, island wide delivery in 2-4 days. Delivery fee is Rs. 400."],
            ["What are your opening hours?", "Open 9am to 7pm, every day."],
            ["What payment methods do you accept?", "Cash on delivery, bank transfer and card."],
            ["Can I return a toy?", "Unused toys can be returned within 7 days with the receipt."],
        ],
    },
    "gift_shop.xlsx": {
        "products": [
            ["Scented Candle Set", "Gift", "", "", "Set of 3 vanilla and rose candles", 1800, 10, "candle, ittapandama"],
            ["Wooden Photo Frame", "Gift", "8x10", "Brown", "Handmade wooden frame", 1500, 3, "frame, photo"],
            ["Chocolate Gift Hamper", "Hamper", "", "", "Chocolates and cookies in a basket", 6500, 4, "hamper, chocolate"],
            ["Printed Coffee Mug", "Gift", "", "White", "Custom name printing available", 1200, 0, "mug, cup, koppaya"],
            ["Greeting Card Pack", "Card", "", "", "Pack of 10 assorted cards", 650, 20, "card, cards"],
        ],
        "faqs": [
            ["Do you deliver island wide?", "Yes, island wide delivery in 1-3 days. Delivery fee is Rs. 300."],
            ["Do you gift wrap?", "Free gift wrapping on every order."],
            ["What payment methods do you accept?", "Cash on delivery and bank transfer."],
            ["Can you add a name on the mug?", "Yes, name printing on mugs takes 2 extra days."],
        ],
    },
    "clothing_shop.xlsx": {
        "products": [
            ["Classic Shirt", "Shirt", "M", "Blue", "Cotton, long sleeve", 3500, 5, "kamisaya"],
            ["Classic Shirt", "Shirt", "L", "Blue", "Cotton, long sleeve", 3500, 0, "kamisaya"],
            ["Classic Shirt", "Shirt", "M", "White", "Cotton, long sleeve", 3500, 2, "kamisaya"],
            ["Slim Jeans", "Pants", "32", "Black", "Stretch denim", 6900, 4, "jeans, denim"],
            ["Cotton Chinos", "Pants", "34", "Beige", "Regular fit", 5900, 3, "chinos"],
        ],
        "faqs": [
            ["Do you deliver island wide?", "Yes, island wide delivery in 2-4 days. Delivery fee is Rs. 350."],
            ["What are your opening hours?", "Open 10am to 8pm, Monday to Saturday."],
            ["What payment methods do you accept?", "Cash on delivery and bank transfer."],
            ["Can I exchange a size?", "Size exchanges within 14 days if tags are attached."],
        ],
    },
}


def write_shop(path: Path, products: list[list], faqs: list[list]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(HEADER)
    for row in products:
        ws.append(row)
    fs = wb.create_sheet("FAQ")
    fs.append(FAQ_HEADER)
    for row in faqs:
        fs.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def write_all(data_dir: str | Path, overwrite: bool = False) -> list[Path]:
    """Write the demo sheets into data_dir; existing files are kept unless overwrite=True."""
    written = []
    for filename, shop in SHOPS.items():
        path = Path(data_dir) / filename
        if overwrite or not path.exists():
            write_shop(path, shop["products"], shop["faqs"])
            written.append(path)
    return written
