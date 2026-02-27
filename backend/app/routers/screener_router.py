"""
Screener Router — DB-backed, SimFin bulk fundamentals (ALL US companies)

Flow:
  GET  /screener/stocks   → citeste din DB (instant)
  POST /screener/refresh  → declanseaza background refresh

Refresh strategy (inspirat din notebooks):
  1. sf.load_companies() + sf.load_industries() — metadata + sector
  2. sf.load_income(quarterly)   — Revenue, Net Income, EPS, Gross, EBIT
  3. sf.load_balance(quarterly)  — Equity, Assets, Liabilities, Shares
  4. sf.load_cashflow(quarterly) — OCF, Capex → FCF
  5. sf.load_shareprices(latest) — pret curent, 52w high/low
  6. Calcul TTM + metrici din raw data
  7. Filtrare: market cap > $500M + equity > 0 + revenue > 0
  8. Upsert in PostgreSQL

Universe: ~1500-2000 companii US cu date complete

FIX LOG:
  - BUG 1: SimFin shares sunt in MII (x1000), nu in unitati raw
            market_cap = price * shares * 1000  (fix aplicat)
  - BUG 2: eps_growth5 (EPS G5Y) nu era calculat - fix: rolling 20 quarters
  - BUG 3: div_yield nu vine din SimFin quarterly → folosim sf.load_derived()
            sau calculam din cashflow dividends paid / shares
  - BUG 4: current_ratio lipsea date la unele companii din cauza merge inner
            fix: folosim merge how='left' si completam cu coloana din balance
  - BUG 5: ebit luat din row direct dar coloana putea fi redenumita in merge
            fix: cautam coloana dupa multiple variante de nume
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
import httpx
import asyncio
import os
import time
import math
import json
import logging
from typing import Optional
from datetime import datetime, timezone

import models
import auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")
FINNHUB_BASE = "https://finnhub.io/api/v1"

_refresh_running    = False
_refresh_started_at: Optional[float] = None

# ─── CONSTANTE ───────────────────────────────────────────────
# SimFin stocheaza shares in MII (thousand shares)
# Deci market_cap = price * shares_in_thousands * 1000
SIMFIN_SHARES_MULTIPLIER = 1_000  # ← FIX BUG 1

# S&P 500 — pastrat pentru a marca companiile in DB (camp is_sp500 optional)
SP500_TICKERS = set([
    "MMM","AOS","ABT","ABBV","ACN","ADBE","AMD","AES","AFL","A","APD","ABNB","AKAM",
    "ALB","ARE","ALGN","ALLE","LNT","ALL","GOOGL","GOOG","MO","AMZN","AMCR","AEE",
    "AAL","AEP","AXP","AIG","AMT","AWK","AMP","AME","AMGN","APH","ADI","ANSS","AON",
    "APA","AAPL","AMAT","APTV","ACGL","ADM","ANET","AJG","AIZ","T","ATO","ADSK",
    "ADP","AZO","AVB","AVY","AXON","BKR","BALL","BAC","BK","BBWI","BAX","BDX","BBY",
    "BIO","BIIB","BLK","BX","BA","BSX","BMY","AVGO","BR","BRO","BLDR","BG","CDNS",
    "CPT","CPB","COF","CAH","KMX","CCL","CARR","CAT","CBOE","CBRE","CDW","CE","COR",
    "CNC","CF","CRL","SCHW","CHTR","CVX","CMG","CB","CHD","CI","CINF","CTAS","CSCO",
    "C","CFG","CLX","CME","CMS","KO","CTSH","CL","CMCSA","CAG","COP","ED","STZ",
    "CEG","COO","CPRT","GLW","CPAY","CTVA","COST","CTRA","CCI","CSX","CMI","CVS",
    "DHR","DRI","DVA","DE","DELL","DAL","DVN","DXCM","FANG","DLR","DFS","DG","DLTR",
    "D","DPZ","DOV","DOW","DHI","DTE","DUK","DD","EMN","ETN","EBAY","ECL","EIX","EW",
    "EA","ELV","LLY","EMR","ENPH","ETR","EOG","EPAM","EQT","EFX","EQIX","EQR","ESS",
    "EL","ETSY","EG","ES","EXC","EXPE","EXPD","EXR","XOM","FFIV","FDS","FICO","FAST",
    "FRT","FDX","FIS","FITB","FSLR","FE","FI","FMC","F","FTNT","FTV","FOXA","FOX",
    "BEN","FCX","GRMN","IT","GE","GEHC","GEV","GEN","GNRC","GD","GIS","GM","GPC",
    "GILD","GS","HAL","HIG","HAS","HCA","HSIC","HSY","HES","HPE","HLT","HOLX","HD",
    "HON","HRL","HST","HWM","HPQ","HUBB","HUM","HBAN","HII","IBM","IEX","IDXX","ITW",
    "INCY","IR","PODD","INTC","ICE","IFF","IP","IPG","INTU","ISRG","IVZ","INVH","IQV",
    "IRM","JKHY","J","JBL","K","KVUE","KDP","KEY","KEYS","KMB","KIM","KMI","KLAC",
    "KHC","KR","LHX","LH","LRCX","LW","LVS","LDOS","LEN","LIN","LYV","LKQ","LMT",
    "L","LOW","LULU","LYB","MTB","MRO","MPC","MKTX","MAR","MMC","MLM","MAS","MA",
    "MTCH","MKC","MCD","MCK","MDT","MRK","META","MET","MTD","MGM","MCHP","MU","MSFT",
    "MAA","MRNA","MHK","MOH","TAP","MDLZ","MPWR","MNST","MCO","MS","MOS","MSI","MSCI",
    "NDAQ","NTAP","NFLX","NEM","NWSA","NWS","NEE","NKE","NI","NDSN","NSC","NTRS",
    "NOC","NCLH","NRG","NUE","NVDA","NVR","NXPI","ORLY","OXY","ODFL","OMC","ON",
    "OKE","ORCL","OTIS","PCAR","PKG","PLTR","PANW","PARA","PH","PAYX","PAYC","PYPL",
    "PNR","PEP","PFE","PCG","PM","PSX","PNW","PNC","POOL","PPG","PPL","PFG","PG",
    "PGR","PLD","PRU","PEG","PTC","PSA","PHM","PWR","QCOM","DGX","RL","RJF","RTX",
    "O","REG","REGN","RF","RSG","RMD","ROK","ROL","ROP","ROST","RCL","SPGI","CRM",
    "SBAC","SLB","STX","SRE","NOW","SHW","SPG","SWKS","SJM","SNA","SOLV","SO","LUV",
    "SWK","SBUX","STT","STLD","STE","SYK","SYF","SNPS","SYY","TMUS","TROW","TTWO",
    "TPR","TRGP","TGT","TEL","TDY","TFX","TER","TSLA","TMO","TJX","TSCO","TT","TDG",
    "TRV","TRMB","TFC","TYL","TSN","USB","UBER","UDR","ULTA","UNP","UAL","UPS","URI",
    "UNH","UHS","VLO","VTR","VRSN","VRSK","VZ","VTRS","VLTO","V","VST","VFC","VICI",
    "VRTX","VIAV","VMC","WRB","GWW","WAB","WBA","WMT","DIS","WBD","WM","WAT","WEC",
    "WELL","WST","WDC","WHR","WRK","WY","WYNN","XEL","XYL","YUM","ZBRA","ZBH","ZTS",
])

# Filtre calitate date (ca in notebook)
MIN_MARKET_CAP = 500_000_000   # $500M minim
MIN_FISCAL_YEAR = 2015          # date de la 2015 incolo

SECTOR_NORMALIZE = {
    "Communication Services": "Communication Services",
    "Consumer Discretionary": "Consumer Cyclical",
    "Consumer Staples":       "Consumer Defensive",
    "Energy":                 "Energy",
    "Financials":             "Financials",
    "Financial Services":     "Financials",
    "Health Care":            "Healthcare",
    "Healthcare":             "Healthcare",
    "Industrials":            "Industrials",
    "Information Technology": "Technology",
    "Technology":             "Technology",
    "Materials":              "Basic Materials",
    "Real Estate":            "Real Estate",
    "Utilities":              "Utilities",
}

# ─── HELPERS ─────────────────────────────────────────────────
def sv(v, lo=-1e12, hi=1e12) -> Optional[float]:
    if v is None: return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f): return None
        return round(f, 4) if lo <= f <= hi else None
    except: return None


# ─── SIMFIN BULK LOAD ────────────────────────────────────────
import simfin as sf
import pandas as pd
import numpy as np


def _setup_simfin():
    key = os.getenv("SIMFIN_API_KEY", "")
    if not key:
        raise ValueError("SIMFIN_API_KEY not set")
    sf.set_api_key(key)
    sf.set_data_dir("/tmp/simfin_data")
    os.makedirs("/tmp/simfin_data", exist_ok=True)


def _load_all_simfin_data() -> dict:
    """
    Descarca toate datele pentru TOATE companiile US — ca Notebook 01.
    Nu filtram la S&P 500 aici, filtram dupa la calcul.
    """
    _setup_simfin()
    RD = 1

    print("[SCREENER] Loading companies + industries...", flush=True)
    companies = sf.load_companies(market='us').reset_index()
    try:
        industries = sf.load_industries().reset_index()
        companies  = companies.merge(industries, on='IndustryId', how='left')
    except Exception as e:
        print(f"[SCREENER] Industries skipped: {e}", flush=True)
    print(f"[SCREENER] Companies total: {len(companies)}", flush=True)

    print("[SCREENER] Loading income (quarterly, all US)...", flush=True)
    income = sf.load_income(variant='quarterly', market='us', refresh_days=RD).reset_index()
    print(f"[SCREENER] Income: {len(income):,} rows, {income['Ticker'].nunique():,} companies", flush=True)

    print("[SCREENER] Loading balance (quarterly, all US)...", flush=True)
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=RD).reset_index()
    print(f"[SCREENER] Balance: {len(balance):,} rows", flush=True)

    print("[SCREENER] Loading cashflow (quarterly, all US)...", flush=True)
    cashflow = sf.load_cashflow(variant='quarterly', market='us', refresh_days=RD).reset_index()
    print(f"[SCREENER] Cashflow: {len(cashflow):,} rows", flush=True)

    print("[SCREENER] Loading shareprices (latest, all US)...", flush=True)
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=RD).reset_index()
    print(f"[SCREENER] Prices: {len(prices):,} rows", flush=True)

    # FIX BUG 3: Incarca datele anuale pentru dividend yield
    # SimFin are dividends in cashflow anual sau in derived
    div_data = {}
    try:
        print("[SCREENER] Loading cashflow (annual) for dividends...", flush=True)
        cf_annual = sf.load_cashflow(variant='annual', market='us', refresh_days=RD).reset_index()
        div_cols = [c for c in cf_annual.columns if 'dividend' in c.lower() or 'Dividend' in c]
        print(f"[SCREENER] Dividend columns found: {div_cols}", flush=True)
        if div_cols:
            div_df = cf_annual[['Ticker'] + div_cols].copy()
            # Ia ultimul an per ticker
            if 'Fiscal Year' in cf_annual.columns:
                cf_latest = cf_annual.groupby('Ticker').last().reset_index()
                div_data = cf_latest.set_index('Ticker')[div_cols[0]].to_dict()
        print(f"[SCREENER] Dividends loaded for {len(div_data)} tickers", flush=True)
    except Exception as e:
        print(f"[SCREENER] Dividend load skipped: {e}", flush=True)

    return {
        "companies": companies,
        "income":    income,
        "balance":   balance,
        "cashflow":  cashflow,
        "prices":    prices,
        "div_data":  div_data,
    }


def _compute_screener_metrics(data: dict) -> list:
    """
    Calculeaza metrici din raw data pentru TOATE companiile US.
    Filtreaza la final: market cap > $500M + equity > 0 + revenue > 0.
    """
    companies = data["companies"]
    income    = data["income"]
    balance   = data["balance"]
    cashflow  = data["cashflow"]
    prices    = data["prices"]
    div_data  = data.get("div_data", {})

    # ── 1. Company info ───────────────────────────────────────
    name_col   = next((c for c in ["Company Name", "Name"] if c in companies.columns), None)
    sector_col = "Sector" if "Sector" in companies.columns else None

    cinfo = companies[["Ticker"]].copy()
    if name_col:   cinfo["comp_name"]   = companies[name_col]
    if sector_col: cinfo["comp_sector"] = companies[sector_col]
    valid_tickers = set(cinfo["Ticker"].dropna().unique())
    print(f"[SCREENER] Valid tickers in SimFin: {len(valid_tickers)}", flush=True)

    # ── 2. Prep helper ────────────────────────────────────────
    QUARTERS = ["Q1", "Q2", "Q3", "Q4"]
    QMAP     = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}

    def prep(df, needed):
        base = ["Ticker", "Fiscal Year", "Fiscal Period"]
        keep = base + [c for c in needed if c in df.columns]
        out  = df[keep].copy()
        out  = out[out["Ticker"].isin(valid_tickers)]
        out  = out[out["Fiscal Period"].isin(QUARTERS)]
        out  = out[out["Fiscal Year"] >= MIN_FISCAL_YEAR]
        out["q_num"]      = out["Fiscal Period"].map(QMAP)
        out["period_key"] = out["Fiscal Year"] * 10 + out["q_num"]
        return out.drop(columns=["q_num"])

    print("[SCREENER] Prepping income...", flush=True)
    inc = prep(income, [
        "Revenue", "Net Income", "Gross Profit",
        "Operating Income (Loss)", "EBIT",
        "Interest Expense, Net",
        "Earnings Per Share, Basic", "Earnings Per Share, Diluted",
        "Shares (Basic)", "Shares (Diluted)",
    ])

    # FIX BUG 4: Includem explicit Current Assets/Liabilities din balance
    print("[SCREENER] Prepping balance...", flush=True)
    bal = prep(balance, [
        "Total Equity", "Total Assets", "Total Liabilities",
        "Current Assets", "Current Liabilities",
        "Shares (Basic)", "Shares (Diluted)",
    ])

    print("[SCREENER] Prepping cashflow...", flush=True)
    cf = prep(cashflow, [
        "Net Cash from Operating Activities",
        "Change in Fixed Assets & Intangibles",
        "Dividends Paid",  # pentru dividend yield
        "Common Dividends",
    ])

    # ── 3. Merge ──────────────────────────────────────────────
    merge_key = ["Ticker", "Fiscal Year", "Fiscal Period", "period_key"]

    # FIX BUG 4: Rename coloane din balance inainte de merge ca sa nu se piarda
    bal_renamed = bal.copy()
    bal_col_map = {}
    for col in bal.columns:
        if col not in merge_key:
            new_name = f"bal_{col}"
            bal_col_map[col] = new_name
    bal_renamed = bal_renamed.rename(columns=bal_col_map)

    df = inc.merge(
        bal_renamed[merge_key + [f"bal_{c}" for c in bal_col_map.keys()]],
        on=merge_key, how="inner"
    )

    cf_extra = [c for c in cf.columns if c not in merge_key + list(df.columns)]
    df = df.merge(cf[merge_key + cf_extra], on=merge_key, how="left")

    df = df.sort_values(["Ticker", "period_key"]).reset_index(drop=True)
    print(f"[SCREENER] Merged dataset: {len(df):,} rows, {df['Ticker'].nunique():,} companies", flush=True)

    # Helper: gaseste coloana indiferent de prefix
    def find_col(df, names):
        for n in names:
            if n in df.columns: return n
            prefixed = f"bal_{n}"
            if prefixed in df.columns: return prefixed
        return None

    # ── 4. Shares ─────────────────────────────────────────────
    # FIX BUG 1: SimFin shares sunt in MII. Trebuie *1000 pentru unitati reale.
    shares_col = find_col(df, ["Shares (Basic)", "Shares (Diluted)"])
    if shares_col:
        # Shares in SimFin = mii de actiuni => inmultim cu 1000
        df["shares_raw"] = df[shares_col]
        df["shares"]     = df[shares_col] * SIMFIN_SHARES_MULTIPLIER

    # ── 5. TTM (rolling 4 quarters sum) ──────────────────────
    TTM_COLS = [
        "Revenue", "Net Income", "Gross Profit",
        "Net Cash from Operating Activities",
        "Change in Fixed Assets & Intangibles",
    ]
    # Adauga si dividends daca exista
    for div_col in ["Dividends Paid", "Common Dividends"]:
        if div_col in df.columns:
            TTM_COLS.append(div_col)

    for col in TTM_COLS:
        if col in df.columns:
            df[f"ttm_{col}"] = (
                df.groupby("Ticker")[col]
                .transform(lambda x: x.rolling(4, min_periods=4).sum())
            )

    # FCF = OCF + Capex (Capex e negativ in SimFin)
    ocf_col = "ttm_Net Cash from Operating Activities"
    cap_col = "ttm_Change in Fixed Assets & Intangibles"
    df["ttm_FCF"] = df.get(ocf_col, 0) + df.get(cap_col, pd.Series(0, index=df.index)).fillna(0)

    # ── 6. EPS TTM ────────────────────────────────────────────
    eps_src = next(
        (c for c in ["Earnings Per Share, Basic", "Earnings Per Share, Diluted"] if c in df.columns),
        None
    )
    if eps_src:
        df["ttm_EPS"] = (
            df.groupby("Ticker")[eps_src]
            .transform(lambda x: x.rolling(4, min_periods=4).sum())
        )

    # ── 7. Growth rates ───────────────────────────────────────
    if "ttm_Revenue" in df.columns:
        df["ttm_rev_4q_ago"]  = df.groupby("Ticker")["ttm_Revenue"].shift(4)
        df["rev_growth_yoy"]  = np.where(
            df["ttm_rev_4q_ago"] > 0,
            df["ttm_Revenue"] / df["ttm_rev_4q_ago"] - 1,
            np.nan
        )
        df["ttm_rev_12q_ago"] = df.groupby("Ticker")["ttm_Revenue"].shift(12)
        df["rev_cagr_3y"]     = np.where(
            (df["ttm_rev_12q_ago"] > 0) & (df["ttm_Revenue"] > 0),
            (df["ttm_Revenue"] / df["ttm_rev_12q_ago"]) ** (1/3) - 1,
            np.nan
        )

    if "ttm_EPS" in df.columns:
        df["ttm_eps_4q_ago"] = df.groupby("Ticker")["ttm_EPS"].shift(4)
        df["eps_growth_yoy"] = np.where(
            df["ttm_eps_4q_ago"].abs() > 0.001,
            df["ttm_EPS"] / df["ttm_eps_4q_ago"].abs() - 1,
            np.nan
        )

        # FIX BUG 2: EPS Growth 5Y (20 quarters ago)
        # CAGR formula: (EPS_now / |EPS_20q_ago|)^(1/5) - 1
        df["ttm_eps_20q_ago"] = df.groupby("Ticker")["ttm_EPS"].shift(20)
        df["eps_growth_5y"] = np.where(
            (df["ttm_eps_20q_ago"].abs() > 0.001) & (df["ttm_EPS"] > 0),
            (df["ttm_EPS"] / df["ttm_eps_20q_ago"].abs()) ** (1/5) - 1,
            np.nan
        )

    # ── 8. Latest snapshot per ticker ────────────────────────
    latest = df.groupby("Ticker").last().reset_index()
    print(f"[SCREENER] Latest snapshot: {len(latest)} companies", flush=True)

    # ── 9. Merge pret curent ──────────────────────────────────
    price_col = next((c for c in ["Last Closing Price", "Close", "Adj. Close"] if c in prices.columns), None)
    high_col  = next((c for c in ["52 Week High", "Highest Price"] if c in prices.columns), None)
    low_col   = next((c for c in ["52 Week Low",  "Lowest Price"]  if c in prices.columns), None)

    px = prices.copy()
    if "Date" in px.columns:
        px = px.sort_values("Date")
    px_latest = px.groupby("Ticker").last().reset_index()
    px_keep   = ["Ticker"] + [c for c in [price_col, high_col, low_col] if c]
    px_latest = px_latest[[c for c in px_keep if c in px_latest.columns]]
    latest    = latest.merge(px_latest, on="Ticker", how="left")

    # ── 10. Merge company info ────────────────────────────────
    latest = latest.merge(cinfo, on="Ticker", how="left")

    # ── 11. Calcul metrici + filtrare calitate ────────────────
    rows = []
    skipped = 0

    # Gaseste coloanele balance cu prefix
    equity_col   = find_col(latest, ["Total Equity"])
    assets_col   = find_col(latest, ["Total Assets"])
    liab_col     = find_col(latest, ["Total Liabilities"])
    cur_a_col    = find_col(latest, ["Current Assets"])
    cur_l_col    = find_col(latest, ["Current Liabilities"])

    print(f"[SCREENER] Balance cols found: equity={equity_col}, assets={assets_col}, "
          f"cur_a={cur_a_col}, cur_l={cur_l_col}", flush=True)

    for _, row in latest.iterrows():
        ticker = row["Ticker"]
        if not isinstance(ticker, str) or not ticker.strip():
            continue

        # Name & sector
        name    = str(row.get("comp_name") or ticker)
        if name == "nan": name = ticker
        sec_raw = str(row.get("comp_sector") or "Unknown")
        sector  = SECTOR_NORMALIZE.get(sec_raw, sec_raw) if sec_raw != "nan" else "Unknown"

        # Price
        price  = sv(row.get(price_col), 0, 1e6)  if price_col else None
        w52h   = sv(row.get(high_col),  0, 1e6)  if high_col  else None
        w52l   = sv(row.get(low_col),   0, 1e6)  if low_col   else None

        # Shares & Market Cap
        # FIX BUG 1: shares deja inmultite cu 1000 in coloana "shares"
        shares = sv(row.get("shares"), 0, 1e13)
        mktcap = (price * shares) if (price and shares) else None

        # Filtrare calitate
        revenue = row.get("ttm_Revenue")
        equity  = row.get(equity_col) if equity_col else None

        try:
            rev_ok = revenue and float(revenue) > 0
            eq_ok  = equity  and float(equity)  > 0
            cap_ok = mktcap  and float(mktcap)  >= MIN_MARKET_CAP
        except: rev_ok = eq_ok = cap_ok = False

        if not (rev_ok and eq_ok and cap_ok):
            skipped += 1
            continue

        # ── Calcul metrici ────────────────────────────────────
        ni     = row.get("ttm_Net Income")
        gp     = row.get("ttm_Gross Profit")
        assets = row.get(assets_col)    if assets_col  else None
        liab   = row.get(liab_col)      if liab_col    else None
        cur_a  = row.get(cur_a_col)     if cur_a_col   else None
        cur_l  = row.get(cur_l_col)     if cur_l_col   else None
        eps_ttm = row.get("ttm_EPS")

        def safe_div(a, b, lo, hi):
            try:
                v = float(a) / float(b)
                return sv(v, lo, hi)
            except: return None

        # Valuation
        rev_per_share  = safe_div(revenue, shares, 0, 1e8)
        book_per_share = safe_div(equity,  shares, -1e8, 1e8)

        pb = safe_div(price, book_per_share, -100, 1000)
        ps = safe_div(price, rev_per_share,  0,   1000)
        pe = safe_div(price, eps_ttm,        -500, 5000) if eps_ttm else None

        # Graham Formula
        g_growth_raw = row.get("rev_growth_yoy")
        g_growth = 0.05
        try:
            if g_growth_raw is not None and not math.isnan(float(g_growth_raw)):
                g_growth = max(-0.5, min(float(g_growth_raw), 1.0))
        except: pass

        graham_iv = graham_up = None
        if eps_ttm and price:
            try:
                eps_f = float(eps_ttm)
                if eps_f > 0:
                    giv = eps_f * (8.5 + 2 * g_growth * 100) * (4.4 / 4.5)
                    if giv > 0:
                        graham_iv = sv(giv, -1e6, 1e6)
                        graham_up = sv((giv - float(price)) / float(price) * 100, -100, 5000)
            except: pass

        # PEG
        eps_g_raw = row.get("eps_growth_yoy")
        peg = None
        if pe and eps_g_raw:
            try:
                eps_g_pct = float(eps_g_raw) * 100
                if eps_g_pct > 0:
                    peg = sv(pe / eps_g_pct, -50, 200)
            except: pass

        # Profitability (%)
        roe     = safe_div(ni,      equity,  -500,  500)
        roa     = safe_div(ni,      assets,  -200,  200)
        gross_m = safe_div(gp,      revenue, -100,  100)
        net_m   = safe_div(ni,      revenue, -200,  100)
        if roe:     roe     = sv(roe     * 100, -500,  500)
        if roa:     roa     = sv(roa     * 100, -200,  200)
        if gross_m: gross_m = sv(gross_m * 100, -100,  100)
        if net_m:   net_m   = sv(net_m   * 100, -200,  100)

        # FIX BUG 5: EBIT — cauta mai multe variante de coloane
        ebit = None
        for ebit_col_name in ["Operating Income (Loss)", "EBIT",
                               "bal_Operating Income (Loss)", "bal_EBIT"]:
            v = row.get(ebit_col_name)
            if v is not None:
                try:
                    if not math.isnan(float(v)):
                        ebit = v
                        break
                except: pass

        ebit_m   = None
        if ebit and revenue:
            try: ebit_m = sv(float(ebit) / float(revenue) * 100, -200, 100)
            except: pass

        # Interest coverage
        int_exp = row.get("Interest Expense, Net")
        int_cov = None
        if ebit and int_exp:
            try:
                ie = abs(float(int_exp))
                if ie > 0: int_cov = sv(float(ebit) / ie, -1000, 1000)
            except: pass

        # FIX BUG 4: Current Ratio — folosim coloanele gasite cu prefix
        cur_ratio = None
        if cur_a is not None and cur_l is not None:
            cur_ratio = safe_div(cur_a, cur_l, 0, 100)

        # Leverage
        debt_eq = safe_div(liab, equity, -100, 1000)

        # Growth (%)
        def safe_pct(key, lo, hi):
            v = row.get(key)
            if v is None: return None
            try:
                f = float(v)
                if math.isnan(f) or math.isinf(f): return None
                return sv(f * 100, lo, hi)
            except: return None

        rev_g  = safe_pct("rev_growth_yoy", -100, 1000)
        eps_g1 = safe_pct("eps_growth_yoy", -500, 2000)

        # FIX BUG 2: EPS Growth 5Y — acum calculat
        eps_g5 = safe_pct("eps_growth_5y", -100, 2000)

        # FIX BUG 3: Dividend Yield — calculat din TTM dividends / market cap
        # sau din div_data (annual cashflow)
        div_yield = None
        if price and shares:
            # Metoda 1: din TTM dividends paid (cashflow)
            ttm_div = None
            for div_col_name in ["ttm_Dividends Paid", "ttm_Common Dividends"]:
                v = row.get(div_col_name)
                if v is not None:
                    try:
                        f = float(v)
                        if not math.isnan(f):
                            ttm_div = f
                            break
                    except: pass

            if ttm_div is not None and ttm_div < 0:
                # Dividends paid e negativ in SimFin (outflow)
                # Div per share = |dividends_paid| / shares
                dps = abs(ttm_div) / shares
                div_yield = sv(dps / float(price) * 100, 0, 50)

            # Metoda 2: din div_data anual (fallback)
            if div_yield is None and ticker in div_data:
                try:
                    annual_div = float(div_data[ticker])
                    if annual_div < 0 and shares > 0:
                        dps = abs(annual_div) / shares
                        div_yield = sv(dps / float(price) * 100, 0, 50)
                except: pass

        # % from 52w high/low
        pfh = pfl = None
        if price and w52h and w52h > 0:
            pfh = sv((float(price) / float(w52h) - 1) * 100, -100, 50)
        if price and w52l and w52l > 0:
            pfl = sv((float(price) / float(w52l) - 1) * 100, 0, 5000)

        rows.append({
            "ticker":         ticker,
            "name":           name,
            "sector":         sector,
            "price":          price,
            "market_cap":     sv(mktcap, 0, 1e14),
            "pe":             pe,
            "pb":             pb,
            "ps":             ps,
            "peg":            peg,
            "ev_ebitda":      None,
            "eps":            sv(eps_ttm, -1e5, 1e5),
            "rev_growth":     rev_g,
            "eps_growth1":    eps_g1,
            "eps_growth5":    eps_g5,       # FIX BUG 2 ✓
            "roe":            roe,
            "roa":            roa,
            "roic":           None,
            "gross_margin":   gross_m,
            "net_margin":     net_m,
            "ebitda_margin":  ebit_m,       # FIX BUG 5 ✓
            "div_yield":      div_yield,    # FIX BUG 3 ✓
            "debt_equity":    debt_eq,
            "current_ratio":  cur_ratio,    # FIX BUG 4 ✓
            "interest_cover": int_cov,
            "beta":           None,
            "week52_high":    w52h,
            "week52_low":     w52l,
            "pct_from_high":  pfh,
            "pct_from_low":   pfl,
            "graham_iv":      graham_iv,
            "graham_upside":  graham_up,
        })

    print(f"[SCREENER] Built {len(rows)} rows ({skipped} skipped - low quality/market cap)", flush=True)
    return rows


# ─── UPSERT HELPER ───────────────────────────────────────────
def upsert_screener_rows(db: Session, rows: list):
    if not rows:
        return
    stmt = pg_insert(models.ScreenerData).values(rows)
    update_cols = {
        c.name: c
        for c in stmt.excluded
        if c.name not in ("id", "ticker")
    }
    stmt = stmt.on_conflict_do_update(
        index_elements=["ticker"],
        set_=update_cols,
    )
    db.execute(stmt)
    db.commit()


# ─── FINNHUB BETA ENRICHMENT (doar S&P 500 pentru a economisi quota) ──
_fh_sem  = asyncio.Semaphore(5)
_fh_last = 0.0


async def _fh_get_beta(client: httpx.AsyncClient, ticker: str) -> Optional[float]:
    global _fh_last
    async with _fh_sem:
        now = time.monotonic()
        wait = 0.15 - (now - _fh_last)
        if wait > 0: await asyncio.sleep(wait)
        _fh_last = time.monotonic()
        try:
            r = await client.get(
                f"{FINNHUB_BASE}/stock/metric",
                params={"symbol": ticker, "metric": "all", "token": FINNHUB_KEY},
                timeout=8,
            )
            if r.status_code == 200:
                return r.json().get("metric", {}).get("beta")
        except: pass
    return None


async def _enrich_with_finnhub(rows: list) -> list:
    """
    Fetch beta din Finnhub.
    Pentru a economisi quota Finnhub, facem beta doar pentru S&P 500.
    Restul companiilor raman cu beta=None.
    """
    sp500_rows = [r for r in rows if r["ticker"] in SP500_TICKERS]
    print(f"[SCREENER] Fetching beta for {len(sp500_rows)} S&P 500 tickers from Finnhub...", flush=True)

    tickers = [r["ticker"] for r in sp500_rows]
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(
            *[_fh_get_beta(client, t) for t in tickers],
            return_exceptions=True,
        )

    # Map ticker → beta
    beta_map = {}
    for t, res in zip(tickers, results):
        if isinstance(res, (int, float)):
            try:
                b = float(res)
                if not math.isnan(b) and not math.isinf(b):
                    beta_map[t] = round(b, 4)
            except: pass

    # Aplica beta pe rows
    for row in rows:
        if row["ticker"] in beta_map:
            row["beta"] = beta_map[row["ticker"]]

    print(f"[SCREENER] Beta enriched: {len(beta_map)}/{len(sp500_rows)}", flush=True)
    return rows


# ─── BACKGROUND REFRESH ──────────────────────────────────────
async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running    = True
    _refresh_started_at = time.time()
    t0 = time.time()

    def elapsed(): return f"{time.time()-t0:.0f}s"

    print(f"[SCREENER] Refresh STARTED at {datetime.now(timezone.utc).isoformat()}", flush=True)

    try:
        loop = asyncio.get_event_loop()

        # Step 1: Bulk download SimFin (toate companiile US)
        print("[SCREENER] Step 1: SimFin bulk download (ALL US companies)...", flush=True)
        data = await loop.run_in_executor(None, _load_all_simfin_data)
        print(f"[SCREENER] Bulk complete | {elapsed()}", flush=True)

        # Step 2: Calcul metrici
        print("[SCREENER] Step 2: Computing metrics...", flush=True)
        rows = await loop.run_in_executor(None, lambda: _compute_screener_metrics(data))
        print(f"[SCREENER] Built {len(rows)} rows | {elapsed()}", flush=True)

        # Step 3: Enrich beta (S&P 500 only, Finnhub quota)
        print("[SCREENER] Step 3: Enriching S&P 500 with Finnhub beta...", flush=True)
        rows = await _enrich_with_finnhub(rows)
        print(f"[SCREENER] Enrich complete | {elapsed()}", flush=True)

        # Step 4: Upsert in DB
        print("[SCREENER] Step 4: Saving to PostgreSQL...", flush=True)
        db = SessionLocal()
        try:
            chunk = 200
            total_saved = 0
            for i in range(0, len(rows), chunk):
                upsert_screener_rows(db, rows[i:i+chunk])
                total_saved += len(rows[i:i+chunk])
            print(f"[SCREENER] DONE: {total_saved} companies saved | {elapsed()}", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {type(e).__name__}: {e}", flush=True)
    finally:
        _refresh_running    = False
        _refresh_started_at = None


# ─── ENDPOINTS ───────────────────────────────────────────────

@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: models.User = Depends(auth.get_current_user),
):
    count = db.query(models.ScreenerData).count()

    latest = db.query(models.ScreenerData.updated_at).order_by(
        models.ScreenerData.updated_at.desc()
    ).first()

    age_hours = 999
    if latest and latest[0]:
        age_hours = (
            datetime.now(timezone.utc) - latest[0].replace(tzinfo=timezone.utc)
        ).total_seconds() / 3600

    is_stale       = age_hours > 24
    should_refresh = (count == 0 or is_stale) and not _refresh_running

    if count == 0 and should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)
        return {
            "stocks": [], "count": 0, "cached": False,
            "refreshing": True,
            "message": "DB goala. Refresh pornit automat (~8-12 min pentru toate companiile US).",
        }

    if should_refresh and background_tasks:
        background_tasks.add_task(do_refresh)

    rows = db.query(models.ScreenerData).order_by(
        models.ScreenerData.market_cap.desc().nullslast()
    ).all()

    stocks = [{
        "ticker":         r.ticker,
        "name":           r.name,
        "sector":         r.sector,
        "price":          r.price,
        "market_cap":     r.market_cap,
        "pe":             r.pe,
        "pb":             r.pb,
        "ps":             r.ps,
        "peg":            r.peg,
        "ev_ebitda":      r.ev_ebitda,
        "eps":            r.eps,
        "eps_growth1":    r.eps_growth1,
        "eps_growth5":    r.eps_growth5,
        "rev_growth":     r.rev_growth,
        "roe":            r.roe,
        "roa":            r.roa,
        "roic":           r.roic,
        "gross_margin":   r.gross_margin,
        "net_margin":     r.net_margin,
        "ebitda_margin":  r.ebitda_margin,
        "div_yield":      r.div_yield,
        "debt_equity":    r.debt_equity,
        "current_ratio":  r.current_ratio,
        "interest_cover": r.interest_cover,
        "beta":           r.beta,
        "week52_high":    r.week52_high,
        "week52_low":     r.week52_low,
        "pct_from_high":  r.pct_from_high,
        "pct_from_low":   r.pct_from_low,
        "graham_iv":      r.graham_iv,
        "graham_upside":  r.graham_upside,
    } for r in rows]

    return {
        "stocks":     stocks,
        "count":      len(stocks),
        "cached":     True,
        "refreshing": _refresh_running,
        "is_stale":   is_stale,
        "updated_at": latest[0].isoformat() if latest and latest[0] else None,
    }


@router.get("/prices-live")
async def get_live_prices(
    tickers: str,
    current_user: models.User = Depends(auth.get_current_user),
):
    ticker_list = [t.strip().upper() for t in tickers.split(",") if t.strip()][:50]
    prices = {}
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(*[
            client.get("https://finnhub.io/api/v1/quote",
                       params={"symbol": t, "token": FINNHUB_KEY})
            for t in ticker_list
        ], return_exceptions=True)

    for ticker, res in zip(ticker_list, results):
        if isinstance(res, Exception): continue
        if res.status_code == 200:
            d  = res.json()
            c  = d.get("c")
            pc = d.get("pc")
            if c and c > 0:
                prices[ticker] = {
                    "price":      round(c, 2),
                    "change_pct": round((c - pc) / pc * 100, 2) if pc and pc > 0 else None,
                    "prev_close": round(pc, 2) if pc else None,
                }
    return {"prices": prices, "count": len(prices)}


@router.post("/refresh")
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: models.User = Depends(auth.get_current_user),
):
    global _refresh_running
    if _refresh_running:
        elapsed = round(time.time() - (_refresh_started_at or time.time()))
        return {"status": "already_running", "elapsed_seconds": elapsed,
                "message": f"Refresh in curs ({elapsed}s). Asteapta finalizarea."}
    background_tasks.add_task(do_refresh)
    return {"status": "started",
            "message": "Refresh pornit. Dureaza ~8-12 minute pentru toate companiile US."}


@router.get("/refresh/ping")
def refresh_ping():
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except Exception as e:
        return {"error": str(e), "running": _refresh_running}
    return {
        "running":         _refresh_running,
        "elapsed_seconds": round(time.time() - _refresh_started_at) if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "status":          "syncing" if _refresh_running else ("ready" if db_count > 0 else "empty"),
    }


@router.get("/refresh/status")
def refresh_status(current_user: models.User = Depends(auth.get_current_user)):
    db_count = 0
    latest_updated = None
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        latest = db.query(models.ScreenerData.updated_at).order_by(
            models.ScreenerData.updated_at.desc()
        ).first()
        if latest and latest[0]:
            latest_updated = latest[0].isoformat()
        db.close()
    except: pass
    return {
        "running":         _refresh_running,
        "elapsed_seconds": round(time.time() - _refresh_started_at) if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "last_updated":    latest_updated,
        "status_message":  "In curs de sincronizare..." if _refresh_running else (
            f"{db_count} companii in DB" if db_count > 0 else "DB goala - apasa Refresh"
        ),
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in rows if r[0] and r[0] not in ("Unknown", "None", "")))
    return {"sectors": sectors}


@router.post("/refresh/cron")
async def cron_refresh(
    background_tasks: BackgroundTasks,
    x_cron_secret: str = Header(default="", alias="X-Cron-Secret"),
):
    expected = os.getenv("SCREENER_CRON_SECRET", "")
    if not expected or x_cron_secret != expected:
        raise HTTPException(status_code=401, detail="Invalid cron secret")
    global _refresh_running
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh)
    return {"status": "started", "triggered_by": "cron"}


# ─── SAVED SCREENERS CRUD ────────────────────────────────────
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list


@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    screeners = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [{
        "id": s.id, "name": s.name,
        "filters":    json.loads(s.filters) if s.filters else {},
        "columns":    json.loads(s.columns) if s.columns else [],
        "created_at": s.created_at.isoformat() if s.created_at else None,
    } for s in screeners]


@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    s = models.SavedScreener(
        user_id=current_user.id, name=payload.name,
        filters=json.dumps(payload.filters), columns=json.dumps(payload.columns),
    )
    db.add(s); db.commit(); db.refresh(s)
    return {"id": s.id, "name": s.name}


@router.delete("/saved/{screener_id}")
def delete_screener(
    screener_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    s = db.query(models.SavedScreener).filter(
        models.SavedScreener.id == screener_id,
        models.SavedScreener.user_id == current_user.id,
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Screener negasit")
    db.delete(s); db.commit()
    return {"deleted": True}