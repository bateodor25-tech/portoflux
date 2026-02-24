from fastapi import APIRouter, HTTPException, Depends, Query
import httpx
import pandas as pd
import numpy as np
import auth
import models
import os
from datetime import datetime, timedelta

router = APIRouter(prefix="/stocks", tags=["Stocks"])

SIMFIN_KEY = os.getenv("SIMFIN_API_KEY", "")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"
SIMFIN_BASE = "https://backend.simfin.com/api/v3"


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

        revenue_raw = get_val("Revenue", "Total Revenue", "revenuePerShareTTM")
        rev_growth_raw = get_val("Revenue Growth (YoY)", "revenueGrowthTTMYoy")
        rev_growth = rev_growth_raw if rev_growth_raw is not None and abs(rev_growth_raw) > 1 else (rev_growth_raw * 100 if rev_growth_raw is not None else None)

        return {
            "ticker": t,
            "name": profile.get("name"),
            "sector": profile.get("finnhubIndustry"),
            "industry": profile.get("finnhubIndustry"),
            "description": profile.get("description"),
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
            "pe_ratio": clean_value(get_val("P/E (Diluted)", "P/E", "peBasicExclExtraTTM")),
            "forward_pe": clean_value(get_val("peTTM")),
            "pb_ratio": clean_value(get_val("P/B", "Price to Book Value", "pbQuarterly")),
            "ps_ratio": clean_value(get_val("P/S", "psTTM")),
            "eps": clean_value(get_val("EPS Diluted", "EPS", "epsBasicExclExtraItemsTTM")),
            "eps_forward": None,
            "revenue": clean_value(revenue_raw),
            "revenue_growth": clean_value(rev_growth),
            "profit_margin": clean_value(pm),
            "operating_margin": clean_value(get_val("Operating Margin", "operatingMarginTTM")),
            "roe": clean_value(roe),
            "roa": clean_value(get_val("Return on Assets", "ROA", "roaTTM")),
            "debt_to_equity": clean_value(get_val("Debt to Equity", "D/E (Book)", "totalDebt/totalEquityQuarterly")),
            "free_cash_flow": clean_value(get_val("Free Cash Flow", "FCF Per Share Basic")),
            "dividend_yield": clean_value(get_val("Dividend Yield", "dividendYieldIndicatedAnnual")),
            "payout_ratio": clean_value(get_val("Dividend Payout Ratio")),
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

        period_days = {"1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730, "5y": 1825}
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
            raise HTTPException(status_code=404, detail=f"Nu exista date pentru {t}")

        company_data = data[0]
        cols = company_data.get("columns", [])
        rows = company_data.get("data", [])

        if not cols or not rows:
            raise HTTPException(status_code=404, detail=f"Nu exista date pentru {t}")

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
#
# Formula (din lucrarea de licenta):
#   VALUE    = (rank_Graham_Upside + rank_PB_inv + rank_PS_inv) / 3
#   GROWTH   = (rank_Revenue_CAGR + rank_FCF_CAGR + rank_ROIC + rank_Momentum) / 4
#   FINAL    = (VALUE + GROWTH) / 2
#
# rank_X   = percentila companiei fata de peers din acelasi sector (0-100)
# _inv     = inversat: valori mai mici = rank mai mare (mai bun)
# Graham Upside = (EPS * (8.5 + 2g) - Price) / Price, unde g = Revenue CAGR
# Momentum = media Return_6M si Return_12M

@router.get("/{ticker}/flux-score")
def get_flux_score(
    ticker: str,
    current_user: models.User = Depends(auth.get_current_user)
):
    try:
        t = ticker.upper()

        # ── 1. Obtine peers din Finnhub ──────────────────────
        try:
            peers_raw = finnhub_get("/stock/peers", {"symbol": t})
            all_tickers = list(dict.fromkeys([t] + [p for p in peers_raw if p != t]))[:16]
        except Exception:
            all_tickers = [t]

        # ── 2. Helper: fetch fundamentale pentru un ticker ───
        def fetch_fundamentals(tick: str) -> dict:
            result = {"ticker": tick}
            try:
                # Ratios SimFin
                ratio_data = {}
                try:
                    sf_ratios = simfin_get("/companies/ratios/compact", {"ticker": tick})
                    if sf_ratios and len(sf_ratios) > 0:
                        r = sf_ratios[0]
                        cols = r.get("columns", [])
                        rows = r.get("data", [])
                        if cols and rows:
                            ratio_data = dict(zip(cols, rows[-1]))
                except Exception:
                    pass

                # Income statement TTM (curent + anterior pentru CAGR)
                pl_data, pl_prev = {}, {}
                try:
                    sf_pl = simfin_get("/companies/statements/compact", {
                        "ticker": tick, "statements": "pl", "period": "ttm"
                    })
                    if sf_pl and len(sf_pl) > 0:
                        stmt = sf_pl[0]
                        cols = stmt.get("columns", [])
                        rows = stmt.get("data", [])
                        if cols and rows:
                            pl_data = dict(zip(cols, rows[-1]))
                            if len(rows) >= 2:
                                pl_prev = dict(zip(cols, rows[-2]))
                except Exception:
                    pass

                # Cash flow TTM
                cf_data, cf_prev = {}, {}
                try:
                    sf_cf = simfin_get("/companies/statements/compact", {
                        "ticker": tick, "statements": "cf", "period": "ttm"
                    })
                    if sf_cf and len(sf_cf) > 0:
                        stmt = sf_cf[0]
                        cols = stmt.get("columns", [])
                        rows = stmt.get("data", [])
                        if cols and rows:
                            cf_data = dict(zip(cols, rows[-1]))
                            if len(rows) >= 2:
                                cf_prev = dict(zip(cols, rows[-2]))
                except Exception:
                    pass

                def safe_float(src, *keys):
                    """Extrage prima valoare numerica valida din sursa data."""
                    for key in keys:
                        val = src.get(key)
                        if val is not None:
                            try:
                                v = float(val)
                                if not (np.isnan(v) or np.isinf(v)):
                                    return v
                            except (TypeError, ValueError):
                                continue
                    return None

                def get_num(*keys):
                    """Cauta in toate sursele."""
                    for src in [ratio_data, pl_data, cf_data]:
                        v = safe_float(src, *keys)
                        if v is not None:
                            return v
                    return None

                # Pret curent
                try:
                    q = finnhub_get("/quote", {"symbol": tick})
                    result["price"] = clean_value(q.get("c"))
                except Exception:
                    result["price"] = None

                # P/B si P/S (inversat in formula - mai mic = mai bun)
                result["pb"] = get_num("P/B", "Price to Book Value")
                result["ps"] = get_num("P/S", "Price to Sales")

                # EPS pentru Graham
                result["eps"] = get_num("EPS Diluted", "EPS")

                # Revenue CAGR (YoY aproximare)
                rev_curr = safe_float(pl_data, "Revenue", "Total Revenue")
                rev_prev = safe_float(pl_prev, "Revenue", "Total Revenue")
                if rev_curr and rev_prev and rev_prev != 0:
                    result["revenue_cagr"] = (rev_curr / rev_prev - 1) * 100
                else:
                    raw = get_num("Revenue Growth (YoY)")
                    if raw is not None:
                        result["revenue_cagr"] = raw if abs(raw) > 1 else raw * 100
                    else:
                        result["revenue_cagr"] = None

                # FCF CAGR
                fcf_curr = safe_float(cf_data, "Free Cash Flow", "Net Cash from Operating Activities")
                fcf_prev = safe_float(cf_prev, "Free Cash Flow", "Net Cash from Operating Activities")
                if fcf_curr and fcf_prev and fcf_prev != 0 and fcf_curr > 0 and fcf_prev > 0:
                    result["fcf_cagr"] = (fcf_curr / fcf_prev - 1) * 100
                else:
                    result["fcf_cagr"] = None

                # ROIC (fallback la ROE ca proxy)
                roic_raw = get_num("Return on Invested Capital", "ROIC")
                if roic_raw is not None:
                    result["roic"] = roic_raw if abs(roic_raw) > 1 else roic_raw * 100
                else:
                    roe_raw = get_num("Return on Equity", "ROE")
                    if roe_raw is not None:
                        result["roic"] = roe_raw if abs(roe_raw) > 1 else roe_raw * 100
                    else:
                        result["roic"] = None

                # Graham Upside = (EPS * (8.5 + 2g) - Price) / Price
                eps = result.get("eps")
                price = result.get("price")
                g = result.get("revenue_cagr")
                if eps and price and price > 0 and g is not None:
                    g_pct = g if abs(g) <= 100 else g / 100
                    graham_val = eps * (8.5 + 2 * g_pct)
                    result["graham_upside"] = (graham_val - price) / price * 100
                else:
                    result["graham_upside"] = None

            except Exception:
                pass

            return result

        # ── 3. Helper: fetch momentum pentru un ticker ───────
        def fetch_momentum(tick: str) -> dict:
            try:
                end_date = datetime.now().strftime("%Y-%m-%d")
                start_date = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")
                headers = {"Authorization": f"api-key {SIMFIN_KEY}"}
                with httpx.Client(timeout=20) as client:
                    res = client.get(
                        f"{SIMFIN_BASE}/companies/prices/compact",
                        params={"ticker": tick, "start": start_date, "end": end_date},
                        headers=headers
                    )
                    data = res.json()

                if not data or len(data) == 0:
                    return {}

                company_data = data[0]
                cols = company_data.get("columns", [])
                rows = company_data.get("data", [])
                if not cols or not rows:
                    return {}

                col_map = {c.lower(): i for i, c in enumerate(cols)}
                date_idx = col_map.get("date", 0)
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
                current_p = prices[sorted_dates[-1]]

                def closest_price(target_date_str):
                    target = datetime.strptime(target_date_str, "%Y-%m-%d")
                    closest = min(sorted_dates, key=lambda d: abs(
                        (datetime.strptime(d, "%Y-%m-%d") - target).days
                    ))
                    return prices.get(closest)

                p6m = closest_price((datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d"))
                p12m = closest_price((datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d"))

                mom_6m = (current_p / p6m - 1) * 100 if p6m else None
                mom_12m = (current_p / p12m - 1) * 100 if p12m else None
                valid = [x for x in [mom_6m, mom_12m] if x is not None]
                mom_avg = sum(valid) / len(valid) if valid else None

                return {"momentum_6m": mom_6m, "momentum_12m": mom_12m, "momentum": mom_avg}

            except Exception:
                return {}

        # ── 4. Fetch date pentru toti peers ──────────────────
        peers_data = []
        for tick in all_tickers:
            try:
                fund = fetch_fundamentals(tick)
                mom = fetch_momentum(tick)
                peers_data.append({**fund, **mom})
            except Exception:
                peers_data.append({"ticker": tick})

        # ── 5. Calcul percentile rank ─────────────────────────
        def percentile_rank(all_vals: list, target_val, inverted=False) -> float:
            valid = [v for v in all_vals if v is not None and not np.isnan(float(v)) and not np.isinf(float(v))]
            if not valid or target_val is None:
                return 50.0
            if inverted:
                # Mai mic e mai bun -> rank invers
                rank = sum(1 for v in valid if v >= target_val) / len(valid) * 100
            else:
                rank = sum(1 for v in valid if v <= target_val) / len(valid) * 100
            return round(rank, 2)

        target = next((d for d in peers_data if d["ticker"] == t), None)
        if not target:
            raise HTTPException(status_code=404, detail="Nu s-au putut obtine date pentru ticker")

        # Colecteaza valorile tuturor peers pentru fiecare metrica
        def all_vals(key):
            return [d.get(key) for d in peers_data]

        rank_graham   = percentile_rank(all_vals("graham_upside"), target.get("graham_upside"), inverted=False)
        rank_pb_inv   = percentile_rank(all_vals("pb"),            target.get("pb"),            inverted=True)
        rank_ps_inv   = percentile_rank(all_vals("ps"),            target.get("ps"),            inverted=True)
        rank_rev_cagr = percentile_rank(all_vals("revenue_cagr"),  target.get("revenue_cagr"),  inverted=False)
        rank_fcf_cagr = percentile_rank(all_vals("fcf_cagr"),      target.get("fcf_cagr"),      inverted=False)
        rank_roic     = percentile_rank(all_vals("roic"),          target.get("roic"),          inverted=False)
        rank_momentum = percentile_rank(all_vals("momentum"),      target.get("momentum"),      inverted=False)

        # ── 6. Scoruri compuse ────────────────────────────────
        value_score  = (rank_graham + rank_pb_inv + rank_ps_inv) / 3
        growth_score = (rank_rev_cagr + rank_fcf_cagr + rank_roic + rank_momentum) / 4
        final_score  = (value_score + growth_score) / 2

        # ── 7. Badge ──────────────────────────────────────────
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

        return {
            "ticker": t,
            "flux_score":   round(final_score,  1),
            "value_score":  round(value_score,  1),
            "growth_score": round(growth_score, 1),
            "badge": badge,
            "peers_count": len([d for d in peers_data if d["ticker"] != t]),
            "breakdown": {
                "graham_upside": clean_value(target.get("graham_upside")),
                "pb":            clean_value(target.get("pb")),
                "ps":            clean_value(target.get("ps")),
                "revenue_cagr":  clean_value(target.get("revenue_cagr")),
                "fcf_cagr":      clean_value(target.get("fcf_cagr")),
                "roic":          clean_value(target.get("roic")),
                "momentum_6m":   clean_value(target.get("momentum_6m")),
                "momentum_12m":  clean_value(target.get("momentum_12m")),
            },
            "ranks": {
                "graham_upside": rank_graham,
                "pb_inv":        rank_pb_inv,
                "ps_inv":        rank_ps_inv,
                "revenue_cagr":  rank_rev_cagr,
                "fcf_cagr":      rank_fcf_cagr,
                "roic":          rank_roic,
                "momentum":      rank_momentum,
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Eroare Flux Score: {str(e)}")