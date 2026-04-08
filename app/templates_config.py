"""Shared Jinja2Templates instance used by all routers."""
from pathlib import Path
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")


def _shop_name() -> str:
    from .database import SessionLocal
    from .models import Setting
    db = SessionLocal()
    try:
        s = db.query(Setting).filter(Setting.key == "shop_name").first()
        return s.value if s else "My Shop"
    except Exception:
        return "My Shop"
    finally:
        db.close()


templates.env.globals["shop_name"] = _shop_name
