from fastapi import APIRouter, HTTPException, Depends, Query
import httpx
import pandas as pd
import numpy as np
import auth
import models
import os
from datetime import datetime, timedelta

router = APIRouter(prefix="/stocks", tags=["Stocks"])

ALPHAVANTAGE_KEY = os.getenv("ALPHAVANTAGE_API_KEY", "")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
AV_BASE = "https://www.alphavantage.co/query"


def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return val


def finnhub_get(path: str, params: dict = {}):
    params["token"] = FINNHUB_KEY
    with httpx.Client(timeout=15) as client:
        res = client.get(f"{FINNHUB_BASE}{path}", params=params)
        res.raise_for_status()
        return res.json()


def av_get(params: dict):
    params["apikey"] = ALPHAVANTAGE_KEY
    with httpx.Client(timeout=30) as client:
        res = client.get(AV_BASE, params=params)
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
        metrics_data = finnhub_get("/stock/metric", {"symbol": t, "metric": "all"})
        metrics = metrics_data.get("metric", {})

        if not profile.get("name"):
            raise HTTPException(status_code=404, detail=f"Ticker {t} negasit")

        return {
            "ticker": t,
            "name": profile.get("name"),
            "sector": profile.get("finnhubIndustry"),
            "industry": profile.get("finnhubIndustry"),
            "description": None,
            "website": profile.get("weburl"),
            "country": profile.get("country"),
            "currency": profile.get("currency", "USD"),
            "current_price": clean_value(quote.get("c")),
            "previous_close": clean_value(quote.get("pc")),
            "open": clean_value(quote.get("o")),
            "day_high": clean_value(quote.get("h")),
            "day_low": clean_value(quote.get("l")),
            "week_52_high": clean_value(metrics.get("52WeekHigh")),
            "week_52_low": clean_value(metrics.get("52WeekLow")),
            "market_cap": clean_value(profile.get("marketCapitalization", 0) * 1e6) if profile.get("marketCapitalization") else None,
            "pe_ratio": clean_value(metrics.get("peBasicExclExtraTTM")),
            "forward_pe": clean_value(metrics.get("peTTM")),
            "pb_ratio": clean_value(metrics.get("pbQuarterly")),
            "ps_ratio": clean_value(metrics.get("psTTM")),
            "eps": clean_value(metrics.get("epsBasicExclExtraItemsTTM")),
            "eps_forward": None,
            "revenue": clean_value(metrics.get("revenuePerShareTTM")),
            "revenue_growth": clean_value(metrics.get("revenueGrowthTTMYoy")),
            "profit_margin": clean_value(metrics.get("netProfitMarginTTM")),
            "operating_margin": clean_value(metrics.get("operatingMarginTTM")),
            "roe": clean_value(metrics.get("roeTTM")),
            "roa": clean_value(metrics.get("roaTTM")),
            "debt_to_equity": clean_value(metrics.get("totalDebt/totalEquityQuarterly")),
            "free_cash_flow": None,
            "dividend_yield": clean_value(metrics.get("dividendYieldIndicatedAnnual")),
            "payout_ratio": None,
            "beta": clean_value(metrics.get("beta")),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Eroare: {str(e)}")


# ─── PRETURI ISTORICE ────────────────────────────────────────

@router.get("/{ticker}/history")
def get_stock_history(
    ticker: str,
    period: str = Query(default="1y", enum=["1mo", "3mo", "6mo", "1y", "2y", "5y"]),
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = ticker.upper()

        # Alpha Vantage - date zilnice compacte (ultimii 2 ani) sau full (5 ani)
        output_size = "compact" if period in ["1mo", "3mo", "6mo", "1y"] else "full"
        data = av_get({
            "function": "TIME_SERIES_DAILY",
            "symbol": t,
            "outputsize": output_size,
        })

        if "Error Message" in data:
            raise HTTPException(status_code=404, detail=f"Ticker {t} negasit")
        
        if "Note" in data or "Information" in data:
            note = data.get("Note") or data.get("Information", "")
            raise HTTPException(
                status_code=429, 
                detail="Limita API Alpha Vantage depasita. Incearca din nou in 1 minut sau schimba perioada la 1y sau mai putin."
            )

        time_series = data.get("Time Series (Daily)", {})
        if not time_series:
            raise HTTPException(status_code=404, detail=f"Nu exista date pentru {t}")

        # Filtram dupa perioada
        period_days = {"1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730, "5y": 1825}
        days = period_days.get(period, 365)
        cutoff = datetime.now() - timedelta(days=days)

        rows = []
        for date_str, values in sorted(time_series.items()):
            date = datetime.strptime(date_str, "%Y-%m-%d")
            if date >= cutoff:
                rows.append({
                    "date": date_str,
                    "open": float(values["1. open"]),
                    "high": float(values["2. high"]),
                    "low": float(values["3. low"]),
                    "close": float(values["4. close"]),
                    "volume": int(values["5. volume"]),
                })

        if not rows:
            raise HTTPException(status_code=404, detail=f"Nu exista date pentru {t}")

        closes = pd.Series([r["close"] for r in rows])
        rsi_series = calculate_rsi(closes)
        macd_line, signal_line = calculate_macd(closes)
        bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(closes)
        sma200 = closes.rolling(window=200).mean()

        result = []
        for i, row in enumerate(rows):
            result.append({
                **row,
                "rsi": clean_value(round(rsi_series.iloc[i], 2)) if not pd.isna(rsi_series.iloc[i]) else None,
                "macd": clean_value(round(macd_line.iloc[i], 4)) if not pd.isna(macd_line.iloc[i]) else None,
                "bb_upper": clean_value(round(bb_upper.iloc[i], 2)) if not pd.isna(bb_upper.iloc[i]) else None,
                "bb_lower": clean_value(round(bb_lower.iloc[i], 2)) if not pd.isna(bb_lower.iloc[i]) else None,
            })

        last_rsi = rsi_series.dropna().iloc[-1] if not rsi_series.dropna().empty else None
        rsi_signal = None
        if last_rsi:
            rsi_signal = "oversold" if last_rsi < 35 else "overbought" if last_rsi > 65 else "neutral"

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
                "rsi": {"value": clean_value(round(last_rsi, 2)) if last_rsi else None, "signal": rsi_signal},
                "macd": {"value": clean_value(round(last_macd, 4)) if last_macd else None, "signal": macd_signal},
                "bollinger": {"signal": bb_signal},
                "sma200": {"signal": sma200_signal}
            }
        }

    except HTTPException:
        raise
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