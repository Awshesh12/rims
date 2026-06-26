from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
import math

from ..database import get_db
from ..models import Supplier, Purchase
from .auth import get_current_user_from_cookie, require_admin

router = APIRouter(tags=["suppliers"])

PAGE_SIZE = 25


@router.get("/", response_class=HTMLResponse)
async def supplier_list(request: Request, page: int = 1, q: str = "", db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    query = db.query(Supplier).filter(Supplier.is_active == True)
    if q:
        query = query.filter(Supplier.name.ilike(f"%{q}%"))

    total = query.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    suppliers = query.order_by(Supplier.name).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()

    return templates.TemplateResponse("suppliers/list.html", {
        "request": request, "user": user,
        "suppliers": suppliers, "q": q,
        "page": page, "pages": pages, "total": total,
    })


@router.get("/new", response_class=HTMLResponse)
async def supplier_new(request: Request):
    user = await require_admin(request)
    return templates.TemplateResponse("suppliers/form.html", {
        "request": request, "user": user, "supplier": None, "error": "",
    })


@router.post("/new")
async def supplier_create(
    request: Request,
    name: str = Form(...),
    contact: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    address: str = Form(""),
    gstin: str = Form(""),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    s = Supplier(
        name=name, contact=contact or None, phone=phone or None,
        email=email or None, address=address or None, gstin=gstin or None,
    )
    db.add(s)
    db.commit()
    return RedirectResponse(f"/suppliers/{s.id}", status_code=302)


@router.get("/{supplier_id}", response_class=HTMLResponse)
async def supplier_detail(request: Request, supplier_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not supplier:
        raise HTTPException(404)
    purchases = (db.query(Purchase)
                 .filter(Purchase.supplier_id == supplier_id)
                 .order_by(Purchase.purchase_date.desc()).limit(20).all())
    return templates.TemplateResponse("suppliers/detail.html", {
        "request": request, "user": user,
        "supplier": supplier, "purchases": purchases,
    })


@router.get("/{supplier_id}/edit", response_class=HTMLResponse)
async def supplier_edit(request: Request, supplier_id: int, db: Session = Depends(get_db)):
    user = await require_admin(request)
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not supplier:
        raise HTTPException(404)
    return templates.TemplateResponse("suppliers/form.html", {
        "request": request, "user": user, "supplier": supplier, "error": "",
    })


@router.post("/{supplier_id}/edit")
async def supplier_update(
    request: Request,
    supplier_id: int,
    name: str = Form(...),
    contact: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    address: str = Form(""),
    gstin: str = Form(""),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not supplier:
        raise HTTPException(404)
    supplier.name = name
    supplier.contact = contact or None
    supplier.phone = phone or None
    supplier.email = email or None
    supplier.address = address or None
    supplier.gstin = gstin or None
    db.commit()
    return RedirectResponse(f"/suppliers/{supplier_id}", status_code=302)
