# RIMS — Retail & Inventory Management System

A complete, offline-first retail POS and inventory management system built for small shops running on Windows.

## Requirements

- Windows 10/11
- Python 3.10 or newer — download from https://python.org
- ~200 MB disk space for Python packages

## Quick Start

1. Double-click **`run.bat`**
2. Wait for setup to complete (first run downloads packages — needs internet)
3. Browser opens to http://127.0.0.1:8000 automatically

**Default login:** `admin` / `admin` (you'll be asked to change it on first login)

## Features

| Module | Description |
|--------|-------------|
| **POS / Billing** | Barcode scan, cart, customer selection, payment, PDF receipt |
| **Products** | Full CRUD, CSV import/export, barcode label printing |
| **Inventory** | Live stock view, adjustments, movement history, low-stock alerts |
| **Purchases** | Supplier invoices / GRN, auto-updates stock and cost price |
| **Sales History** | All bills, reprint receipts, process returns |
| **Customers** | Contact info, purchase history, loyalty points |
| **Suppliers** | Contact management, purchase history |
| **Reports** | Sales, profit, inventory valuation reports with CSV export |
| **Settings** | Shop info, GST number, receipt footer, user management, backup |

## Using the POS

1. Navigate to **POS / Billing** or press `F2` to focus the scan field
2. Scan barcode or search by name/SKU
3. Adjust quantities and item discounts in the cart
4. Select customer (optional) and payment method
5. Click **Complete Sale** or press `F4`
6. Print receipt from the success modal

**Keyboard shortcuts:**
- `F2` — Focus barcode scan input
- `F4` — Complete sale / checkout
- `Esc` — Clear search dropdowns

## Printing Receipts

Receipts open as PDF in a new browser tab. Use the browser's print function (Ctrl+P).
For thermal printers (80mm), set paper size to "Custom" and margins to minimum.

## Backing Up Your Data

1. Go to **Settings → Backup & Restore**
2. Click **Download Backup** — saves `rims_backup_YYYYMMDD_HHMMSS.db`
3. Store the backup file in a safe location (USB drive, cloud, email)

**Restore:** Upload the `.db` file via Settings → Restore. This replaces all current data.

## CSV Import (Products)

Format your CSV with these columns:
```
SKU, Barcode, Name, Category, Unit, MRP, Purchase Price, Selling Price, Tax Rate, HSN, Low Stock Threshold
```
Go to Products → Import CSV and upload the file.

## File Locations

| File | Purpose |
|------|---------|
| `data/rims.db` | SQLite database — all your data |
| `.env` | Configuration (secret key, DB path) |
| `app/templates/` | HTML templates |
| `alembic/versions/` | Database migrations |

## Troubleshooting

**App won't start:**
- Make sure Python is installed: open Command Prompt and type `python --version`
- Delete the `venv/` folder and run `run.bat` again

**Port 8000 already in use:**
- Edit `run.bat` and change `--port 8000` to another port like `--port 8001`
- Access at http://127.0.0.1:8001

**Database errors after update:**
- Run `venv\Scripts\activate.bat` then `python -m alembic upgrade head`

**Forgot admin password:**
- Open Command Prompt in the rims folder
- Run: `venv\Scripts\activate && python -c "from app.database import SessionLocal; from app.models import User; from passlib.context import CryptContext; db=SessionLocal(); u=db.query(User).filter_by(username='admin').first(); u.password_hash=CryptContext(['bcrypt']).hash('admin'); u.force_password_change=True; db.commit(); print('Done')"`

## GST / Tax Notes

- Tax rates are per-product (0%, 5%, 12%, 18%, 28%)
- Tax is stored as tax-inclusive in line totals
- GSTIN appears on all receipts
- Export sales report CSV for GST filing

## Default Demo Data

On first run, the following sample data is created:
- 5 categories (Groceries, Beverages, Snacks, Dairy, Personal Care)
- 8 sample products with realistic Indian retail prices
- 2 suppliers, 3 customers
- 2 users: `admin` (admin role) and `cashier` (cashier role, password: `cashier123`)
