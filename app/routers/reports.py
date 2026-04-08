from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, cast, Numeric
from decimal import Decimal
from datetime import date, datetime, timedelta
import csv, io

from ..database import get_db
from ..models import Sale, SaleItem, Product, Inventory, Setting, Purchase, PurchaseItem
from .auth import get_current_user_from_cookie, require_admin

router = APIRouter(tags=["reports"])


def _get_settings(db: Session) -> dict:
    rows = db.query(Setting).all()
    return {r.key: r.value for r in rows}


def _date_range(period: str):
    today = date.today()
    if period == "today":
        return today, today
    elif period == "week":
        return today - timedelta(days=today.weekday()), today
    elif period == "month":
        return today.replace(day=1), today
    elif period == "year":
        return today.replace(month=1, day=1), today
    return today, today


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    today = date.today()
    settings = _get_settings(db)
    currency = settings.get("currency_symbol", "₹")

    # Today's sales
    today_sales = (db.query(func.count(Sale.id), func.coalesce(func.sum(Sale.grand_total), 0))
                   .filter(func.date(Sale.sale_date) == today, Sale.is_return == False)
                   .first())

    # Month sales
    month_start = today.replace(day=1)
    month_sales = (db.query(func.count(Sale.id), func.coalesce(func.sum(Sale.grand_total), 0))
                   .filter(func.date(Sale.sale_date) >= month_start, Sale.is_return == False)
                   .first())

    # Low stock count
    from sqlalchemy import text
    low_stock_count = (db.query(Product)
                       .join(Inventory, Inventory.product_id == Product.id)
                       .filter(Product.is_active == True,
                               Inventory.quantity_on_hand <= Product.low_stock_threshold)
                       .count())

    # Total inventory value (qty * purchase_price)
    inv_value = (db.query(func.coalesce(func.sum(Inventory.quantity_on_hand * Product.purchase_price), 0))
                 .join(Product, Product.id == Inventory.product_id)
                 .scalar()) or Decimal("0")

    # Top products today (by qty sold)
    top_products = (db.query(
            Product.name,
            func.sum(SaleItem.quantity).label("qty"),
            func.sum(SaleItem.line_total).label("revenue"),
        )
        .join(SaleItem, SaleItem.product_id == Product.id)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(func.date(Sale.sale_date) == today, Sale.is_return == False)
        .group_by(Product.id)
        .order_by(func.sum(SaleItem.line_total).desc())
        .limit(5).all())

    # Low stock items
    low_stock_items = (db.query(Product, Inventory)
                       .join(Inventory, Inventory.product_id == Product.id)
                       .filter(Product.is_active == True,
                               Inventory.quantity_on_hand <= Product.low_stock_threshold)
                       .order_by(Inventory.quantity_on_hand)
                       .limit(10).all())

    # Recent sales
    recent_sales = (db.query(Sale)
                    .filter(Sale.is_return == False)
                    .order_by(Sale.sale_date.desc())
                    .limit(5).all())

    return templates.TemplateResponse("reports/dashboard.html", {
        "request": request, "user": user, "currency": currency,
        "today": today,
        "today_count": today_sales[0],
        "today_total": Decimal(str(today_sales[1])),
        "month_count": month_sales[0],
        "month_total": Decimal(str(month_sales[1])),
        "low_stock_count": low_stock_count,
        "inv_value": Decimal(str(inv_value)),
        "top_products": top_products,
        "low_stock_items": low_stock_items,
        "recent_sales": recent_sales,
        "settings": settings,
    })


@router.get("/sales", response_class=HTMLResponse)
async def sales_report(
    request: Request,
    period: str = "month",
    date_from: str = "",
    date_to: str = "",
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    settings = _get_settings(db)
    currency = settings.get("currency_symbol", "₹")

    if date_from and date_to:
        d_from = date.fromisoformat(date_from)
        d_to = date.fromisoformat(date_to)
    else:
        d_from, d_to = _date_range(period)
        date_from = d_from.isoformat()
        date_to = d_to.isoformat()

    # Daily breakdown
    daily = (db.query(
            func.date(Sale.sale_date).label("day"),
            func.count(Sale.id).label("count"),
            func.sum(Sale.grand_total).label("total"),
            func.sum(Sale.tax_total).label("tax"),
            func.sum(Sale.discount).label("discount"),
        )
        .filter(
            func.date(Sale.sale_date) >= d_from,
            func.date(Sale.sale_date) <= d_to,
            Sale.is_return == False,
        )
        .group_by(func.date(Sale.sale_date))
        .order_by(func.date(Sale.sale_date))
        .all())

    totals = (db.query(
            func.count(Sale.id),
            func.coalesce(func.sum(Sale.grand_total), 0),
            func.coalesce(func.sum(Sale.tax_total), 0),
            func.coalesce(func.sum(Sale.discount), 0),
        )
        .filter(
            func.date(Sale.sale_date) >= d_from,
            func.date(Sale.sale_date) <= d_to,
            Sale.is_return == False,
        ).first())

    return templates.TemplateResponse("reports/sales_report.html", {
        "request": request, "user": user, "currency": currency,
        "daily": daily, "period": period,
        "date_from": date_from, "date_to": date_to,
        "total_count": totals[0],
        "total_revenue": Decimal(str(totals[1])),
        "total_tax": Decimal(str(totals[2])),
        "total_discount": Decimal(str(totals[3])),
    })


@router.get("/inventory", response_class=HTMLResponse)
async def inventory_report(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    settings = _get_settings(db)
    currency = settings.get("currency_symbol", "₹")

    rows = (db.query(Product, Inventory)
            .outerjoin(Inventory, Inventory.product_id == Product.id)
            .filter(Product.is_active == True)
            .order_by(Product.name).all())

    total_value = sum(
        (r[1].quantity_on_hand if r[1] else 0) * r[0].purchase_price for r in rows
    )
    total_mrp_value = sum(
        (r[1].quantity_on_hand if r[1] else 0) * r[0].mrp for r in rows
    )

    return templates.TemplateResponse("reports/inventory_report.html", {
        "request": request, "user": user, "currency": currency,
        "rows": rows, "total_value": total_value, "total_mrp_value": total_mrp_value,
    })


@router.get("/profit", response_class=HTMLResponse)
async def profit_report(
    request: Request,
    period: str = "month",
    date_from: str = "",
    date_to: str = "",
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    settings = _get_settings(db)
    currency = settings.get("currency_symbol", "₹")

    if date_from and date_to:
        d_from = date.fromisoformat(date_from)
        d_to = date.fromisoformat(date_to)
    else:
        d_from, d_to = _date_range(period)
        date_from = d_from.isoformat()
        date_to = d_to.isoformat()

    rows = (db.query(
            Product.name,
            func.sum(SaleItem.quantity).label("qty"),
            func.sum(SaleItem.line_total).label("revenue"),
            func.sum(SaleItem.quantity * Product.purchase_price).label("cost"),
        )
        .join(SaleItem, SaleItem.product_id == Product.id)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(
            func.date(Sale.sale_date) >= d_from,
            func.date(Sale.sale_date) <= d_to,
            Sale.is_return == False,
        )
        .group_by(Product.id)
        .order_by(func.sum(SaleItem.line_total).desc())
        .all())

    total_revenue = sum(Decimal(str(r.revenue or 0)) for r in rows)
    total_cost = sum(Decimal(str(r.cost or 0)) for r in rows)

    return templates.TemplateResponse("reports/profit_report.html", {
        "request": request, "user": user, "currency": currency,
        "rows": rows, "period": period,
        "date_from": date_from, "date_to": date_to,
        "total_revenue": total_revenue,
        "total_cost": total_cost,
        "total_profit": total_revenue - total_cost,
    })


@router.get("/sales/csv")
async def sales_report_csv(
    request: Request,
    date_from: str = "",
    date_to: str = "",
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    d_from = date.fromisoformat(date_from) if date_from else date.today().replace(day=1)
    d_to = date.fromisoformat(date_to) if date_to else date.today()

    sales = (db.query(Sale)
             .filter(func.date(Sale.sale_date) >= d_from, func.date(Sale.sale_date) <= d_to, Sale.is_return == False)
             .order_by(Sale.sale_date).all())

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Bill No", "Date", "Customer", "Payment Method", "Subtotal", "Discount", "Tax", "Grand Total"])
    for s in sales:
        writer.writerow([
            s.bill_no, s.sale_date.strftime("%Y-%m-%d %H:%M"),
            s.customer.name if s.customer else "Walk-in",
            s.payment_method, s.subtotal, s.discount, s.tax_total, s.grand_total,
        ])
    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=sales_{date_from}_{date_to}.csv"},
    )
