"""
Screener Router — S&P 500 only
Data flow (toate bulk, fara apeluri per-ticker):
  1. Wikipedia (html.parser, fara lxml)  → S&P 500 tickers
  2. sf.load_companies() + sf.load_industries() merged pe IndustryId → Sector
  3. sf.load_shareprices(variant='latest')   → Price + Shares Outstanding
  4. sf.load_derived_shareprices(latest)     → P/Book (pb), P/Sales (ps), P/Earnings (pe), Dividend Yield
  5. sf.load_derived(variant='ttm')          → ROE, ROA, EPS, Current Ratio, D/E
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

def clean(val):
    """Return None for NaN/Inf, else return val as-is."""
    if val is None:
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


def f(val) -> Optional[float]:
    """Safe float conversion, returns None on failure or NaN/Inf."""
    if val is None:
        return None
    try:
        v = float(val)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except (TypeError, ValueError):
        return None


def pct(val) -> Optional[float]:
    """
    SimFin derived ratios are stored as decimals (0.15 = 15%).
    Convert to percentage points. If already > 1 assume already %.
    """
    v = f(val)
    if v is None:
        return None
    return v if abs(v) > 1 else v * 100


def first_col(df: pd.DataFrame, candidates: list) -> Optional[str]:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def latest_per_ticker(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """Keep only the most recent row per Ticker."""
    return (
        df.sort_values(date_col)
          .groupby("Ticker", sort=False)
          .last()
          .reset_index()
    )


# ─── S&P 500 TICKERS ─────────────────────────────────────────

def get_sp500_tickers() -> list:
    """
    Download current S&P 500 list from Wikipedia.
    Uses html.parser (Python built-in, no lxml needed).
    Falls back to a hardcoded top-50 list if network fails.
    """
    try:
        tables = pd.read_html(
            "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
            flavor="html.parser",   # ← no lxml required
        )
        df  = tables[0]
        col = "Symbol" if "Symbol" in df.columns else df.columns[0]
        tickers = (
            df[col]
            .astype(str)
            .str.replace(".", "-", regex=False)   # BRK.B → BRK-B
            .str.strip()
            .tolist()
        )
        tickers = [t for t in tickers if t and len(t) <= 10]
        print(f"[SCREENER] S&P 500 from Wikipedia: {len(tickers)} tickers", flush=True)
        return tickers
    except Exception as e:
        print(f"[SCREENER] Wikipedia failed ({e}), using hardcoded fallback", flush=True)
        return [
            "AAPL","MSFT","NVDA","AMZN","GOOGL","GOOG","META","TSLA","BRK-B","AVGO",
            "JPM","LLY","UNH","V","XOM","MA","COST","HD","PG","JNJ",
            "ABBV","BAC","MRK","ORCL","CVX","KO","WMT","CRM","NFLX","AMD",
            "TMO","ACN","ABT","DHR","ADBE","TXN","WFC","CMCSA","NEE","PM",
            "RTX","INTC","AMGN","HON","IBM","QCOM","GE","SPGI","CAT","LOW",
        ]


# ─── BULK DATA LOAD ──────────────────────────────────────────

def load_bulk_data(sp500_set: set) -> pd.DataFrame:
    sf.set_api_key(SIMFIN_KEY)
    sf.set_data_dir(SIMFIN_DATA_DIR)

    # ── 1. Companies → merge cu Industries pentru Sector ────
    # IMPORTANT: load_companies() NU are coloana Sector!
    # Sector vine din load_industries() merge pe IndustryId
    # (exact ca in Notebook 01)
    print("[SCREENER] Loading companies + industries...", flush=True)
    companies  = sf.load_companies(market="us").reset_index()
    industries = sf.load_industries().reset_index()

    print(f"[SCREENER] companies cols: {list(companies.columns)}", flush=True)
    print(f"[SCREENER] industries cols: {list(industries.columns)}", flush=True)

    companies = companies.merge(industries, on="IndustryId", how="left")
    companies = companies[companies["Ticker"].isin(sp500_set)].copy()

    # Normalize column names (SimFin poate returna 'Sector' sau 'sector')
    sector_col = first_col(companies, ["Sector", "sector", "GICS Sector"])
    name_col   = first_col(companies, ["Company Name", "name", "Name"])

    companies = companies[["Ticker"] +
                           ([name_col]   if name_col   else []) +
                           ([sector_col] if sector_col else [])].copy()
    if name_col   and name_col   != "name":   companies.rename(columns={name_col:   "name"},   inplace=True)
    if sector_col and sector_col != "sector": companies.rename(columns={sector_col: "sector"}, inplace=True)
    if "name"   not in companies.columns: companies["name"]   = companies["Ticker"]
    if "sector" not in companies.columns: companies["sector"] = "Unknown"

    print(f"[SCREENER] S&P 500 companies in SimFin: {len(companies)}", flush=True)

    # ── 2. Latest prices ─────────────────────────────────────
    print("[SCREENER] Loading latest prices...", flush=True)
    prices_raw = sf.load_shareprices(variant="latest", market="us", refresh_days=1).reset_index()
    prices_raw = prices_raw[prices_raw["Ticker"].isin(sp500_set)]
    date_col   = first_col(prices_raw, ["Date", "date"])
    if date_col:
        prices_raw = latest_per_ticker(prices_raw, date_col)

    price_col  = first_col(prices_raw, ["Adj. Close", "Close", "Last Closing Price"])
    shares_col = first_col(prices_raw, [
        "Shares Outstanding", "Common Shares Outstanding",
        "Shares (Basic)", "Shares (Diluted)",
    ])
    print(f"[SCREENER] Price col={price_col}, Shares col={shares_col}", flush=True)

    keep = ["Ticker"]
    if price_col:  keep.append(price_col)
    if shares_col: keep.append(shares_col)
    prices = prices_raw[keep].copy()
    if price_col:  prices.rename(columns={price_col:  "price"},  inplace=True)
    if shares_col: prices.rename(columns={shares_col: "shares"}, inplace=True)

    # ── 3. Price-derived ratios: P/B, P/S, P/E, Div Yield ───
    # SimFin load_derived_shareprices columns:
    #   "P/Book", "P/Sales", "P/Earnings", "P/Free Cash Flow", "Dividend Yield"
    print("[SCREENER] Loading P/B, P/S, P/E from derived_shareprices...", flush=True)
    price_ratios = pd.DataFrame()
    try:
        pr_raw = sf.load_derived_shareprices(variant="latest", market="us", refresh_days=1).reset_index()
        pr_raw = pr_raw[pr_raw["Ticker"].isin(sp500_set)]
        date_col_pr = first_col(pr_raw, ["Date", "date"])
        if date_col_pr:
            pr_raw = latest_per_ticker(pr_raw, date_col_pr)

        pr_map = {
            "P/Book":         "pb",
            "P/Sales":        "ps",
            "P/Earnings":     "pe",
            "Dividend Yield": "div_yield",
        }
        keep_pr = ["Ticker"] + [c for c in pr_map if c in pr_raw.columns]
        price_ratios = pr_raw[keep_pr].rename(columns=pr_map)
        found = [v for k, v in pr_map.items() if k in pr_raw.columns]
        print(f"[SCREENER] Price ratios found: {found} ({len(price_ratios)} rows)", flush=True)
    except Exception as e:
        print(f"[SCREENER] load_derived_shareprices failed: {e}", flush=True)

    # ── 4. Fundamental derived ratios: ROE, ROA, EPS, etc. ──
    # SimFin load_derived columns (variant=ttm):
    #   "Return on Equity", "Return on Assets", "Current Ratio",
    #   "Liabilities to Equity Ratio", "Earnings Per Share, Diluted",
    #   "Earnings Per Share, Basic", "Net Profit Margin", "Gross Profit Margin"
    print("[SCREENER] Loading ROE, ROA, EPS from derived (TTM)...", flush=True)
    fund_ratios = pd.DataFrame()
    try:
        fr_raw = sf.load_derived(variant="ttm", market="us", refresh_days=1).reset_index()
        fr_raw = fr_raw[fr_raw["Ticker"].isin(sp500_set)]
        date_col_fr = first_col(fr_raw, ["Report Date", "Publish Date", "Date"])
        if date_col_fr:
            fr_raw = latest_per_ticker(fr_raw, date_col_fr)

        fr_map = {
            "Return on Equity":            "roe",
            "Return on Assets":            "roa",
            "Current Ratio":               "current_ratio",
            "Liabilities to Equity Ratio": "debt_equity",
            "Earnings Per Share, Diluted": "eps",
            "Earnings Per Share, Basic":   "eps_basic",
        }
        keep_fr = ["Ticker"] + [c for c in fr_map if c in fr_raw.columns]
        fund_ratios = fr_raw[keep_fr].rename(columns=fr_map)
        fund_ratios = fund_ratios.loc[:, ~fund_ratios.columns.duplicated()]

        # Prefer diluted EPS, fallback to basic
        if "eps" not in fund_ratios.columns and "eps_basic" in fund_ratios.columns:
            fund_ratios.rename(columns={"eps_basic": "eps"}, inplace=True)
        elif "eps_basic" in fund_ratios.columns:
            fund_ratios.drop(columns=["eps_basic"], inplace=True)

        found = [v for k, v in fr_map.items() if k in fr_raw.columns and v != "eps_basic"]
        print(f"[SCREENER] Fund ratios found: {found} ({len(fund_ratios)} rows)", flush=True)
    except Exception as e:
        print(f"[SCREENER] load_derived (fund) failed: {e}", flush=True)

    # ── 5. Merge ─────────────────────────────────────────────
    df = companies.copy()
    df = df.merge(prices,       on="Ticker", how="left")
    if not price_ratios.empty:
        df = df.merge(price_ratios, on="Ticker", how="left")
    if not fund_ratios.empty:
        df = df.merge(fund_ratios,  on="Ticker", how="left")

    print(f"[SCREENER] Final df: {len(df)} rows | cols: {list(df.columns)}", flush=True)
    return df


# ─── BUILD DB ROWS ───────────────────────────────────────────

def build_rows(df: pd.DataFrame, sp500_set: set) -> list:
    rows = []
    for _, row in df.iterrows():
        ticker = row.get("Ticker")
        if not ticker or ticker not in sp500_set:
            continue

        price = f(row.get("price"))
        if not price or price <= 0:
            continue

        # Market cap
        shares = f(row.get("shares"))
        mktcap = None
        if shares and shares > 0:
            # SimFin shares can be in millions or thousands depending on variant
            if   shares < 10_000:       shares *= 1_000_000  # stored in millions
            elif shares < 500_000_000:  shares *= 1_000       # stored in thousands
            mktcap = price * shares

        # Valuation — sanity bounds
        def ratio(key, lo=0.001, hi=2000):
            v = f(row.get(key))
            if v is None or v < lo or v > hi:
                return None
            return v

        pb = ratio("pb", lo=0.01, hi=500)
        ps = ratio("ps", lo=0.01, hi=500)
        pe = ratio("pe", lo=0.01, hi=2000)

        # Dividend yield
        div_raw = f(row.get("div_yield"))
        div_yield = None
        if div_raw is not None and div_raw >= 0:
            # SimFin may store as decimal (0.025) or % (2.5)
            div_yield = div_raw if div_raw >= 1 else div_raw * 100
            if div_yield > 25:
                div_yield = None

        # Fundamental ratios stored as decimals → convert to %
        roe = pct(f(row.get("roe")))
        roa = pct(f(row.get("roa")))

        debt_equity   = f(row.get("debt_equity"))
        current_ratio = f(row.get("current_ratio"))
        if current_ratio and current_ratio <= 0:
            current_ratio = None

        eps = f(row.get("eps"))

        rows.append({
            "ticker":        ticker,
            "name":          str(row.get("name") or ticker),
            "sector":        str(row.get("sector") or "Unknown"),
            "price":         clean(price),
            "market_cap":    clean(mktcap),
            "pe":            clean(pe),
            "pb":            clean(pb),
            "ps":            clean(ps),
            "eps":           clean(eps),
            "roe":           clean(roe),
            "roa":           clean(roa),
            "debt_equity":   clean(debt_equity),
            "current_ratio": clean(current_ratio),
            "div_yield":     clean(div_yield),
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

def upsert_rows(db: Session, rows: list):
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
        # Step 1: S&P 500 tickers
        sp500_tickers = await asyncio.to_thread(get_sp500_tickers)
        sp500_set     = set(sp500_tickers)

        # Step 2: Bulk SimFin load
        df = await asyncio.to_thread(load_bulk_data, sp500_set)

        # Step 3: Build rows
        rows = build_rows(df, sp500_set)
        print(f"[SCREENER] Valid rows to save: {len(rows)}", flush=True)

        if not rows:
            print("[SCREENER] WARNING: 0 rows — aborting save", flush=True)
            return

        # Step 4: Save to DB
        db = SessionLocal()
        try:
            upsert_rows(db, rows)
        finally:
            db.close()

        # Coverage report
        total = len(rows)
        def cov(key):
            n = sum(1 for r in rows if r[key] is not None)
            return f"{n}/{total} ({n*100//total if total else 0}%)"

        elapsed = int(time.time() - _refresh_started_at)
        print(
            f"[SCREENER] DONE in {elapsed}s | "
            f"PE={cov('pe')} | PB={cov('pb')} | PS={cov('ps')} | "
            f"ROE={cov('roe')} | ROA={cov('roa')} | EPS={cov('eps')} | "
            f"DIV={cov('div_yield')}",
            flush=True,
        )

    except Exception as e:
        logger.error(f"[SCREENER] ERROR: {e}", exc_info=True)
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

    # Auto-start refresh if DB is empty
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
    """Trigger a background data refresh. Admin only recommended."""
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    """Poll this endpoint to track refresh progress."""
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except Exception:
        pass

    elapsed = None
    if _refresh_running and _refresh_started_at:
        elapsed = int(time.time() - _refresh_started_at)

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