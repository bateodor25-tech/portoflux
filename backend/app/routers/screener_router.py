"""
Screener Router — DB-backed, SimFin Python package bulk download

Flow:
  GET /screener/stocks   → citeste din DB (instant)
  POST /screener/refresh → declanseaza background refresh
                           1. sf.load_companies()   — bulk CSV de la SimFin S3
                           2. sf.load_derived(ttm)  — P/E, P/B, ROE, margins etc.
                           3. sf.load_shareprices() — pretul curent
                           4. Upsert in PostgreSQL (batch 500)

DB se populeaza automat la primul request daca e goala.
SimFin bulk download: ~30-60s prima data, instant din cache dupa.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
import httpx
import asyncio
import os
import time
import math
import json
import logging
from typing import Optional, List
from datetime import datetime, timezone, timedelta

import models
import auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
SIMFIN_KEY   = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"

# Refresh ruleaza in background — flag pentru a evita rulari simultane
_refresh_running = False
_refresh_started_at: Optional[float] = None

# ─── HELPERS ─────────────────────────────────────────────────
def safe(val, mult=1.0) -> Optional[float]:
    if val is None: return None
    try:
        f = float(val) * mult
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 6)
    except: return None

def pct(val) -> Optional[float]:
    """Normalizeaza la procente: |val| <= 10 => inmulteste cu 100."""
    v = safe(val)
    if v is None: return None
    result = round(v * 100, 3) if abs(v) <= 10 else round(v, 3)
    # Cap la +/-1000% pentru a evita outliers
    return result if abs(result) < 1000 else None

def cap_val(v, lo=-1e9, hi=1e9) -> Optional[float]:
    if v is None: return None
    return v if lo <= v <= hi else None

# ─── RATE LIMITED FINNHUB (doar pentru preturi fallback) ─────
_fh_sem  = asyncio.Semaphore(5)
_fh_last = 0.0

async def fh_get(client: httpx.AsyncClient, path: str, params: dict) -> dict:
    global _fh_last
    params = {**params, "token": FINNHUB_KEY}
    for attempt in range(3):
        async with _fh_sem:
            now = time.monotonic()
            wait = 0.15 - (now - _fh_last)
            if wait > 0: await asyncio.sleep(wait)
            _fh_last = time.monotonic()
            try:
                r = await client.get(f"{FINNHUB_BASE}{path}", params=params, timeout=10)
                if r.status_code == 429:
                    await asyncio.sleep(2 ** attempt + 1)
                    continue
                if r.status_code == 200:
                    return r.json()
            except: pass
    return {}

# ─── SIMFIN BULK DOWNLOAD ────────────────────────────────────
import simfin as sf
import pandas as pd
import os

def _setup_simfin():
    """Configureaza simfin cu API key si data dir."""
    key = os.getenv("SIMFIN_API_KEY", "")
    if not key:
        raise ValueError("SIMFIN_API_KEY not set")
    sf.set_api_key(key)
    # Folosim /tmp pentru cache — persistent pe durata containerului
    sf.set_data_dir("/tmp/simfin_data")
    os.makedirs("/tmp/simfin_data", exist_ok=True)

def _load_simfin_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Incarca bulk data din SimFin:
    - companies: ticker, name, sector
    - derived TTM: P/E, P/B, ROE, margins etc.
    - shareprices latest: pretul curent
    
    Primul download: ~30-60s (bulk CSV de la S3)
    Urmatoarele: instant din cache local (30 zile)
    """
    _setup_simfin()
    
    print("[SCREENER] Downloading SimFin bulk data (may take 30-60s on first run)...", flush=True)
    
    # Companies list cu sector info
    companies = sf.load_companies(market='us', refresh_days=1)
    print(f"[SCREENER] Companies: {len(companies)}", flush=True)
    
    # Derived ratios TTM (P/E, P/B, ROE, margins etc.)
    # refresh_days=1 = re-descarca daca fisierul e mai vechi de 1 zi
    derived = sf.load_derived(variant='ttm', market='us', refresh_days=1)
    print(f"[SCREENER] Derived TTM rows: {len(derived)}", flush=True)
    
    # Share prices - ultima zi disponibila
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1)
    print(f"[SCREENER] Prices rows: {len(prices)}", flush=True)
    
    return companies, derived, prices

def _build_screener_rows(companies: pd.DataFrame, derived: pd.DataFrame, prices: pd.DataFrame) -> list[dict]:
    """Combina datele in rows pentru screener_data table."""
    
    rows = []
    
    # Get latest derived per ticker (unii au mai multe randuri TTM)
    if isinstance(derived.index, pd.MultiIndex):
        # Index e (Ticker, Report Date) - ia cel mai recent per ticker
        derived_latest = derived.groupby(level='Ticker').last()
    else:
        derived_latest = derived
    
    # Get latest price per ticker
    if isinstance(prices.index, pd.MultiIndex):
        prices_latest = prices.groupby(level='Ticker').last()
    else:
        prices_latest = prices
    
    # Company info
    for ticker in derived_latest.index:
        try:
            row_d = derived_latest.loc[ticker]
            
            # Pret
            price = None
            if ticker in prices_latest.index:
                p = prices_latest.loc[ticker]
                close_col = next((c for c in ['Close', 'Last Close', 'Adj. Close'] if c in p.index), None)
                if close_col:
                    price = safe(p[close_col])
            
            # Company info
            name = ticker
            sector = "Unknown"
            if ticker in companies.index:
                c = companies.loc[ticker]
                name   = str(c.get('Company Name', ticker) or ticker)
                sector = str(c.get('Sector', 'Unknown') or 'Unknown')
                # Normalizeaza sector
                sector = SECTOR_NORMALIZE.get(sector, sector)
            
            def g(col_options):
                """Get first available column value."""
                for col in col_options:
                    if col in row_d.index:
                        v = safe(row_d[col])
                        if v is not None:
                            return v
                return None
            
            # SimFin derived TTM column names
            pe        = g(['P/E', 'Price to Earnings Ratio (ttm)'])
            pb        = g(['P/B', 'Price to Book Value'])
            ps        = g(['P/S', 'Price to Sales Ratio'])
            ev_ebitda = g(['EV/EBITDA'])
            eps       = g(['EPS', 'Earnings Per Share (Diluted)'])
            
            rev_growth = pct(g(['Revenue Growth (YoY)', 'Revenue Growth']))
            eps_g1     = pct(g(['EPS Growth (YoY)', 'EPS Diluted Growth']))
            eps_g5     = pct(g(['EPS Growth (5Y)', 'EPS Diluted Growth (5Y)']))
            roe        = pct(g(['Return on Equity', 'Return on Equity (ttm)']))
            roa        = pct(g(['Return on Assets', 'Return on Assets (ttm)']))
            roic       = pct(g(['Return on Inv. Capital', 'ROIC']))
            gross_m    = pct(g(['Gross Profit Margin', 'Gross Margin']))
            net_m      = pct(g(['Net Profit Margin', 'Profit Margin']))
            ebitda_m   = pct(g(['EBITDA Margin']))
            div_yield  = g(['Dividend Yield', 'Dividend Yield %'])
            if div_yield and abs(div_yield) <= 1:
                div_yield = round(div_yield * 100, 3)
            debt_eq    = g(['Debt to Equity', 'D/E Ratio'])
            cur_ratio  = g(['Current Ratio'])
            int_cover  = g(['Interest Coverage'])
            market_cap = g(['Market Capitalisation', 'Market Cap'])
            beta       = g(['Beta (5Y Monthly)'])
            w52h       = g(['52 Week High'])
            w52l       = g(['52 Week Low'])
            
            # PEG
            peg = None
            if pe and eps_g5 and eps_g5 > 0:
                peg = round(pe / eps_g5, 3)
            
            # Graham IV
            graham_iv = graham_upside = None
            if eps and eps_g5 is not None and eps > 0 and price:
                g_val = max(0, min(eps_g5, 50))
                iv = eps * (8.5 + 2 * g_val) * (4.4 / 4.5)
                if iv > 0:
                    graham_iv     = round(iv, 2)
                    graham_upside = round((iv - price) / price * 100, 2)
            
            pct_from_high = round((price / w52h - 1) * 100, 2) if price and w52h and w52h > 0 else None
            pct_from_low  = round((price / w52l - 1) * 100, 2) if price and w52l and w52l > 0 else None
            
            rows.append({
                "ticker": ticker, "name": name, "sector": sector,
                "price": price, "market_cap": cap_val(market_cap, 0, 1e10),
                "pe": cap_val(pe, -500, 5000), "pb": cap_val(pb, -100, 1000),
                "ps": cap_val(ps, 0, 1000), "peg": cap_val(peg, -50, 200),
                "ev_ebitda": cap_val(ev_ebitda, -100, 1000),
                "eps": cap_val(eps, -1e6, 1e6),
                "rev_growth": cap_val(rev_growth, -100, 1000),
                "eps_growth1": cap_val(eps_g1, -500, 2000),
                "eps_growth5": cap_val(eps_g5, -100, 500),
                "roe": cap_val(roe, -1000, 1000), "roa": cap_val(roa, -200, 200),
                "roic": cap_val(roic, -200, 200),
                "gross_margin": cap_val(gross_m, -100, 100),
                "net_margin": cap_val(net_m, -200, 100),
                "ebitda_margin": cap_val(ebitda_m, -200, 100),
                "div_yield": cap_val(div_yield, 0, 50),
                "debt_equity": cap_val(debt_eq, -100, 1000),
                "current_ratio": cap_val(cur_ratio, 0, 100),
                "interest_cover": cap_val(int_cover, -1000, 1000),
                "beta": cap_val(beta, -10, 10),
                "week52_high": w52h, "week52_low": w52l,
                "pct_from_high": pct_from_high, "pct_from_low": pct_from_low,
                "graham_iv": graham_iv,
                "graham_upside": cap_val(graham_upside, -100, 5000),
            })
        except Exception as e:
            logger.debug(f"Row build error for {ticker}: {e}")
            continue
    
    return rows

SECTOR_NORMALIZE = {
    "Communication Services": "Communication Services",
    "Consumer Discretionary": "Consumer Cyclical",
    "Consumer Staples": "Consumer Defensive",
    "Energy": "Energy",
    "Financials": "Financials",
    "Health Care": "Healthcare",
    "Healthcare": "Healthcare",
    "Industrials": "Industrials",
    "Information Technology": "Technology",
    "Technology": "Technology",
    "Materials": "Basic Materials",
    "Real Estate": "Real Estate",
    "Utilities": "Utilities",
}

# ─── BACKGROUND REFRESH ──────────────────────────────────────
async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running = True
    _refresh_started_at = time.time()
    t0 = time.time()

    def elapsed(): return f"{time.time()-t0:.0f}s"

    print(f"[SCREENER] Refresh STARTED at {datetime.now(timezone.utc).isoformat()}", flush=True)

    try:
        # SimFin bulk download ruleaza in thread separat (e sincron/blocking)
        loop = asyncio.get_event_loop()
        
        print("[SCREENER] Step 1: SimFin bulk download...", flush=True)
        companies, derived, prices = await loop.run_in_executor(
            None, _load_simfin_data
        )
        print(f"[SCREENER] Bulk download complete | {elapsed()}", flush=True)
        
        # Build rows
        print("[SCREENER] Step 2: Building screener rows...", flush=True)
        rows = await loop.run_in_executor(
            None, _build_screener_rows, companies, derived, prices
        )
        print(f"[SCREENER] Built {len(rows)} rows | {elapsed()}", flush=True)
        
        # Upsert in DB
        print("[SCREENER] Step 3: Saving to PostgreSQL...", flush=True)
        db = SessionLocal()
        try:
            chunk = 500
            total_saved = 0
            for i in range(0, len(rows), chunk):
                upsert_screener_rows(db, rows[i:i+chunk])
                total_saved += len(rows[i:i+chunk])
            print(f"[SCREENER] DONE: {total_saved} companies saved | {elapsed()}", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {type(e).__name__}: {e}", flush=True)
    finally:
        _refresh_running = False
        _refresh_started_at = None

# ─── ENDPOINTS ───────────────────────────────────────────────

@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: models.User = Depends(auth.get_current_user)
):
    """
    Citeste date screener din DB (instant).
    Daca DB e goala sau datele sunt mai vechi de 24h, porneste refresh automat in background.
    """
    count = db.query(models.ScreenerData).count()

    # Auto-trigger refresh daca DB e goala
    if count == 0 and not _refresh_running and background_tasks:
        background_tasks.add_task(do_refresh)
        return {
            "stocks": [],
            "count": 0,
            "cached": False,
            "refreshing": True,
            "message": "Baza de date e goala. Refresh pornit in background (~5-10 min). Incearca din nou in cateva minute."
        }

    # Check data freshness
    latest = db.query(models.ScreenerData.updated_at).order_by(
        models.ScreenerData.updated_at.desc()
    ).first()

    is_stale = False
    if latest and latest[0]:
        age_hours = (datetime.now(timezone.utc) - latest[0].replace(tzinfo=timezone.utc)).total_seconds() / 3600
        is_stale = age_hours > 24

    rows = db.query(models.ScreenerData).order_by(
        models.ScreenerData.market_cap.desc().nullslast()
    ).all()

    stocks = []
    for r in rows:
        stocks.append({
            "ticker":        r.ticker,
            "name":          r.name,
            "sector":        r.sector,
            "price":         r.price,
            "market_cap":    r.market_cap,
            "pe":            r.pe,
            "pb":            r.pb,
            "ps":            r.ps,
            "peg":           r.peg,
            "ev_ebitda":     r.ev_ebitda,
            "eps":           r.eps,
            "eps_growth1":   r.eps_growth1,
            "eps_growth5":   r.eps_growth5,
            "rev_growth":    r.rev_growth,
            "roe":           r.roe,
            "roa":           r.roa,
            "roic":          r.roic,
            "gross_margin":  r.gross_margin,
            "net_margin":    r.net_margin,
            "ebitda_margin": r.ebitda_margin,
            "div_yield":     r.div_yield,
            "debt_equity":   r.debt_equity,
            "current_ratio": r.current_ratio,
            "interest_cover":r.interest_cover,
            "beta":          r.beta,
            "week52_high":   r.week52_high,
            "week52_low":    r.week52_low,
            "pct_from_high": r.pct_from_high,
            "pct_from_low":  r.pct_from_low,
            "graham_iv":     r.graham_iv,
            "graham_upside": r.graham_upside,
        })

    return {
        "stocks":    stocks,
        "count":     len(stocks),
        "cached":    True,
        "refreshing": _refresh_running,
        "is_stale":  is_stale,
        "updated_at": latest[0].isoformat() if latest and latest[0] else None,
    }


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: models.User = Depends(auth.get_current_user)
):
    """Porneste un refresh complet al datelor screener in background."""
    global _refresh_running

    if _refresh_running:
        elapsed = round(time.time() - (_refresh_started_at or time.time()))
        return {
            "status": "already_running",
            "message": f"Refresh deja in curs ({elapsed}s). Asteapta finalizarea.",
            "elapsed_seconds": elapsed
        }

    background_tasks.add_task(do_refresh)
    return {
        "status": "started",
        "message": "Refresh pornit. Va dura 5-15 minute pentru 3000+ companii. Pagina se va actualiza automat."
    }


@router.get("/refresh/ping")
def refresh_ping():
    """Status public fara autentificare — pentru debugging."""
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except Exception as e:
        return {"error": str(e), "running": _refresh_running}

    return {
        "running":         _refresh_running,
        "elapsed_seconds": round(time.time() - _refresh_started_at) if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "status":          "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty"),
    }


@router.get("/refresh/status")
def refresh_status(
    current_user: models.User = Depends(auth.get_current_user)
):
    """Verifica statusul refresh-ului curent."""
    db_count = 0
    latest_updated = None
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        latest = db.query(models.ScreenerData.updated_at).order_by(
            models.ScreenerData.updated_at.desc()
        ).first()
        if latest and latest[0]:
            latest_updated = latest[0].isoformat()
        db.close()
    except: pass

    return {
        "running":          _refresh_running,
        "elapsed_seconds":  round(time.time() - _refresh_started_at) if _refresh_running and _refresh_started_at else None,
        "companies_in_db":  db_count,
        "last_updated":     latest_updated,
        "status_message":   "In curs de sincronizare..." if _refresh_running else (
                                f"{db_count} companii in DB" if db_count > 0 else "DB goala - apasa Refresh"
                            ),
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(
        r[0] for r in rows
        if r[0] and r[0] not in ("Unknown", "None", "")
    ))
    return {"sectors": sectors}




@router.post("/refresh/cron")
async def cron_refresh(
    background_tasks: BackgroundTasks,
    x_cron_secret: str = Header(default="", alias="X-Cron-Secret"),
):
    """
    Endpoint pentru Cloud Scheduler — nu necesita JWT.
    Securizat cu header X-Cron-Secret care trebuie sa coincida cu
    env var SCREENER_CRON_SECRET.
    """
    expected = os.getenv("SCREENER_CRON_SECRET", "")
    if not expected or x_cron_secret != expected:
        raise HTTPException(status_code=401, detail="Invalid cron secret")

    global _refresh_running
    if _refresh_running:
        elapsed = round(time.time() - (_refresh_started_at or time.time()))
        return {"status": "already_running", "elapsed_seconds": elapsed}

    background_tasks.add_task(do_refresh)
    logger.info("Cron refresh triggered by Cloud Scheduler")
    return {"status": "started", "triggered_by": "cron"}

# ─── SAVED SCREENERS CRUD ────────────────────────────────────

class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    screeners = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [
        {
            "id": s.id, "name": s.name,
            "filters": json.loads(s.filters) if s.filters else {},
            "columns": json.loads(s.columns) if s.columns else [],
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in screeners
    ]

@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = models.SavedScreener(
        user_id = current_user.id,
        name    = payload.name,
        filters = json.dumps(payload.filters),
        columns = json.dumps(payload.columns),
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
        raise HTTPException(status_code=404, detail="Screener negasit")
    db.delete(s)
    db.commit()
    return {"deleted": True}