from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from decimal import Decimal
import math

from ..database import get_db
from ..models import Product, Inventory, StockMovement
from .auth import get_current_user_from_cookie, require_admin

router = APIRouter(tags=["inventory"])

PAGE_SIZE = 25

ADJUSTMENT_REASONS = [
    "Recount / Physical audit",
    "Damaged goods",
    "Lost / theft",
    "Expired goods",
    "Found extra stock",
    "Supplier bonus",
    "Other",
]


@router.get("/", response_class=HTMLResponse)
async def inventory_list(
    request: Request,
    page: int = 1,
    q: str = "",
    low_stock_only: bool = False,
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    query = (db.query(Product, Inventory)
             .outerjoin(Inventory, Inventory.product_id == Product.id)
             .filter(Product.is_active == True))

    if q:
        query = query.filter(Product.name.ilike(f"%{q}%") | Product.sku.ilike(f"%{q}%"))

    if low_stock_only:
        query = query.filter(
            func.coalesce(Inventory.quantity_on_hand, 0) <= Product.low_stock_threshold
        )

    total = query.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    rows = query.order_by(Product.name).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()

    return templates.TemplateResponse("inventory/list.html", {
        "request": request, "user": user,
        "rows": rows, "q": q, "low_stock_only": low_stock_only,
        "page": page, "pages": pages, "total": total,
    })


@router.get("/adjust/{product_id}", response_class=HTMLResponse)
async def adjust_form(request: Request, product_id: int, db: Session = Depends(get_db)):
    user = await require_admin(request)
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404)
    inv = db.query(Inventory).filter(Inventory.product_id == product_id).first()
    return templates.TemplateResponse("inventory/adjust.html", {
        "request": request, "user": user,
        "product": product, "inv": inv,
        "reasons": ADJUSTMENT_REASONS, "error": "",
    })


@router.post("/adjust/{product_id}")
async def adjust_stock(
    request: Request,
    product_id: int,
    adjustment_type: str = Form(...),  # "set" or "add" or "subtract"
    quantity: str = Form(...),
    reason: str = Form(...),
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404)

    inv = db.query(Inventory).filter(Inventory.product_id == product_id).first()
    if not inv:
        inv = Inventory(product_id=product_id, quantity_on_hand=Decimal("0"))
        db.add(inv)
        db.flush()

    qty = Decimal(quantity)
    old_qty = inv.quantity_on_hand

    if adjustment_type == "set":
        diff = qty - old_qty
        inv.quantity_on_hand = qty
    elif adjustment_type == "add":
        diff = qty
        inv.quantity_on_hand = old_qty + qty
    elif adjustment_type == "subtract":
        diff = -qty
        inv.quantity_on_hand = max(Decimal("0"), old_qty - qty)
    else:
        diff = Decimal("0")

    db.add(StockMovement(
        product_id=product_id,
        movement_type="adjustment",
        quantity=diff,
        notes=f"{reason}: {notes}".strip(": "),
    ))

    db.commit()
    return RedirectResponse(f"/inventory/?flash=Stock updated for {product.name}", status_code=302)


@router.get("/movements/{product_id}", response_class=HTMLResponse)
async def movement_history(request: Request, product_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404)
    movements = (db.query(StockMovement)
                 .filter(StockMovement.product_id == product_id)
                 .order_by(StockMovement.created_at.desc())
                 .all())
    inv = db.query(Inventory).filter(Inventory.product_id == product_id).first()
    return templates.TemplateResponse("inventory/movements.html", {
        "request": request, "user": user,
        "product": product, "inv": inv, "movements": movements,
    })
