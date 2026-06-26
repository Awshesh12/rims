from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
import math

from ..database import get_db
from ..models import Customer, Sale
from .auth import get_current_user_from_cookie

router = APIRouter(tags=["customers"])

PAGE_SIZE = 25


@router.get("/", response_class=HTMLResponse)
async def customer_list(request: Request, page: int = 1, q: str = "", db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    query = db.query(Customer).filter(Customer.is_active == True)
    if q:
        query = query.filter(Customer.name.ilike(f"%{q}%") | Customer.phone.ilike(f"%{q}%"))

    total = query.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    customers = query.order_by(Customer.name).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()

    return templates.TemplateResponse("customers/list.html", {
        "request": request, "user": user,
        "customers": customers, "q": q,
        "page": page, "pages": pages, "total": total,
    })


@router.get("/search")
async def customer_search(q: str = "", db: Session = Depends(get_db)):
    """HTMX endpoint: returns JSON list for POS customer lookup."""
    customers = (db.query(Customer)
                 .filter(Customer.is_active == True)
                 .filter(Customer.name.ilike(f"%{q}%") | Customer.phone.ilike(f"%{q}%"))
                 .limit(10).all())
    return JSONResponse([{"id": c.id, "name": c.name, "phone": c.phone or ""} for c in customers])


@router.get("/new", response_class=HTMLResponse)
async def customer_new(request: Request):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse("customers/form.html", {
        "request": request, "user": user, "customer": None, "error": "",
    })


@router.post("/new")
async def customer_create(
    request: Request,
    name: str = Form(...),
    phone: str = Form(""),
    email: str = Form(""),
    address: str = Form(""),
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    c = Customer(name=name, phone=phone or None, email=email or None, address=address or None)
    db.add(c)
    db.commit()
    return RedirectResponse(f"/customers/{c.id}", status_code=302)


@router.get("/{customer_id}", response_class=HTMLResponse)
async def customer_detail(request: Request, customer_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(404)
    sales = (db.query(Sale)
             .filter(Sale.customer_id == customer_id, Sale.is_return == False)
             .order_by(Sale.sale_date.desc()).limit(20).all())
    return templates.TemplateResponse("customers/detail.html", {
        "request": request, "user": user, "customer": customer, "sales": sales,
    })


@router.get("/{customer_id}/edit", response_class=HTMLResponse)
async def customer_edit(request: Request, customer_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(404)
    return templates.TemplateResponse("customers/form.html", {
        "request": request, "user": user, "customer": customer, "error": "",
    })


@router.post("/{customer_id}/edit")
async def customer_update(
    request: Request,
    customer_id: int,
    name: str = Form(...),
    phone: str = Form(""),
    email: str = Form(""),
    address: str = Form(""),
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(404)
    customer.name = name
    customer.phone = phone or None
    customer.email = email or None
    customer.address = address or None
    db.commit()
    return RedirectResponse(f"/customers/{customer_id}", status_code=302)
