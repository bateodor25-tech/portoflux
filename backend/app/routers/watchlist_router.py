from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
import httpx
import os
import models
import auth
from database import get_db
from pydantic import BaseModel

router = APIRouter(prefix="/watchlist", tags=["Watchlist"])

FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"


def finnhub_quote(ticker: str):
    try:
        with httpx.Client(timeout=10) as client:
            res = client.get(f"{FINNHUB_BASE}/quote", params={"symbol": ticker, "token": FINNHUB_KEY})
            data = res.json()
            current = data.get("c")
            prev = data.get("pc")
            if not current or current == 0:
                return None, None
            change_pct = ((current - prev) / prev * 100) if prev and prev != 0 else None
            return float(current), round(change_pct, 2) if change_pct is not None else None
    except Exception:
        return None, None


class WatchlistCreate(BaseModel):
    ticker: str
    target_price: Optional[float] = None
    alert_type: Optional[str] = "below"
    notes: Optional[str] = None


class WatchlistUpdate(BaseModel):
    target_price: Optional[float] = None
    alert_type: Optional[str] = None
    notes: Optional[str] = None


@router.post("/", status_code=201)
def add_to_watchlist(
    data: WatchlistCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    existing = db.query(models.Watchlist).filter(
        models.Watchlist.user_id == current_user.id,
        models.Watchlist.ticker == data.ticker.upper()
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Tickerul exista deja in watchlist")

    item = models.Watchlist(
        user_id=current_user.id,
        ticker=data.ticker.upper(),
        target_price=data.target_price,
        alert_type=data.alert_type or "below",
        notes=data.notes
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/")
def get_watchlist(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    items = db.query(models.Watchlist).filter(
        models.Watchlist.user_id == current_user.id
    ).all()

    result = []
    for item in items:
        current_price, change_percent = finnhub_quote(item.ticker)

        target_hit = False
        if item.target_price and current_price:
            alert_type = item.alert_type or "below"
            if alert_type == "below":
                target_hit = current_price <= item.target_price
            else:
                target_hit = current_price >= item.target_price

        result.append({
            "id": item.id,
            "ticker": item.ticker,
            "target_price": item.target_price,
            "alert_type": item.alert_type or "below",
            "notes": item.notes,
            "added_at": item.added_at,
            "current_price": round(current_price, 2) if current_price else None,
            "change_percent": change_percent,
            "target_hit": target_hit,
        })

    return result


@router.patch("/{item_id}")
def update_watchlist_item(
    item_id: int,
    data: WatchlistUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    item = db.query(models.Watchlist).filter(
        models.Watchlist.id == item_id,
        models.Watchlist.user_id == current_user.id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item negasit")

    if data.target_price is not None:
        item.target_price = data.target_price
    if data.alert_type is not None:
        item.alert_type = data.alert_type
    if data.notes is not None:
        item.notes = data.notes

    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}")
def remove_from_watchlist(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    item = db.query(models.Watchlist).filter(
        models.Watchlist.id == item_id,
        models.Watchlist.user_id == current_user.id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item negasit")

    db.delete(item)
    db.commit()
    return {"message": "Sters cu succes"}