from ..templates_config import templates
from fastapi import APIRouter, Request, Depends, Form, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
import shutil, io, os

from ..database import get_db
from ..models import Setting, User
from .auth import get_current_user_from_cookie, require_admin
import bcrypt as _bcrypt

router = APIRouter(tags=["settings"])
def _hash(pw: str) -> str:
    return _bcrypt.hashpw(pw.encode(), _bcrypt.gensalt()).decode()

SETTING_KEYS = [
    "shop_name", "shop_address", "shop_phone", "shop_gstin",
    "currency_symbol", "receipt_footer", "bill_prefix",
]


def _get_settings(db: Session) -> dict:
    rows = db.query(Setting).all()
    return {r.key: r.value for r in rows}


@router.get("/", response_class=HTMLResponse)
async def settings_page(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    settings = _get_settings(db)
    users = db.query(User).order_by(User.username).all()
    return templates.TemplateResponse("settings/index.html", {
        "request": request, "user": user,
        "settings": settings, "users": users,
        "flash_success": request.query_params.get("flash"),
    })


@router.post("/shop")
async def save_shop_settings(request: Request, db: Session = Depends(get_db)):
    user = await require_admin(request)
    form = await request.form()
    for key in SETTING_KEYS:
        value = form.get(key, "")
        setting = db.query(Setting).filter(Setting.key == key).first()
        if setting:
            setting.value = value
        else:
            db.add(Setting(key=key, value=value))
    db.commit()
    return RedirectResponse("/settings/?flash=Settings saved", status_code=302)


@router.get("/backup")
async def backup_db(request: Request):
    user = await require_admin(request)
    db_path = Path("data/rims.db")
    if not db_path.exists():
        return RedirectResponse("/settings/?flash=Database file not found", status_code=302)

    with open(db_path, "rb") as f:
        content = f.read()

    from datetime import datetime
    filename = f"rims_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.post("/restore")
async def restore_db(request: Request, backup_file: UploadFile = File(...)):
    user = await require_admin(request)
    db_path = Path("data/rims.db")

    content = await backup_file.read()
    # Verify it's a SQLite file
    if not content.startswith(b"SQLite format 3"):
        return RedirectResponse("/settings/?flash=Invalid database file", status_code=302)

    # Write to temp then rename
    tmp_path = db_path.with_suffix(".tmp")
    with open(tmp_path, "wb") as f:
        f.write(content)
    shutil.move(str(tmp_path), str(db_path))

    return RedirectResponse("/settings/?flash=Database restored. Please restart the server.", status_code=302)


@router.post("/users/new")
async def create_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    role: str = Form("cashier"),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    if db.query(User).filter(User.username == username).first():
        return RedirectResponse("/settings/?flash=Username already exists", status_code=302)
    db.add(User(username=username, password_hash=_hash(password), role=role, is_active=True))
    db.commit()
    return RedirectResponse("/settings/?flash=User created", status_code=302)


@router.post("/users/{user_id}/toggle")
async def toggle_user(request: Request, user_id: int, db: Session = Depends(get_db)):
    current = await require_admin(request)
    target = db.query(User).filter(User.id == user_id).first()
    if target and target.id != current.id:
        target.is_active = not target.is_active
        db.commit()
    return RedirectResponse("/settings/", status_code=302)


@router.post("/users/{user_id}/reset-password")
async def reset_password(
    request: Request,
    user_id: int,
    new_password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = await require_admin(request)
    target = db.query(User).filter(User.id == user_id).first()
    if target:
        target.password_hash = _hash(new_password)
        target.force_password_change = True
        db.commit()
    return RedirectResponse("/settings/?flash=Password reset", status_code=302)
