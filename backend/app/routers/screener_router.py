from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
import httpx
import asyncio
import os
import time
import math
import json
from typing import Optional, List

import models
import auth
from database import get_db

router = APIRouter(prefix="/screener", tags=["Screener"])

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
SIMFIN_KEY   = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
SIMFIN_BASE  = "https://backend.simfin.com/api/v3"

# ─── SECTOR MAP (fallback hardcodat) ─────────────────────────
SECTOR_MAP = {
    "AAPL":"Technology","MSFT":"Technology","NVDA":"Technology","GOOGL":"Technology",
    "META":"Technology","AMZN":"Consumer Cyclical","TSLA":"Consumer Cyclical",
    "AVGO":"Technology","ORCL":"Technology","ADBE":"Technology","CRM":"Technology",
    "QCOM":"Technology","TXN":"Technology","AMAT":"Technology","MU":"Technology",
    "INTC":"Technology","AMD":"Technology","LRCX":"Technology","KLAC":"Technology",
    "MRVL":"Technology","NOW":"Technology","SNOW":"Technology","PANW":"Technology",
    "CRWD":"Technology","FTNT":"Technology","CDNS":"Technology","SNPS":"Technology",
    "ANSS":"Technology","MPWR":"Technology","ENPH":"Technology","SHOP":"Technology",
    "DDOG":"Technology","ZS":"Technology","OKTA":"Technology","NET":"Technology",
    "MDB":"Technology","TEAM":"Technology","HUBS":"Technology","WDAY":"Technology",
    "VEEV":"Technology","SPLK":"Technology","ZM":"Technology","DOCU":"Technology",
    "BRK-B":"Financials","JPM":"Financials","V":"Financials","MA":"Financials",
    "BAC":"Financials","WFC":"Financials","GS":"Financials","MS":"Financials",
    "AXP":"Financials","BLK":"Financials","SPGI":"Financials","MCO":"Financials",
    "ICE":"Financials","CME":"Financials","COF":"Financials","USB":"Financials",
    "PNC":"Financials","TFC":"Financials","SCHW":"Financials","CB":"Financials",
    "MMC":"Financials","AON":"Financials","MET":"Financials","PRU":"Financials",
    "AFL":"Financials","ALL":"Financials","TRV":"Financials","PGR":"Financials",
    "LLY":"Healthcare","UNH":"Healthcare","JNJ":"Healthcare","ABBV":"Healthcare",
    "MRK":"Healthcare","TMO":"Healthcare","ABT":"Healthcare","DHR":"Healthcare",
    "BMY":"Healthcare","AMGN":"Healthcare","GILD":"Healthcare","ISRG":"Healthcare",
    "SYK":"Healthcare","BSX":"Healthcare","MDT":"Healthcare","ELV":"Healthcare",
    "CVS":"Healthcare","CI":"Healthcare","HUM":"Healthcare","MRNA":"Healthcare",
    "REGN":"Healthcare","VRTX":"Healthcare","BIIB":"Healthcare","ILMN":"Healthcare",
    "WMT":"Consumer Defensive","COST":"Consumer Defensive","PG":"Consumer Defensive",
    "KO":"Consumer Defensive","PEP":"Consumer Defensive","GIS":"Consumer Defensive",
    "MKC":"Consumer Defensive","CLX":"Consumer Defensive","CL":"Consumer Defensive",
    "KMB":"Consumer Defensive","MDLZ":"Consumer Defensive","STZ":"Consumer Defensive",
    "MCD":"Consumer Cyclical","SBUX":"Consumer Cyclical","NKE":"Consumer Cyclical",
    "TGT":"Consumer Cyclical","HD":"Consumer Cyclical","LOW":"Consumer Cyclical",
    "TJX":"Consumer Cyclical","ROST":"Consumer Cyclical","ORLY":"Consumer Cyclical",
    "AZO":"Consumer Cyclical","YUM":"Consumer Cyclical","CMG":"Consumer Cyclical",
    "XOM":"Energy","CVX":"Energy","COP":"Energy","EOG":"Energy","SLB":"Energy",
    "MPC":"Energy","VLO":"Energy","PSX":"Energy","OXY":"Energy","DVN":"Energy",
    "HAL":"Energy","KMI":"Energy","WMB":"Energy","OKE":"Energy","LNG":"Energy",
    "CAT":"Industrials","DE":"Industrials","HON":"Industrials","UPS":"Industrials",
    "FDX":"Industrials","RTX":"Industrials","LMT":"Industrials","GD":"Industrials",
    "NOC":"Industrials","BA":"Industrials","GE":"Industrials","MMM":"Industrials",
    "EMR":"Industrials","ETN":"Industrials","PH":"Industrials","UNP":"Industrials",
    "CSX":"Industrials","NSC":"Industrials","FAST":"Industrials","GWW":"Industrials",
    "NFLX":"Communication Services","DIS":"Communication Services",
    "CMCSA":"Communication Services","T":"Communication Services",
    "VZ":"Communication Services","TMUS":"Communication Services",
    "EA":"Communication Services","TTWO":"Communication Services",
    "AMT":"Real Estate","PLD":"Real Estate","CCI":"Real Estate",
    "EQIX":"Real Estate","PSA":"Real Estate","O":"Real Estate",
    "SPG":"Real Estate","WELL":"Real Estate","DLR":"Real Estate",
    "NEE":"Utilities","DUK":"Utilities","SO":"Utilities","D":"Utilities",
    "AEP":"Utilities","EXC":"Utilities","SRE":"Utilities","XEL":"Utilities",
    "LIN":"Basic Materials","APD":"Basic Materials","SHW":"Basic Materials",
    "FCX":"Basic Materials","NEM":"Basic Materials","NUE":"Basic Materials",
    "STLD":"Basic Materials","ALB":"Basic Materials","PPG":"Basic Materials",
}

# ─── CACHE ───────────────────────────────────────────────────
_cache: dict = {}
CACHE_TTL = 12 * 3600  # 12h


def cache_get(key):
    e = _cache.get(key)
    return e["data"] if e and time.time() - e["ts"] < CACHE_TTL else None


def cache_set(key, data):
    _cache[key] = {"ts": time.time(), "data": data}


# ─── HELPERS ─────────────────────────────────────────────────
def safe(val, mult=1.0):
    if val is None: return None
    try:
        f = float(val) * mult
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
    except: return None


def pct(val):
    """Normalizeaza la procente: daca |val| <= 10 e zecimala, altfel e deja procent."""
    if val is None: return None
    v = safe(val)
    if v is None: return None
    return round(v * 100, 2) if abs(v) <= 10 else round(v, 2)


# ─── RATE LIMITED FINNHUB ────────────────────────────────────
_fh_sem  = asyncio.Semaphore(5)
_fh_last = 0.0


async def fh_get(client, path, params, retries=2):
    global _fh_last
    params["token"] = FINNHUB_KEY
    for attempt in range(retries):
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


# ─── SIMFIN: GET ALL US COMPANIES ────────────────────────────
async def get_simfin_universe() -> List[dict]:
    """Returneaza lista de companii US din SimFin."""
    cached = cache_get("simfin_universe")
    if cached: return cached

    if not SIMFIN_KEY: return []

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"{SIMFIN_BASE}/companies/list",
                params={"api-key": SIMFIN_KEY},
                timeout=20
            )
            if r.status_code != 200: return []
            data = r.json()

            companies = []
            if isinstance(data, list):
                for c in data:
                    t = c.get("ticker") or c.get("Ticker")
                    n = c.get("companyName") or c.get("Company Name") or c.get("name") or t
                    if t and len(t) <= 5:  # filtra tickere prea lungi (ADR-uri, warrants)
                        companies.append({"ticker": t, "name": n or t})
            elif isinstance(data, dict) and "data" in data:
                cols = data.get("columns", [])
                for row in data.get("data", []):
                    d = dict(zip(cols, row))
                    t = d.get("Ticker") or d.get("ticker")
                    n = d.get("Company Name") or d.get("companyName") or t
                    if t and len(t) <= 5:
                        companies.append({"ticker": t, "name": n or t})

            cache_set("simfin_universe", companies)
            return companies
    except:
        return []


# ─── SIMFIN: GET RATIOS FOR A TICKER ─────────────────────────
_sf_sem  = asyncio.Semaphore(10)
_sf_last = 0.0


async def sf_get_ratios(client, ticker):
    global _sf_last
    if not SIMFIN_KEY: return {}
    async with _sf_sem:
        now = time.monotonic()
        wait = 0.05 - (now - _sf_last)
        if wait > 0: await asyncio.sleep(wait)
        _sf_last = time.monotonic()
        try:
            r = await client.get(
                f"{SIMFIN_BASE}/companies/ratios/compact",
                params={"ticker": ticker, "api-key": SIMFIN_KEY},
                timeout=8
            )
            if r.status_code != 200: return {}
            data = r.json()
            if isinstance(data, list) and len(data) > 0:
                item = data[0]
                cols = item.get("columns", [])
                rows = item.get("data", [])
                if cols and rows:
                    return dict(zip(cols, rows[-1]))
        except: pass
        return {}


# ─── FETCH ONE TICKER ────────────────────────────────────────
async def fetch_ticker(client, ticker, name_hint=""):
    try:
        # Parallel: Finnhub metric + quote + SimFin ratios
        fh_metric, fh_quote, sf_ratios = await asyncio.gather(
            fh_get(client, "/stock/metric", {"symbol": ticker, "metric": "all"}),
            fh_get(client, "/quote",         {"symbol": ticker}),
            sf_get_ratios(client, ticker),
            return_exceptions=True
        )

        if isinstance(fh_quote, Exception): fh_quote = {}
        if isinstance(fh_metric, Exception): fh_metric = {}
        if isinstance(sf_ratios, Exception): sf_ratios = {}

        price = safe(fh_quote.get("c")) if isinstance(fh_quote, dict) else None
        if not price or price == 0:
            return None

        m = fh_metric.get("metric", {}) if isinstance(fh_metric, dict) else {}

        def fh(*keys):
            for k in keys:
                v = safe(m.get(k))
                if v is not None: return v
            return None

        def sf(*keys):
            for k in keys:
                v = safe(sf_ratios.get(k)) if isinstance(sf_ratios, dict) else None
                if v is not None: return v
            return None

        # --- Metrici de baza ---
        pe         = sf("P/E") or fh("peBasicExclExtraTTM", "peTTM")
        pb         = sf("P/B") or fh("pbQuarterly", "pbAnnual")
        ps         = sf("P/S") or fh("psTTM")
        eps        = fh("epsBasicExclExtraItemsTTM", "epsNormalizedAnnual")
        rev_growth = pct(sf("Revenue Growth (YoY)") or fh("revenueGrowthTTMYoy"))
        eps_g5     = pct(sf("EPS Growth (5Y)") or fh("epsGrowth5Y"))
        eps_g1     = pct(fh("epsGrowthTTMYoy"))
        roe        = pct(sf("Return on Equity") or fh("roeTTM"))
        roa        = pct(sf("Return on Assets") or fh("roaTTM"))
        div_yield  = fh("dividendYieldIndicatedAnnual")
        week52_hi  = fh("52WeekHigh")
        week52_lo  = fh("52WeekLow")
        beta       = fh("beta")
        gross_margin = pct(sf("Gross Margin") or fh("grossMarginTTM"))
        net_margin   = pct(sf("Net Profit Margin") or fh("netProfitMarginTTM"))
        debt_equity  = sf("Debt/Equity Ratio") or fh("totalDebt/totalEquityQuarterly")
        current_ratio = sf("Current Ratio") or fh("currentRatioQuarterly")
        market_cap    = safe(fh_quote.get("mc")) or fh("marketCapitalization")

        # 52W distance
        pct_from_high = round((price / week52_hi - 1) * 100, 2) if week52_hi and week52_hi > 0 else None
        pct_from_low  = round((price / week52_lo - 1) * 100, 2) if week52_lo and week52_lo > 0 else None

        # PEG
        peg = None
        if pe and eps_g5 and eps_g5 > 0:
            peg = round(pe / eps_g5, 3)

        # Graham IV
        graham_iv = graham_upside = None
        bond_yield = 4.5
        if eps and eps_g5 is not None:
            g = max(0, min(eps_g5, 50))
            iv = eps * (8.5 + 2 * g) * (4.4 / bond_yield)
            if iv > 0:
                graham_iv     = round(iv, 2)
                graham_upside = round((iv - price) / price * 100, 2)

        sector = SECTOR_MAP.get(ticker, "Unknown")
        name   = name_hint or ticker

        return {
            "ticker": ticker, "name": name, "sector": sector, "price": price,
            "market_cap": market_cap,
            "pe": pe, "pb": pb, "ps": ps, "peg": peg,
            "eps": eps, "eps_growth5": eps_g5, "eps_growth1": eps_g1,
            "rev_growth": rev_growth, "roe": roe, "roa": roa,
            "gross_margin": gross_margin, "net_margin": net_margin,
            "div_yield": div_yield,
            "debt_equity": debt_equity, "current_ratio": current_ratio,
            "beta": beta,
            "week52_high": week52_hi, "week52_low": week52_lo,
            "pct_from_high": pct_from_high, "pct_from_low": pct_from_low,
            "graham_iv": graham_iv, "graham_upside": graham_upside,
        }
    except:
        return None


async def fetch_all(tickers_with_names: List[dict]) -> List[dict]:
    async with httpx.AsyncClient() as client:
        tasks = [
            fetch_ticker(client, t["ticker"], t.get("name", ""))
            for t in tickers_with_names
        ]
        raw = await asyncio.gather(*tasks, return_exceptions=True)
    results = [r for r in raw if isinstance(r, dict) and r is not None]
    results.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)
    return results


# ─── SCREENER ENDPOINTS ──────────────────────────────────────

@router.get("/stocks")
async def get_screener_stocks(
    refresh: bool = Query(default=False),
    current_user: models.User = Depends(auth.get_current_user)
):
    cache_key = "screener_all_us_v3"

    if not refresh:
        cached = cache_get(cache_key)
        if cached:
            return {"stocks": cached, "cached": True, "count": len(cached)}

    # Ia universul de companii - SimFin pentru tot, fallback hardcoded
    universe = await get_simfin_universe()
    if not universe:
        # Fallback la hardcoded map
        universe = [{"ticker": t, "name": t} for t in SECTOR_MAP.keys()]
    else:
        # Filtreaza la cele cu sector cunoscut SAU adauga toate cele din SimFin
        # Adauga si cele hardcoded care nu sunt in SimFin
        sf_tickers = {c["ticker"] for c in universe}
        for t in SECTOR_MAP:
            if t not in sf_tickers:
                universe.append({"ticker": t, "name": t})

    stocks = await fetch_all(universe)
    cache_set(cache_key, stocks)
    return {"stocks": stocks, "cached": False, "count": len(stocks)}


@router.get("/sectors")
async def get_sectors(
    current_user: models.User = Depends(auth.get_current_user)
):
    cached = cache_get("screener_all_us_v3")
    if cached:
        sectors = sorted(set(
            s["sector"] for s in cached
            if s.get("sector") and s["sector"] != "Unknown"
        ))
        return {"sectors": sectors}
    return {"sectors": sorted(set(SECTOR_MAP.values()))}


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
            "id": s.id,
            "name": s.name,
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
    screener = models.SavedScreener(
        user_id = current_user.id,
        name    = payload.name,
        filters = json.dumps(payload.filters),
        columns = json.dumps(payload.columns),
    )
    db.add(screener)
    db.commit()
    db.refresh(screener)
    return {"id": screener.id, "name": screener.name}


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