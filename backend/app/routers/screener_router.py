from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
import httpx
import asyncio
import os
import time
import math
from typing import Optional

import models
import auth
from database import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/screener", tags=["Screener"])

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
SIMFIN_KEY   = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
SIMFIN_BASE  = "https://backend.simfin.com/api/v3"

# ─── SECTOR MAP HARDCODAT (elimina 200 Finnhub /profile calls) ───
SECTOR_MAP = {
    # Technology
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
    # Finance
    "BRK-B":"Financials","JPM":"Financials","V":"Financials","MA":"Financials",
    "BAC":"Financials","WFC":"Financials","GS":"Financials","MS":"Financials",
    "AXP":"Financials","BLK":"Financials","SPGI":"Financials","MCO":"Financials",
    "ICE":"Financials","CME":"Financials","COF":"Financials","USB":"Financials",
    "PNC":"Financials","TFC":"Financials","SCHW":"Financials","CB":"Financials",
    "MMC":"Financials","AON":"Financials","MET":"Financials","PRU":"Financials",
    "AFL":"Financials","ALL":"Financials","TRV":"Financials","PGR":"Financials",
    "WRB":"Financials","CINF":"Financials","AIG":"Financials","HIG":"Financials",
    # Healthcare
    "LLY":"Healthcare","UNH":"Healthcare","JNJ":"Healthcare","ABBV":"Healthcare",
    "MRK":"Healthcare","TMO":"Healthcare","ABT":"Healthcare","DHR":"Healthcare",
    "BMY":"Healthcare","AMGN":"Healthcare","GILD":"Healthcare","ISRG":"Healthcare",
    "SYK":"Healthcare","BSX":"Healthcare","MDT":"Healthcare","ELV":"Healthcare",
    "CVS":"Healthcare","CI":"Healthcare","HUM":"Healthcare","MRNA":"Healthcare",
    "REGN":"Healthcare","VRTX":"Healthcare","BIIB":"Healthcare","ILMN":"Healthcare",
    "IQV":"Healthcare","A":"Healthcare","BIO":"Healthcare","HOLX":"Healthcare",
    "PKI":"Healthcare","DGX":"Healthcare","LH":"Healthcare","ZBH":"Healthcare",
    # Consumer
    "WMT":"Consumer Defensive","COST":"Consumer Defensive","PG":"Consumer Defensive",
    "KO":"Consumer Defensive","PEP":"Consumer Defensive","MCD":"Consumer Cyclical",
    "SBUX":"Consumer Cyclical","NKE":"Consumer Cyclical","TGT":"Consumer Cyclical",
    "HD":"Consumer Cyclical","LOW":"Consumer Cyclical","TJX":"Consumer Cyclical",
    "ROST":"Consumer Cyclical","ORLY":"Consumer Cyclical","AZO":"Consumer Cyclical",
    "TSCO":"Consumer Cyclical","YUM":"Consumer Cyclical","CMG":"Consumer Cyclical",
    "DRI":"Consumer Cyclical","MKC":"Consumer Defensive","GIS":"Consumer Defensive",
    "K":"Consumer Defensive","CPB":"Consumer Defensive","HRL":"Consumer Defensive",
    "SJM":"Consumer Defensive","CAG":"Consumer Defensive","CLX":"Consumer Defensive",
    "CHD":"Consumer Defensive","CL":"Consumer Defensive","KMB":"Consumer Defensive",
    "MDLZ":"Consumer Defensive","MNST":"Consumer Defensive","STZ":"Consumer Defensive",
    # Energy
    "XOM":"Energy","CVX":"Energy","COP":"Energy","EOG":"Energy","SLB":"Energy",
    "PXD":"Energy","MPC":"Energy","VLO":"Energy","PSX":"Energy","OXY":"Energy",
    "DVN":"Energy","FANG":"Energy","HES":"Energy","BKR":"Energy","HAL":"Energy",
    "KMI":"Energy","WMB":"Energy","OKE":"Energy","LNG":"Energy","CTRA":"Energy",
    # Industrials
    "CAT":"Industrials","DE":"Industrials","HON":"Industrials","UPS":"Industrials",
    "FDX":"Industrials","RTX":"Industrials","LMT":"Industrials","GD":"Industrials",
    "NOC":"Industrials","BA":"Industrials","GE":"Industrials","MMM":"Industrials",
    "EMR":"Industrials","ETN":"Industrials","PH":"Industrials","ROK":"Industrials",
    "IR":"Industrials","CARR":"Industrials","OTIS":"Industrials","TDG":"Industrials",
    "FAST":"Industrials","GWW":"Industrials","EXPD":"Industrials","JBHT":"Industrials",
    "CSX":"Industrials","UNP":"Industrials","NSC":"Industrials","WAB":"Industrials",
    # Communication
    "NFLX":"Communication Services","DIS":"Communication Services",
    "CMCSA":"Communication Services","T":"Communication Services",
    "VZ":"Communication Services","TMUS":"Communication Services",
    "EA":"Communication Services","TTWO":"Communication Services",
    "MTCH":"Communication Services","WBD":"Communication Services",
    "PARA":"Communication Services","FOX":"Communication Services",
    # Real Estate
    "AMT":"Real Estate","PLD":"Real Estate","CCI":"Real Estate",
    "EQIX":"Real Estate","PSA":"Real Estate","O":"Real Estate",
    "SPG":"Real Estate","WELL":"Real Estate","DLR":"Real Estate","EXR":"Real Estate",
    "AVB":"Real Estate","EQR":"Real Estate","MAA":"Real Estate","UDR":"Real Estate",
    # Utilities
    "NEE":"Utilities","DUK":"Utilities","SO":"Utilities","D":"Utilities",
    "AEP":"Utilities","EXC":"Utilities","SRE":"Utilities","PCG":"Utilities",
    "XEL":"Utilities","WEC":"Utilities","ES":"Utilities","ETR":"Utilities",
    "PPL":"Utilities","CMS":"Utilities","AEE":"Utilities","LNT":"Utilities",
    # Materials
    "LIN":"Basic Materials","APD":"Basic Materials","SHW":"Basic Materials",
    "FCX":"Basic Materials","NEM":"Basic Materials","NUE":"Basic Materials",
    "STLD":"Basic Materials","ALB":"Basic Materials","CE":"Basic Materials",
    "EMN":"Basic Materials","PPG":"Basic Materials","ECL":"Basic Materials",
    "IFF":"Basic Materials","FMC":"Basic Materials","MOS":"Basic Materials",
}

# ─── TICKER LIST COMPLET ─────────────────────────────────────
SP500_TICKERS = list(SECTOR_MAP.keys())

# ─── IN-MEMORY CACHE ─────────────────────────────────────────
_cache: dict = {}
CACHE_TTL = 6 * 3600  # 6 ore


def cache_get(key: str):
    entry = _cache.get(key)
    if entry and time.time() - entry["ts"] < CACHE_TTL:
        return entry["data"]
    return None


def cache_set(key: str, data):
    _cache[key] = {"ts": time.time(), "data": data}


# ─── RATE-LIMITED FINNHUB FETCH ──────────────────────────────
# Finnhub free = 60 req/min → max 1 req/sec per connection
# Folosim semaphore=5 + sleep mic intre batch-uri

_rate_limiter_lock = asyncio.Semaphore(5)
_last_request_time = 0.0


async def finnhub_get(client: httpx.AsyncClient, path: str, params: dict, retries: int = 3) -> dict:
    global _last_request_time
    params["token"] = FINNHUB_KEY

    for attempt in range(retries):
        async with _rate_limiter_lock:
            # Asigura minim 0.12s intre request-uri (=~50 req/min, sub limita de 60)
            now = time.monotonic()
            global _last_request_time
            wait = 0.12 - (now - _last_request_time)
            if wait > 0:
                await asyncio.sleep(wait)
            _last_request_time = time.monotonic()

            try:
                r = await client.get(f"{FINNHUB_BASE}{path}", params=params, timeout=10)
                if r.status_code == 429:
                    # Rate limit — asteapta si reincearca
                    await asyncio.sleep(2 ** attempt)
                    continue
                if r.status_code == 200:
                    return r.json()
            except Exception:
                await asyncio.sleep(1)
                continue

    return {}


def safe_float(val) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, 4)
    except (TypeError, ValueError):
        return None


async def fetch_ticker(client: httpx.AsyncClient, ticker: str) -> Optional[dict]:
    """Fetch metric + quote pentru un ticker (2 call-uri in loc de 3)."""
    try:
        m_raw, q_raw = await asyncio.gather(
            finnhub_get(client, "/stock/metric", {"symbol": ticker, "metric": "all"}),
            finnhub_get(client, "/quote",        {"symbol": ticker}),
        )

        m     = m_raw.get("metric", {})
        price = safe_float(q_raw.get("c"))

        if not price or price == 0:
            return None

        def fget(*keys):
            for k in keys:
                v = safe_float(m.get(k))
                if v is not None:
                    return v
            return None

        pe         = fget("peBasicExclExtraTTM", "peTTM")
        pb         = fget("pbQuarterly", "pbAnnual")
        ps         = fget("psTTM")
        eps        = fget("epsBasicExclExtraItemsTTM", "epsNormalizedAnnual")
        rev_growth = fget("revenueGrowthTTMYoy", "revenueGrowth5Y")
        eps_g5     = fget("epsGrowth5Y", "epsGrowthTTMYoy")
        div_yield  = fget("dividendYieldIndicatedAnnual")
        market_cap = fget("marketCapitalization")  # in milioane USD

        # Normalizeaza rev_growth (Finnhub da 0.08 = 8%)
        if rev_growth is not None and abs(rev_growth) <= 10:
            rev_growth = round(rev_growth * 100, 2)
        if eps_g5 is not None and abs(eps_g5) <= 10:
            eps_g5 = round(eps_g5 * 100, 2)

        # PEG
        peg = None
        if pe and eps_g5 and eps_g5 > 0:
            peg = round(pe / eps_g5, 3)

        # Graham IV: EPS × (8.5 + 2g) × 4.4 / bond_yield
        graham_iv = graham_upside = None
        bond_yield = 4.5
        if eps and eps_g5 is not None:
            g = max(0, min(eps_g5, 50))
            iv = eps * (8.5 + 2 * g) * (4.4 / bond_yield)
            if iv > 0:
                graham_iv     = round(iv, 2)
                graham_upside = round((iv - price) / price * 100, 2)

        sector = SECTOR_MAP.get(ticker, "Unknown")

        return {
            "ticker":        ticker,
            "name":          ticker,   # fallback — profile nu e fetched
            "sector":        sector,
            "price":         price,
            "market_cap":    market_cap,
            "pe":            pe,
            "pb":            pb,
            "ps":            ps,
            "peg":           peg,
            "eps":           eps,
            "eps_growth5":   eps_g5,
            "rev_growth":    rev_growth,
            "div_yield":     div_yield,
            "graham_iv":     graham_iv,
            "graham_upside": graham_upside,
        }
    except Exception:
        return None


# ─── SIMFIN ENRICHMENT ───────────────────────────────────────
async def enrich_names_from_simfin(stocks: list) -> list:
    """Adauga nume companie din SimFin pentru tickerele care au ticker=name."""
    if not SIMFIN_KEY:
        return stocks

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"{SIMFIN_BASE}/companies/list",
                params={"api-key": SIMFIN_KEY},
                timeout=15
            )
            if r.status_code != 200:
                return stocks

            companies = r.json()
            name_map = {}
            if isinstance(companies, list):
                for c in companies:
                    if isinstance(c, dict):
                        ticker = c.get("ticker") or c.get("Ticker")
                        name   = c.get("companyName") or c.get("Company Name") or c.get("name")
                        if ticker and name:
                            name_map[ticker] = name
            elif isinstance(companies, dict) and "data" in companies:
                cols = companies.get("columns", [])
                rows = companies.get("data", [])
                if cols and rows:
                    for row in rows:
                        d = dict(zip(cols, row))
                        t = d.get("Ticker") or d.get("ticker")
                        n = d.get("Company Name") or d.get("companyName")
                        if t and n:
                            name_map[t] = n

            for s in stocks:
                if s["ticker"] in name_map:
                    s["name"] = name_map[s["ticker"]]

    except Exception:
        pass

    return stocks


async def fetch_all(tickers: list) -> list:
    results = []
    async with httpx.AsyncClient() as client:
        tasks = [fetch_ticker(client, t) for t in tickers]
        raw = await asyncio.gather(*tasks, return_exceptions=True)
        results = [r for r in raw if isinstance(r, dict) and r is not None]

    # Enrichment nume din SimFin
    results = await enrich_names_from_simfin(results)
    return results


# ─── ENDPOINTS ───────────────────────────────────────────────

@router.get("/stocks")
async def get_screener_stocks(
    refresh: bool = Query(default=False),
    current_user: models.User = Depends(auth.get_current_user)
):
    cache_key = "screener_sp500_v2"

    if not refresh:
        cached = cache_get(cache_key)
        if cached:
            return {"stocks": cached, "cached": True, "count": len(cached)}

    stocks = await fetch_all(SP500_TICKERS)
    stocks.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)

    cache_set(cache_key, stocks)
    return {"stocks": stocks, "cached": False, "count": len(stocks)}


@router.get("/sectors")
async def get_sectors(
    current_user: models.User = Depends(auth.get_current_user)
):
    cached = cache_get("screener_sp500_v2")
    if cached:
        sectors = sorted(set(s["sector"] for s in cached if s.get("sector") and s["sector"] != "Unknown"))
        return {"sectors": sectors}
    # Fallback din SECTOR_MAP static
    sectors = sorted(set(SECTOR_MAP.values()))
    return {"sectors": sectors}