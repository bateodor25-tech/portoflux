from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from collections import defaultdict
from pydantic import BaseModel
from datetime import date, date as DateType
import httpx
import os
import models
import auth
from database import get_db

FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"


def get_current_price_finnhub(ticker: str) -> Optional[float]:
    try:
        with httpx.Client(timeout=10) as client:
            res = client.get(
                f"{FINNHUB_BASE}/quote",
                params={"symbol": ticker, "token": FINNHUB_KEY}
            )
            data = res.json()
            price = data.get("c")
            return float(price) if price and price > 0 else None
    except Exception:
        return None


def get_stock_profile_finnhub(ticker: str) -> dict:
    """Get stock name and sector from Finnhub"""
    try:
        with httpx.Client(timeout=10) as client:
            res = client.get(
                f"{FINNHUB_BASE}/stock/profile2",
                params={"symbol": ticker, "token": FINNHUB_KEY}
            )
            data = res.json()
            return {
                "name": data.get("name") or ticker,
                "sector": data.get("finnhubIndustry") or "Unknown"
            }
    except Exception:
        return {"name": ticker, "sector": "Unknown"}

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


class PortfolioCreate(BaseModel):
    name: str
    description: Optional[str] = None


class TransactionCreate(BaseModel):
    ticker: str
    transaction_type: str
    shares: float
    price_per_share: float
    date: date
    fees: Optional[float] = 0.0
    notes: Optional[str] = None


class TransactionUpdate(BaseModel):
    ticker: Optional[str] = None
    transaction_type: Optional[str] = None
    shares: Optional[float] = None
    price_per_share: Optional[float] = None
    date: Optional[str] = None  # string pentru a evita probleme de validare
    fees: Optional[float] = None
    notes: Optional[str] = None


# ─── PORTOFOLII ──────────────────────────────────────────────

@router.post("/", status_code=201)
def create_portfolio(
    data: PortfolioCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = models.Portfolio(
        name=data.name,
        description=data.description,
        user_id=current_user.id
    )
    db.add(portfolio)
    db.commit()
    db.refresh(portfolio)
    return portfolio


@router.get("/")
def get_portfolios(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    return db.query(models.Portfolio).filter(
        models.Portfolio.user_id == current_user.id
    ).all()


@router.delete("/{portfolio_id}")
def delete_portfolio(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")
    db.delete(portfolio)
    db.commit()
    return {"message": "Sters cu succes"}


# ─── TRANZACTII ──────────────────────────────────────────────

@router.post("/{portfolio_id}/transactions", status_code=201)
def add_transaction(
    portfolio_id: int,
    data: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    transaction = models.Transaction(
        portfolio_id=portfolio_id,
        ticker=data.ticker.upper(),
        transaction_type=models.TransactionType[data.transaction_type],
        shares=data.shares,
        price_per_share=data.price_per_share,
        date=data.date,
        fees=data.fees or 0.0,
        notes=data.notes
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


@router.get("/{portfolio_id}/transactions")
def get_transactions(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    return db.query(models.Transaction).filter(
        models.Transaction.portfolio_id == portfolio_id
    ).order_by(models.Transaction.date.desc()).all()


@router.put("/{portfolio_id}/transactions/{transaction_id}")
def update_transaction(
    portfolio_id: int,
    transaction_id: int,
    data: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    transaction = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id,
        models.Transaction.portfolio_id == portfolio_id
    ).first()
    if not transaction:
        raise HTTPException(status_code=404, detail="Tranzactie negasita")

    if data.ticker is not None:
        transaction.ticker = data.ticker.upper()
    if data.transaction_type is not None:
        transaction.transaction_type = models.TransactionType[data.transaction_type]
    if data.shares is not None:
        transaction.shares = data.shares
    if data.price_per_share is not None:
        transaction.price_per_share = data.price_per_share
    if data.date is not None:
        transaction.date = DateType.fromisoformat(str(data.date))
    if data.fees is not None:
        transaction.fees = data.fees
    if data.notes is not None:
        transaction.notes = data.notes

    db.commit()
    db.refresh(transaction)
    return transaction


@router.delete("/{portfolio_id}/transactions/{transaction_id}")
def delete_transaction(
    portfolio_id: int,
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    transaction = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id,
        models.Transaction.portfolio_id == portfolio_id
    ).first()
    if not transaction:
        raise HTTPException(status_code=404, detail="Tranzactie negasita")

    db.delete(transaction)
    db.commit()
    return {"message": "Tranzactie stearsa"}


# ─── HOLDINGS ────────────────────────────────────────────────

@router.get("/{portfolio_id}/holdings")
def get_holdings(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    transactions = db.query(models.Transaction).filter(
        models.Transaction.portfolio_id == portfolio_id
    ).all()

    holdings = defaultdict(lambda: {"shares": 0, "total_cost": 0})
    for t in transactions:
        if t.transaction_type.value == "buy":
            holdings[t.ticker]["shares"] += t.shares
            holdings[t.ticker]["total_cost"] += t.shares * t.price_per_share + t.fees
        elif t.transaction_type.value == "sell":
            holdings[t.ticker]["shares"] -= t.shares
            holdings[t.ticker]["total_cost"] -= t.shares * t.price_per_share

    active_holdings = {k: v for k, v in holdings.items() if v["shares"] > 0}

    result = []
    total_value = 0
    total_cost = 0

    for ticker, data in active_holdings.items():
        try:
            current_price = get_current_price_finnhub(ticker)
        except Exception:
            current_price = None

        # Get stock profile (name and sector)
        profile = get_stock_profile_finnhub(ticker)

        shares = data["shares"]
        cost = data["total_cost"]
        avg_buy_price = cost / shares if shares > 0 else 0
        current_value = shares * current_price if current_price else 0
        pnl = current_value - cost
        pnl_percent = (pnl / cost * 100) if cost > 0 else 0

        total_value += current_value
        total_cost += cost

        result.append({
            "ticker": ticker,
            "name": profile["name"],
            "sector": profile["sector"],
            "shares": round(shares, 4),
            "avg_buy_price": round(avg_buy_price, 2),
            "current_price": round(current_price, 2) if current_price else None,
            "current_value": round(current_value, 2),
            "total_cost": round(cost, 2),
            "pnl": round(pnl, 2),
            "pnl_percent": round(pnl_percent, 2),
        })

    total_pnl = total_value - total_cost
    total_pnl_percent = (total_pnl / total_cost * 100) if total_cost > 0 else 0

    return {
        "holdings": result,
        "total_value": round(total_value, 2),
        "total_cost": round(total_cost, 2),
        "total_pnl": round(total_pnl, 2),
        "total_pnl_percent": round(total_pnl_percent, 2),
    }