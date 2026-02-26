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

# S&P 500 tickers (503 companii) — actualizat Q1 2025
SP500_TICKERS = [
    "MMM","AOS","ABT","ABBV","ACN","ADBE","AMD","AES","AFL","A","APD","ABNB","AKAM",
    "ALB","ARE","ALGN","ALLE","LNT","ALL","GOOGL","GOOG","MO","AMZN","AMCR","AEE",
    "AAL","AEP","AXP","AIG","AMT","AWK","AMP","AME","AMGN","APH","ADI","ANSS","AON",
    "APA","AAPL","AMAT","APTV","ACGL","ADM","ANET","AJG","AIZ","T","ATO","ADSK",
    "ADP","AZO","AVB","AVY","AXON","BKR","BALL","BAC","BK","BBWI","BAX","BDX","BBY",
    "BIO","BIIB","BLK","BX","BA","BSX","BMY","AVGO","BR","BRO","BLDR","BG","CDNS",
    "CPT","CPB","COF","CAH","KMX","CCL","CARR","CAT","CBOE","CBRE","CDW","CE","COR",
    "CNC","CF","CRL","SCHW","CHTR","CVX","CMG","CB","CHD","CI","CINF","CTAS","CSCO",
    "C","CFG","CLX","CME","CMS","KO","CTSH","CL","CMCSA","CAG","COP","ED","STZ",
    "CEG","COO","CPRT","GLW","CPAY","CTVA","COST","CTRA","CCI","CSX","CMI","CVS",
    "DHR","DRI","DVA","DE","DELL","DAL","DVN","DXCM","FANG","DLR","DFS","DG","DLTR",
    "D","DPZ","DOV","DOW","DHI","DTE","DUK","DD","EMN","ETN","EBAY","ECL","EIX","EW",
    "EA","ELV","LLY","EMR","ENPH","ETR","EOG","EPAM","EQT","EFX","EQIX","EQR","ESS",
    "EL","ETSY","EG","ES","EXC","EXPE","EXPD","EXR","XOM","FFIV","FDS","FICO","FAST",
    "FRT","FDX","FIS","FITB","FSLR","FE","FI","FMC","F","FTNT","FTV","FOXA","FOX",
    "BEN","FCX","GRMN","IT","GE","GEHC","GEV","GEN","GNRC","GD","GIS","GM","GPC",
    "GILD","GS","HAL","HIG","HAS","HCA","HSIC","HSY","HES","HPE","HLT","HOLX","HD",
    "HON","HRL","HST","HWM","HPQ","HUBB","HUM","HBAN","HII","IBM","IEX","IDXX","ITW",
    "INCY","IR","PODD","INTC","ICE","IFF","IP","IPG","INTU","ISRG","IVZ","INVH","IQV",
    "IRM","JKHY","J","JBL","K","KVUE","KDP","KEY","KEYS","KMB","KIM","KMI","KLAC",
    "KHC","KR","LHX","LH","LRCX","LW","LVS","LDOS","LEN","LIN","LYV","LKQ","LMT",
    "L","LOW","LULU","LYB","MTB","MRO","MPC","MKTX","MAR","MMC","MLM","MAS","MA",
    "MTCH","MKC","MCD","MCK","MDT","MRK","META","MET","MTD","MGM","MCHP","MU","MSFT",
    "MAA","MRNA","MHK","MOH","TAP","MDLZ","MPWR","MNST","MCO","MS","MOS","MSI","MSCI",
    "NDAQ","NTAP","NFLX","NEM","NWSA","NWS","NEE","NKE","NI","NDSN","NSC","NTRS",
    "NOC","NCLH","NRG","NUE","NVDA","NVR","NXPI","ORLY","OXY","ODFL","OMC","ON",
    "OKE","ORCL","OTIS","PCAR","PKG","PLTR","PANW","PARA","PH","PAYX","PAYC","PYPL",
    "PNR","PEP","PFE","PCG","PM","PSX","PNW","PNC","POOL","PPG","PPL","PFG","PG",
    "PGR","PLD","PRU","PEG","PTC","PSA","PHM","PWR","QCOM","DGX","RL","RJF","RTX",
    "O","REG","REGN","RF","RSG","RMD","ROK","ROL","ROP","ROST","RCL","SPGI","CRM",
    "SBAC","SLB","STX","SRE","NOW","SHW","SPG","SWKS","SJM","SNA","SOLV","SO","LUV",
    "SWK","SBUX","STT","STLD","STE","SYK","SYF","SNPS","SYY","TMUS","TROW","TTWO",
    "TPR","TRGP","TGT","TEL","TDY","TFX","TER","TSLA","TMO","TJX","TSCO","TT","TDG",
    "TRV","TRMB","TFC","TYL","TSN","USB","UBER","UDR","ULTA","UNP","UAL","UPS","URI",
    "UNH","UHS","VLO","VTR","VRSN","VRSK","VZ","VTRS","VLTO","V","VST","VFC","VICI",
    "VRTX","VIAV","VMC","WRB","GWW","WAB","WBA","WMT","DIS","WBD","WM","WAT","WEC",
    "WELL","WST","WDC","WHR","WRK","WY","WYNN","XEL","XYL","YUM","ZBRA","ZBH","ZTS",
]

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

def _load_simfin_data() -> tuple:
    """Bulk download: companies + shareprices (ambele disponibile pe Start plan)."""
    _setup_simfin()
    print("[SCREENER] Downloading SimFin bulk data...", flush=True)
    RD = 1
    companies = sf.load_companies(market='us', refresh_days=RD)
    print(f"[SCREENER] Companies: {len(companies)}", flush=True)
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=RD)
    print(f"[SCREENER] Prices: {len(prices)} rows", flush=True)
    return companies, prices

async def _fetch_fundamentals_batch(client: httpx.AsyncClient, tickers: list, sem: asyncio.Semaphore) -> dict:
    """Fetch derived FY pentru un batch de tickers. Returneaza {ticker: {col: val}}."""
    async with sem:
        headers = {"Authorization": f"api-key {os.getenv('SIMFIN_API_KEY','')}"}
        try:
            r = await client.get(
                "https://prod.simfin.com/api/v3/companies/statements/compact",
                params={"ticker": ",".join(tickers), "statements": "derived", "period": "FY"},
                headers=headers,
                timeout=30,
            )
            if r.status_code == 429:
                await asyncio.sleep(5)
                return {}
            if r.status_code != 200:
                print(f"[SCREENER] batch {r.status_code}: {r.text[:120]}", flush=True)
                return {}
            data = r.json()
        except Exception as e:
            print(f"[SCREENER] batch exception: {type(e).__name__}: {e}", flush=True)
            return {}

    result = {}
    if not isinstance(data, list):
        print(f"[SCREENER] batch unexpected type: {type(data)}, val: {str(data)[:100]}", flush=True)
        return result
    
    for item in data:
        if not isinstance(item, dict):
            continue
        t = item.get("ticker") or item.get("Ticker")
        if not t:
            continue
        stmts = item.get("statements", [])
        if not stmts:
            continue
        # statements e o lista de dicts cu keys: statement, columns, data
        for stmt in stmts:
            if not isinstance(stmt, dict):
                continue
            cols = stmt.get("columns", [])
            rows = stmt.get("data", [])
            if cols and rows:
                result[t] = dict(zip(cols, rows[-1]))
                break  # primul statement valid e de ajuns
    return result


async def _fetch_all_fundamentals(_unused: list) -> dict:
    """
    Fetch fundamentals DOAR pentru S&P 500 (~503 tickers) via v3 API.
    - 1 ticker per request (Start plan limita)
    - 10 concurrent (conservativ, evita quota burnout)
    - ~503 requests / 10 = ~60s
    """
    tickers = SP500_TICKERS
    sem     = asyncio.Semaphore(10)
    print(f"[SCREENER] Fetching fundamentals for {len(tickers)} S&P 500 tickers...", flush=True)

    all_data: dict = {}
    errors = 0
    async with httpx.AsyncClient(timeout=30) as client:
        results = await asyncio.gather(
            *[_fetch_fundamentals_batch(client, [t], sem) for t in tickers],
            return_exceptions=True,
        )
    for i, res in enumerate(results):
        if isinstance(res, Exception):
            errors += 1
        elif isinstance(res, dict):
            all_data.update(res)

    print(f"[SCREENER] Fundamentals: {len(all_data)}/{len(tickers)} ok, {errors} errors", flush=True)
    return all_data


def _build_screener_rows(companies, prices, fundamentals: dict) -> list:
    """Construieste rows DOAR pentru S&P 500. Pret din bulk, fundamentale din v3 API."""
    rows = []

    def get_latest(df):
        if df is None: return None
        if isinstance(df.index, pd.MultiIndex):
            return df.groupby(level=0).last()
        return df

    px = get_latest(prices)
    # Doar S&P 500 — date de calitate garantata
    all_tickers = set(SP500_TICKERS)

    for ticker in all_tickers:
        try:
            name = ticker
            sector = "Unknown"
            if ticker in companies.index:
                c = companies.loc[ticker]
                name   = str(c.get('Company Name', ticker) or ticker)
                sector = str(c.get('Sector', 'Unknown') or 'Unknown')
                sector = SECTOR_NORMALIZE.get(sector, sector)

            price = w52h = w52l = None
            if ticker in px.index:
                row_px = px.loc[ticker]
                price = safe(row_px.get('Last Closing Price') or row_px.get('Close') or row_px.get('Adj. Close'))
                w52h  = safe(row_px.get('Highest Price') or row_px.get('52 Week High'))
                w52l  = safe(row_px.get('Lowest Price')  or row_px.get('52 Week Low'))

            fd = fundamentals.get(ticker, {})

            def g(*keys):
                for k in keys:
                    v = safe(fd.get(k))
                    if v is not None: return v
                return None

            pe        = g('P/E', 'Price to Earnings Ratio')
            pb        = g('Price to Book Value', 'P/B')
            ps        = g('P/Sales', 'Price to Sales Ratio')
            ev_ebitda = g('EV/EBITDA')
            eps       = g('Earnings Per Share, Basic', 'Earnings Per Share, Diluted')
            market_cap= g('Market-Cap', 'Market Capitalization')
            roe       = pct(g('Return on Equity'))
            roa       = pct(g('Return on Assets'))
            roic      = pct(g('Return on Inv. Capital', 'ROIC'))
            gross_m   = pct(g('Gross Profit Margin'))
            net_m     = pct(g('Net Profit Margin'))
            ebitda_m  = pct(g('EBITDA Margin', 'Operating Margin'))
            div_yield = g('Dividend Yield')
            if div_yield and abs(div_yield) <= 1:
                div_yield = round(div_yield * 100, 3)
            debt_eq   = g('Liabilities to Equity Ratio', 'Debt Ratio')
            cur_ratio = g('Current Ratio')
            int_cover = g('Interest Coverage')
            beta      = g('Beta')
            rev_growth= pct(g('Sales Growth YOY', 'Sales Growth'))
            eps_g1    = pct(g('Earnings Growth YOY', 'Earnings Growth'))

            peg = None
            if pe and eps_g1 and eps_g1 > 0:
                peg = round(pe / eps_g1, 3)

            graham_iv = graham_upside = None
            if eps and eps > 0 and price:
                g_growth = max(0, min(eps_g1 or 5, 50))
                iv = eps * (8.5 + 2 * g_growth) * (4.4 / 4.5)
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
                "eps_growth5": None,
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
            logger.debug(f"Row error {ticker}: {e}")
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
        loop = asyncio.get_event_loop()

        # Step 1: Bulk download companies + shareprices
        print("[SCREENER] Step 1: SimFin bulk download...", flush=True)
        companies, prices = await loop.run_in_executor(None, _load_simfin_data)
        print(f"[SCREENER] Bulk complete | {elapsed()}", flush=True)

        # Step 2: v3 API fundamentals in batches paralele
        print("[SCREENER] Step 2: Fetching fundamentals via v3 API...", flush=True)
        fundamentals = await _fetch_all_fundamentals([])  # SP500_TICKERS folosit intern
        print(f"[SCREENER] Fundamentals complete | {elapsed()}", flush=True)

        # Step 3: Build rows
        print("[SCREENER] Step 3: Building rows...", flush=True)
        from functools import partial as _partial
        build_fn = _partial(_build_screener_rows, companies, prices, fundamentals)
        rows = await loop.run_in_executor(None, build_fn)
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

    # Auto-trigger refresh daca DB e goala sau datele sunt mai vechi de 24h
    latest = db.query(models.ScreenerData.updated_at).order_by(
        models.ScreenerData.updated_at.desc()
    ).first()

    age_hours = 999
    if latest and latest[0]:
        age_hours = (datetime.now(timezone.utc) - latest[0].replace(tzinfo=timezone.utc)).total_seconds() / 3600

    is_stale = age_hours > 24
    should_refresh = (count == 0 or is_stale) and not _refresh_running

    if count == 0 and should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)
        return {
            "stocks": [],
            "count": 0,
            "cached": False,
            "refreshing": True,
            "message": "Baza de date e goala. Refresh pornit automat in background (~2-3 min)."
        }

    # Daca datele sunt stale, refresh in background dar returneaza datele vechi imediat
    if should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)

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



@router.get("/prices-live")
async def get_live_prices(
    tickers: str,  # comma-separated: "AAPL,MSFT,NVDA"
    current_user: models.User = Depends(auth.get_current_user)
):
    """
    Returneaza preturile live din Finnhub pentru o lista de tickers.
    Apelat de frontend la fiecare page load pentru a overlay preturile din DB.
    Max 50 tickers per request (rate limit Finnhub free: 60/min).
    """
    FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()][:50]

    prices = {}
    async with httpx.AsyncClient(timeout=10) as client:
        tasks = [
            client.get(
                "https://finnhub.io/api/v1/quote",
                params={"symbol": t, "token": FINNHUB_KEY},
            )
            for t in ticker_list
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    for ticker, res in zip(ticker_list, results):
        if isinstance(res, Exception):
            continue
        if res.status_code == 200:
            data = res.json()
            c = data.get("c")  # current price
            pc = data.get("pc")  # previous close
            if c and c > 0:
                prices[ticker] = {
                    "price": round(c, 2),
                    "change_pct": round((c - pc) / pc * 100, 2) if pc and pc > 0 else None,
                    "prev_close": round(pc, 2) if pc else None,
                }

    return {"prices": prices, "count": len(prices)}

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




@router.get("/debug/simfin")
async def debug_simfin():
    """Testeaza ce endpoints SimFin sunt disponibile pe planul curent."""
    import httpx as _httpx
    KEY = os.getenv("SIMFIN_API_KEY", "")
    BASE = "https://prod.simfin.com/api/v3"
    BULK = "https://prod.simfin.com/api/bulk-download/s3"
    headers = {"Authorization": f"api-key {KEY}"}
    results = {}

    async with _httpx.AsyncClient(timeout=15) as client:
        # Test v3 API endpoints cu parametri diferiti
        tests = [
            ("v3_prices", f"{BASE}/companies/prices/compact",
             {"ticker": "AAPL", "start": "2025-01-01"}),
            ("v3_stmt_FY", f"{BASE}/companies/statements/compact",
             {"ticker": "AAPL", "statements": "derived", "period": "FY"}),
            ("v3_stmt_TTM", f"{BASE}/companies/statements/compact",
             {"ticker": "AAPL", "statements": "derived", "period": "TTM"}),
            ("v3_stmt_Q4", f"{BASE}/companies/statements/compact",
             {"ticker": "AAPL", "statements": "derived", "period": "Q4"}),
            ("bulk_companies", BULK, {"dataset": "companies", "market": "us"}),
            ("bulk_derived_annual", BULK, {"dataset": "derived", "variant": "annual", "market": "us"}),
            ("bulk_derived_sp", BULK, {"dataset": "derived-shareprices", "variant": "latest", "market": "us"}),
            ("bulk_shareprices", BULK, {"dataset": "shareprices", "variant": "latest", "market": "us"}),
        ]
        for name, url, params in tests:
            try:
                r = await client.get(url, params=params, headers=headers)
                body = r.text[:120]
                # Daca e 200 si e JSON, arata primele coloane
                if r.status_code == 200:
                    try:
                        data = r.json()
                        if isinstance(data, list) and data:
                            item = data[0]
                            cols = item.get("columns", list(item.keys())[:5]) if isinstance(item, dict) else []
                            body = f"OK rows={len(data)} cols={cols[:8]}"
                        else:
                            body = f"OK size={len(r.content)//1024}KB"
                    except: body = f"OK size={len(r.content)//1024}KB"
                results[name] = {"status": r.status_code, "info": body}
            except Exception as e:
                results[name] = {"status": "error", "info": str(e)[:80]}

    return results


@router.get("/debug/simfin-structure")
async def debug_simfin_structure():
    """Arata structura exacta a raspunsului v3 statements pentru AAPL."""
    import httpx as _httpx
    KEY = os.getenv("SIMFIN_API_KEY", "")
    headers = {"Authorization": f"api-key {KEY}"}

    async with _httpx.AsyncClient(timeout=15) as client:
        r = await client.get(
            "https://prod.simfin.com/api/v3/companies/statements/compact",
            params={"ticker": "AAPL", "statements": "derived", "period": "FY"},
            headers=headers,
        )
        if r.status_code != 200:
            return {"status": r.status_code, "body": r.text[:500]}
        
        data = r.json()
        
        # Arata structura completa pentru primul item
        if isinstance(data, list) and data:
            item = data[0]
            result = {
                "top_level_keys": list(item.keys()) if isinstance(item, dict) else type(data).__name__,
                "raw_first_item": str(item)[:2000],
            }
            # Cauta recursive unde sunt datele numerice
            if isinstance(item, dict):
                for k, v in item.items():
                    if isinstance(v, list) and v:
                        result[f"key_{k}_type"] = str(type(v[0]))
                        result[f"key_{k}_first"] = str(v[0])[:300]
            return result
        return {"data_type": str(type(data)), "raw": str(data)[:500]}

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