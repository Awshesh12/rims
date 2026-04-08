from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from dotenv import load_dotenv

load_dotenv()

from .database import engine, SessionLocal, Base
from . import models  # noqa: F401
from .templates_config import templates  # shared instance with shop_name global

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path("data").mkdir(exist_ok=True)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        from .utils.seed import run_seed
        run_seed(db)
    finally:
        db.close()
    yield


app = FastAPI(title="RIMS - Retail & Inventory Management", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

from .routers import auth, products, inventory, sales, purchases, customers, suppliers, reports, settings as settings_router, pos  # noqa: E402

app.include_router(auth.router)
app.include_router(pos.router)
app.include_router(products.router, prefix="/products")
app.include_router(inventory.router, prefix="/inventory")
app.include_router(sales.router, prefix="/sales")
app.include_router(purchases.router, prefix="/purchases")
app.include_router(customers.router, prefix="/customers")
app.include_router(suppliers.router, prefix="/suppliers")
app.include_router(reports.router, prefix="/reports")
app.include_router(settings_router.router, prefix="/settings")


@app.get("/")
async def root(request: Request):
    from .routers.auth import get_current_user_from_cookie
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse(url="/login")
    return RedirectResponse(url="/reports/")


@app.get("/pos")
async def pos_page(request: Request):
    from .routers.auth import get_current_user_from_cookie
    user = await get_current_user_from_cookie(request)
    if not user:
        return RedirectResponse(url="/login")
    if user.force_password_change:
        return RedirectResponse(url="/change-password")
    return templates.TemplateResponse("pos.html", {"request": request, "user": user})
