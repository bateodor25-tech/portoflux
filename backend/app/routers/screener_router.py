"""
Screener Router — All US companies from SimFin with proper ratios
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
import httpx
import asyncio
import os, time, math, json, logging
from typing import Optional
from datetime import datetime, timezone

import models, auth
from database import get_db, SessionLocal

import simfin as sf
import pandas as pd
import numpy as np

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
SIMFIN_BASE = "https://backend.simfin.com/api/v3"

_refresh_running = False
_refresh_started_at: Optional[float] = None

# Constants
MIN_MARKET_CAP = 50_000_000   # $50M minimum
MAX_MARKET_CAP = 5_000_000_000_000  # $5T max


def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return val


def simfin_get(path: str, params: dict = {}):
    headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
    with httpx.Client(timeout=30) as client:
        res = client.get(f"{SIMFIN_BASE}{path}", params=params, headers=headers)
        res.raise_for_status()
        return res.json()


async def fetch_company_ratios(ticker: str) -> dict:
    """Fetch P/B, P/S and other ratios from SimFin API (same as stocks router)"""
    result = {}
    try:
        sf_ratios = simfin_get("/companies/ratios/compact", {"ticker": ticker})
        if sf_ratios and len(sf_ratios) > 0:
            r = sf_ratios[0]
            cols = r.get("columns", [])
            rows = r.get("data", [])
            if cols and rows:
                rd = dict(zip(cols, rows[-1]))
                
                # P/B ratio
                for key in ["P/B", "Price to Book Value", "Price/Book", "PB Ratio"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["pb"] = fv
                                break
                        except:
                            pass
                
                # P/S ratio
                for key in ["P/S", "Price to Sales", "Price/Sales", "PS Ratio"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["ps"] = fv
                                break
                        except:
                            pass
                
                # P/E ratio
                for key in ["P/E", "Price to Earnings", "PE Ratio", "P/E (Diluted)"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["pe"] = fv
                                break
                        except:
                            pass
                
                # ROE
                for key in ["Return on Equity", "ROE"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["roe"] = fv if abs(fv) > 1 else fv * 100
                                break
                        except:
                            pass
                
                # ROA
                for key in ["Return on Assets", "ROA"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["roa"] = fv if abs(fv) > 1 else fv * 100
                                break
                        except:
                            pass
                
                # Debt to Equity
                for key in ["Debt to Equity", "D/E", "Debt/Equity"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["debt_equity"] = fv
                                break
                        except:
                            pass
                
                # Current Ratio
                for key in ["Current Ratio"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv > 0:
                                result["current_ratio"] = fv
                                break
                        except:
                            pass
                
                # Dividend Yield
                for key in ["Dividend Yield"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)) and fv >= 0:
                                result["div_yield"] = fv if abs(fv) > 1 else fv * 100
                                break
                        except:
                            pass
                
                # EPS
                for key in ["EPS", "EPS Diluted", "Earnings Per Share"]:
                    v = rd.get(key)
                    if v is not None:
                        try:
                            fv = float(v)
                            if not (np.isnan(fv) or np.isinf(fv)):
                                result["eps"] = fv
                                break
                        except:
                            pass
    except Exception as e:
        print(f"[RATIOS_ERROR] {ticker}: {e}", flush=True)
    
    return result


def load_all_companies_list():
    """Load list of all US companies from SimFin"""
    sf.set_api_key(SIMFIN_KEY)
    sf.set_data_dir("/tmp/simfin_data")
    
    companies = sf.load_companies(market='us').reset_index()
    print(f"[SCREENER] Total companies in SimFin: {len(companies)}", flush=True)
    
    # Get latest prices
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    
    # Get price column
    price_col = 'Adj. Close' if 'Adj. Close' in prices.columns else 'Close'
    
    # Get latest price per ticker
    latest_prices = prices.groupby('Ticker').last().reset_index()
    price_map = dict(zip(latest_prices['Ticker'], latest_prices[price_col]))
    shares_map = dict(zip(latest_prices['Ticker'], latest_prices.get('Shares Outstanding', latest_prices.get('Shares (Basic)', 0))))
    
    valid_companies = []
    for _, row in companies.iterrows():
        ticker = row.get('Ticker')
        if not ticker:
            continue
        
        price = price_map.get(ticker)
        shares = shares_map.get(ticker)
        
        if not price or not shares or price <= 0 or shares <= 0:
            continue
        
        # Calculate market cap
        if shares < 1_000_000:
            shares = shares * 1_000_000
        
        mktcap = price * shares
        
        # Filter by market cap
        if mktcap < MIN_MARKET_CAP or mktcap > MAX_MARKET_CAP:
            continue
        
        # Try multiple possible column names for sector
        sector = (row.get('Sector') or 
                 row.get('Industry') or 
                 row.get('industry') or 
                 row.get('sector') or 'Unknown')
        
        valid_companies.append({
            'ticker': ticker,
            'name': row.get('Company Name') or row.get('Name') or ticker,
            'sector': sector,
            'price': price,
            'shares': shares,
            'market_cap': mktcap
        })
    
    print(f"[SCREENER] Companies with valid price/shares: {len(valid_companies)}", flush=True)
    return valid_companies


async def fetch_all_ratios(companies: list) -> list:
    """Fetch ratios for all companies concurrently"""
    semaphore = asyncio.Semaphore(10)  # Limit concurrent requests
    
    async def fetch_with_limit(company):
        async with semaphore:
            await asyncio.sleep(0.05)  # Small delay to be nice to API
            ratios = await asyncio.to_thread(fetch_company_ratios, company['ticker'])
            return {**company, **ratios}
    
    tasks = [fetch_with_limit(c) for c in companies]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Filter out exceptions
    valid_results = []
    for r in results:
        if isinstance(r, dict):
            valid_results.append(r)
    
    return valid_results


def upsert_screener_rows(db: Session, rows: list):
    if not rows:
        return
    
    # Clear old data first
    db.query(models.ScreenerData).delete()
    db.commit()
    
    # Insert new data
    stmt = pg_insert(models.ScreenerData).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=['ticker'],
        set_={c.name: c for c in stmt.excluded if c.name not in ('id', 'ticker')},
    )
    db.execute(stmt)
    db.commit()


async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running = True
    _refresh_started_at = time.time()
    
    print(f"[SCREENER] START {datetime.now(timezone.utc).isoformat()}", flush=True)
    
    try:
        # Step 1: Load all companies
        companies = await asyncio.to_thread(load_all_companies_list)
        print(f"[SCREENER] Loaded {len(companies)} companies", flush=True)
        
        # Step 2: Fetch ratios for all companies
        print(f"[SCREENER] Fetching ratios for all companies...", flush=True)
        companies_with_ratios = await fetch_all_ratios(companies)
        print(f"[SCREENER] Fetched ratios for {len(companies_with_ratios)} companies", flush=True)
        
        # Step 3: Format for database
        rows = []
        for c in companies_with_ratios:
            rows.append({
                "ticker": c['ticker'],
                "name": c['name'],
                "sector": c['sector'],
                "price": clean_value(c['price']),
                "market_cap": clean_value(c['market_cap']),
                "pe": clean_value(c.get('pe')),
                "pb": clean_value(c.get('pb')),
                "ps": clean_value(c.get('ps')),
                "eps": clean_value(c.get('eps')),
                "roe": clean_value(c.get('roe')),
                "roa": clean_value(c.get('roa')),
                "debt_equity": clean_value(c.get('debt_equity')),
                "current_ratio": clean_value(c.get('current_ratio')),
                "div_yield": clean_value(c.get('div_yield')),
                "beta": None,
                "week52_high": None,
                "week52_low": None,
                "pct_from_high": None,
                "pct_from_low": None,
                "graham_iv": None,
                "graham_upside": None,
            })
        
        # Step 4: Save to database
        db = SessionLocal()
        try:
            upsert_screener_rows(db, rows)
            print(f"[SCREENER] Saved {len(rows)} companies to database", flush=True)
        finally:
            db.close()
        
        # Report coverage
        pb_count = sum(1 for r in rows if r['pb'] is not None)
        ps_count = sum(1 for r in rows if r['ps'] is not None)
        pe_count = sum(1 for r in rows if r['pe'] is not None)
        print(f"[SCREENER] COVERAGE: PE={pe_count}/{len(rows)}, PB={pb_count}/{len(rows)}, PS={ps_count}/{len(rows)}", flush=True)
        
    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {e}", flush=True)
    finally:
        _refresh_running = False
        _refresh_started_at = None


# Optional auth
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)) -> Optional[models.User]:
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except:
        return None


# API Endpoints
@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    count = db.query(models.ScreenerData).count()
    latest = db.query(models.ScreenerData.updated_at).order_by(models.ScreenerData.updated_at.desc()).first()
    
    if count == 0 and not _refresh_running:
        # Auto-start refresh if empty
        if background_tasks:
            background_tasks.add_task(do_refresh)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True, "message": "Loading all companies..."}
    
    db_rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
    
    stocks = [{
        "ticker": r.ticker,
        "name": r.name,
        "sector": r.sector,
        "price": r.price,
        "market_cap": r.market_cap,
        "pe": r.pe,
        "pb": r.pb,
        "ps": r.ps,
        "eps": r.eps,
        "roe": r.roe,
        "roa": r.roa,
        "debt_equity": r.debt_equity,
        "current_ratio": r.current_ratio,
        "div_yield": r.div_yield,
    } for r in db_rows]
    
    return {
        "stocks": stocks,
        "count": len(stocks),
        "cached": True,
        "refreshing": _refresh_running,
        "updated_at": latest[0].isoformat() if latest and latest[0] else None
    }


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except:
        pass
    return {
        "running": _refresh_running,
        "companies_in_db": db_count,
        "status": "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty")
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    db_rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in db_rows if r[0] and r[0] not in ('Unknown', 'None', '')))
    return {"sectors": sectors}


# Saved screeners (keep existing)
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    rows = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [{
        "id": s.id,
        "name": s.name,
        "filters": json.loads(s.filters) if s.filters else {},
        "columns": json.loads(s.columns) if s.columns else [],
        "created_at": s.created_at.isoformat() if s.created_at else None
    } for s in rows]

@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = models.SavedScreener(
        user_id=current_user.id,
        name=payload.name,
        filters=json.dumps(payload.filters),
        columns=json.dumps(payload.columns)
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{screener_id}")
def delete_screener(
    screener_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = db.query(models.SavedScreener).filter(
        models.SavedScreener.id == screener_id,
        models.SavedScreener.user_id == current_user.id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}