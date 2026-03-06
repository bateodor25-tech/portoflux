from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from scipy.optimize import minimize
import numpy as np
import pandas as pd
import httpx
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta

import models
import auth
from database import get_db

router = APIRouter(prefix="/analysis", tags=["Analysis"])

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
TWELVEDATA_KEY = os.getenv("TWELVEDATA_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
SIMFIN_BASE = "https://backend.simfin.com/api/v3"
TWELVEDATA_BASE = "https://api.twelvedata.com"

# Sector ETF mapping for correlation proxy
SECTOR_ETFS = {
    "Technology": "XLK",
    "Communication Services": "XLC",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Energy": "XLE",
    "Financials": "XLF",
    "Health Care": "XLV",
    "Industrials": "XLI",
    "Materials": "XLB",
    "Real Estate": "XLRE",
    "Utilities": "XLU",
    "Unknown": "SPY",  # Fallback to S&P 500
}

# Rate limiting for TwelveData: 8 calls per minute
_twelvedata_calls = []
MAX_TWELVEDATA_CALLS = 8


def _check_twelvedata_rate_limit():
    """Check if we can make a TwelveData API call (max 8/min)."""
    global _twelvedata_calls
    now = datetime.now()
    # Remove calls older than 1 minute
    _twelvedata_calls = [t for t in _twelvedata_calls if (now - t).seconds < 60]
    return len(_twelvedata_calls) < MAX_TWELVEDATA_CALLS


def _record_twelvedata_call():
    """Record a TwelveData API call."""
    global _twelvedata_calls
    _twelvedata_calls.append(datetime.now())


def twelvedata_prices(ticker: str, days: int = 365) -> pd.Series:
    """Fetch price history from TwelveData (fallback for small caps)."""
    print(f"[TWELVEDATA-ANALYSIS] Checking for {ticker}: have_key={bool(TWELVEDATA_KEY)}, rate_ok={_check_twelvedata_rate_limit()}")
    if not TWELVEDATA_KEY or not _check_twelvedata_rate_limit():
        return pd.Series(dtype=float)
    
    try:
        _record_twelvedata_call()
        print(f"[TWELVEDATA-ANALYSIS] Fetching for {ticker}")
        
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        with httpx.Client(timeout=30) as client:
            res = client.get(
                f"{TWELVEDATA_BASE}/time_series",
                params={
                    "symbol": ticker,
                    "interval": "1day",
                    "start_date": start_date.strftime("%Y-%m-%d"),
                    "end_date": end_date.strftime("%Y-%m-%d"),
                    "apikey": TWELVEDATA_KEY
                }
            )
            data = res.json()
        
        print(f"[TWELVEDATA-ANALYSIS] Response for {ticker}: status={data.get('status')}, values={len(data.get('values', []))}")
        
        if data.get("status") != "ok" or "values" not in data:
            return pd.Series(dtype=float)
        
        values = data["values"]
        if not values or len(values) < 10:
            return pd.Series(dtype=float)
        
        series = {}
        for item in values:
            try:
                date = datetime.strptime(item["datetime"], "%Y-%m-%d")
                close = float(item["close"])
                series[date] = close
            except (ValueError, TypeError):
                continue
        
        if len(series) >= 10:
            return pd.Series(series).sort_index()
    except Exception as e:
        print(f"[TWELVEDATA] Error for {ticker}: {e}")
    
    return pd.Series(dtype=float)


def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return round(val, 4) if isinstance(val, float) else val


def finnhub_quote(ticker: str):
    try:
        with httpx.Client(timeout=10) as client:
            res = client.get(f"{FINNHUB_BASE}/quote", params={"symbol": ticker, "token": FINNHUB_KEY})
            data = res.json()
            price = data.get("c")
            return float(price) if price and price > 0 else None
    except Exception:
        return None


def finnhub_sector(ticker: str) -> str:
    try:
        with httpx.Client(timeout=10) as client:
            res = client.get(f"{FINNHUB_BASE}/stock/profile2", params={"symbol": ticker, "token": FINNHUB_KEY})
            data = res.json()
            return data.get("finnhubIndustry") or "Unknown"
    except Exception:
        return "Unknown"


def finnhub_candles(ticker: str, days: int = 365) -> pd.Series:
    """Fetch price history from Finnhub as fallback."""
    try:
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        with httpx.Client(timeout=15) as client:
            res = client.get(
                f"{FINNHUB_BASE}/stock/candle",
                params={
                    "symbol": ticker,
                    "resolution": "D",
                    "from": int(start_date.timestamp()),
                    "to": int(end_date.timestamp()),
                    "token": FINNHUB_KEY
                }
            )
            data = res.json()
        
        if data.get("s") != "ok":
            return pd.Series(dtype=float)
        
        timestamps = data.get("t", [])
        closes = data.get("c", [])
        
        if not timestamps or not closes:
            return pd.Series(dtype=float)
        
        series = {}
        for ts, close in zip(timestamps, closes):
            if close is not None:
                date = datetime.fromtimestamp(ts)
                series[date] = float(close)
        
        return pd.Series(series).sort_index()
    except Exception:
        return pd.Series(dtype=float)


def fetch_prices(ticker: str, days: int = 365, max_retries: int = 3) -> pd.Series:
    """Fetch price history - tries Finnhub first (more reliable), then SimFin, then TwelveData."""
    
    # Try Finnhub first (more reliable for free tier)
    for attempt in range(max_retries):
        try:
            finnhub_data = finnhub_candles(ticker, days)
            if len(finnhub_data) >= 10:
                return finnhub_data
            if attempt < max_retries - 1:
                time.sleep(0.5)  # Wait before retry
        except Exception:
            if attempt < max_retries - 1:
                time.sleep(0.5)
    
    # Fallback 1: SimFin
    try:
        cutoff = datetime.now() - timedelta(days=days)
        start_date = cutoff.strftime("%Y-%m-%d")
        end_date = datetime.now().strftime("%Y-%m-%d")
        headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
        
        with httpx.Client(timeout=30) as client:
            res = client.get(
                f"{SIMFIN_BASE}/companies/prices/compact",
                params={"ticker": ticker, "start": start_date, "end": end_date},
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
                    
                    if len(series) >= 10:
                        return pd.Series(series).sort_index()
    except Exception:
        pass
    
    # Fallback 2: TwelveData
    return twelvedata_prices(ticker, days)


# Keep old function for backward compatibility
def simfin_prices(ticker: str, days: int = 365) -> pd.Series:
    """Fetch price history from SimFin with Finnhub fallback."""
    return fetch_prices(ticker, days)


def get_portfolio_holdings(portfolio_id: int, db: Session):
    transactions = db.query(models.Transaction).filter(
        models.Transaction.portfolio_id == portfolio_id
    ).all()
    holdings = defaultdict(lambda: {"shares": 0, "total_cost": 0})
    for t in transactions:
        if t.transaction_type.value == "buy":
            holdings[t.ticker]["shares"] += t.shares
            holdings[t.ticker]["total_cost"] += t.shares * t.price_per_share + t.fees
        elif t.transaction_type.value == "sell":
            holdings[t.ticker]["shares"] -= t.shares
            holdings[t.ticker]["total_cost"] -= t.shares * t.price_per_share
    return {k: v for k, v in holdings.items() if v["shares"] > 0}


# ─── STATISTICS ──────────────────────────────────────────────

@router.get("/{portfolio_id}/statistics")
def get_portfolio_statistics(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    holdings = get_portfolio_holdings(portfolio_id, db)
    if not holdings:
        raise HTTPException(status_code=400, detail="Portofoliul nu are holdings")

    tickers = list(holdings.keys())

    # Get price data for all holdings
    price_series = {}
    missing_data_tickers = []  # Track tickers without price data
    ticker_sectors = {}  # Track sectors for proxy
    
    # Delay between API calls to avoid rate limits (SimFin free tier)
    API_DELAY = 0.2  # 200ms between calls
    
    for i, ticker in enumerate(tickers + ["SPY"]):
        try:
            if i > 0:
                time.sleep(API_DELAY)
            series = fetch_prices(ticker, days=365)
            if not series.empty:
                price_series[ticker] = series
        except Exception:
            pass
    
    # Identify tickers without price data
    for ticker in tickers:
        if ticker not in price_series:
            missing_data_tickers.append(ticker)
    
    # Get sector info for missing tickers and fetch sector ETFs
    if missing_data_tickers:
        # Query sectors from database
        for ticker in missing_data_tickers:
            screener_data = db.query(models.ScreenerData).filter(
                models.ScreenerData.ticker == ticker
            ).first()
            if screener_data and screener_data.sector:
                ticker_sectors[ticker] = screener_data.sector
            else:
                ticker_sectors[ticker] = "Unknown"
        
        # Fetch sector ETF prices for unique sectors
        unique_sectors = set(ticker_sectors.values())
        for i, sector in enumerate(unique_sectors):
            etf = SECTOR_ETFS.get(sector, "SPY")
            if etf not in price_series:
                try:
                    if i > 0:
                        time.sleep(API_DELAY)
                    series = fetch_prices(etf, days=365)
                    if not series.empty:
                        price_series[etf] = series
                except Exception:
                    pass
    
    if not price_series or not any(t in price_series for t in tickers):
        raise HTTPException(status_code=500, detail="Nu s-au putut obtine date de pret.")

    prices_df = pd.DataFrame(price_series).dropna(how="all")
    returns = prices_df.pct_change().dropna()
    spy_returns = returns["SPY"] if "SPY" in returns.columns else None
    stock_returns = returns.drop(columns=["SPY"], errors="ignore")

    current_prices = {ticker: finnhub_quote(ticker) for ticker in tickers}

    portfolio_values = {}
    total_value = 0
    for ticker, data in holdings.items():
        price = current_prices.get(ticker)
        if price:
            val = data["shares"] * price
            portfolio_values[ticker] = val
            total_value += val

    if total_value == 0:
        weights = {t: 1 / len(tickers) for t in tickers}
    else:
        weights = {t: portfolio_values.get(t, 0) / total_value for t in tickers}

    available = [t for t in tickers if t in stock_returns.columns]
    portfolio_returns = pd.Series(0.0, index=stock_returns.index)
    for ticker in available:
        portfolio_returns += stock_returns[ticker] * weights.get(ticker, 0)

    if portfolio_returns.empty or portfolio_returns.std() == 0:
        raise HTTPException(status_code=400, detail="Date insuficiente pentru calcul")

    trading_days = 252
    risk_free_rate = 0.05 / trading_days

    sharpe = clean_value(float(((portfolio_returns.mean() - risk_free_rate) / portfolio_returns.std()) * np.sqrt(trading_days)))
    downside = portfolio_returns[portfolio_returns < 0]
    downside_std = float(downside.std()) * np.sqrt(trading_days) if len(downside) > 0 else 0
    sortino = clean_value(float(((portfolio_returns.mean() - risk_free_rate) * trading_days) / downside_std)) if downside_std > 0 else None

    cumulative = (1 + portfolio_returns).cumprod()
    rolling_max = cumulative.cummax()
    drawdown = (cumulative - rolling_max) / rolling_max
    max_drawdown = float(drawdown.min())

    var_95 = float(np.percentile(portfolio_returns, 5))
    var_99 = float(np.percentile(portfolio_returns, 1))
    volatility = float(portfolio_returns.std() * np.sqrt(trading_days))
    annual_return = float(portfolio_returns.mean() * trading_days)
    calmar = clean_value(float(annual_return / abs(max_drawdown))) if max_drawdown != 0 else None

    beta = None
    alpha = None
    if spy_returns is not None:
        aligned = pd.concat([portfolio_returns, spy_returns], axis=1).dropna()
        aligned.columns = ["portfolio", "spy"]
        if len(aligned) > 10:
            cov_matrix = np.cov(aligned["portfolio"], aligned["spy"])
            beta = clean_value(float(cov_matrix[0, 1] / cov_matrix[1, 1]))
            alpha_val = (portfolio_returns.mean() - risk_free_rate - (beta or 0) * (spy_returns.mean() - risk_free_rate)) * trading_days
            alpha = clean_value(float(alpha_val))

    # Build complete correlation matrix for ALL tickers
    correlation_matrix = []
    proxy_tickers = {}  # Track which tickers use sector proxy
    
    # Get actual correlations for available tickers
    actual_corrs = {}
    if len(available) > 1:
        corr = stock_returns[available].corr()
        for t1 in available:
            actual_corrs[t1] = {}
            for t2 in available:
                actual_corrs[t1][t2] = clean_value(float(corr.loc[t2, t1]))
    
    # Build complete correlation matrix for ALL tickers (available + missing)
    all_tickers = list(set(available + missing_data_tickers))
    
    for t1 in all_tickers:
        for t2 in all_tickers:
            # Self-correlation is always 1
            if t1 == t2:
                correlation_matrix.append({
                    "ticker1": t1,
                    "ticker2": t2,
                    "correlation": 1.0,
                    "is_proxy": t1 not in available
                })
                continue
            
            # Both have real data
            if t1 in available and t2 in available:
                correlation_matrix.append({
                    "ticker1": t1,
                    "ticker2": t2,
                    "correlation": actual_corrs[t1][t2],
                    "is_proxy": False
                })
                continue
            
            # At least one is missing - use sector-based proxy
            s1 = ticker_sectors.get(t1, "Unknown")
            s2 = ticker_sectors.get(t2, "Unknown")
            
            # Same sector = higher correlation, different = lower
            if s1 != "Unknown" and s2 != "Unknown" and s1 == s2:
                proxy_value = 0.6  # Same sector stocks tend to move together
            else:
                proxy_value = 0.2  # Different sectors = lower correlation
            
            # Try to use actual ETF correlation if available
            etf1 = SECTOR_ETFS.get(s1, "SPY") if s1 != "Unknown" else "SPY"
            etf2 = SECTOR_ETFS.get(s2, "SPY") if s2 != "Unknown" else "SPY"
            
            if etf1 in stock_returns.columns and t2 in available:
                try:
                    etf_corr = stock_returns[etf1].corr(stock_returns[t2])
                    if not pd.isna(etf_corr):
                        proxy_value = clean_value(float(etf_corr))
                except:
                    pass
            elif etf2 in stock_returns.columns and t1 in available:
                try:
                    etf_corr = stock_returns[etf2].corr(stock_returns[t1])
                    if not pd.isna(etf_corr):
                        proxy_value = clean_value(float(etf_corr))
                except:
                    pass
            
            correlation_matrix.append({
                "ticker1": t1,
                "ticker2": t2,
                "correlation": proxy_value,
                "is_proxy": True
            })
            
            # Track proxy usage
            if t1 not in available:
                proxy_tickers[t1] = {
                    "sector": s1,
                    "proxy_etf": etf1,
                    "reason": "Date insuficiente pentru calcul"
                }
            if t2 not in available:
                proxy_tickers[t2] = {
                    "sector": s2,
                    "proxy_etf": etf2,
                    "reason": "Date insuficiente pentru calcul"
                }

    sector_allocation = {}
    for ticker in tickers:
        sector = finnhub_sector(ticker)
        val = portfolio_values.get(ticker, 0)
        sector_allocation[sector] = sector_allocation.get(sector, 0) + val

    sector_pct = [
        {
            "sector": s,
            "value": round(v, 2),
            "percentage": round(v / total_value * 100, 2) if total_value > 0 else 0
        }
        for s, v in sector_allocation.items()
    ]

    evolution = [
        {"date": date.strftime("%Y-%m-%d"), "value": clean_value(float(val))}
        for date, val in cumulative.items()
    ]

    # Combine available tickers with proxy tickers for complete list
    all_tickers = list(set(available + missing_data_tickers))
    
    # DEBUG logging
    print(f"[ANALYSIS DEBUG] Portfolio tickers: {tickers}")
    print(f"[ANALYSIS DEBUG] Available (with data): {available}")
    print(f"[ANALYSIS DEBUG] Missing data: {missing_data_tickers}")
    print(f"[ANALYSIS DEBUG] All tickers returned: {all_tickers}")
    print(f"[ANALYSIS DEBUG] Correlation matrix entries: {len(correlation_matrix)}")
    
    return {
        "portfolio_id": portfolio_id,
        "tickers": all_tickers,
        "tickers_with_real_data": available,
        "tickers_with_proxy": proxy_tickers,
        "weights": {k: round(v * 100, 2) for k, v in weights.items()},
        "total_value": round(total_value, 2),
        "metrics": {
            "annual_return": clean_value(annual_return * 100),
            "volatility": clean_value(volatility * 100),
            "sharpe_ratio": sharpe,
            "sortino_ratio": sortino,
            "max_drawdown": clean_value(max_drawdown * 100),
            "var_95": clean_value(var_95 * 100),
            "var_99": clean_value(var_99 * 100),
            "beta": beta,
            "alpha": clean_value(alpha * 100) if alpha is not None else None,
            "calmar_ratio": calmar,
        },
        "correlation_matrix": correlation_matrix,
        "sector_allocation": sector_pct,
        "evolution": evolution,
        "interpretations": {
            "sharpe": "Excelent" if sharpe and sharpe > 2 else "Bun" if sharpe and sharpe > 1 else "Acceptabil" if sharpe and sharpe > 0 else "Slab",
            "beta": "Agresiv (mai volatil decat piata)" if beta and beta > 1.2 else "Moderat" if beta and beta > 0.8 else "Defensiv" if beta else "N/A",
            "max_drawdown": "Risc redus" if abs(max_drawdown) < 0.1 else "Risc moderat" if abs(max_drawdown) < 0.2 else "Risc ridicat",
            "var_95": f"Probabilitate de 95% ca pierderea zilnica sa nu depaseasca {abs(round(var_95 * 100, 2))}%"
        }
    }


# ─── MONTE CARLO SIMULATION ──────────────────────────────────

@router.get("/{portfolio_id}/monte-carlo")
def get_monte_carlo(
    portfolio_id: int,
    simulations: int = Query(default=500, ge=100, le=2000),
    days: int = Query(default=252, ge=30, le=504),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    holdings = get_portfolio_holdings(portfolio_id, db)
    if not holdings:
        raise HTTPException(status_code=400, detail="Portofoliul nu are holdings")

    tickers = list(holdings.keys())

    price_series = {}
    API_DELAY = 0.2  # 200ms between calls to avoid rate limits
    for i, ticker in enumerate(tickers):
        try:
            if i > 0:
                time.sleep(API_DELAY)
            series = fetch_prices(ticker, days=730)
            if not series.empty:
                price_series[ticker] = series
        except Exception:
            pass

    if not price_series:
        raise HTTPException(status_code=500, detail="Nu s-au putut obtine date de pret")

    prices_df = pd.DataFrame(price_series).dropna(how="all")
    returns = prices_df.pct_change().dropna()

    current_prices = {ticker: finnhub_quote(ticker) for ticker in tickers}
    portfolio_values = {}
    total_value = 0
    for ticker, data in holdings.items():
        price = current_prices.get(ticker)
        if price:
            val = data["shares"] * price
            portfolio_values[ticker] = val
            total_value += val

    if total_value == 0:
        raise HTTPException(status_code=400, detail="Nu s-au putut obtine preturi curente")

    available = [t for t in tickers if t in returns.columns]
    if not available:
        raise HTTPException(status_code=400, detail="Date insuficiente")

    weights = np.array([portfolio_values.get(t, 0) / total_value for t in available])
    weights = weights / weights.sum()

    port_returns = returns[available].values @ weights

    # Bootstrap Monte Carlo
    np.random.seed(42)
    sim_paths = np.zeros((simulations, days + 1))
    sim_paths[:, 0] = total_value

    for i in range(simulations):
        sampled_returns = np.random.choice(port_returns, size=days, replace=True)
        cumulative = total_value * np.cumprod(1 + sampled_returns)
        sim_paths[i, 1:] = cumulative

    percentiles = [5, 25, 50, 75, 95]
    pct_paths = {}
    for p in percentiles:
        pct_paths[f"p{p}"] = np.percentile(sim_paths, p, axis=0).tolist()

    final_values = sim_paths[:, -1]

    stats_final = {
        "initial_value": round(total_value, 2),
        "expected_value": round(float(np.mean(final_values)), 2),
        "median_value": round(float(np.median(final_values)), 2),
        "p5_value": round(float(np.percentile(final_values, 5)), 2),
        "p95_value": round(float(np.percentile(final_values, 95)), 2),
        "prob_profit": round(float(np.mean(final_values > total_value) * 100), 1),
        "prob_loss_10pct": round(float(np.mean(final_values < total_value * 0.9) * 100), 1),
        "expected_return_pct": round(float((np.mean(final_values) / total_value - 1) * 100), 2),
        "var_95_pct": round(float((np.percentile(final_values, 5) / total_value - 1) * 100), 2),
    }

    hist_counts, hist_edges = np.histogram(final_values, bins=20)
    histogram = [
        {
            "range_low": round(float(hist_edges[i]), 0),
            "range_high": round(float(hist_edges[i + 1]), 0),
            "count": int(hist_counts[i]),
            "pct": round(float(hist_counts[i] / simulations * 100), 1)
        }
        for i in range(len(hist_counts))
    ]

    step = max(1, days // 50)
    time_axis = list(range(0, days + 1, step))
    chart_paths = {k: [v[i] for i in time_axis] for k, v in pct_paths.items()}

    return {
        "portfolio_id": portfolio_id,
        "simulations": simulations,
        "days": days,
        "initial_value": round(total_value, 2),
        "stats": stats_final,
        "paths": chart_paths,
        "time_axis": time_axis,
        "histogram": histogram,
    }


# ─── MARKOWITZ OPTIMIZATION ──────────────────────────────────

@router.get("/{portfolio_id}/markowitz")
def get_markowitz(
    portfolio_id: int,
    n_portfolios: int = Query(default=2000, ge=500, le=10000),
    max_weight: int = Query(default=100, ge=10, le=100),
    min_weight: int = Query(default=0,   ge=0,  le=50),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    portfolio = db.query(models.Portfolio).filter(
        models.Portfolio.id == portfolio_id,
        models.Portfolio.user_id == current_user.id
    ).first()
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portofoliu negasit")

    holdings = get_portfolio_holdings(portfolio_id, db)
    if not holdings:
        raise HTTPException(status_code=400, detail="Portofoliul nu are holdings")

    tickers = list(holdings.keys())
    if len(tickers) < 2:
        raise HTTPException(status_code=400, detail="Markowitz necesita minim 2 active")

    # Fetch preturi (2 ani)
    price_series = {}
    API_DELAY = 0.2  # 200ms between calls to avoid rate limits
    for i, ticker in enumerate(tickers):
        try:
            if i > 0:
                time.sleep(API_DELAY)
            series = fetch_prices(ticker, days=730)
            if not series.empty:
                price_series[ticker] = series
        except Exception:
            pass

    if len(price_series) < 2:
        raise HTTPException(status_code=400, detail="Date insuficiente pentru optimizare")

    prices_df = pd.DataFrame(price_series).dropna(how="all").dropna(axis=1, how="any")
    available = list(prices_df.columns)

    if len(available) < 2:
        raise HTTPException(status_code=400, detail="Date insuficiente dupa curatare")

    returns = prices_df.pct_change().dropna()
    trading_days = 252
    risk_free_annual = 0.05

    # Returns si covarianta anualizate
    mean_returns = returns.mean() * trading_days
    cov_matrix   = returns.cov()  * trading_days
    cov_values   = cov_matrix.values
    n = len(available)

    # ── Portofoliu curent ────────────────────────────────────
    current_prices = {ticker: finnhub_quote(ticker) for ticker in available}
    portfolio_values = {}
    total_value = 0
    for ticker in available:
        price = current_prices.get(ticker)
        data  = holdings.get(ticker)
        if price and data:
            val = data["shares"] * price
            portfolio_values[ticker] = val
            total_value += val

    current_weights = np.array([
        portfolio_values.get(t, 0) / total_value if total_value > 0 else 1 / n
        for t in available
    ])
    current_weights = current_weights / current_weights.sum()

    # ── Helpers ──────────────────────────────────────────────
    def portfolio_stats(w):
        ret    = float(np.dot(w, mean_returns))
        vol    = float(np.sqrt(w @ cov_values @ w))
        sharpe = (ret - risk_free_annual) / vol if vol > 0 else 0
        return ret, vol, sharpe

    max_w = max_weight / 100.0
    min_w = min_weight / 100.0

    # Validate feasibility: daca min_w * n > 1, e imposibil
    if min_w * n > 1.0:
        min_w = 0.0

    bounds      = tuple((min_w, max_w) for _ in range(n))
    constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}]
    w0          = np.full(n, 1.0 / n)  # start uniform

    # ── 1. Max Sharpe via scipy SLSQP ────────────────────────
    def neg_sharpe(w):
        ret = float(np.dot(w, mean_returns))
        vol = float(np.sqrt(w @ cov_values @ w))
        return -(ret - risk_free_annual) / vol if vol > 0 else 0.0

    res_sharpe = minimize(
        neg_sharpe, w0,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000}
    )
    w_max_sharpe = res_sharpe.x if res_sharpe.success else w0.copy()
    w_max_sharpe = np.clip(w_max_sharpe, min_w, max_w)
    w_max_sharpe /= w_max_sharpe.sum()

    # ── 2. Min Volatility via scipy SLSQP ────────────────────
    def portfolio_vol(w):
        return float(np.sqrt(w @ cov_values @ w))

    res_minvol = minimize(
        portfolio_vol, w0,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000}
    )
    w_min_vol = res_minvol.x if res_minvol.success else w0.copy()
    w_min_vol = np.clip(w_min_vol, min_w, max_w)
    w_min_vol /= w_min_vol.sum()

    # ── 3. Frontiera eficienta (min vol per nivel de return) ──
    ret_min_vol,    _, _ = portfolio_stats(w_min_vol)
    ret_max_sharpe, _, _ = portfolio_stats(w_max_sharpe)

    # Extinde frontiera de la min_vol pana la maximul posibil
    ret_low  = min(ret_min_vol, ret_max_sharpe)
    ret_high = max(float(mean_returns.max()), ret_max_sharpe)
    target_returns = np.linspace(ret_low, ret_high, 60)

    frontier_points = []
    for target in target_returns:
        constraints_f = [
            {"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
            {"type": "eq", "fun": lambda w, r=target: float(np.dot(w, mean_returns)) - r},
        ]
        res_f = minimize(
            portfolio_vol, w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints_f,
            options={"ftol": 1e-10, "maxiter": 500}
        )
        if res_f.success:
            w_f = np.clip(res_f.x, min_w, max_w)
            w_f /= w_f.sum()
            f_ret, f_vol, f_sharpe = portfolio_stats(w_f)
            frontier_points.append({
                "volatility": round(f_vol * 100, 3),
                "return":     round(f_ret * 100, 3),
                "sharpe":     round(f_sharpe, 3),
            })

    # ── 4. Scatter decorativ (portofolii random) ──────────────
    # Separat complet de Max Sharpe / Min Vol care sunt calculate exact
    np.random.seed(42)
    scatter_results = []
    attempts = 0
    while len(scatter_results) < n_portfolios and attempts < n_portfolios * 10:
        attempts += 1
        w = np.random.dirichlet(np.ones(n))
        w = np.clip(w, min_w, max_w)
        if w.sum() == 0:
            continue
        w /= w.sum()
        if np.any(w > max_w + 0.01) or np.any(w < min_w - 0.01):
            continue
        ret, vol, sharpe = portfolio_stats(w)
        scatter_results.append({
            "return":     round(ret * 100, 3),
            "volatility": round(vol * 100, 3),
            "sharpe":     round(sharpe, 3),
        })

    # Returnam toate punctele - frontend-ul randeaza cu SVG custom eficient

    # ── 5. Stats finale ───────────────────────────────────────
    curr_ret, curr_vol, curr_sharpe = portfolio_stats(current_weights)
    ms_ret,   ms_vol,   ms_sharpe  = portfolio_stats(w_max_sharpe)
    mv_ret,   mv_vol,   mv_sharpe  = portfolio_stats(w_min_vol)

    return {
        "portfolio_id": portfolio_id,
        "tickers": available,
        "scatter":  scatter_results,
        "frontier": frontier_points,
        "current_portfolio": {
            "return":     round(curr_ret * 100, 3),
            "volatility": round(curr_vol * 100, 3),
            "sharpe":     round(curr_sharpe, 3),
            "weights":    {t: round(float(w) * 100, 1) for t, w in zip(available, current_weights)},
        },
        "max_sharpe_portfolio": {
            "return":     round(ms_ret * 100, 3),
            "volatility": round(ms_vol * 100, 3),
            "sharpe":     round(ms_sharpe, 3),
            "weights":    {t: round(float(w) * 100, 1) for t, w in zip(available, w_max_sharpe)},
        },
        "min_vol_portfolio": {
            "return":     round(mv_ret * 100, 3),
            "volatility": round(mv_vol * 100, 3),
            "sharpe":     round(mv_sharpe, 3),
            "weights":    {t: round(float(w) * 100, 1) for t, w in zip(available, w_min_vol)},
        },
    }