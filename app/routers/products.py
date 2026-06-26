from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, Query, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_, func
from decimal import Decimal, InvalidOperation
import csv, io, math

from ..database import get_db
from ..models import Product, Category, Inventory, StockMovement
from .auth import get_current_user_from_cookie, require_admin

router = APIRouter(tags=["products"])

PAGE_SIZE = 20


def _get_next_sku(db: Session) -> str:
    count = db.query(Product).count()
    return f"PRD-{count + 1:04d}"


def _get_next_barcode(db: Session) -> str:
    """Generate a simple sequential EAN-8 style barcode."""
    count = db.query(Product).count()
    base = f"890{count + 1:08d}"
    # EAN-13: compute check digit
    digits = [int(d) for d in base[:12].zfill(12)]
    check = (10 - sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits)) % 10) % 10
    return base[:12].zfill(12) + str(check)


@router.get("/", response_class=HTMLResponse)
async def product_list(
    request: Request,
    page: int = 1,
    q: str = "",
    category_id: int = 0,
    active_only: bool = True,
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")

    query = db.query(Product)
    if q:
        query = query.filter(or_(
            Product.name.ilike(f"%{q}%"),
            Product.sku.ilike(f"%{q}%"),
            Product.barcode.ilike(f"%{q}%"),
        ))
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if active_only:
        query = query.filter(Product.is_active == True)

    total = query.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    products = query.order_by(Product.name).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()

    categories = db.query(Category).order_by(Category.name).all()

    return templates.TemplateResponse("products/list.html", {
        "request": request, "user": user,
        "products": products, "categories": categories,
        "q": q, "category_id": category_id, "active_only": active_only,
        "page": page, "pages": pages, "total": total,
    })


@router.get("/new", response_class=HTMLResponse)
async def product_new(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    categories = db.query(Category).order_by(Category.name).all()
    suggested_sku = _get_next_sku(db)
    return templates.TemplateResponse("products/form.html", {
        "request": request, "user": user,
        "product": None, "categories": categories,
        "suggested_sku": suggested_sku, "error": "",
    })


@router.post("/new")
async def product_create(
    request: Request,
    name: str = Form(...),
    sku: str = Form(...),
    barcode: str = Form(""),
    description: str = Form(""),
    category_id: int = Form(0),
    unit: str = Form("pcs"),
    mrp: str = Form("0"),
    purchase_price: str = Form("0"),
    selling_price: str = Form("0"),
    tax_rate: str = Form("0"),
    hsn_code: str = Form(""),
    low_stock_threshold: int = Form(10),
    initial_stock: str = Form("0"),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    categories = db.query(Category).order_by(Category.name).all()

    # Validate
    try:
        mrp_d = Decimal(mrp)
        pp_d = Decimal(purchase_price)
        sp_d = Decimal(selling_price)
        tr_d = Decimal(tax_rate)
        init_stock = Decimal(initial_stock)
    except InvalidOperation:
        return templates.TemplateResponse("products/form.html", {
            "request": request, "user": user, "product": None,
            "categories": categories, "suggested_sku": sku,
            "error": "Invalid numeric value",
        })

    # Check duplicates
    if db.query(Product).filter(Product.sku == sku).first():
        return templates.TemplateResponse("products/form.html", {
            "request": request, "user": user, "product": None,
            "categories": categories, "suggested_sku": sku,
            "error": f"SKU '{sku}' already exists",
        })

    if not barcode:
        barcode = _get_next_barcode(db)
    elif db.query(Product).filter(Product.barcode == barcode).first():
        return templates.TemplateResponse("products/form.html", {
            "request": request, "user": user, "product": None,
            "categories": categories, "suggested_sku": sku,
            "error": f"Barcode '{barcode}' already exists",
        })

    product = Product(
        sku=sku, barcode=barcode, name=name, description=description,
        category_id=category_id if category_id else None,
        unit=unit, mrp=mrp_d, purchase_price=pp_d, selling_price=sp_d,
        tax_rate=tr_d, hsn_code=hsn_code or None,
        low_stock_threshold=low_stock_threshold, is_active=True,
    )
    db.add(product)
    db.flush()

    inv = Inventory(product_id=product.id, quantity_on_hand=init_stock)
    db.add(inv)

    if init_stock > 0:
        db.add(StockMovement(
            product_id=product.id,
            movement_type="adjustment",
            quantity=init_stock,
            notes="Initial stock on product creation",
        ))

    db.commit()
    return RedirectResponse(f"/products/{product.id}", status_code=302)


@router.get("/{product_id}", response_class=HTMLResponse)
async def product_detail(request: Request, product_id: int, db: Session = Depends(get_db)):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse("/login")
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404)
    movements = (db.query(StockMovement)
                 .filter(StockMovement.product_id == product_id)
                 .order_by(StockMovement.created_at.desc())
                 .limit(20).all())
    return templates.TemplateResponse("products/detail.html", {
        "request": request, "user": user,
        "product": product, "movements": movements,
    })


@router.get("/{product_id}/edit", response_class=HTMLResponse)
async def product_edit(request: Request, product_id: int, db: Session = Depends(get_db)):
    user = await require_admin(request)
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404)
    categories = db.query(Category).order_by(Category.name).all()
    return templates.TemplateResponse("products/form.html", {
        "request": request, "user": user,
        "product": product, "categories": categories,
        "suggested_sku": product.sku, "error": "",
    })


@router.post("/{product_id}/edit")
async def product_update(
    request: Request,
    product_id: int,
    name: str = Form(...),
    sku: str = Form(...),
    barcode: str = Form(""),
    description: str = Form(""),
    category_id: int = Form(0),
    unit: str = Form("pcs"),
    mrp: str = Form("0"),
    purchase_price: str = Form("0"),
    selling_price: str = Form("0"),
    tax_rate: str = Form("0"),
    hsn_code: str = Form(""),
    low_stock_threshold: int = Form(10),
    is_active: bool = Form(False),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404)

    # Check sku/barcode uniqueness (excluding self)
    if db.query(Product).filter(Product.sku == sku, Product.id != product_id).first():
        categories = db.query(Category).order_by(Category.name).all()
        return templates.TemplateResponse("products/form.html", {
            "request": request, "user": user, "product": product,
            "categories": categories, "suggested_sku": sku,
            "error": f"SKU '{sku}' already used",
        })

    product.name = name
    product.sku = sku
    product.barcode = barcode or None
    product.description = description
    product.category_id = category_id if category_id else None
    product.unit = unit
    product.mrp = Decimal(mrp)
    product.purchase_price = Decimal(purchase_price)
    product.selling_price = Decimal(selling_price)
    product.tax_rate = Decimal(tax_rate)
    product.hsn_code = hsn_code or None
    product.low_stock_threshold = low_stock_threshold
    product.is_active = is_active

    db.commit()
    return RedirectResponse(f"/products/{product_id}", status_code=302)


@router.post("/{product_id}/deactivate")
async def product_deactivate(request: Request, product_id: int, db: Session = Depends(get_db)):
    user = await require_admin(request)
    product = db.query(Product).filter(Product.id == product_id).first()
    if product:
        product.is_active = not product.is_active
        db.commit()
    return RedirectResponse(f"/products/{product_id}", status_code=302)


@router.get("/export/csv")
async def export_csv(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    products = db.query(Product).order_by(Product.name).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["SKU","Barcode","Name","Category","Unit","MRP","Purchase Price","Selling Price","Tax Rate","HSN","Low Stock Threshold","Active"])
    for p in products:
        writer.writerow([
            p.sku, p.barcode or "", p.name,
            p.category.name if p.category else "",
            p.unit, p.mrp, p.purchase_price, p.selling_price,
            p.tax_rate, p.hsn_code or "", p.low_stock_threshold,
            "Yes" if p.is_active else "No",
        ])

    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=products.csv"},
    )


@router.post("/import/csv")
async def import_csv(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    user = await require_admin(request)
    content = await file.read()
    reader = csv.DictReader(io.StringIO(content.decode()))
    imported = 0
    errors = []

    all_cats = {c.name.lower(): c for c in db.query(Category).all()}

    for row in reader:
        try:
            sku = row.get("SKU", "").strip()
            if not sku:
                continue
            existing = db.query(Product).filter(Product.sku == sku).first()
            cat_name = row.get("Category", "").strip().lower()
            cat = all_cats.get(cat_name)

            barcode = row.get("Barcode", "").strip() or None
            if barcode and db.query(Product).filter(Product.barcode == barcode, Product.id != (existing.id if existing else -1)).first():
                barcode = None

            data = dict(
                sku=sku,
                barcode=barcode,
                name=row.get("Name", sku),
                category_id=cat.id if cat else None,
                unit=row.get("Unit", "pcs"),
                mrp=Decimal(row.get("MRP", "0") or "0"),
                purchase_price=Decimal(row.get("Purchase Price", "0") or "0"),
                selling_price=Decimal(row.get("Selling Price", "0") or "0"),
                tax_rate=Decimal(row.get("Tax Rate", "0") or "0"),
                hsn_code=row.get("HSN", "").strip() or None,
                low_stock_threshold=int(row.get("Low Stock Threshold", 10) or 10),
                is_active=True,
            )
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
            else:
                p = Product(**data)
                db.add(p)
                db.flush()
                db.add(Inventory(product_id=p.id, quantity_on_hand=Decimal("0")))
            imported += 1
        except Exception as e:
            errors.append(str(e))

    db.commit()
    return RedirectResponse(f"/products/?flash=Imported {imported} products", status_code=302)
