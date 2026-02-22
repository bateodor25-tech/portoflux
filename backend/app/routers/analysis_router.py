from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import numpy as np
import pandas as pd
import yfinance as yf
from collections import defaultdict
from datetime import datetime, timedelta

import models
import auth
from database import get_db

router = APIRouter(prefix="/analysis", tags=["Analysis"])


# ─── HELPERS ────────────────────────────────────────────────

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


def clean_value(val):
    if val is None:
        return None
    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
        return None
    return round(val, 4) if isinstance(val, float) else val


# ─── PORTFOLIO STATISTICS ────────────────────────────────────

@router.get("/{portfolio_id}/statistics")
def get_portfolio_statistics(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    # Verificam portofoliul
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

    # Descarcam date istorice (1 an)
    try:
        raw = yf.download(tickers + ["SPY"], period="1y", auto_adjust=True, progress=False)
        if isinstance(raw.columns, pd.MultiIndex):
            prices = raw["Close"]
        else:
            prices = raw[["Close"]]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Eroare la descarcarea datelor: {str(e)}")

    # Calculam returns zilnice
    returns = prices.pct_change().dropna()

    # Separam SPY de restul
    spy_returns = returns["SPY"] if "SPY" in returns.columns else None
    stock_returns = returns.drop(columns=["SPY"], errors="ignore")

    # Calculam ponderile portofoliului bazate pe valoare
    current_prices = {}
    for ticker in tickers:
        try:
            current_prices[ticker] = yf.Ticker(ticker).fast_info.last_price
        except:
            current_prices[ticker] = None

    portfolio_values = {}
    total_value = 0
    for ticker, data in holdings.items():
        price = current_prices.get(ticker)
        if price:
            val = data["shares"] * price
            portfolio_values[ticker] = val
            total_value += val

    weights = {}
    for ticker, val in portfolio_values.items():
        weights[ticker] = val / total_value if total_value > 0 else 1 / len(tickers)

    # Returns ponderate ale portofoliului
    portfolio_returns = pd.Series(0.0, index=stock_returns.index)
    for ticker in tickers:
        if ticker in stock_returns.columns and ticker in weights:
            portfolio_returns += stock_returns[ticker] * weights[ticker]

    # ─── METRICI ────────────────────────────────────────────
    trading_days = 252
    risk_free_rate = 0.05 / trading_days  # 5% anual

    # Sharpe Ratio
    excess_returns = portfolio_returns - risk_free_rate
    sharpe = (excess_returns.mean() / portfolio_returns.std()) * np.sqrt(trading_days)

    # Sortino Ratio (penalizeaza doar volatilitatea negativa)
    downside_returns = portfolio_returns[portfolio_returns < 0]
    downside_std = downside_returns.std() * np.sqrt(trading_days)
    sortino = ((portfolio_returns.mean() - risk_free_rate) * trading_days) / downside_std if downside_std > 0 else None

    # Max Drawdown
    cumulative = (1 + portfolio_returns).cumprod()
    rolling_max = cumulative.cummax()
    drawdown = (cumulative - rolling_max) / rolling_max
    max_drawdown = drawdown.min()

    # VaR (Value at Risk) 95% si 99%
    var_95 = np.percentile(portfolio_returns, 5)
    var_99 = np.percentile(portfolio_returns, 1)

    # Beta si Alpha fata de S&P500
    beta = None
    alpha = None
    if spy_returns is not None:
        aligned = pd.concat([portfolio_returns, spy_returns], axis=1).dropna()
        aligned.columns = ["portfolio", "spy"]
        if len(aligned) > 10:
            cov_matrix = np.cov(aligned["portfolio"], aligned["spy"])
            beta = cov_matrix[0, 1] / cov_matrix[1, 1]
            alpha = (portfolio_returns.mean() - risk_free_rate - beta * (spy_returns.mean() - risk_free_rate)) * trading_days

    # Volatilitate anualizata
    volatility = portfolio_returns.std() * np.sqrt(trading_days)

    # Return total anual
    annual_return = portfolio_returns.mean() * trading_days

    # Calmar Ratio
    calmar = annual_return / abs(max_drawdown) if max_drawdown != 0 else None

    # ─── CORELATIE MATRIX ───────────────────────────────────
    correlation_matrix = []
    if len(tickers) > 1:
        corr = stock_returns[tickers].corr()
        for t1 in tickers:
            for t2 in tickers:
                if t1 in corr.columns and t2 in corr.index:
                    correlation_matrix.append({
                        "ticker1": t1,
                        "ticker2": t2,
                        "correlation": clean_value(corr.loc[t2, t1])
                    })

    # ─── SECTOR ALLOCATION ──────────────────────────────────
    sector_allocation = {}
    for ticker in tickers:
        try:
            info = yf.Ticker(ticker).info
            sector = info.get("sector", "Unknown")
            val = portfolio_values.get(ticker, 0)
            sector_allocation[sector] = sector_allocation.get(sector, 0) + val
        except:
            sector_allocation["Unknown"] = sector_allocation.get("Unknown", 0) + portfolio_values.get(ticker, 0)

    sector_pct = [
        {"sector": s, "value": round(v, 2), "percentage": round(v / total_value * 100, 2)}
        for s, v in sector_allocation.items()
    ]

    # ─── PORTFOLIO EVOLUTION ────────────────────────────────
    evolution = []
    for date, cum_val in cumulative.items():
        evolution.append({
            "date": date.strftime("%Y-%m-%d"),
            "value": clean_value(cum_val)
        })

    return {
        "portfolio_id": portfolio_id,
        "tickers": tickers,
        "weights": {k: round(v * 100, 2) for k, v in weights.items()},
        "total_value": round(total_value, 2),
        "metrics": {
            "annual_return": clean_value(annual_return * 100),
            "volatility": clean_value(volatility * 100),
            "sharpe_ratio": clean_value(sharpe),
            "sortino_ratio": clean_value(sortino),
            "max_drawdown": clean_value(max_drawdown * 100),
            "var_95": clean_value(var_95 * 100),
            "var_99": clean_value(var_99 * 100),
            "beta": clean_value(beta),
            "alpha": clean_value(alpha * 100) if alpha else None,
            "calmar_ratio": clean_value(calmar),
        },
        "correlation_matrix": correlation_matrix,
        "sector_allocation": sector_pct,
        "evolution": evolution,
        "interpretations": {
            "sharpe": "Excelent" if sharpe and sharpe > 2 else "Bun" if sharpe and sharpe > 1 else "Acceptabil" if sharpe and sharpe > 0 else "Slab",
            "beta": "Agresiv (mai volatil decat piata)" if beta and beta > 1.2 else "Moderat" if beta and beta > 0.8 else "Defensiv (mai putin volatil decat piata)" if beta else "N/A",
            "max_drawdown": "Risc redus" if max_drawdown and abs(max_drawdown) < 0.1 else "Risc moderat" if abs(max_drawdown) < 0.2 else "Risc ridicat",
            "var_95": f"Probabilitate de 95% ca pierderea zilnica sa nu depaseasca {abs(round(var_95 * 100, 2))}%"
        }
    }