from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from decimal import Decimal
from datetime import date
import json, math

from ..database import get_db
from ..models import Purchase, PurchaseItem, Product, Inventory, StockMovement, Supplier
from .auth import get_current_user_from_cookie, require_admin

router = APIRouter(tags=["purchases"])

PAGE_SIZE = 25


@router.get("/", response_class=HTMLResponse)
async def purchases_list(
    request: Request,
    page: int = 1,
    supplier_id: int = 0,
    date_from: str = "",
    date_to: str = "",
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    query = db.query(Purchase)
    if supplier_id:
        query = query.filter(Purchase.supplier_id == supplier_id)
    if date_from:
        query = query.filter(Purchase.purchase_date >= date_from)
    if date_to:
        query = query.filter(Purchase.purchase_date <= date_to)

    total = query.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    purchases = query.order_by(Purchase.purchase_date.desc(), Purchase.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()
    suppliers = db.query(Supplier).filter(Supplier.is_active == True).order_by(Supplier.name).all()

    return templates.TemplateResponse("purchases/list.html", {
        "request": request, "user": user,
        "purchases": purchases, "suppliers": suppliers,
        "supplier_id": supplier_id, "date_from": date_from, "date_to": date_to,
        "page": page, "pages": pages, "total": total,
    })


@router.get("/new", response_class=HTMLResponse)
async def purchase_new(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    suppliers = db.query(Supplier).filter(Supplier.is_active == True).order_by(Supplier.name).all()
    products = db.query(Product).filter(Product.is_active == True).order_by(Product.name).all()
    return templates.TemplateResponse("purchases/form.html", {
        "request": request, "user": user,
        "purchase": None, "suppliers": suppliers, "products": products,
        "today": date.today().isoformat(),
    })


@router.post("/new")
async def purchase_create(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    form = await request.form()

    supplier_id = int(form.get("supplier_id", 0)) or None
    invoice_no = form.get("invoice_no", "").strip() or None
    purchase_date_str = form.get("purchase_date", date.today().isoformat())
    payment_status = form.get("payment_status", "unpaid")
    notes = form.get("notes", "").strip() or None

    try:
        purchase_date = date.fromisoformat(purchase_date_str)
    except ValueError:
        purchase_date = date.today()

    # Parse line items from JSON
    items_json = form.get("items_json", "[]")
    try:
        items = json.loads(items_json)
    except json.JSONDecodeError:
        items = []

    if not items:
        suppliers = db.query(Supplier).filter(Supplier.is_active == True).order_by(Supplier.name).all()
        products = db.query(Product).filter(Product.is_active == True).order_by(Product.name).all()
        return templates.TemplateResponse("purchases/form.html", {
            "request": request, "user": user, "purchase": None,
            "suppliers": suppliers, "products": products,
            "today": purchase_date_str, "error": "Add at least one item",
        })

    subtotal = Decimal("0")
    tax_total = Decimal("0")

    purchase = Purchase(
        supplier_id=supplier_id, invoice_no=invoice_no,
        purchase_date=purchase_date, payment_status=payment_status, notes=notes,
    )
    db.add(purchase)
    db.flush()

    for item in items:
        product_id = int(item["product_id"])
        qty = Decimal(str(item["quantity"]))
        unit_price = Decimal(str(item["unit_price"]))
        tax_rate = Decimal(str(item.get("tax_rate", "0")))
        line_total = qty * unit_price

        subtotal += line_total
        tax_total += line_total * tax_rate / 100

        db.add(PurchaseItem(
            purchase_id=purchase.id,
            product_id=product_id,
            quantity=qty,
            unit_price=unit_price,
            tax_rate=tax_rate,
            line_total=line_total,
        ))

        # Update inventory
        inv = db.query(Inventory).filter(Inventory.product_id == product_id).first()
        if inv:
            inv.quantity_on_hand += qty
        else:
            db.add(Inventory(product_id=product_id, quantity_on_hand=qty))

        db.add(StockMovement(
            product_id=product_id,
            movement_type="purchase",
            quantity=qty,
            reference_id=purchase.id,
            notes=f"Purchase #{purchase.id}",
        ))

        # Update purchase price on product
        product = db.query(Product).filter(Product.id == product_id).first()
        if product:
            product.purchase_price = unit_price

    purchase.subtotal = subtotal
    purchase.tax_total = tax_total
    purchase.grand_total = subtotal + tax_total

    db.commit()
    return RedirectResponse(f"/purchases/{purchase.id}", status_code=302)


@router.get("/{purchase_id}", response_class=HTMLResponse)
async def purchase_detail(request: Request, purchase_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        raise HTTPException(404)
    return templates.TemplateResponse("purchases/detail.html", {
        "request": request, "user": user, "purchase": purchase,
    })
