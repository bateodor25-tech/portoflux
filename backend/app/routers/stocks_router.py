from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional
import yfinance as yf
import pandas as pd
import numpy as np
import auth
import models

router = APIRouter(prefix="/stocks", tags=["Stocks"])


# ─── HELPER: INDICATORI TEHNICI ─────────────────────────────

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
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def calculate_bollinger_bands(prices: pd.Series, period: int = 20):
    sma = prices.rolling(window=period).mean()
    std = prices.rolling(window=period).std()
    upper = sma + (std * 2)
    lower = sma - (std * 2)
    return upper, sma, lower


def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return val


# ─── INFO COMPANIE ───────────────────────────────────────────

@router.get("/{ticker}/info")
def get_stock_info(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        stock = yf.Ticker(ticker.upper())
        info = stock.info
        fast_info = stock.fast_info

        return {
            "ticker": ticker.upper(),
            "name": info.get("longName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "description": info.get("longBusinessSummary"),
            "website": info.get("website"),
            "employees": info.get("fullTimeEmployees"),
            "country": info.get("country"),
            "currency": info.get("currency", "USD"),

            # Preturi
            "current_price": clean_value(fast_info.last_price),
            "previous_close": clean_value(fast_info.previous_close),
            "open": clean_value(fast_info.open),
            "day_high": clean_value(info.get("dayHigh")),
            "day_low": clean_value(info.get("dayLow")),
            "week_52_high": clean_value(info.get("fiftyTwoWeekHigh")),
            "week_52_low": clean_value(info.get("fiftyTwoWeekLow")),
            "volume": clean_value(info.get("averageVolume")),
            "market_cap": clean_value(info.get("marketCap")),

            # Fundamentale
            "pe_ratio": clean_value(info.get("trailingPE")),
            "forward_pe": clean_value(info.get("forwardPE")),
            "pb_ratio": clean_value(info.get("priceToBook")),
            "ps_ratio": clean_value(info.get("priceToSalesTrailing12Months")),
            "eps": clean_value(info.get("trailingEps")),
            "eps_forward": clean_value(info.get("forwardEps")),
            "revenue": clean_value(info.get("totalRevenue")),
            "revenue_growth": clean_value(info.get("revenueGrowth")),
            "earnings_growth": clean_value(info.get("earningsGrowth")),
            "profit_margin": clean_value(info.get("profitMargins")),
            "operating_margin": clean_value(info.get("operatingMargins")),
            "roe": clean_value(info.get("returnOnEquity")),
            "roa": clean_value(info.get("returnOnAssets")),
            "debt_to_equity": clean_value(info.get("debtToEquity")),
            "free_cash_flow": clean_value(info.get("freeCashflow")),
            "dividend_yield": clean_value(info.get("dividendYield")),
            "payout_ratio": clean_value(info.get("payoutRatio")),
            "beta": clean_value(info.get("beta")),
        }
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Ticker {ticker} negasit sau eroare: {str(e)}")


# ─── PRETURI ISTORICE + INDICATORI TEHNICI ──────────────────

@router.get("/{ticker}/history")
def get_stock_history(
    ticker: str,
    period: str = Query(default="1y", enum=["1mo", "3mo", "6mo", "1y", "2y", "5y"]),
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        stock = yf.Ticker(ticker.upper())
        df = stock.history(period=period)

        if df.empty:
            raise HTTPException(status_code=404, detail=f"Nu exista date pentru {ticker}")

        # Calculam indicatorii tehnici
        df["SMA20"] = df["Close"].rolling(window=20).mean()
        df["SMA50"] = df["Close"].rolling(window=50).mean()
        df["SMA200"] = df["Close"].rolling(window=200).mean()
        df["EMA12"] = df["Close"].ewm(span=12, adjust=False).mean()
        df["EMA26"] = df["Close"].ewm(span=26, adjust=False).mean()
        df["RSI"] = calculate_rsi(df["Close"])

        macd, signal, histogram = calculate_macd(df["Close"])
        df["MACD"] = macd
        df["MACD_Signal"] = signal
        df["MACD_Histogram"] = histogram

        bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(df["Close"])
        df["BB_Upper"] = bb_upper
        df["BB_Middle"] = bb_middle
        df["BB_Lower"] = bb_lower

        # Convertim in lista de dictionare
        result = []
        for date, row in df.iterrows():
            result.append({
                "date": date.strftime("%Y-%m-%d"),
                "open": clean_value(round(row["Open"], 2)),
                "high": clean_value(round(row["High"], 2)),
                "low": clean_value(round(row["Low"], 2)),
                "close": clean_value(round(row["Close"], 2)),
                "volume": clean_value(int(row["Volume"])),
                "sma20": clean_value(round(row["SMA20"], 2)) if not pd.isna(row["SMA20"]) else None,
                "sma50": clean_value(round(row["SMA50"], 2)) if not pd.isna(row["SMA50"]) else None,
                "sma200": clean_value(round(row["SMA200"], 2)) if not pd.isna(row["SMA200"]) else None,
                "ema12": clean_value(round(row["EMA12"], 2)) if not pd.isna(row["EMA12"]) else None,
                "ema26": clean_value(round(row["EMA26"], 2)) if not pd.isna(row["EMA26"]) else None,
                "rsi": clean_value(round(row["RSI"], 2)) if not pd.isna(row["RSI"]) else None,
                "macd": clean_value(round(row["MACD"], 4)) if not pd.isna(row["MACD"]) else None,
                "macd_signal": clean_value(round(row["MACD_Signal"], 4)) if not pd.isna(row["MACD_Signal"]) else None,
                "macd_histogram": clean_value(round(row["MACD_Histogram"], 4)) if not pd.isna(row["MACD_Histogram"]) else None,
                "bb_upper": clean_value(round(row["BB_Upper"], 2)) if not pd.isna(row["BB_Upper"]) else None,
                "bb_middle": clean_value(round(row["BB_Middle"], 2)) if not pd.isna(row["BB_Middle"]) else None,
                "bb_lower": clean_value(round(row["BB_Lower"], 2)) if not pd.isna(row["BB_Lower"]) else None,
            })

        # Semnal RSI curent
        last_rsi = df["RSI"].dropna().iloc[-1] if not df["RSI"].dropna().empty else None
        rsi_signal = None
        if last_rsi:
            if last_rsi < 35:
                rsi_signal = "oversold"
            elif last_rsi > 70:
                rsi_signal = "overbought"
            else:
                rsi_signal = "neutral"

        # Semnal MACD curent
        last_macd = df["MACD"].dropna().iloc[-1] if not df["MACD"].dropna().empty else None
        last_signal_val = df["MACD_Signal"].dropna().iloc[-1] if not df["MACD_Signal"].dropna().empty else None
        macd_signal = None
        if last_macd and last_signal_val:
            macd_signal = "bullish" if last_macd > last_signal_val else "bearish"

        # Semnal Bollinger Bands curent
        last_close = df["Close"].iloc[-1]
        last_bb_upper = df["BB_Upper"].dropna().iloc[-1] if not df["BB_Upper"].dropna().empty else None
        last_bb_lower = df["BB_Lower"].dropna().iloc[-1] if not df["BB_Lower"].dropna().empty else None
        bb_signal = None
        if last_bb_upper and last_bb_lower:
            if last_close > last_bb_upper:
                bb_signal = "overbought"
            elif last_close < last_bb_lower:
                bb_signal = "oversold"
            else:
                bb_signal = "neutral"

        # Semnal SMA200
        sma200_series = df["SMA200"].dropna()
        sma200_signal = None
        if not sma200_series.empty:
            sma200_signal = "bullish" if last_close > sma200_series.iloc[-1] else "bearish"

        return {
            "ticker": ticker.upper(),
            "period": period,
            "data": result,
            "signals": {
                "rsi": {
                    "value": clean_value(round(last_rsi, 2)) if last_rsi else None,
                    "signal": rsi_signal
                },
                "macd": {
                    "value": clean_value(round(last_macd, 4)) if last_macd else None,
                    "signal": macd_signal
                },
                "bollinger": {
                    "signal": bb_signal
                },
                "sma200": {
                    "signal": sma200_signal
                }
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── SEARCH TICKER ───────────────────────────────────────────

@router.get("/search/{query}")
def search_ticker(
    query: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        ticker = yf.Ticker(query.upper())
        info = ticker.info
        if not info.get("longName"):
            raise HTTPException(status_code=404, detail="Ticker negasit")
        return {
            "ticker": query.upper(),
            "name": info.get("longName"),
            "sector": info.get("sector"),
            "current_price": clean_value(ticker.fast_info.last_price),
            "market_cap": clean_value(info.get("marketCap")),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Ticker negasit: {str(e)}")