from fastapi import APIRouter, HTTPException, Depends, Query
import httpx
import pandas as pd
import numpy as np
import auth
import models
import os
import time
from datetime import datetime, timedelta

router = APIRouter(prefix="/stocks", tags=["Stocks"])

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
TWELVEDATA_KEY = os.getenv("TWELVEDATA_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
SIMFIN_BASE = "https://backend.simfin.com/api/v3"
TWELVEDATA_BASE = "https://api.twelvedata.com"

# Rate limiting for TwelveData: 8 calls per minute
_twelvedata_calls = []
MAX_TWELVEDATA_CALLS = 8

def _check_twelvedata_rate_limit():
    """Check if we can make a TwelveData API call (max 8/min)."""
    global _twelvedata_calls
    now = datetime.now()
    _twelvedata_calls = [t for t in _twelvedata_calls if (now - t).seconds < 60]
    return len(_twelvedata_calls) < MAX_TWELVEDATA_CALLS

def _record_twelvedata_call():
    """Record a TwelveData API call."""
    global _twelvedata_calls
    _twelvedata_calls.append(datetime.now())

# Simple cache for Flux Score to ensure consistency between pages
_flux_score_cache = {}
CACHE_TTL_SECONDS = 300  # 5 minutes

def _get_cached_flux_score(ticker: str):
    if ticker in _flux_score_cache:
        result, timestamp = _flux_score_cache[ticker]
        if time.time() - timestamp < CACHE_TTL_SECONDS:
            return result
    return None

def _set_cached_flux_score(ticker: str, result):
    _flux_score_cache[ticker] = (result, time.time())


def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return val


# Screener CSV path - for reading correct fundamentals
def get_screener_data(ticker: str, db=None) -> dict:
    """Get fundamentals from Screener DB table (most reliable data source)."""
    from database import SessionLocal
    
    try:
        # Use provided db session or create new one
        if db is None:
            db = SessionLocal()
            close_db = True
        else:
            close_db = False
        
        # Query ScreenerData table
        screener_row = db.query(models.ScreenerData).filter(
            models.ScreenerData.ticker == ticker.upper()
        ).first()
        
        if close_db:
            db.close()
        
        if not screener_row:
            return None
        
        return {
            'ticker': ticker.upper(),
            'price': clean_value(screener_row.price),
            'pb': clean_value(screener_row.pb),
            'ps': clean_value(screener_row.ps),
            'eps': clean_value(screener_row.eps),
            'rev_growth': clean_value(screener_row.rev_growth),
            'roe': clean_value(screener_row.roe),
            'graham_upside': clean_value(screener_row.graham_upside),
            'beta': clean_value(screener_row.beta),
            'sector': screener_row.sector,
        }
    except Exception as e:
        print(f"[STOCKS] Error reading screener data for {ticker}: {e}")
        return None


# Ticker variants for US stocks that might have different formats
# Only US stocks are supported - international exchanges not needed
TICKER_VARIANTS = {
    # Add specific US stock mappings if needed
    # For example, stocks that changed ticker, Class A/B shares, etc.
}


def get_ticker_variants(ticker: str) -> list:
    """Get list of ticker variants to try for fetching data.
    
    Only US stocks are supported. Returns just the ticker 
    or specific mappings if defined in TICKER_VARIANTS.
    """
    ticker = ticker.upper()
    
    # Check if we have predefined variants
    if ticker in TICKER_VARIANTS:
        return TICKER_VARIANTS[ticker]
    
    # For US stocks, just return the ticker as-is
    return [ticker]


def finnhub_get_with_fallback(path: str, params: dict, ticker_key: str = "symbol") -> tuple:
    """
    Call Finnhub API with ticker fallback variants.
    Returns (data, used_ticker) tuple.
    """
    original_ticker = params.get(ticker_key, "")
    variants = get_ticker_variants(original_ticker)
    
    last_error = None
    for variant in variants:
        try:
            params_copy = {**params, ticker_key: variant}
            params_copy["token"] = FINNHUB_KEY
            
            with httpx.Client(timeout=15) as client:
                res = client.get(f"{FINNHUB_BASE}{path}", params=params_copy)
                
            if res.status_code == 200:
                data = res.json()
                # Validate response has meaningful data
                if path == "/stock/metric":
                    metrics = data.get("metric", {})
                    if metrics.get("pbQuarterly") or metrics.get("psTTM"):
                        return data, variant
                elif path == "/quote":
                    if data.get("c") is not None:  # Has price
                        return data, variant
                elif path == "/stock/profile2":
                    if data.get("name"):
                        return data, variant
                else:
                    return data, variant
        except Exception as e:
            last_error = e
            continue
    
    # All variants failed
    if last_error:
        raise last_error
    return {}, original_ticker


def simfin_get_with_fallback(path: str, params: dict, ticker_key: str = "ticker") -> tuple:
    """
    Call SimFin API with ticker fallback variants.
    Returns (data, used_ticker) tuple.
    """
    original_ticker = params.get(ticker_key, "")
    variants = get_ticker_variants(original_ticker)
    
    headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
    last_error = None
    
    for variant in variants:
        try:
            params_copy = {**params, ticker_key: variant}
            
            with httpx.Client(timeout=20) as client:
                res = client.get(f"{SIMFIN_BASE}{path}", params=params_copy, headers=headers)
                
            if res.status_code == 200:
                data = res.json()
                # Validate response has data
                if data and len(data) > 0:
                    return data, variant
        except Exception as e:
            last_error = e
            continue
    
    # All variants failed
    if last_error:
        raise last_error
    return [], original_ticker


def finnhub_get(path: str, params: dict = {}):
    params["token"] = FINNHUB_KEY
    with httpx.Client(timeout=15) as client:
        res = client.get(f"{FINNHUB_BASE}{path}", params=params)
        res.raise_for_status()
        return res.json()


def simfin_get(path: str, params: dict = {}):
    headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
    with httpx.Client(timeout=30) as client:
        res = client.get(f"{SIMFIN_BASE}{path}", params=params, headers=headers)
        res.raise_for_status()
        return res.json()


def calculate_rsi(prices: pd.Series, period: int = 14) -> pd.Series:
    delta = prices.diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = -delta.where(delta < 0, 0).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def calculate_macd(prices: pd.Series):
    ema12 = prices.ewm(span=12, adjust=False).mean()
    ema26 = prices.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9, adjust=False).mean()
    return macd_line, signal_line


def calculate_bollinger_bands(prices: pd.Series, period: int = 20):
    sma = prices.rolling(window=period).mean()
    std = prices.rolling(window=period).std()
    return sma + (std * 2), sma, sma - (std * 2)


# ─── INFO COMPANIE ───────────────────────────────────────────

@router.get("/{ticker}/info")
def get_stock_info(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = ticker.upper()

        profile = finnhub_get("/stock/profile2", {"symbol": t})
        quote = finnhub_get("/quote", {"symbol": t})

        if not profile.get("name"):
            raise HTTPException(status_code=404, detail=f"Ticker {t} negasit")

        ratio_data = {}
        try:
            sf_ratios = simfin_get("/companies/ratios/compact", {"ticker": t})
            if sf_ratios and len(sf_ratios) > 0:
                ratio = sf_ratios[0]
                cols = ratio.get("columns", [])
                rows = ratio.get("data", [])
                if cols and rows:
                    ratio_data = dict(zip(cols, rows[-1]))
        except Exception:
            pass

        fin_data = {}
        try:
            sf_fin = simfin_get("/companies/statements/compact", {
                "ticker": t,
                "statements": "pl",
                "period": "ttm",
            })
            if sf_fin and len(sf_fin) > 0:
                stmt = sf_fin[0]
                cols = stmt.get("columns", [])
                rows = stmt.get("data", [])
                if cols and rows:
                    fin_data = dict(zip(cols, rows[-1]))
        except Exception:
            pass

        metrics = {}
        try:
            metrics_data = finnhub_get("/stock/metric", {"symbol": t, "metric": "all"})
            metrics = metrics_data.get("metric", {})
        except Exception:
            pass

        def get_val(*keys):
            for key in keys:
                for source in [ratio_data, fin_data, metrics]:
                    if key in source and source[key] is not None:
                        try:
                            return float(source[key])
                        except (TypeError, ValueError):
                            continue
            return None

        pm_raw = get_val("Net Profit Margin", "netProfitMarginTTM")
        pm = pm_raw if pm_raw is not None and abs(pm_raw) > 1 else (pm_raw * 100 if pm_raw is not None else None)

        roe_raw = get_val("Return on Equity", "roeTTM")
        roe = roe_raw if roe_raw is not None and abs(roe_raw) > 1 else (roe_raw * 100 if roe_raw is not None else None)

        roa_raw = get_val("Return on Assets", "ROA", "roaTTM")
        roa = roa_raw if roa_raw is not None and abs(roa_raw) > 1 else (roa_raw * 100 if roa_raw is not None else None)

        om_raw = get_val("Operating Margin", "operatingMarginTTM")
        om = om_raw if om_raw is not None and abs(om_raw) > 1 else (om_raw * 100 if om_raw is not None else None)

        revenue_raw = get_val("Revenue", "Total Revenue", "revenuePerShareTTM")
        rev_growth_raw = get_val("Revenue Growth (YoY)", "revenueGrowthTTMYoy")
        rev_growth = rev_growth_raw if rev_growth_raw is not None and abs(rev_growth_raw) > 1 else (rev_growth_raw * 100 if rev_growth_raw is not None else None)

        # Graham Upside - get from Screener DB (most accurate)
        screener_data = get_screener_data(t)
        graham_upside = screener_data.get("graham_upside") if screener_data else None
        
        # Fallback: calculate from API data (same formula as Screener)
        if graham_upside is None:
            eps_val = get_val("EPS Diluted", "EPS", "epsBasicExclExtraItemsTTM")
            price_val = clean_value(quote.get("c"))
            if eps_val and price_val and price_val > 0 and rev_growth is not None:
                # rev_growth is already in percentage (e.g., 16.6 for 16.6%)
                # Graham cap: ±25%
                g_capped = max(-25.0, min(25.0, rev_growth))
                graham_val = eps_val * (8.5 + 2 * g_capped)
                graham_upside = (graham_val - price_val) / price_val * 100

        return {
            "ticker": t,
            "name": profile.get("name"),
            "sector": profile.get("finnhubIndustry"),
            "industry": profile.get("finnhubIndustry"),
            "description": profile.get("description"),
            "website": profile.get("weburl"),
            "country": profile.get("country"),
            "currency": profile.get("currency", "USD"),
            "exchange": profile.get("exchange"),
            "ipo": profile.get("ipo"),
            "shares_outstanding": clean_value(profile.get("shareOutstanding")),
            "current_price": clean_value(quote.get("c")),
            "previous_close": clean_value(quote.get("pc")),
            "open": clean_value(quote.get("o")),
            "day_high": clean_value(quote.get("h")),
            "day_low": clean_value(quote.get("l")),
            "week_52_high": clean_value(metrics.get("52WeekHigh")),
            "week_52_low": clean_value(metrics.get("52WeekLow")),
            "market_cap": clean_value(profile.get("marketCapitalization", 0) * 1e6) if profile.get("marketCapitalization") else None,
            "pe_ratio": clean_value(get_val("P/E (Diluted)", "P/E", "peBasicExclExtraTTM")),
            "forward_pe": clean_value(get_val("peTTM")),
            "pb_ratio": clean_value(get_val("P/B", "Price to Book Value", "pbQuarterly")),
            "ps_ratio": clean_value(get_val("P/S", "psTTM")),
            "eps": clean_value(get_val("EPS Diluted", "EPS", "epsBasicExclExtraItemsTTM")),
            "eps_forward": None,
            "revenue": clean_value(revenue_raw),
            "revenue_growth": clean_value(rev_growth),
            "profit_margin": clean_value(pm),
            "operating_margin": clean_value(om),
            "roe": clean_value(roe),
            "roa": clean_value(roa),
            "roic": clean_value(get_val("Return on Invested Capital", "ROIC")),
            "debt_to_equity": clean_value(get_val("Debt to Equity", "D/E (Book)", "totalDebt/totalEquityQuarterly")),
            "current_ratio": clean_value(get_val("Current Ratio", "currentRatioQuarterly")),
            "quick_ratio": clean_value(get_val("Quick Ratio", "quickRatioQuarterly")),
            "free_cash_flow": clean_value(get_val("Free Cash Flow", "FCF Per Share Basic")),
            "dividend_yield": clean_value(get_val("Dividend Yield", "dividendYieldIndicatedAnnual")),
            "payout_ratio": clean_value(get_val("Dividend Payout Ratio")),
            "beta": clean_value(metrics.get("beta")),  # From Finnhub - most reliable
            "avg_volume_10d": clean_value(metrics.get("10DayAverageTradingVolume")),
            "avg_volume_3m": clean_value(metrics.get("3MonthAverageTradingVolume")),
            "graham_upside": clean_value(graham_upside),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Eroare: {str(e)}")


# ─── PRETURI ISTORICE ────────────────────────────────────────
# Perioade suportate: 1w, 1mo, 3mo, 6mo, 1y, 2y, 5y, all

@router.get("/{ticker}/history")
def get_stock_history(
    ticker: str,
    period: str = Query(default="1y", enum=["1w", "1mo", "3mo", "6mo", "1y", "2y", "5y", "all"]),
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = ticker.upper()

        period_days = {
            "1w": 7, "1mo": 30, "3mo": 90, "6mo": 180,
            "1y": 365, "2y": 730, "5y": 1825, "all": 5000
        }
        days = period_days.get(period, 365)
        cutoff = datetime.now() - timedelta(days=days)
        start_date = cutoff.strftime("%Y-%m-%d")
        end_date = datetime.now().strftime("%Y-%m-%d")

        data = simfin_get("/companies/prices/compact", {
            "ticker": t,
            "start": start_date,
            "end": end_date,
        })

        if not data or len(data) == 0:
            raise HTTPException(
                status_code=404, 
                detail=f"Date indisponibile pentru {t}. Această acțiune poate fi listată recent sau are volum redus de tranzacționare."
            )

        company_data = data[0]
        cols = company_data.get("columns", [])
        rows = company_data.get("data", [])

        if not cols or not rows:
            raise HTTPException(
                status_code=404, 
                detail=f"Date insuficiente pentru {t}."
            )

        col_map = {c.lower(): i for i, c in enumerate(cols)}

        def get_col(row, *names):
            for name in names:
                idx = col_map.get(name.lower())
                if idx is not None and idx < len(row) and row[idx] is not None:
                    try:
                        return float(row[idx])
                    except (TypeError, ValueError):
                        continue
            return None

        rows_out = []
        for row in rows:
            date_idx = col_map.get("date", 0)
            date_str = str(row[date_idx]) if date_idx < len(row) else None
            if not date_str:
                continue
            close_val = get_col(row, "adj. close", "close", "last closing price")
            rows_out.append({
                "date": date_str,
                "open": get_col(row, "open"),
                "high": get_col(row, "high"),
                "low": get_col(row, "low"),
                "close": close_val,
                "volume": int(get_col(row, "volume") or 0),
            })

        rows_out = [r for r in rows_out if r["close"] is not None]
        if not rows_out:
            raise HTTPException(status_code=404, detail=f"Nu exista date de pret pentru {t}")

        rows_out.sort(key=lambda x: x["date"])

        closes = pd.Series([r["close"] for r in rows_out])
        rsi_series = calculate_rsi(closes)
        macd_line, signal_line = calculate_macd(closes)
        bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(closes)
        sma200 = closes.rolling(window=200).mean()

        result = []
        for i, row in enumerate(rows_out):
            result.append({
                **row,
                "rsi": clean_value(round(float(rsi_series.iloc[i]), 2)) if not pd.isna(rsi_series.iloc[i]) else None,
                "macd": clean_value(round(float(macd_line.iloc[i]), 4)) if not pd.isna(macd_line.iloc[i]) else None,
                "bb_upper": clean_value(round(float(bb_upper.iloc[i]), 2)) if not pd.isna(bb_upper.iloc[i]) else None,
                "bb_lower": clean_value(round(float(bb_lower.iloc[i]), 2)) if not pd.isna(bb_lower.iloc[i]) else None,
            })

        last_rsi = rsi_series.dropna().iloc[-1] if not rsi_series.dropna().empty else None
        rsi_signal = "oversold" if last_rsi and last_rsi < 35 else "overbought" if last_rsi and last_rsi > 65 else "neutral"

        last_macd = macd_line.dropna().iloc[-1] if not macd_line.dropna().empty else None
        last_signal_val = signal_line.dropna().iloc[-1] if not signal_line.dropna().empty else None
        macd_signal = "bullish" if (last_macd and last_signal_val and last_macd > last_signal_val) else "bearish"

        last_close = closes.iloc[-1]
        last_bb_upper = bb_upper.dropna().iloc[-1] if not bb_upper.dropna().empty else None
        last_bb_lower = bb_lower.dropna().iloc[-1] if not bb_lower.dropna().empty else None
        bb_signal = None
        if last_bb_upper and last_bb_lower:
            bb_signal = "overbought" if last_close > last_bb_upper else "oversold" if last_close < last_bb_lower else "neutral"

        sma200_val = sma200.dropna().iloc[-1] if not sma200.dropna().empty else None
        sma200_signal = "bullish" if (sma200_val and last_close > sma200_val) else "bearish"

        return {
            "ticker": t,
            "period": period,
            "data": result,
            "signals": {
                "rsi": {"value": clean_value(round(float(last_rsi), 2)) if last_rsi else None, "signal": rsi_signal},
                "macd": {"value": clean_value(round(float(last_macd), 4)) if last_macd else None, "signal": macd_signal},
                "bollinger": {"signal": bb_signal},
                "sma200": {"signal": sma200_signal}
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── INTRADAY (1D) ───────────────────────────────────────────
# Finnhub stock/candle cu resolution=60 (hourly), ultimele 48h

@router.get("/{ticker}/intraday")
def get_intraday(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    t = ticker.upper()
    to_ts = int(time.time())
    from_ts = to_ts - 172800  # 48h in urma (garantam date pt ziua curenta de tranzactionare)

    try:
        data = finnhub_get("/stock/candle", {
            "symbol": t,
            "resolution": "60",
            "from": from_ts,
            "to": to_ts,
        })

        if data.get("s") != "ok":
            raise HTTPException(status_code=404, detail="No intraday data available")

        timestamps = data.get("t", [])
        closes = data.get("c", [])
        opens = data.get("o", [])
        highs = data.get("h", [])
        lows = data.get("l", [])
        volumes = data.get("v", [])

        result = []
        for i, ts in enumerate(timestamps):
            dt = datetime.utcfromtimestamp(ts)
            result.append({
                "time": ts,
                "date": dt.strftime("%m/%d %H:%M"),
                "open": clean_value(opens[i]) if i < len(opens) else None,
                "high": clean_value(highs[i]) if i < len(highs) else None,
                "low": clean_value(lows[i]) if i < len(lows) else None,
                "close": clean_value(closes[i]) if i < len(closes) else None,
                "volume": int(volumes[i]) if i < len(volumes) else 0,
            })

        result = [r for r in result if r["close"] is not None]
        return {"ticker": t, "resolution": "60", "data": result}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── NEWS ────────────────────────────────────────────────────
# Finnhub company-news, ultimele 30 zile, max 10 articole

@router.get("/{ticker}/news")
def get_stock_news(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    t = ticker.upper()
    from_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    to_date = datetime.now().strftime("%Y-%m-%d")

    try:
        news = finnhub_get("/company-news", {
            "symbol": t,
            "from": from_date,
            "to": to_date,
        })

        filtered = []
        seen = set()
        for item in news:
            headline = item.get("headline", "").strip()
            url = item.get("url", "")
            if not headline or not url or headline in seen:
                continue
            seen.add(headline)
            summary = item.get("summary", "")
            filtered.append({
                "id": item.get("id"),
                "headline": headline,
                "summary": summary[:250] if summary else "",
                "source": item.get("source", ""),
                "url": url,
                "image": item.get("image", ""),
                "datetime": item.get("datetime"),
                "category": item.get("category", ""),
            })
            if len(filtered) >= 10:
                break

        return filtered

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── SEARCH ──────────────────────────────────────────────────

@router.get("/search/{query}")
def search_ticker(
    query: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = query.upper()
        profile = finnhub_get("/stock/profile2", {"symbol": t})
        quote = finnhub_get("/quote", {"symbol": t})

        if not profile.get("name"):
            raise HTTPException(status_code=404, detail="Ticker negasit")

        return {
            "ticker": t,
            "name": profile.get("name"),
            "sector": profile.get("finnhubIndustry"),
            "current_price": clean_value(quote.get("c")),
            "market_cap": clean_value(profile.get("marketCapitalization", 0) * 1e6) if profile.get("marketCapitalization") else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Ticker negasit: {str(e)}")


# ─── FLUX SCORE ──────────────────────────────────────────────

@router.get("/{ticker}/flux-score")
def get_flux_score(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = ticker.upper()
        
        # Check cache for consistency
        cached = _get_cached_flux_score(t)
        if cached is not None:
            return cached

        try:
            peers_raw = finnhub_get("/stock/peers", {"symbol": t})
            all_tickers = list(dict.fromkeys([t] + [p for p in peers_raw if p != t]))[:16]
        except Exception:
            all_tickers = [t]

        def fetch_fundamentals(tick: str) -> dict:
            result = {"ticker": tick, "_source_ticker": tick}  # Track which ticker variant worked
            try:
                # ─── Finnhub: sursa primara pentru metrici ────────────────
                # Use fallback for tickers that might be on different exchanges
                try:
                    q, used_ticker = finnhub_get_with_fallback("/quote", {"symbol": tick})
                    result["price"] = clean_value(q.get("c"))
                    result["_source_ticker"] = used_ticker
                except Exception:
                    result["price"] = None

                fh_metrics = {}
                try:
                    m, _ = finnhub_get_with_fallback("/stock/metric", {"symbol": tick, "metric": "all"})
                    fh_metrics = m.get("metric", {})
                except Exception:
                    pass

                def fh(key, *keys):
                    for k in [key] + list(keys):
                        v = fh_metrics.get(k)
                        if v is not None:
                            try:
                                f = float(v)
                                if not (np.isnan(f) or np.isinf(f)):
                                    return f
                            except (TypeError, ValueError):
                                continue
                    return None

                # P/B, P/S, EPS din Finnhub
                result["pb"] = fh("pbQuarterly", "pb")
                result["ps"] = fh("psTTM", "ps")
                result["eps"] = fh("epsBasicExclExtraItemsTTM", "epsTTM", "epsInclExtraItemsTTM")

                # Revenue Growth YoY din Finnhub
                rev_growth_raw = fh("revenueGrowthTTMYoy", "revenueGrowth5Y")
                if rev_growth_raw is not None:
                    result["revenue_cagr"] = rev_growth_raw if abs(rev_growth_raw) > 1 else rev_growth_raw * 100
                else:
                    result["revenue_cagr"] = None

                # ROE ca proxy pentru ROIC din Finnhub
                roe_raw = fh("roeTTM", "roe5Y")
                if roe_raw is not None:
                    result["roic"] = roe_raw if abs(roe_raw) > 1 else roe_raw * 100
                else:
                    result["roic"] = None

                # ─── SimFin: override pentru ROIC, Revenue, P/B, P/S si FCF CAGR ───
                try:
                    sf_ratios, used_ticker = simfin_get_with_fallback("/companies/ratios/compact", {"ticker": tick})
                    if sf_ratios and len(sf_ratios) > 0:
                        r = sf_ratios[0]
                        cols = r.get("columns", [])
                        rows = r.get("data", [])
                        if cols and rows:
                            rd = dict(zip(cols, rows[-1]))
                            result["_source_ticker"] = used_ticker

                            # Override ROIC
                            for key in ["Return on Invested Capital", "ROIC", "Return on Equity"]:
                                v = rd.get(key)
                                if v is not None:
                                    try:
                                        fv = float(v)
                                        if not (np.isnan(fv) or np.isinf(fv)):
                                            result["roic"] = fv if abs(fv) > 1 else fv * 100
                                            break
                                    except (TypeError, ValueError):
                                        continue

                            # Override Revenue CAGR
                            for key in ["Revenue Growth (YoY)", "Revenue Growth"]:
                                v = rd.get(key)
                                if v is not None:
                                    try:
                                        fv = float(v)
                                        if not (np.isnan(fv) or np.isinf(fv)):
                                            result["revenue_cagr"] = fv if abs(fv) > 1 else fv * 100
                                            break
                                    except (TypeError, ValueError):
                                        continue

                            # Override P/B si P/S daca lipsesc
                            for sf_key, res_key in [("P/B", "pb"), ("Price to Book Value", "pb"),
                                                     ("P/S", "ps"), ("Price to Sales", "ps")]:
                                if result.get(res_key) is None:
                                    v = rd.get(sf_key)
                                    if v is not None:
                                        try:
                                            fv = float(v)
                                            if not (np.isnan(fv) or np.isinf(fv)):
                                                result[res_key] = fv
                                        except (TypeError, ValueError):
                                            pass
                except Exception:
                    pass

                # ─── SimFin: FCF CAGR din Cash Flow statements ────────────
                def get_fcf_from_cf_data(cf_data):
                    """Extract FCF or Operating Cash Flow from SimFin CF statement"""
                    if not cf_data:
                        return None
                    
                    # Try FCF first, then Operating Cash Flow as fallback
                    fcf_keys = [
                        "Free Cash Flow", "Free Cash Flow (FCF)", "FCF",
                        "Operating Cash Flow", "Cash from Operations", 
                        "Net Cash from Operating Activities",
                        "Net Cash provided by Operating Activities",
                        "Cash generated from Operations",
                        "Operating Activities Cash Flow",
                        "Net Cash from Operating Activity"
                    ]
                    
                    for key in fcf_keys:
                        v = cf_data.get(key)
                        if v is not None:
                            try:
                                fv = float(v)
                                if not (np.isnan(fv) or np.isinf(fv)):
                                    return fv
                            except (TypeError, ValueError):
                                continue
                    return None
                
                fcf_cagr_calculated = None
                
                # Try TTM first
                try:
                    sf_cf = simfin_get("/companies/statements/compact", {
                        "ticker": tick, "statements": "cf", "period": "ttm"
                    })
                    if sf_cf and len(sf_cf) > 0:
                        stmt = sf_cf[0]
                        cols = stmt.get("columns", [])
                        rows = stmt.get("data", [])
                        if cols and rows and len(rows) >= 2:
                            cf_curr = dict(zip(cols, rows[-1]))
                            cf_prev = dict(zip(cols, rows[-2]))
                            
                            fcf_c = get_fcf_from_cf_data(cf_curr)
                            fcf_p = get_fcf_from_cf_data(cf_prev)
                            
                            if fcf_c is not None and fcf_p is not None and fcf_p != 0:
                                fcf_cagr_calculated = (fcf_c / fcf_p - 1) * 100
                except Exception:
                    pass
                
                # If TTM failed, try annual statements
                if fcf_cagr_calculated is None:
                    try:
                        sf_cf_ann = simfin_get("/companies/statements/compact", {
                            "ticker": tick, "statements": "cf", "period": "annual"
                        })
                        if sf_cf_ann and len(sf_cf_ann) > 0:
                            stmt = sf_cf_ann[0]
                            cols = stmt.get("columns", [])
                            rows = stmt.get("data", [])
                            if cols and rows and len(rows) >= 2:
                                cf_curr = dict(zip(cols, rows[-1]))
                                cf_prev = dict(zip(cols, rows[-2]))
                                
                                fcf_c = get_fcf_from_cf_data(cf_curr)
                                fcf_p = get_fcf_from_cf_data(cf_prev)
                                
                                if fcf_c is not None and fcf_p is not None and fcf_p != 0:
                                    fcf_cagr_calculated = (fcf_c / fcf_p - 1) * 100
                    except Exception:
                        pass
                
                result["fcf_cagr"] = fcf_cagr_calculated

                # ─── Graham Upside ───────────────────────────────────────
                # First try to get from Screener (most accurate)
                screener_data = get_screener_data(tick)
                if screener_data and screener_data.get("graham_upside") is not None:
                    result["graham_upside"] = screener_data["graham_upside"]
                else:
                    # Calculate from API data (same formula as Screener)
                    eps   = result.get("eps")
                    price = result.get("price")
                    g     = result.get("revenue_cagr")  # Already in percentage from API
                    if eps and price and price > 0 and g is not None:
                        # Cap growth at ±25% like Graham intended
                        g_capped = max(-25.0, min(25.0, g))
                        graham_val = eps * (8.5 + 2 * g_capped)
                        result["graham_upside"] = (graham_val - price) / price * 100
                    else:
                        result["graham_upside"] = None

            except Exception:
                pass

            return result

        def fetch_momentum(tick: str) -> dict:
            """Fetch momentum data with ticker fallback for different exchanges."""
            try:
                end_date   = datetime.now().strftime("%Y-%m-%d")
                start_date = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")
                headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
                
                # Try different ticker variants
                variants = get_ticker_variants(tick)
                data = None
                
                for variant in variants:
                    try:
                        with httpx.Client(timeout=20) as client:
                            res = client.get(
                                f"{SIMFIN_BASE}/companies/prices/compact",
                                params={"ticker": variant, "start": start_date, "end": end_date},
                                headers=headers
                            )
                            if res.status_code == 200:
                                result = res.json()
                                if result and len(result) > 0 and result[0].get("data"):
                                    data = result
                                    break
                    except Exception:
                        continue
                
                if not data or len(data) == 0:
                    return {}

                company_data = data[0]
                cols = company_data.get("columns", [])
                rows = company_data.get("data", [])
                if not cols or not rows:
                    return {}

                col_map   = {c.lower(): i for i, c in enumerate(cols)}
                date_idx  = col_map.get("date", 0)
                close_idx = next(
                    (col_map[n] for n in ["adj. close", "close", "last closing price"] if n in col_map),
                    None
                )
                if close_idx is None:
                    return {}

                prices = {}
                for row in rows:
                    try:
                        d = str(row[date_idx])
                        v = row[close_idx]
                        if v is not None:
                            prices[d] = float(v)
                    except (ValueError, IndexError, TypeError):
                        continue

                if not prices:
                    return {}

                sorted_dates = sorted(prices.keys())
                current_p   = prices[sorted_dates[-1]]

                def closest_price(target_dt):
                    closest = min(sorted_dates, key=lambda d: abs(
                        (datetime.strptime(d, "%Y-%m-%d") - target_dt).days
                    ))
                    return prices.get(closest)

                p6m  = closest_price(datetime.now() - timedelta(days=180))
                p12m = closest_price(datetime.now() - timedelta(days=365))

                mom_6m  = (current_p / p6m  - 1) * 100 if p6m  else None
                mom_12m = (current_p / p12m - 1) * 100 if p12m else None
                valid   = [x for x in [mom_6m, mom_12m] if x is not None]
                mom_avg = sum(valid) / len(valid) if valid else None

                return {"momentum_6m": mom_6m, "momentum_12m": mom_12m, "momentum": mom_avg}
            except Exception:
                return {}

        peers_data = []
        for tick in all_tickers:
            try:
                fund = fetch_fundamentals(tick)
                mom  = fetch_momentum(tick)
                peers_data.append({**fund, **mom})
            except Exception:
                peers_data.append({"ticker": tick})

        def percentile_rank(all_vals: list, target_val, inverted=False, allow_negative=False) -> float:
            """
            Calculate statistical percentile rank (0-100) for target_val among all_vals.
            Uses actual percentile calculation (percentage of values below target).
            Outliers are winsorized to prevent distortion.
            
            Args:
                all_vals: List of values from all peers
                target_val: The value to rank
                inverted: If True, lower values get higher ranks (for P/B, P/S)
                allow_negative: If False, negative target values are penalized
            """
            valid = []
            for v in all_vals:
                if v is None:
                    continue
                try:
                    f = float(v)
                    if not (np.isnan(f) or np.isinf(f)):
                        valid.append(f)
                except (TypeError, ValueError):
                    continue

            if not valid or target_val is None:
                return None

            try:
                tv = float(target_val)
            except (TypeError, ValueError):
                return None
            
            # Winsorize outliers (cap at 1st and 99th percentile)
            # This prevents extreme values from distorting the ranking
            if len(valid) >= 10:
                sorted_vals = sorted(valid)
                n = len(sorted_vals)
                p1_idx = max(0, int(n * 0.01))
                p99_idx = min(n - 1, int(n * 0.99))
                lower_cap = sorted_vals[p1_idx]
                upper_cap = sorted_vals[p99_idx]
                
                # Apply caps
                valid_winsorized = [max(lower_cap, min(v, upper_cap)) for v in valid]
                tv_winsorized = max(lower_cap, min(tv, upper_cap))
            else:
                valid_winsorized = valid
                tv_winsorized = tv
            
            # For negative values on "good is positive" metrics: penalize but don't zero out
            if not allow_negative and tv < 0:
                # Find how many values are negative vs positive
                neg_count = sum(1 for v in valid_winsorized if v < 0)
                total = len(valid_winsorized)
                
                if neg_count == total:
                    # All are negative - rank within negatives (0 to 50)
                    neg_vals = [v for v in valid_winsorized if v < 0]
                    neg_min, neg_max = min(neg_vals), max(neg_vals)
                    if neg_max == neg_min:
                        rank = 25  # Middle of negative range
                    else:
                        # Among negatives, less negative is better
                        rank = (tv_winsorized - neg_min) / (neg_max - neg_min) * 50
                else:
                    # Some positive values exist
                    # Negatives get ranks 0-25 based on how negative
                    pos_vals = [v for v in valid_winsorized if v >= 0]
                    neg_vals = [v for v in valid_winsorized if v < 0]
                    neg_min = min(neg_vals)
                    neg_max = max(neg_vals) if max(neg_vals) < 0 else -0.001
                    
                    if tv <= neg_min:
                        rank = 0
                    else:
                        # Linear interpolation within negative range (0-25)
                        rank = (tv - neg_min) / (neg_max - neg_min) * 25
                
                return round(max(0, rank), 2)
            
            # Statistical percentile calculation
            if inverted:
                # For P/B, P/S: lower is better
                # Count how many values are >= target (higher or equal)
                count_higher = sum(1 for v in valid_winsorized if v >= tv_winsorized)
                rank = (count_higher / len(valid_winsorized)) * 100
            else:
                # For Graham, Revenue, ROIC, Momentum: higher is better
                # Count how many values are <= target (lower or equal)
                count_lower = sum(1 for v in valid_winsorized if v <= tv_winsorized)
                rank = (count_lower / len(valid_winsorized)) * 100
            
            # Clamp between 0 and 100
            rank = max(0, min(100, rank))
            return round(rank, 2)

        target = next((d for d in peers_data if d["ticker"] == t), None)
        if not target:
            raise HTTPException(status_code=404, detail="Nu s-au putut obtine date")

        def all_vals(key):
            return [d.get(key) for d in peers_data]

        rank_graham   = percentile_rank(all_vals("graham_upside"), target.get("graham_upside"), inverted=False)
        rank_pb_inv   = percentile_rank(all_vals("pb"),            target.get("pb"),            inverted=True)
        rank_ps_inv   = percentile_rank(all_vals("ps"),            target.get("ps"),            inverted=True)
        rank_rev_cagr = percentile_rank(all_vals("revenue_cagr"),  target.get("revenue_cagr"),  inverted=False)
        # FCF CAGR removed - data not reliable
        rank_roic     = percentile_rank(all_vals("roic"),          target.get("roic"),          inverted=False)
        rank_momentum = percentile_rank(all_vals("momentum"),      target.get("momentum"),      inverted=False)

        def avg_ranks(*ranks):
            valid = [r for r in ranks if r is not None]
            return sum(valid) / len(valid) if valid else 50.0

        value_score  = avg_ranks(rank_graham, rank_pb_inv, rank_ps_inv)
        growth_score = avg_ranks(rank_rev_cagr, rank_roic, rank_momentum)
        final_score  = (value_score + growth_score) / 2

        if final_score >= 80:
            badge = {"label": "Strong Buy", "color": "green"}
        elif final_score >= 60:
            badge = {"label": "Bullish",    "color": "lime"}
        elif final_score >= 40:
            badge = {"label": "Neutral",    "color": "gray"}
        elif final_score >= 20:
            badge = {"label": "Bearish",    "color": "orange"}
        else:
            badge = {"label": "Avoid",      "color": "red"}

        ranks_out = {
            "graham_upside": rank_graham,
            "pb_inv":        rank_pb_inv,
            "ps_inv":        rank_ps_inv,
            "revenue_cagr":  rank_rev_cagr,
            "roic":          rank_roic,
            "momentum":      rank_momentum,
        }

        result = {
            "ticker":       t,
            "flux_score":   round(final_score,  1),
            "value_score":  round(value_score,  1),
            "growth_score": round(growth_score, 1),
            "badge":        badge,
            "peers_count":  len([d for d in peers_data if d["ticker"] != t]),
            "breakdown": {
                "graham_upside": clean_value(target.get("graham_upside")),
                "pb":            clean_value(target.get("pb")),
                "ps":            clean_value(target.get("ps")),
                "revenue_cagr":  clean_value(target.get("revenue_cagr")),
                "roic":          clean_value(target.get("roic")),
                "momentum_6m":   clean_value(target.get("momentum_6m")),
                "momentum_12m":  clean_value(target.get("momentum_12m")),
                "eps":           clean_value(target.get("eps")),
                "price":         clean_value(target.get("price")),
            },
            "ranks": ranks_out,
        }
        
        # Cache the result for consistency across pages
        _set_cached_flux_score(t, result)
        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Eroare Flux Score: {str(e)}")


# ─── CANDLE DATA (SimFin) ──────────────────────────────────

def fetch_finnhub_candles(ticker: str, days: int) -> list:
    """Fetch candles from Finnhub as fallback."""
    try:
        end_ts = int(datetime.now().timestamp())
        start_ts = int((datetime.now() - timedelta(days=days + 30)).timestamp())
        
        with httpx.Client(timeout=15) as client:
            res = client.get(
                f"{FINNHUB_BASE}/stock/candle",
                params={
                    "symbol": ticker,
                    "resolution": "D",
                    "from": start_ts,
                    "to": end_ts,
                    "token": FINNHUB_KEY
                }
            )
            data = res.json()
        
        if data.get("s") != "ok":
            return []
        
        timestamps = data.get("t", [])
        opens = data.get("o", [])
        highs = data.get("h", [])
        lows = data.get("l", [])
        closes = data.get("c", [])
        volumes = data.get("v", [])
        
        daily = []
        cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        
        for i, ts in enumerate(timestamps):
            if i >= len(closes) or closes[i] is None:
                continue
            
            dt = datetime.fromtimestamp(ts)
            date_str = dt.strftime("%Y-%m-%d")
            
            daily.append({
                "time": ts,
                "date": date_str,
                "open": round(opens[i], 4) if i < len(opens) and opens[i] is not None else round(closes[i], 4),
                "high": round(highs[i], 4) if i < len(highs) and highs[i] is not None else round(closes[i], 4),
                "low": round(lows[i], 4) if i < len(lows) and lows[i] is not None else round(closes[i], 4),
                "close": round(closes[i], 4),
                "volume": int(volumes[i]) if i < len(volumes) and volumes[i] is not None else 0,
                "in_window": date_str >= cutoff_date,
            })
        
        return daily
    except Exception:
        return []


@router.get("/{ticker}/candles")
def get_candles(
    ticker: str,
    resolution: str = Query(default="D", enum=["D", "W", "M"]),
    days: int = Query(default=365, ge=1, le=5000),
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = ticker.upper()

        fetch_days = days + 260
        end_date   = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=fetch_days)).strftime("%Y-%m-%d")

        daily = []
        
        # Try SimFin first
        try:
            data = simfin_get("/companies/prices/compact", {
                "ticker": t,
                "start":  start_date,
                "end":    end_date,
            })

            if data and len(data) > 0:
                company_data = data[0]
                cols = company_data.get("columns", [])
                rows = company_data.get("data", [])

                if cols and rows:
                    col_map = {c.lower().strip(): i for i, c in enumerate(cols)}

                    def get_col(row, *names):
                        for name in names:
                            idx = col_map.get(name.lower())
                            if idx is not None and idx < len(row) and row[idx] is not None:
                                try:
                                    return float(row[idx])
                                except (TypeError, ValueError):
                                    continue
                        return None

                    cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

                    for row in rows:
                        date_idx = col_map.get("date", 0)
                        date_str = str(row[date_idx]).strip() if date_idx < len(row) else None
                        if not date_str or len(date_str) < 8:
                            continue

                        close_val = get_col(row,
                            "adj. close", "adjclose", "adjusted close",
                            "close", "last closing price", "price"
                        )
                        if close_val is None:
                            continue

                        open_val  = get_col(row, "open")  or close_val
                        high_val  = get_col(row, "high")  or close_val
                        low_val   = get_col(row, "low")   or close_val
                        vol_val = get_col(row, "volume", "adj. volume") or 0

                        try:
                            dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
                            ts = int((dt - datetime(1970, 1, 1)).total_seconds())
                        except ValueError:
                            continue

                        daily.append({
                            "time":    ts,
                            "date":    date_str[:10],
                            "open":    round(open_val,  4),
                            "high":    round(high_val,  4),
                            "low":     round(low_val,   4),
                            "close":   round(close_val, 4),
                            "volume":  int(vol_val),
                            "in_window": date_str[:10] >= cutoff_date,
                        })
        except Exception:
            pass
        
        # Fallback 1: Finnhub
        if len(daily) < 10:
            daily = fetch_finnhub_candles(t, days)
        
        # Fallback 2: TwelveData (rate limited to 8/min)
        print(f"[TWELVEDATA] Checking for {t}: have_key={bool(TWELVEDATA_KEY)}, rate_ok={_check_twelvedata_rate_limit()}")
        if len(daily) < 10 and TWELVEDATA_KEY and _check_twelvedata_rate_limit():
            try:
                _record_twelvedata_call()
                cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
                print(f"[TWELVEDATA] Fetching data for {t}")
                
                with httpx.Client(timeout=30) as client:
                    res = client.get(
                        f"{TWELVEDATA_BASE}/time_series",
                        params={
                            "symbol": t,
                            "interval": "1day",
                            "start_date": (datetime.now() - timedelta(days=days+30)).strftime("%Y-%m-%d"),
                            "end_date": datetime.now().strftime("%Y-%m-%d"),
                            "apikey": TWELVEDATA_KEY
                        }
                    )
                    data = res.json()
                    print(f"[TWELVEDATA] Response for {t}: status={data.get('status')}, values_count={len(data.get('values', []))}")
                
                if data.get("status") == "ok" and "values" in data:
                    for item in data["values"]:
                        try:
                            date_str = item["datetime"]
                            if date_str < cutoff_date:
                                continue
                            close_val = float(item["close"])
                            open_val = float(item.get("open", close_val))
                            high_val = float(item.get("high", close_val))
                            low_val = float(item.get("low", close_val))
                            vol_val = int(float(item.get("volume", 0)))
                            
                            dt = datetime.strptime(date_str, "%Y-%m-%d")
                            ts = int((dt - datetime(1970, 1, 1)).total_seconds())
                            
                            daily.append({
                                "time": ts,
                                "date": date_str,
                                "open": round(open_val, 4),
                                "high": round(high_val, 4),
                                "low": round(low_val, 4),
                                "close": round(close_val, 4),
                                "volume": vol_val,
                                "in_window": True,
                            })
                        except Exception:
                            continue
            except Exception as e:
                print(f"[TWELVEDATA] Error for {t}: {e}")
        
        if not daily:
            raise HTTPException(
                status_code=404, 
                detail=f"Date indisponibile pentru {t}. Această acțiune este listată recent sau are volum de tranzacționare redus. Corelația va fi calculată folosind proxy prin sector."
            )

        daily.sort(key=lambda x: x["time"])

        def aggregate(rows_in, period):
            buckets = {}
            for r in rows_in:
                dt = datetime.strptime(r["date"], "%Y-%m-%d")
                if period == "W":
                    monday = dt - timedelta(days=dt.weekday())
                    key = monday.strftime("%Y-%m-%d")
                else:
                    key = dt.strftime("%Y-%m-01")
                if key not in buckets:
                    buckets[key] = []
                buckets[key].append(r)

            out = []
            for key in sorted(buckets.keys()):
                g = buckets[key]
                dt_key = datetime.strptime(key, "%Y-%m-%d")
                ts = int((dt_key - datetime(1970, 1, 1)).total_seconds())
                in_win = any(r["in_window"] for r in g)
                out.append({
                    "time":      ts,
                    "date":      key,
                    "open":      g[0]["open"],
                    "high":      max(r["high"]   for r in g),
                    "low":       min(r["low"]    for r in g),
                    "close":     g[-1]["close"],
                    "volume":    sum(r["volume"] for r in g),
                    "in_window": in_win,
                })
            return out

        if resolution == "W":
            all_candles = aggregate(daily, "W")
        elif resolution == "M":
            all_candles = aggregate(daily, "M")
        else:
            all_candles = daily

        if not all_candles:
            raise HTTPException(status_code=404, detail="No candles after aggregation")

        closes_series = pd.Series([c["close"] for c in all_candles])

        ma21   = closes_series.rolling(21).mean()
        ma50   = closes_series.rolling(50).mean()
        ma200  = closes_series.rolling(200).mean()

        bb_upper, bb_mid, bb_lower = calculate_bollinger_bands(closes_series)
        rsi_series  = calculate_rsi(closes_series)
        macd_line, signal_line = calculate_macd(closes_series)
        macd_hist = macd_line - signal_line

        ema9 = closes_series.ewm(span=9, adjust=False).mean()

        def safe(series, i):
            try:
                v = series.iloc[i]
                return None if pd.isna(v) else clean_value(round(float(v), 4))
            except Exception:
                return None

        for i, c in enumerate(all_candles):
            c["ma21"]        = safe(ma21,       i)
            c["ma50"]        = safe(ma50,        i)
            c["ma200"]       = safe(ma200,       i)
            c["ema9"]        = safe(ema9,        i)
            c["bb_upper"]    = safe(bb_upper,    i)
            c["bb_mid"]      = safe(bb_mid,      i)
            c["bb_lower"]    = safe(bb_lower,    i)
            c["rsi"]         = safe(rsi_series,  i)
            c["macd"]        = safe(macd_line,   i)
            c["macd_signal"] = safe(signal_line, i)
            c["macd_hist"]   = safe(macd_hist,   i)

        result = [c for c in all_candles if c.get("in_window", True)]
        for c in result:
            c.pop("date",      None)
            c.pop("in_window", None)

        return {
            "ticker":     t,
            "resolution": resolution,
            "count":      len(result),
            "candles":    result,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Candle error: {str(e)}")

# ─── BETA ENDPOINT ───────────────────────────────────────────

@router.get("/{ticker}/beta")
def get_beta(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    """Calculate Beta from price history vs SPY (S&P 500 ETF)."""
    try:
        t = ticker.upper()
        
        # Try to get from Finnhub first
        try:
            metrics = finnhub_get("/stock/metric", {"symbol": t, "metric": "all"})
            beta = metrics.get("metric", {}).get("beta")
            if beta is not None and not np.isnan(beta):
                return {"ticker": t, "beta": round(float(beta), 2), "source": "finnhub"}
        except Exception:
            pass
        
        # Calculate from price history
        def get_prices_for_beta(symbol: str, days: int = 365) -> pd.Series:
            try:
                cutoff = datetime.now() - timedelta(days=days)
                start_date = cutoff.strftime("%Y-%m-%d")
                end_date = datetime.now().strftime("%Y-%m-%d")
                headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
                
                with httpx.Client(timeout=30) as client:
                    res = client.get(
                        f"{SIMFIN_BASE}/companies/prices/compact",
                        params={"ticker": symbol, "start": start_date, "end": end_date},
                        headers=headers,
                    )
                    data = res.json()
                
                if data and len(data) > 0:
                    company_data = data[0]
                    cols = company_data.get("columns", [])
                    rows = company_data.get("data", [])
                    
                    if cols and rows:
                        col_map = {c.lower(): i for i, c in enumerate(cols)}
                        date_idx = col_map.get("date", 0)
                        close_idx = None
                        
                        for name in ["adj. close", "close", "last closing price"]:
                            if name in col_map:
                                close_idx = col_map[name]
                                break
                        
                        if close_idx is not None:
                            series = {}
                            for row in rows:
                                try:
                                    date_str = str(row[date_idx])
                                    close_val = row[close_idx]
                                    if close_val is not None:
                                        date = datetime.strptime(date_str, "%Y-%m-%d")
                                        series[date] = float(close_val)
                                except (ValueError, IndexError, TypeError):
                                    continue
                            
                            if len(series) >= 30:
                                return pd.Series(series).sort_index()
            except Exception:
                pass
            
            # Fallback to Finnhub
            try:
                end_ts = int(datetime.now().timestamp())
                start_ts = int((datetime.now() - timedelta(days=days + 30)).timestamp())
                
                with httpx.Client(timeout=15) as client:
                    res = client.get(
                        f"{FINNHUB_BASE}/stock/candle",
                        params={
                            "symbol": symbol,
                            "resolution": "D",
                            "from": start_ts,
                            "to": end_ts,
                            "token": FINNHUB_KEY
                        }
                    )
                    data = res.json()
                
                if data.get("s") == "ok":
                    timestamps = data.get("t", [])
                    closes = data.get("c", [])
                    
                    series = {}
                    for ts, close in zip(timestamps, closes):
                        if close is not None:
                            date = datetime.fromtimestamp(ts)
                            series[date] = float(close)
                    
                    if len(series) >= 30:
                        return pd.Series(series).sort_index()
            except Exception:
                pass
            
            return pd.Series(dtype=float)
        
        # Get prices for stock and SPY
        stock_prices = get_prices_for_beta(t, 365)
        spy_prices = get_prices_for_beta("SPY", 365)
        
        if stock_prices.empty or spy_prices.empty:
            return {"ticker": t, "beta": None, "source": "none", "error": "Insufficient price data"}
        
        # Align dates
        combined = pd.DataFrame({'stock': stock_prices, 'spy': spy_prices}).dropna()
        if len(combined) < 30:
            return {"ticker": t, "beta": None, "source": "none", "error": "Insufficient overlapping data"}
        
        # Calculate daily returns
        stock_returns = combined['stock'].pct_change().dropna()
        spy_returns = combined['spy'].pct_change().dropna()
        
        # Calculate beta
        covariance = stock_returns.cov(spy_returns)
        spy_variance = spy_returns.var()
        
        if spy_variance == 0:
            return {"ticker": t, "beta": None, "source": "none", "error": "Cannot calculate beta"}
        
        beta = covariance / spy_variance
        
        return {"ticker": t, "beta": round(beta, 2), "source": "calculated"}
    
    except Exception as e:
        return {"ticker": ticker.upper(), "beta": None, "source": "error", "error": str(e)}
