"""
POS API endpoints — called via HTMX/fetch from the POS template.
The POS page itself is served by app/main.py /pos GET.
"""
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_
from decimal import Decimal
import io

from ..database import get_db
from ..models import Product, Inventory, Sale, SaleItem, Customer, Setting, StockMovement
from .auth import get_current_user_from_cookie
from .sales import _next_bill_no, _get_settings

router = APIRouter(prefix="/pos", tags=["pos"])


@router.get("/lookup")
async def barcode_lookup(barcode: str = "", db: Session = Depends(get_db)):
    """Look up product by barcode or SKU — returns JSON."""
    if not barcode:
        return JSONResponse({"error": "No barcode"}, status_code=400)

    product = (db.query(Product, Inventory)
               .outerjoin(Inventory, Inventory.product_id == Product.id)
               .filter(Product.is_active == True)
               .filter(or_(Product.barcode == barcode, Product.sku == barcode))
               .first())

    if not product:
        return JSONResponse({"error": f"Product not found: {barcode}"}, status_code=404)

    p, inv = product
    stock = float(inv.quantity_on_hand) if inv else 0

    return JSONResponse({
        "id": p.id,
        "sku": p.sku,
        "barcode": p.barcode or "",
        "name": p.name,
        "unit": p.unit,
        "mrp": float(p.mrp),
        "selling_price": float(p.selling_price),
        "tax_rate": float(p.tax_rate),
        "stock": stock,
        "low_stock": stock <= p.low_stock_threshold,
        "low_stock_threshold": p.low_stock_threshold,
    })


@router.get("/search")
async def product_search(q: str = "", db: Session = Depends(get_db)):
    """Text search for POS — returns JSON list."""
    if len(q) < 2:
        return JSONResponse([])

    products = (db.query(Product, Inventory)
                .outerjoin(Inventory, Inventory.product_id == Product.id)
                .filter(Product.is_active == True)
                .filter(or_(
                    Product.name.ilike(f"%{q}%"),
                    Product.sku.ilike(f"%{q}%"),
                    Product.barcode.ilike(f"%{q}%"),
                ))
                .limit(10).all())

    return JSONResponse([{
        "id": p.id, "name": p.name, "sku": p.sku,
        "barcode": p.barcode or "",
        "selling_price": float(p.selling_price),
        "mrp": float(p.mrp),
        "tax_rate": float(p.tax_rate),
        "unit": p.unit,
        "stock": float(inv.quantity_on_hand) if inv else 0,
        "low_stock": (float(inv.quantity_on_hand) if inv else 0) <= p.low_stock_threshold,
    } for p, inv in products])


@router.post("/complete")
async def complete_sale(request: Request, db: Session = Depends(get_db)):
    """Complete a sale — receives JSON cart from frontend."""
    user = await get_current_user_from_cookie(request)
    if not user:
        return JSONResponse({"error": "Not authenticated"}, status_code=401)

    data = await request.json()
    items = data.get("items", [])
    customer_id = data.get("customer_id") or None
    payment_method = data.get("payment_method", "cash")
    discount = Decimal(str(data.get("discount", "0")))
    notes = data.get("notes", "")
    amount_paid = Decimal(str(data.get("amount_paid", "0")))

    if not items:
        return JSONResponse({"error": "Cart is empty"}, status_code=400)

    settings = _get_settings(db)
    bill_no = _next_bill_no(db, settings)

    subtotal = Decimal("0")
    tax_total = Decimal("0")

    sale = Sale(
        bill_no=bill_no,
        customer_id=int(customer_id) if customer_id else None,
        payment_method=payment_method,
        payment_status="paid",
        notes=notes or None,
        discount=discount,
    )
    db.add(sale)
    db.flush()

    for item in items:
        product_id = int(item["id"])
        qty = Decimal(str(item["quantity"]))
        unit_price = Decimal(str(item["selling_price"]))
        mrp = Decimal(str(item["mrp"]))
        item_discount = Decimal(str(item.get("discount", "0")))
        tax_rate = Decimal(str(item["tax_rate"]))

        # Line total = (unit_price - discount) * qty
        effective_price = unit_price - item_discount
        line_total = qty * effective_price
        line_tax = line_total * tax_rate / (100 + tax_rate)  # tax-inclusive

        subtotal += line_total
        tax_total += line_tax

        db.add(SaleItem(
            sale_id=sale.id,
            product_id=product_id,
            quantity=qty,
            unit_price=unit_price,
            mrp=mrp,
            discount=item_discount,
            tax_rate=tax_rate,
            line_total=line_total,
        ))

        # Decrement inventory
        inv = db.query(Inventory).filter(Inventory.product_id == product_id).first()
        if inv:
            inv.quantity_on_hand = max(Decimal("0"), inv.quantity_on_hand - qty)

        db.add(StockMovement(
            product_id=product_id,
            movement_type="sale",
            quantity=-qty,
            reference_id=sale.id,
            notes=f"Sale {bill_no}",
        ))

    grand_total = subtotal - discount
    sale.subtotal = subtotal
    sale.tax_total = tax_total
    sale.grand_total = grand_total
    sale.amount_paid = amount_paid if amount_paid > 0 else grand_total

    # Update customer loyalty points (1 point per ₹100 spent)
    if customer_id:
        customer = db.query(Customer).filter(Customer.id == int(customer_id)).first()
        if customer:
            points = int(grand_total / 100)
            customer.loyalty_points += points

    db.commit()

    return JSONResponse({
        "success": True,
        "sale_id": sale.id,
        "bill_no": bill_no,
        "grand_total": float(grand_total),
        "receipt_url": f"/sales/{sale.id}/receipt",
    })
