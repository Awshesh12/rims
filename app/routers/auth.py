from ..templates_config import templates
from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
import bcrypt as _bcrypt
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import os

from ..database import get_db
from ..models import User

router = APIRouter(tags=["auth"])
def _hash_password(plain: str) -> str:
    return _bcrypt.hashpw(plain.encode(), _bcrypt.gensalt()).decode()

def _verify_password(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(plain.encode(), hashed.encode())

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY environment variable must be set")
serializer = URLSafeTimedSerializer(SECRET_KEY)
COOKIE_NAME = "rims_session"
SESSION_MAX_AGE = 60 * 60 * 8  # 8 hours


def create_session_cookie(user_id: int, role: str) -> str:
    return serializer.dumps({"user_id": user_id, "role": role})


def decode_session_cookie(token: str) -> dict | None:
    try:
        data = serializer.loads(token, max_age=SESSION_MAX_AGE)
        return data
    except (BadSignature, SignatureExpired):
        return None


async def get_current_user_from_cookie(request: Request) -> User | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    data = decode_session_cookie(token)
    if not data:
        return None
    db: Session = next(get_db())
    try:
        user = db.query(User).filter(User.id == data["user_id"], User.is_active == True).first()
        return user
    finally:
        db.close()


async def require_auth(request: Request) -> User:
    user = await get_current_user_from_cookie(request)
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


async def require_admin(request: Request) -> User:
    user = await require_auth(request)
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str = ""):
    user = await get_current_user_from_cookie(request)
    if user:
        return RedirectResponse(url="/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": error})


@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == username, User.is_active == True).first()
    if not user or not _verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid username or password"},
            status_code=401,
        )

    token = create_session_cookie(user.id, user.role)
    response = RedirectResponse(url="/change-password" if user.force_password_change else "/", status_code=302)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=SESSION_MAX_AGE,
        samesite="lax",
    )
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie(COOKIE_NAME)
    return response


@router.get("/change-password", response_class=HTMLResponse)
async def change_password_page(request: Request):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("change_password.html", {"request": request, "user": user, "error": ""})


@router.post("/change-password")
async def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    if not _verify_password(current_password, user.password_hash):
        return templates.TemplateResponse(
            "change_password.html",
            {"request": request, "user": user, "error": "Current password is incorrect"},
        )

    if new_password != confirm_password:
        return templates.TemplateResponse(
            "change_password.html",
            {"request": request, "user": user, "error": "New passwords do not match"},
        )

    if len(new_password) < 8:
        return templates.TemplateResponse(
            "change_password.html",
            {"request": request, "user": user, "error": "Password must be at least 8 characters"},
        )

    db_user = db.query(User).filter(User.id == user.id).first()
    db_user.password_hash = _hash_password(new_password)
    db_user.force_password_change = False
    db.commit()

    return RedirectResponse(url="/", status_code=302)
