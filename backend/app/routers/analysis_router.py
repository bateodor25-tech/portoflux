from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import numpy as np
import pandas as pd
import httpx
import os
from collections import defaultdict
from datetime import datetime, timedelta

import models
import auth
from database import get_db

router = APIRouter(prefix="/analysis", tags=["Analysis"])

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
SIMFIN_BASE = "https://backend.simfin.com/api/v3"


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


def simfin_prices(ticker: str, days: int = 365) -> pd.Series:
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
    if not data or len(data) == 0:
        return pd.Series(dtype=float)
    company_data = data[0]
    cols = company_data.get("columns", [])
    rows = company_data.get("data", [])
    if not cols or not rows:
        return pd.Series(dtype=float)
    col_map = {c.lower(): i for i, c in enumerate(cols)}
    date_idx = col_map.get("date", 0)
    close_idx = None
    for name in ["adj. close", "close", "last closing price"]:
        if name in col_map:
            close_idx = col_map[name]
            break
    if close_idx is None:
        return pd.Series(dtype=float)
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
    return pd.Series(series).sort_index()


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

    price_series = {}
    for ticker in tickers + ["SPY"]:
        try:
            series = simfin_prices(ticker, days=365)
            if not series.empty:
                price_series[ticker] = series
        except Exception:
            pass

    if not price_series or not any(t in price_series for t in tickers):
        raise HTTPException(status_code=500, detail="Nu s-au putut obtine date de pret de la SimFin. Verifica ca tickerele sunt listate pe SimFin (US stocks).")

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

    correlation_matrix = []
    if len(available) > 1:
        corr = stock_returns[available].corr()
        for t1 in available:
            for t2 in available:
                correlation_matrix.append({"ticker1": t1, "ticker2": t2, "correlation": clean_value(float(corr.loc[t2, t1]))})

    sector_allocation = {}
    for ticker in tickers:
        sector = finnhub_sector(ticker)
        val = portfolio_values.get(ticker, 0)
        sector_allocation[sector] = sector_allocation.get(sector, 0) + val

    sector_pct = [
        {"sector": s, "value": round(v, 2), "percentage": round(v / total_value * 100, 2) if total_value > 0 else 0}
        for s, v in sector_allocation.items()
    ]

    evolution = [
        {"date": date.strftime("%Y-%m-%d"), "value": clean_value(float(val))}
        for date, val in cumulative.items()
    ]

    return {
        "portfolio_id": portfolio_id,
        "tickers": available,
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