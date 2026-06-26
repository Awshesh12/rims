from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from decimal import Decimal
from datetime import date, datetime, timedelta
import math, io

from ..database import get_db
from ..models import Sale, SaleItem, Product, Inventory, StockMovement, Customer, Setting
from .auth import get_current_user_from_cookie

router = APIRouter(tags=["sales"])

PAGE_SIZE = 25


def _get_settings(db: Session) -> dict:
    rows = db.query(Setting).all()
    return {r.key: r.value for r in rows}


def _next_bill_no(db: Session, settings: dict) -> str:
    prefix = settings.get("bill_prefix", "INV")
    year = datetime.now().year
    # Get max bill number for this year
    pattern = f"{prefix}-{year}-%"
    last = (db.query(Sale)
            .filter(Sale.bill_no.like(pattern))
            .order_by(Sale.id.desc())
            .first())
    if last:
        try:
            num = int(last.bill_no.split("-")[-1]) + 1
        except (ValueError, IndexError):
            num = 1
    else:
        num = 1
    return f"{prefix}-{year}-{num:04d}"


@router.get("/", response_class=HTMLResponse)
async def sales_list(
    request: Request,
    page: int = 1,
    date_from: str = "",
    date_to: str = "",
    payment_method: str = "",
    customer_id: int = 0,
    q: str = "",
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    query = db.query(Sale).filter(Sale.is_return == False)

    if q:
        query = query.filter(Sale.bill_no.ilike(f"%{q}%"))
    if date_from:
        query = query.filter(func.date(Sale.sale_date) >= date_from)
    if date_to:
        query = query.filter(func.date(Sale.sale_date) <= date_to)
    if payment_method:
        query = query.filter(Sale.payment_method == payment_method)
    if customer_id:
        query = query.filter(Sale.customer_id == customer_id)

    total = query.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    sales = query.order_by(Sale.sale_date.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()

    customers = db.query(Customer).filter(Customer.is_active == True).order_by(Customer.name).all()

    return templates.TemplateResponse("sales/list.html", {
        "request": request, "user": user,
        "sales": sales, "customers": customers,
        "q": q, "date_from": date_from, "date_to": date_to,
        "payment_method": payment_method, "customer_id": customer_id,
        "page": page, "pages": pages, "total": total,
    })


@router.get("/{sale_id}", response_class=HTMLResponse)
async def sale_detail(request: Request, sale_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(404)
    settings = _get_settings(db)
    return templates.TemplateResponse("sales/detail.html", {
        "request": request, "user": user,
        "sale": sale, "settings": settings,
    })


@router.get("/{sale_id}/receipt")
async def print_receipt(request: Request, sale_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(404)
    settings = _get_settings(db)

    from ..utils.receipt_pdf import generate_receipt
    pdf_bytes = generate_receipt(sale, settings)
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=receipt-{sale.bill_no}.pdf"},
    )


@router.post("/{sale_id}/return")
async def process_return(
    request: Request,
    sale_id: int,
    return_reason: str = Form("Customer return"),
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    original = db.query(Sale).filter(Sale.id == sale_id, Sale.is_return == False).first()
    if not original:
        raise HTTPException(404)

    # Check not already returned
    existing_return = db.query(Sale).filter(Sale.original_sale_id == sale_id, Sale.is_return == True).first()
    if existing_return:
        raise HTTPException(400, "Sale already has a return")

    settings = _get_settings(db)
    bill_no = _next_bill_no(db, settings) + "-R"

    return_sale = Sale(
        bill_no=bill_no,
        customer_id=original.customer_id,
        subtotal=-original.subtotal,
        discount=-original.discount,
        tax_total=-original.tax_total,
        grand_total=-original.grand_total,
        amount_paid=-original.grand_total,
        payment_method=original.payment_method,
        payment_status="paid",
        notes=return_reason,
        is_return=True,
        original_sale_id=original.id,
    )
    db.add(return_sale)
    db.flush()

    for item in original.items:
        db.add(SaleItem(
            sale_id=return_sale.id,
            product_id=item.product_id,
            quantity=-item.quantity,
            unit_price=item.unit_price,
            mrp=item.mrp,
            discount=item.discount,
            tax_rate=item.tax_rate,
            line_total=-item.line_total,
        ))
        # Restore inventory
        inv = db.query(Inventory).filter(Inventory.product_id == item.product_id).first()
        if inv:
            inv.quantity_on_hand += item.quantity
        db.add(StockMovement(
            product_id=item.product_id,
            movement_type="return",
            quantity=item.quantity,
            reference_id=return_sale.id,
            notes=f"Return of {original.bill_no}",
        ))

    db.commit()
    return RedirectResponse(f"/sales/{return_sale.id}", status_code=302)
