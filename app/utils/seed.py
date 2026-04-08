"""Seed script — populates demo data on first run."""
from decimal import Decimal
import bcrypt as _bcrypt

def _hash(pw: str) -> str:
    return _bcrypt.hashpw(pw.encode(), _bcrypt.gensalt()).decode()


DEFAULT_SETTINGS = {
    "shop_name": "My Retail Shop",
    "shop_address": "123, Main Street, City - 400001",
    "shop_phone": "+91-9876543210",
    "shop_gstin": "27AABCU9603R1ZX",
    "currency_symbol": "₹",
    "receipt_footer": "Thank you for shopping with us!",
    "bill_prefix": "INV",
    "bill_year": "2025",
    "bill_counter": "0",
}

CATEGORIES = [
    {"name": "Groceries", "parent_id": None},
    {"name": "Beverages", "parent_id": None},
    {"name": "Snacks", "parent_id": None},
    {"name": "Dairy", "parent_id": None},
    {"name": "Personal Care", "parent_id": None},
]

SUB_CATEGORIES = [
    {"name": "Pulses & Grains", "parent": "Groceries"},
    {"name": "Spices", "parent": "Groceries"},
    {"name": "Cold Drinks", "parent": "Beverages"},
    {"name": "Juices", "parent": "Beverages"},
]

SUPPLIERS = [
    {
        "name": "Raj Distributors",
        "contact": "Rajesh Kumar",
        "phone": "9876500001",
        "email": "raj@example.com",
        "address": "Wholesale Market, Mumbai",
        "gstin": "27AABCU0001R1ZX",
    },
    {
        "name": "Metro Wholesale",
        "contact": "Priya Sharma",
        "phone": "9876500002",
        "email": "metro@example.com",
        "address": "Industrial Area, Pune",
        "gstin": "27AABCU0002R1ZX",
    },
]

PRODUCTS = [
    {
        "sku": "GRO-001",
        "barcode": "8901234567890",
        "name": "Tata Salt (1kg)",
        "category": "Groceries",
        "unit": "pcs",
        "mrp": Decimal("22.00"),
        "purchase_price": Decimal("17.00"),
        "selling_price": Decimal("20.00"),
        "tax_rate": Decimal("0.00"),
        "hsn_code": "2501",
        "low_stock_threshold": 20,
        "initial_stock": 50,
    },
    {
        "sku": "GRO-002",
        "barcode": "8901234567891",
        "name": "Fortune Sunflower Oil (1L)",
        "category": "Groceries",
        "unit": "pcs",
        "mrp": Decimal("145.00"),
        "purchase_price": Decimal("125.00"),
        "selling_price": Decimal("140.00"),
        "tax_rate": Decimal("5.00"),
        "hsn_code": "1512",
        "low_stock_threshold": 15,
        "initial_stock": 30,
    },
    {
        "sku": "BEV-001",
        "barcode": "8901234567892",
        "name": "Coca Cola (500ml)",
        "category": "Cold Drinks",
        "unit": "pcs",
        "mrp": Decimal("40.00"),
        "purchase_price": Decimal("30.00"),
        "selling_price": Decimal("38.00"),
        "tax_rate": Decimal("12.00"),
        "hsn_code": "2202",
        "low_stock_threshold": 24,
        "initial_stock": 48,
    },
    {
        "sku": "BEV-002",
        "barcode": "8901234567893",
        "name": "Amul Lassi (200ml)",
        "category": "Dairy",
        "unit": "pcs",
        "mrp": Decimal("25.00"),
        "purchase_price": Decimal("18.00"),
        "selling_price": Decimal("24.00"),
        "tax_rate": Decimal("5.00"),
        "hsn_code": "0403",
        "low_stock_threshold": 12,
        "initial_stock": 5,  # intentionally low to trigger alert
    },
    {
        "sku": "SNK-001",
        "barcode": "8901234567894",
        "name": "Lay's Chips (26g)",
        "category": "Snacks",
        "unit": "pcs",
        "mrp": Decimal("20.00"),
        "purchase_price": Decimal("14.00"),
        "selling_price": Decimal("20.00"),
        "tax_rate": Decimal("12.00"),
        "hsn_code": "1905",
        "low_stock_threshold": 30,
        "initial_stock": 60,
    },
    {
        "sku": "DAI-001",
        "barcode": "8901234567895",
        "name": "Amul Butter (100g)",
        "category": "Dairy",
        "unit": "pcs",
        "mrp": Decimal("56.00"),
        "purchase_price": Decimal("46.00"),
        "selling_price": Decimal("54.00"),
        "tax_rate": Decimal("12.00"),
        "hsn_code": "0405",
        "low_stock_threshold": 10,
        "initial_stock": 25,
    },
    {
        "sku": "PC-001",
        "barcode": "8901234567896",
        "name": "Colgate Toothpaste (100g)",
        "category": "Personal Care",
        "unit": "pcs",
        "mrp": Decimal("68.00"),
        "purchase_price": Decimal("54.00"),
        "selling_price": Decimal("65.00"),
        "tax_rate": Decimal("18.00"),
        "hsn_code": "3306",
        "low_stock_threshold": 10,
        "initial_stock": 20,
    },
    {
        "sku": "GRO-003",
        "barcode": "8901234567897",
        "name": "Toor Dal (1kg)",
        "category": "Pulses & Grains",
        "unit": "pcs",
        "mrp": Decimal("160.00"),
        "purchase_price": Decimal("130.00"),
        "selling_price": Decimal("150.00"),
        "tax_rate": Decimal("0.00"),
        "hsn_code": "0713",
        "low_stock_threshold": 15,
        "initial_stock": 3,  # very low
    },
]

CUSTOMERS = [
    {"name": "Rahul Verma", "phone": "9876543001", "email": "rahul@example.com", "loyalty_points": 50},
    {"name": "Sunita Patel", "phone": "9876543002", "email": "sunita@example.com", "loyalty_points": 120},
    {"name": "Amit Shah", "phone": "9876543003", "email": "", "loyalty_points": 0},
]


def run_seed(db):
    """Idempotent seed — skips if data already exists."""
    from app.models import Category, Product, Inventory, StockMovement, Supplier, Customer, User, Setting

    # Settings
    existing_settings = db.query(Setting).count()
    if existing_settings == 0:
        for key, value in DEFAULT_SETTINGS.items():
            db.add(Setting(key=key, value=value))
        db.flush()

    # Admin user
    admin = db.query(User).filter_by(username="admin").first()
    if not admin:
        db.add(User(
            username="admin",
            password_hash=_hash("admin"),
            role="admin",
            is_active=True,
            force_password_change=True,
        ))
        db.add(User(
            username="cashier",
            password_hash=_hash("cashier123"),
            role="cashier",
            is_active=True,
            force_password_change=False,
        ))
        db.flush()

    # Categories
    existing_cats = db.query(Category).count()
    if existing_cats == 0:
        cat_map = {}
        for c in CATEGORIES:
            obj = Category(name=c["name"], parent_id=None)
            db.add(obj)
            db.flush()
            cat_map[c["name"]] = obj.id

        for sc in SUB_CATEGORIES:
            parent_id = cat_map.get(sc["parent"])
            obj = Category(name=sc["name"], parent_id=parent_id)
            db.add(obj)
            db.flush()
            cat_map[sc["name"]] = obj.id

        # Suppliers
        for s in SUPPLIERS:
            db.add(Supplier(**s))
        db.flush()

        # Customers
        for c in CUSTOMERS:
            db.add(Customer(**c))
        db.flush()

        # Products + Inventory
        all_cats = {c.name: c.id for c in db.query(Category).all()}
        for p in PRODUCTS:
            cat_id = all_cats.get(p["category"])
            product = Product(
                sku=p["sku"],
                barcode=p["barcode"],
                name=p["name"],
                category_id=cat_id,
                unit=p["unit"],
                mrp=p["mrp"],
                purchase_price=p["purchase_price"],
                selling_price=p["selling_price"],
                tax_rate=p["tax_rate"],
                hsn_code=p["hsn_code"],
                low_stock_threshold=p["low_stock_threshold"],
                is_active=True,
            )
            db.add(product)
            db.flush()

            inv = Inventory(product_id=product.id, quantity_on_hand=Decimal(str(p["initial_stock"])))
            db.add(inv)

            if p["initial_stock"] > 0:
                db.add(StockMovement(
                    product_id=product.id,
                    movement_type="adjustment",
                    quantity=Decimal(str(p["initial_stock"])),
                    notes="Initial stock",
                ))
        db.flush()

    db.commit()
    print("[Seed] Demo data loaded successfully.")
