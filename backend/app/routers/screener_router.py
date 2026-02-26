"""
Screener Router — DB-backed, SimFin bulk fetch, 3000+ companii US

Flow:
  GET /screener/stocks   → citeste din DB (instant)
  POST /screener/refresh → declanseaza background refresh
                           1. SimFin /companies/list (toate companiile US)
                           2. SimFin /companies/ratios/compact batch-uri de 50
                           3. Finnhub /quote pentru preturi live
                           4. Upsert in PostgreSQL

DB se populeaza automat la primul request daca e goala.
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
SIMFIN_BASE  = "https://prod.simfin.com/api/v3"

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

# ─── RATE LIMITED FINNHUB ────────────────────────────────────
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

# ─── SIMFIN API ──────────────────────────────────────────────
_sf_sem  = asyncio.Semaphore(10)
_sf_last = 0.0

async def sf_get(client: httpx.AsyncClient, path: str, params: dict) -> dict | list:
    global _sf_last
    # SimFin v3 foloseste Authorization header, NU query param
    headers = {"Authorization": f"api-key {SIMFIN_KEY}"} if SIMFIN_KEY else {}
    async with _sf_sem:
        now = time.monotonic()
        wait = 0.05 - (now - _sf_last)
        if wait > 0: await asyncio.sleep(wait)
        _sf_last = time.monotonic()
        try:
            r = await client.get(f"{SIMFIN_BASE}{path}", params=params, headers=headers, timeout=25)
            if r.status_code == 200:
                return r.json()
            msg = f"SimFin {path} status {r.status_code}: {r.text[:150]}"
            logger.warning(msg)
            print(f"[SCREENER] {msg}", flush=True)
            # Returneaza dict cu error ca sa putem detecta
            try: return r.json()
            except: return {"error": f"status_{r.status_code}"}
        except Exception as e:
            msg = f"SimFin {path} exception: {type(e).__name__}: {e}"
            logger.error(msg)
            print(f"[SCREENER] {msg}", flush=True)
    return {}

# ─── SIMFIN: GET ALL US COMPANIES ────────────────────────────
# ─── S&P 500 FALLBACK (503 companii hardcodate) ──────────────
import json as _json
import httpx as _httpx

SP500_FALLBACK = None  # lazy loaded din GitHub

async def _load_sp500_fallback() -> List[dict]:
    """Fallback: S&P 500 din GitHub dataset (503 companii)."""
    global SP500_FALLBACK
    if SP500_FALLBACK:
        return SP500_FALLBACK
    try:
        async with _httpx.AsyncClient(timeout=15) as c:
            r = await c.get(
                "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
            )
        if r.status_code != 200:
            return []
        SECTOR_TR = {
            "Information Technology": "Technology", "Health Care": "Healthcare",
            "Consumer Discretionary": "Consumer Cyclical", "Consumer Staples": "Consumer Defensive",
            "Financials": "Financials", "Industrials": "Industrials", "Energy": "Energy",
            "Real Estate": "Real Estate", "Materials": "Basic Materials",
            "Communication Services": "Communication Services", "Utilities": "Utilities",
        }
        import csv, io
        reader = csv.DictReader(io.StringIO(r.text))
        companies = []
        for row in reader:
            t = row["Symbol"].strip().replace(".", "-")
            n = row["Security"].strip()
            s = SECTOR_TR.get(row["GICS Sector"].strip(), row["GICS Sector"].strip())
            companies.append({"ticker": t, "name": n, "sector": s})
        SP500_FALLBACK = companies
        print(f"[SCREENER] S&P 500 fallback loaded: {len(companies)} companies", flush=True)
        return companies
    except Exception as e:
        print(f"[SCREENER] S&P 500 fallback failed: {e}", flush=True)
        return []


async def sf_get_all_companies() -> List[dict]:
    """Returneaza lista de companii US din SimFin cu timeout strict + fallback S&P500."""
    print("[SCREENER] Calling SimFin /companies/list...", flush=True)
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            headers={"Authorization": f"api-key {SIMFIN_KEY}"} if SIMFIN_KEY else {}
        ) as client:
            data = await sf_get(client, "/companies/list", {"market": "us"})
    except Exception as e:
        print(f"[SCREENER] SimFin companies/list FAILED: {e} — using S&P 500 fallback", flush=True)
        return await _load_sp500_fallback()

    companies = []
    if isinstance(data, list):
        for c in data:
            t = c.get("ticker") or c.get("Ticker")
            n = c.get("companyName") or c.get("Company Name") or c.get("name") or t
            if t and 1 <= len(t) <= 6:
                companies.append({"ticker": t, "name": n or t})
    elif isinstance(data, dict) and "data" in data:
        cols = data.get("columns", [])
        for row in data.get("data", []):
            d = dict(zip(cols, row))
            t = d.get("Ticker") or d.get("ticker")
            n = d.get("Company Name") or d.get("companyName") or t
            if t and 1 <= len(t) <= 6:
                companies.append({"ticker": t, "name": n or t})
    elif isinstance(data, dict) and "error" in data:
        print(f"[SCREENER] SimFin error: {data['error']} — using S&P 500 fallback", flush=True)
        return await _load_sp500_fallback()

    if not companies:
        print("[SCREENER] SimFin returned 0 companies — using S&P 500 fallback", flush=True)
        return await _load_sp500_fallback()

    print(f"[SCREENER] SimFin returned {len(companies)} companies", flush=True)
    logger.info(f"SimFin returned {len(companies)} US companies")
    return companies

# ─── SIMFIN: GET RATIOS BATCH ─────────────────────────────────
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

async def sf_get_ratios_batch(client: httpx.AsyncClient, tickers: List[str]) -> dict:
    """Fetch derived ratios + statements TTM pentru un batch. Returneaza {ticker: metrics_dict}."""
    ticker_str = ",".join(tickers)

    # /companies/statements cu statements=derived returneaza P/E, P/B, ROE etc.
    data = await sf_get(client, "/companies/statements/compact", {
        "ticker": ticker_str,
        "statements": "derived",
        "period": "ttm",
    })

    result = {}
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict): continue
            t = item.get("ticker") or item.get("Ticker")
            stmts = item.get("statements", [])
            if not t or not stmts:
                continue
            # Ia cel mai recent statement
            latest_stmt = stmts[-1] if stmts else {}
            cols = latest_stmt.get("columns", [])
            rows = latest_stmt.get("data", [])
            if cols and rows:
                result[t] = dict(zip(cols, rows[-1]))
    return result

# ─── SIMFIN: GET PRICES BATCH ────────────────────────────────
async def sf_get_prices_batch(client: httpx.AsyncClient, tickers: List[str]) -> dict:
    """Fetch share prices din SimFin."""
    ticker_str = ",".join(tickers)
    data = await sf_get(client, "/companies/prices/compact", {
        "ticker": ticker_str,
        "start": "2025-01-01",   # limiteaza la date recente - mai rapid
        "columns": "Date,Close",
    })
    result = {}
    if isinstance(data, list):
        for item in data:
            t = item.get("ticker") or item.get("Ticker")
            cols = item.get("columns", [])
            rows = item.get("data", [])
            if t and cols and rows:
                d = dict(zip(cols, rows[-1]))
                price = safe(d.get("Close") or d.get("close") or d.get("Last"))
                if price and price > 0:
                    result[t] = price
    return result

# ─── BUILD SCREENER ROW FROM SIMFIN DATA ─────────────────────
def build_row(ticker: str, name: str, ratios: dict, price: Optional[float]) -> Optional[dict]:
    """Construieste un dict cu toate metricele pentru un ticker.
    Salveaza randul chiar si fara pret — pretul va fi adaugat ulterior de Finnhub.
    """
    # Necesita macar un ratio valid pentru a fi util
    if not ratios:
        return None

    def r(*keys):
        for k in keys:
            v = safe(ratios.get(k))
            if v is not None: return v
        return None

    # Mapare chei SimFin /companies/statements?statements=derived
    # Ref: https://simfin.readme.io/reference/companies-statements
    pe         = r("priceToEarningsRatioTTM", "P/E", "PE Ratio")
    pb         = r("priceToBookRatioQuarterly", "P/B", "PB Ratio")
    ps         = r("priceToSalesRatioTTM", "P/S", "PS Ratio")
    ev_ebitda  = r("enterpriseValueToEBITDATTM", "EV/EBITDA")
    eps        = r("earningsPerShareTTM", "EPS", "Earnings Per Share")
    rev_growth = pct(r("revenueGrowthYoYTTM", "Revenue Growth (YoY)", "Revenue Growth"))
    eps_g1     = pct(r("epsGrowthYoYTTM", "EPS Growth (YoY)", "EPS Growth"))
    eps_g5     = pct(r("epsGrowthAvg5Years", "EPS Growth (5Y)"))
    roe        = pct(r("returnOnEquityTTM", "Return on Equity", "ROE"))
    roa        = pct(r("returnOnAssetsTTM", "Return on Assets", "ROA"))
    roic       = pct(r("returnOnInvestedCapitalTTM", "Return on Invested Capital", "ROIC"))
    gross_m    = pct(r("grossMarginTTM", "Gross Margin", "Gross Profit Margin"))
    net_m      = pct(r("netProfitMarginTTM", "Net Profit Margin", "Net Margin"))
    ebitda_m   = pct(r("ebitdaMarginTTM", "EBITDA Margin"))
    div_yield  = r("dividendYieldIndicatedAnnual", "Dividend Yield", "Dividend Yield (%)")
    if div_yield and abs(div_yield) <= 1:
        div_yield = round(div_yield * 100, 3)
    debt_eq    = r("debtToEquityRatioQuarterly", "Debt/Equity Ratio", "Debt to Equity Ratio")
    cur_ratio  = r("currentRatioQuarterly", "Current Ratio")
    int_cover  = r("interestCoverageRatioTTM", "Interest Coverage Ratio")
    market_cap = r("marketCapitalization", "Market Capitalization", "Market Cap")
    beta       = r("beta", "Beta")
    w52h       = r("fiftyTwoWeekHigh", "52 Week High", "52W High")
    w52l       = r("fiftyTwoWeekLow", "52 Week Low", "52W Low")

    # PEG
    peg = None
    if pe and eps_g5 and eps_g5 > 0:
        peg = round(pe / eps_g5, 3)

    # Graham IV: EPS * (8.5 + 2g) * 4.4 / 4.5
    graham_iv = graham_upside = None
    if eps and eps_g5 is not None and eps > 0:
        g = max(0, min(eps_g5, 50))
        iv = eps * (8.5 + 2 * g) * (4.4 / 4.5)
        if iv > 0:
            graham_iv     = round(iv, 2)
            graham_upside = round((iv - price) / price * 100, 2)

    pct_from_high = round((price / w52h - 1) * 100, 2) if w52h and w52h > 0 else None
    pct_from_low  = round((price / w52l - 1) * 100, 2) if w52l and w52l > 0 else None

    sector_raw = ratios.get("Sector") or ratios.get("sector") or "Unknown"
    sector     = SECTOR_NORMALIZE.get(sector_raw, sector_raw)

    return {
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
        "graham_iv": graham_iv, "graham_upside": cap_val(graham_upside, -100, 5000),
    }

# ─── UPSERT INTO DB ──────────────────────────────────────────
def upsert_screener_rows(db: Session, rows: List[dict]):
    """
    Bulk upsert folosind INSERT ... ON CONFLICT DO UPDATE (PostgreSQL).
    Mult mai rapid decat SELECT + UPDATE per row.
    """
    if not rows:
        return

    now = datetime.now(timezone.utc)

    # Coloanele disponibile pe model (exclude id, updated_at)
    model_cols = {
        c.key for c in models.ScreenerData.__table__.columns
        if c.key not in ("id",)
    }

    stmt = pg_insert(models.ScreenerData.__table__)

    values = []
    for row in rows:
        val = {k: v for k, v in row.items() if k in model_cols}
        val["updated_at"] = now
        values.append(val)

    # ON CONFLICT (ticker) DO UPDATE SET toate coloanele
    update_cols = {
        col: stmt.excluded[col]
        for col in model_cols
        if col != "ticker"
    }

    stmt = stmt.on_conflict_do_update(
        index_elements=["ticker"],
        set_=update_cols
    )

    db.execute(stmt, values)
    db.commit()

# ─── BACKGROUND REFRESH ──────────────────────────────────────
async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running = True
    _refresh_started_at = time.time()
    t0 = time.time()
    # Print merge direct in stdout/stderr — vizibil in Cloud Run logs
    print(f"[SCREENER] Refresh STARTED at {datetime.now(timezone.utc).isoformat()}", flush=True)
    logger.info("Screener refresh started")

    def elapsed(): return f"{time.time()-t0:.0f}s"

    try:
        # ── STEP 1: Companii US din SimFin (1 call) ──
        print(f"[SCREENER] Step 1: Fetching companies list from SimFin...", flush=True)
        companies = await sf_get_all_companies()
        if not companies:
            logger.error("No companies from SimFin")
            return
        tickers_map = {c["ticker"]: c["name"] for c in companies}
        tickers = list(tickers_map.keys())
        logger.info(f"[{elapsed()}] {len(tickers)} companies from SimFin")
        print(f"[SCREENER] {len(tickers)} companies found | {elapsed()}", flush=True)

        # ── STEP 2: Incearca BULK fara ticker (SimFin Start suporta) ──
        all_ratios = {}
        all_prices = {}

        async with httpx.AsyncClient(timeout=90) as client:
            bulk_r, bulk_p = await asyncio.gather(
                sf_get(client, "/companies/statements/compact", {"market": "us", "statements": "derived", "period": "ttm"}),
                sf_get(client, "/companies/prices/compact", {"market": "us", "start": "2025-01-01", "columns": "Date,Close"}),
                return_exceptions=True
            )

        # Proceseaza bulk ratios daca a mers
        if isinstance(bulk_r, list) and len(bulk_r) > 10:
            for item in bulk_r:
                t = item.get("ticker") or item.get("Ticker")
                cols = item.get("columns", [])
                rows = item.get("data", [])
                if t and cols and rows:
                    all_ratios[t] = dict(zip(cols, rows[-1]))
            logger.info(f"[{elapsed()}] BULK ratios OK: {len(all_ratios)} companies")
            print(f"[SCREENER] BULK ratios OK: {len(all_ratios)} | {elapsed()}", flush=True)
        else:
            logger.info(f"[{elapsed()}] Bulk ratios not available, using batch mode")
            print(f"[SCREENER] Bulk ratios not available, falling back to batch | {elapsed()}", flush=True)

        # Proceseaza bulk prices daca a mers
        if isinstance(bulk_p, list) and len(bulk_p) > 10:
            for item in bulk_p:
                t = item.get("ticker") or item.get("Ticker")
                cols = item.get("columns", [])
                rows = item.get("data", [])
                if t and cols and rows:
                    d = dict(zip(cols, rows[-1]))
                    p = safe(d.get("Close") or d.get("close") or d.get("Last Close"))
                    if p and p > 0:
                        all_prices[t] = p
            logger.info(f"[{elapsed()}] BULK prices OK: {len(all_prices)} companies")
            print(f"[SCREENER] BULK prices OK: {len(all_prices)} | {elapsed()}", flush=True)
        else:
            logger.info(f"[{elapsed()}] Bulk prices not available, using batch mode")

        # ── STEP 3: Fallback batch daca bulk n-a mers ──
        BATCH = 500
        CONC  = 10
        sem   = asyncio.Semaphore(CONC)

        async def fetch_r(client, batch):
            async with sem: return await sf_get_ratios_batch(client, batch)

        async def fetch_p(client, batch):
            async with sem: return await sf_get_prices_batch(client, batch)

        batches = [tickers[i:i+BATCH] for i in range(0, len(tickers), BATCH)]

        # Ratios batch daca nu am din bulk
        if not all_ratios:
            async with httpx.AsyncClient(timeout=90) as client:
                results = await asyncio.gather(
                    *[fetch_r(client, b) for b in batches],
                    return_exceptions=True
                )
            for res in results:
                if isinstance(res, dict): all_ratios.update(res)
            logger.info(f"[{elapsed()}] Batch ratios: {len(all_ratios)} companies")

        # Prices batch daca nu am din bulk
        if not all_prices:
            async with httpx.AsyncClient(timeout=90) as client:
                results = await asyncio.gather(
                    *[fetch_p(client, b) for b in batches],
                    return_exceptions=True
                )
            for res in results:
                if isinstance(res, dict): all_prices.update(res)
            logger.info(f"[{elapsed()}] Batch prices: {len(all_prices)} companies")

        # ── STEP 4: Finnhub DOAR pentru cei cu ratios dar fara pret ──
        # Limitam la max 500 pentru a nu depasi 2min
        missing = [t for t in all_ratios if t not in all_prices][:500]
        if missing:
            logger.info(f"[{elapsed()}] Finnhub fallback for {len(missing)} tickers")
            # Paralel masiv — semaphore 30, fara sleep intre
            fh_sem = asyncio.Semaphore(30)
            async def fh_one(client, ticker):
                async with fh_sem:
                    q = await fh_get(client, "/quote", {"symbol": ticker})
                    p = safe(q.get("c")) if isinstance(q, dict) else None
                    return (ticker, p)

            async with httpx.AsyncClient(timeout=20) as client:
                fh_results = await asyncio.gather(
                    *[fh_one(client, t) for t in missing],
                    return_exceptions=True
                )
            for res in fh_results:
                if isinstance(res, tuple) and res[1] and res[1] > 0:
                    all_prices[res[0]] = res[1]
            logger.info(f"[{elapsed()}] After Finnhub: {len(all_prices)} prices total")
            print(f"[SCREENER] After Finnhub fallback: {len(all_prices)} prices | {elapsed()}", flush=True)

        # ── STEP 5: Upsert in DB ──
        db = SessionLocal()
        try:
            rows_batch = []
            total_saved = 0
            for ticker, ratios in all_ratios.items():
                price = all_prices.get(ticker)
                name  = tickers_map.get(ticker, ticker)
                row   = build_row(ticker, name, ratios, price)
                if row:
                    rows_batch.append(row)
                    if len(rows_batch) >= 500:
                        upsert_screener_rows(db, rows_batch)
                        total_saved += len(rows_batch)
                        rows_batch = []
            if rows_batch:
                upsert_screener_rows(db, rows_batch)
                total_saved += len(rows_batch)
            logger.info(f"[{elapsed()}] DONE: {total_saved} companies saved")
            print(f"[SCREENER] DONE: {total_saved} companies saved in DB | {elapsed()}", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {e}", flush=True)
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