"""
Screener Router — S&P 500 only, ratios via SimFin bulk load
Uses:
  sf.load_derived_shareprices(variant='latest') → P/Book, P/Sales, P/Earnings, Dividend Yield
  sf.load_derived(variant='ttm')               → ROE, ROA, margins, EPS, Current Ratio, D/E
  sf.load_shareprices(variant='latest')         → price, shares outstanding
  sf.load_companies()                           → name, sector
  Wikipedia                                     → S&P 500 ticker list
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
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

SIMFIN_KEY      = os.getenv("SIMFIN_API_KEY", "")
SIMFIN_DATA_DIR = "/tmp/simfin_data"

_refresh_running    = False
_refresh_started_at: Optional[float] = None


# ─── HELPERS ─────────────────────────────────────────────────

def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


def to_float(val) -> Optional[float]:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def pct(val: Optional[float]) -> Optional[float]:
    """SimFin derived returns decimals (0.15 = 15%). Normalise to percentage points."""
    if val is None:
        return None
    return val if abs(val) > 1 else val * 100


def first_col(df: pd.DataFrame, candidates: list) -> Optional[str]:
    for c in candidates:
        if c in df.columns:
            return c
    return None


# ─── S&P 500 TICKERS ─────────────────────────────────────────

def get_sp500_tickers() -> list:
    try:
        tables = pd.read_html(
            "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
            flavor="lxml",
        )
        df  = tables[0]
        col = "Symbol" if "Symbol" in df.columns else df.columns[0]
        tickers = (
            df[col]
            .astype(str)
            .str.replace(".", "-", regex=False)
            .str.strip()
            .tolist()
        )
        tickers = [t for t in tickers if t and len(t) <= 10]
        print(f"[SCREENER] S&P 500 from Wikipedia: {len(tickers)} tickers", flush=True)
        return tickers
    except Exception as e:
        print(f"[SCREENER] Wikipedia failed ({e}), using fallback", flush=True)
        return [
            "AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","BRK-B","AVGO","JPM",
            "LLY","UNH","V","XOM","MA","COST","HD","PG","JNJ","ABBV",
            "BAC","MRK","ORCL","CVX","KO","WMT","CRM","NFLX","AMD","TMO",
        ]


# ─── BULK SIMFIN LOAD ────────────────────────────────────────

def load_sp500_data(sp500_set: set) -> pd.DataFrame:
    sf.set_api_key(SIMFIN_KEY)
    sf.set_data_dir(SIMFIN_DATA_DIR)

    # 1. Company names & sectors
    print("[SCREENER] Loading companies...", flush=True)
    companies = sf.load_companies(market="us").reset_index()
    companies = companies[companies["Ticker"].isin(sp500_set)][
        ["Ticker", "Company Name", "Sector"]
    ].copy()
    companies.rename(columns={"Company Name": "name", "Sector": "sector"}, inplace=True)
    print(f"[SCREENER] Companies in SimFin matching S&P 500: {len(companies)}", flush=True)

    # 2. Latest prices + shares outstanding
    print("[SCREENER] Loading latest prices...", flush=True)
    prices_raw = sf.load_shareprices(variant="latest", market="us", refresh_days=1).reset_index()
    prices_raw = prices_raw[prices_raw["Ticker"].isin(sp500_set)]
    prices_raw = prices_raw.sort_values("Date").groupby("Ticker").last().reset_index()

    price_col  = first_col(prices_raw, ["Adj. Close", "Close", "Last Closing Price"])
    shares_col = first_col(prices_raw, [
        "Shares Outstanding", "Common Shares Outstanding",
        "Shares (Basic)", "Shares (Diluted)",
    ])

    keep = ["Ticker"]
    if price_col:  keep.append(price_col)
    if shares_col: keep.append(shares_col)
    prices = prices_raw[keep].copy()
    if price_col:  prices.rename(columns={price_col:  "price"},  inplace=True)
    if shares_col: prices.rename(columns={shares_col: "shares"}, inplace=True)
    print(f"[SCREENER] Prices: {len(prices)} rows (price={price_col}, shares={shares_col})", flush=True)

    # 3. Price-derived ratios: P/Book, P/Sales, P/Earnings, Dividend Yield
    # SimFin column names in load_derived_shareprices:
    #   "P/Book", "P/Sales", "P/Earnings", "P/Free Cash Flow", "Dividend Yield"
    print("[SCREENER] Loading price ratios (P/B, P/S, P/E)...", flush=True)
    price_ratios = pd.DataFrame()
    try:
        pr = sf.load_derived_shareprices(variant="latest", market="us", refresh_days=1).reset_index()
        pr = pr[pr["Ticker"].isin(sp500_set)]
        pr = pr.sort_values("Date").groupby("Ticker").last().reset_index()

        pr_map = {
            "P/Book":         "pb",
            "P/Sales":        "ps",
            "P/Earnings":     "pe",
            "Dividend Yield": "div_yield",
        }
        keep = ["Ticker"] + [c for c in pr_map if c in pr.columns]
        price_ratios = pr[keep].rename(columns=pr_map)
        found = [v for k, v in pr_map.items() if k in pr.columns]
        print(f"[SCREENER] Price ratios found: {found}", flush=True)
    except Exception as e:
        print(f"[SCREENER] load_derived_shareprices failed: {e}", flush=True)

    # 4. Fundamental derived ratios (TTM)
    # SimFin column names in load_derived:
    #   "Return on Equity", "Return on Assets", "Current Ratio",
    #   "Liabilities to Equity Ratio", "Earnings Per Share, Diluted",
    #   "Earnings Per Share, Basic", "Net Profit Margin", "Gross Profit Margin"
    print("[SCREENER] Loading fundamental ratios (ROE, ROA, EPS)...", flush=True)
    fund_ratios = pd.DataFrame()
    try:
        fr = sf.load_derived(variant="ttm", market="us", refresh_days=1).reset_index()
        fr = fr[fr["Ticker"].isin(sp500_set)]
        date_col = first_col(fr, ["Report Date", "Publish Date"])
        if date_col:
            fr = fr.sort_values(date_col).groupby("Ticker").last().reset_index()

        fr_map = {
            "Return on Equity":             "roe",
            "Return on Assets":             "roa",
            "Current Ratio":                "current_ratio",
            "Liabilities to Equity Ratio":  "debt_equity",
            "Earnings Per Share, Diluted":  "eps",
            "Earnings Per Share, Basic":    "eps_basic",
            "Net Profit Margin":            "net_margin",
            "Gross Profit Margin":          "gross_margin",
        }
        keep = ["Ticker"] + [c for c in fr_map if c in fr.columns]
        fund_ratios = fr[keep].rename(columns=fr_map)
        # Prefer diluted EPS; if diluted not present, use basic
        if "eps" not in fund_ratios.columns and "eps_basic" in fund_ratios.columns:
            fund_ratios.rename(columns={"eps_basic": "eps"}, inplace=True)
        elif "eps_basic" in fund_ratios.columns:
            fund_ratios.drop(columns=["eps_basic"], inplace=True)
        fund_ratios = fund_ratios.loc[:, ~fund_ratios.columns.duplicated()]
        found = [v for k, v in fr_map.items() if k in fr.columns]
        print(f"[SCREENER] Fundamental ratios found: {found}", flush=True)
    except Exception as e:
        print(f"[SCREENER] load_derived failed: {e}", flush=True)

    # 5. Merge all
    df = companies.copy()
    df = df.merge(prices, on="Ticker", how="left")
    if not price_ratios.empty:
        df = df.merge(price_ratios, on="Ticker", how="left")
    if not fund_ratios.empty:
        df = df.merge(fund_ratios,  on="Ticker", how="left")

    print(f"[SCREENER] Merged: {len(df)} rows | columns: {list(df.columns)}", flush=True)
    return df


# ─── BUILD DB ROWS ───────────────────────────────────────────

def build_rows(df: pd.DataFrame, sp500_set: set) -> list:
    rows = []
    for _, row in df.iterrows():
        ticker = row.get("Ticker")
        if not ticker or ticker not in sp500_set:
            continue

        price = to_float(row.get("price"))
        if not price or price <= 0:
            continue

        # Market cap — SimFin shares_outstanding is in raw or thousands
        shares = to_float(row.get("shares"))
        mktcap = None
        if shares and shares > 0:
            if shares < 100_000:          # stored in millions → convert
                shares *= 1_000_000
            elif shares < 500_000_000:    # stored in thousands → convert
                shares *= 1_000
            mktcap = price * shares

        def ratio(key, lo=None, hi=None):
            v = to_float(row.get(key))
            if v is None:
                return None
            if lo is not None and v < lo:
                return None
            if hi is not None and v > hi:
                return None
            return v

        pb = ratio("pb", lo=0.01, hi=500)
        ps = ratio("ps", lo=0.01, hi=500)
        pe = ratio("pe", lo=0.01, hi=2000)

        # Dividend yield — SimFin may return as decimal or percentage
        div_raw = to_float(row.get("div_yield"))
        div_yield = None
        if div_raw is not None and div_raw >= 0:
            div_yield = div_raw if div_raw > 1 else div_raw * 100
            if div_yield > 30:
                div_yield = None

        # Fundamental ratios come as decimals → %
        roe          = pct(to_float(row.get("roe")))
        roa          = pct(to_float(row.get("roa")))
        net_margin   = pct(to_float(row.get("net_margin")))
        gross_margin = pct(to_float(row.get("gross_margin")))

        debt_equity   = to_float(row.get("debt_equity"))
        current_ratio = ratio("current_ratio", lo=0.01)
        eps           = to_float(row.get("eps"))

        rows.append({
            "ticker":        ticker,
            "name":          str(row.get("name") or ticker),
            "sector":        str(row.get("sector") or "Unknown"),
            "price":         clean_value(price),
            "market_cap":    clean_value(mktcap),
            "pe":            clean_value(pe),
            "pb":            clean_value(pb),
            "ps":            clean_value(ps),
            "eps":           clean_value(eps),
            "roe":           clean_value(roe),
            "roa":           clean_value(roa),
            "debt_equity":   clean_value(debt_equity),
            "current_ratio": clean_value(current_ratio),
            "div_yield":     clean_value(div_yield),
            "beta":          None,
            "week52_high":   None,
            "week52_low":    None,
            "pct_from_high": None,
            "pct_from_low":  None,
            "graham_iv":     None,
            "graham_upside": None,
        })

    return rows


# ─── DB UPSERT ───────────────────────────────────────────────

def upsert_screener_rows(db: Session, rows: list):
    if not rows:
        return
    db.query(models.ScreenerData).delete()
    db.commit()
    stmt = pg_insert(models.ScreenerData).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["ticker"],
        set_={c.name: c for c in stmt.excluded if c.name not in ("id", "ticker")},
    )
    db.execute(stmt)
    db.commit()


# ─── MAIN REFRESH ────────────────────────────────────────────

async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running    = True
    _refresh_started_at = time.time()
    print(f"[SCREENER] START {datetime.now(timezone.utc).isoformat()}", flush=True)

    try:
        sp500_tickers = await asyncio.to_thread(get_sp500_tickers)
        sp500_set     = set(sp500_tickers)

        df   = await asyncio.to_thread(load_sp500_data, sp500_set)
        rows = build_rows(df, sp500_set)
        print(f"[SCREENER] Valid rows: {len(rows)}", flush=True)

        db = SessionLocal()
        try:
            upsert_screener_rows(db, rows)
        finally:
            db.close()

        total = len(rows)
        def cov(key):
            n = sum(1 for r in rows if r[key] is not None)
            return f"{n}/{total} ({n*100//total if total else 0}%)"

        print(
            f"[SCREENER] COVERAGE — "
            f"PE={cov('pe')} | PB={cov('pb')} | PS={cov('ps')} | "
            f"ROE={cov('roe')} | ROA={cov('roa')} | EPS={cov('eps')} | "
            f"DIV={cov('div_yield')}",
            flush=True,
        )

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {e}", flush=True)
    finally:
        _refresh_running    = False
        _refresh_started_at = None


# ─── OPTIONAL AUTH ───────────────────────────────────────────

from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> Optional[models.User]:
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except Exception:
        return None


# ─── ENDPOINTS ───────────────────────────────────────────────

@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    count  = db.query(models.ScreenerData).count()
    latest = (
        db.query(models.ScreenerData.updated_at)
        .order_by(models.ScreenerData.updated_at.desc())
        .first()
    )

    if count == 0 and not _refresh_running:
        if background_tasks:
            background_tasks.add_task(do_refresh)
        return {
            "stocks": [], "count": 0, "cached": False,
            "refreshing": True, "message": "Loading S&P 500 data...",
        }

    db_rows = (
        db.query(models.ScreenerData)
        .order_by(models.ScreenerData.market_cap.desc().nullslast())
        .all()
    )

    stocks = [
        {
            "ticker":        r.ticker,
            "name":          r.name,
            "sector":        r.sector,
            "price":         r.price,
            "market_cap":    r.market_cap,
            "pe":            r.pe,
            "pb":            r.pb,
            "ps":            r.ps,
            "eps":           r.eps,
            "roe":           r.roe,
            "roa":           r.roa,
            "debt_equity":   r.debt_equity,
            "current_ratio": r.current_ratio,
            "div_yield":     r.div_yield,
        }
        for r in db_rows
    ]

    return {
        "stocks":     stocks,
        "count":      len(stocks),
        "cached":     True,
        "refreshing": _refresh_running,
        "updated_at": latest[0].isoformat() if latest and latest[0] else None,
    }


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: Optional[models.User] = Depends(get_optional_user),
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
    except Exception:
        pass

    elapsed = int(time.time() - _refresh_started_at) if (_refresh_running and _refresh_started_at) else None

    return {
        "running":         _refresh_running,
        "companies_in_db": db_count,
        "elapsed_seconds": elapsed,
        "status": "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty"),
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user),
):
    db_rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(
        set(r[0] for r in db_rows if r[0] and r[0] not in ("Unknown", "None", ""))
    )
    return {"sectors": sectors}


# ─── SAVED SCREENERS ─────────────────────────────────────────

class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list


@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    rows = (
        db.query(models.SavedScreener)
        .filter(models.SavedScreener.user_id == current_user.id)
        .order_by(models.SavedScreener.created_at.desc())
        .all()
    )
    return [
        {
            "id":         s.id,
            "name":       s.name,
            "filters":    json.loads(s.filters)  if s.filters  else {},
            "columns":    json.loads(s.columns)  if s.columns  else [],
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in rows
    ]


@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    s = models.SavedScreener(
        user_id=current_user.id,
        name=payload.name,
        filters=json.dumps(payload.filters),
        columns=json.dumps(payload.columns),
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}


@router.delete("/saved/{screener_id}")
def delete_screener(
    screener_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    s = (
        db.query(models.SavedScreener)
        .filter(
            models.SavedScreener.id == screener_id,
            models.SavedScreener.user_id == current_user.id,
        )
        .first()
    )
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}