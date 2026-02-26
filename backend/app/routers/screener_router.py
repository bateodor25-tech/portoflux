from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
import asyncio
import os
import time
from typing import Optional

import models
import auth
from database import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/screener", tags=["Screener"])

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"

# ─── S&P 500 CURATED LIST (~200 cele mai lichide) ────────────
SP500_TICKERS = [
    # Tech
    "AAPL","MSFT","NVDA","GOOGL","META","AMZN","TSLA","AVGO","ORCL","ADBE",
    "CRM","QCOM","TXN","AMAT","MU","INTC","AMD","LRCX","KLAC","MRVL",
    "NOW","SNOW","PANW","CRWD","FTNT","CDNS","SNPS","ANSS","MPWR","ENPH",
    # Finance
    "BRK-B","JPM","V","MA","BAC","WFC","GS","MS","AXP","BLK",
    "SPGI","MCO","ICE","CME","COF","USB","PNC","TFC","SCHW","CB",
    # Healthcare
    "LLY","UNH","JNJ","ABBV","MRK","TMO","ABT","DHR","BMY","AMGN",
    "GILD","ISRG","SYK","BSX","MDT","ELV","CVS","CI","HUM","MRNA",
    # Consumer
    "WMT","COST","PG","KO","PEP","MCD","SBUX","NKE","TGT","HD",
    "LOW","TJX","ROST","ORLY","AZO","TSCO","YUM","CMG","DRI","MKC",
    # Energy
    "XOM","CVX","COP","EOG","SLB","PXD","MPC","VLO","PSX","OXY",
    "DVN","FANG","HES","BKR","HAL","KMI","WMB","OKE","LNG","CTRA",
    # Industrials
    "CAT","DE","HON","UPS","FDX","RTX","LMT","GD","NOC","BA",
    "GE","MMM","EMR","ETN","PH","ROK","IR","CARR","OTIS","TDG",
    # Communication
    "NFLX","DIS","CMCSA","T","VZ","TMUS","EA","TTWO","MTCH","WBD",
    # Real Estate & Utilities
    "AMT","PLD","CCI","EQIX","PSA","O","SPG","WELL","DLR","EXR",
    "NEE","DUK","SO","D","AEP","EXC","SRE","PCG","XEL","WEC",
    # Materials
    "LIN","APD","SHW","FCX","NEM","NUE","STLD","ALB","CE","EMN",
]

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


# ─── FINNHUB HELPERS ─────────────────────────────────────────
async def fetch_metrics(client: httpx.AsyncClient, ticker: str) -> Optional[dict]:
    """Fetch Finnhub /stock/metric + /quote for one ticker."""
    try:
        r_metric, r_quote, r_profile = await asyncio.gather(
            client.get(f"{FINNHUB_BASE}/stock/metric",
                       params={"symbol": ticker, "metric": "all", "token": FINNHUB_KEY},
                       timeout=8),
            client.get(f"{FINNHUB_BASE}/quote",
                       params={"symbol": ticker, "token": FINNHUB_KEY},
                       timeout=8),
            client.get(f"{FINNHUB_BASE}/stock/profile2",
                       params={"symbol": ticker, "token": FINNHUB_KEY},
                       timeout=8),
            return_exceptions=True
        )

        if isinstance(r_metric, Exception) or isinstance(r_quote, Exception):
            return None

        m   = r_metric.json().get("metric", {}) if r_metric.status_code == 200 else {}
        q   = r_quote.json() if r_quote.status_code == 200 else {}
        pro = r_profile.json() if (not isinstance(r_profile, Exception) and r_profile.status_code == 200) else {}

        price = q.get("c")
        if not price or price == 0:
            return None

        def fget(*keys):
            for k in keys:
                v = m.get(k)
                if v is not None:
                    try:
                        f = float(v)
                        import math
                        if not math.isnan(f) and not math.isinf(f):
                            return round(f, 4)
                    except (TypeError, ValueError):
                        pass
            return None

        # Metrici de baza
        pe          = fget("peBasicExclExtraTTM", "peTTM")
        pb          = fget("pbQuarterly", "pbAnnual")
        ps          = fget("psTTM")
        eps         = fget("epsBasicExclExtraItemsTTM")
        rev_growth  = fget("revenueGrowthTTMYoy", "revenueGrowth5Y")
        eps_growth5 = fget("epsGrowth5Y", "epsGrowthTTMYoy")
        div_yield   = fget("dividendYieldIndicatedAnnual")
        roe         = fget("roeTTM")
        market_cap  = pro.get("marketCapitalization")  # in milioane
        sector      = pro.get("finnhubIndustry", pro.get("ggroup", "Unknown"))
        name        = pro.get("name", ticker)

        # PEG Ratio = P/E / EPS Growth 5Y
        peg = None
        if pe and eps_growth5 and eps_growth5 > 0:
            peg = round(pe / eps_growth5, 3)

        # Graham Intrinsic Value = EPS × (8.5 + 2g) × 4.4 / Y
        # Y = current AAA bond yield (aproximam 4.5%)
        graham_iv  = None
        graham_upside = None
        bond_yield = 4.5
        if eps and eps_growth5 is not None:
            g = max(0, min(eps_growth5, 50))  # cap la 50% ca sa evitam outliers
            iv = eps * (8.5 + 2 * g) * (4.4 / bond_yield)
            if iv > 0 and price > 0:
                graham_iv     = round(iv, 2)
                graham_upside = round((iv - price) / price * 100, 2)

        return {
            "ticker":         ticker,
            "name":           name,
            "sector":         sector,
            "price":          round(price, 2),
            "market_cap":     round(market_cap, 0) if market_cap else None,
            "pe":             pe,
            "pb":             pb,
            "ps":             ps,
            "peg":            peg,
            "eps":            eps,
            "eps_growth5":    eps_growth5,
            "rev_growth":     round(rev_growth * 100, 2) if rev_growth and abs(rev_growth) < 10 else rev_growth,
            "div_yield":      div_yield,
            "roe":            round(roe * 100, 2) if roe and abs(roe) < 10 else roe,
            "graham_iv":      graham_iv,
            "graham_upside":  graham_upside,
        }
    except Exception:
        return None


async def fetch_all_metrics(tickers: list) -> list:
    """Fetch metrics for all tickers cu concurenta limitata (20 simultan)."""
    results = []
    semaphore = asyncio.Semaphore(20)

    async def fetch_with_sem(client, ticker):
        async with semaphore:
            return await fetch_metrics(client, ticker)

    async with httpx.AsyncClient() as client:
        tasks = [fetch_with_sem(client, t) for t in tickers]
        raw = await asyncio.gather(*tasks)
        results = [r for r in raw if r is not None]

    return results


# ─── ENDPOINTS ───────────────────────────────────────────────

@router.get("/stocks")
async def get_screener_stocks(
    refresh: bool = Query(default=False),
    current_user: models.User = Depends(auth.get_current_user)
):
    """
    Returneaza metrici pentru toate stocurile S&P 500 din lista curata.
    Rezultatele sunt cache-uite 6h. Foloseste refresh=true pentru a forta reincarcarea.
    """
    cache_key = "screener_sp500"

    if not refresh:
        cached = cache_get(cache_key)
        if cached:
            return {"stocks": cached, "cached": True, "count": len(cached)}

    stocks = await fetch_all_metrics(SP500_TICKERS)
    cache_set(cache_key, stocks)

    return {"stocks": stocks, "cached": False, "count": len(stocks)}


@router.get("/sectors")
async def get_sectors(
    current_user: models.User = Depends(auth.get_current_user)
):
    """Returneaza lista de sectoare disponibile din cache."""
    cached = cache_get("screener_sp500")
    if not cached:
        return {"sectors": []}
    sectors = sorted(set(s["sector"] for s in cached if s.get("sector") and s["sector"] != "Unknown"))
    return {"sectors": sectors}