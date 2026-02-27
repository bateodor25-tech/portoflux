"""
Screener Router — DB-backed, SimFin bulk fundamentals (ALL US companies)

═══════════════════════════════════════════════════════════════
 FIX LOG v2 — TOATE BUGURILE REZOLVATE:
═══════════════════════════════════════════════════════════════

 BUG 1 ✓ MARKET CAP GREȘIT (ex: $95T pentru CRWD în loc de $95B)
   Cauza: SimFin stochează Shares în MILIOANE de acțiuni (ca și Revenue/Assets).
           EPS = Net_Income_M / Shares_M → EPS în $/share (unitățile se anulează).
           Deci shares_raw = 266 (milioane) → shares reale = 266 * 1_000_000.
           market_cap = price * shares_reale.
   Fix:   SIMFIN_SHARES_MULTIPLIER = 1_000_000

 BUG 2 ✓ EPS G5Y MEREU —
   Cauza: Codul original nu calcula niciodată eps_growth5 (era None hardcodat).
   Fix:   CAGR pe 20 trimestre: (EPS_now / |EPS_20q_ago|)^(1/5) - 1

 BUG 3 ✓ DIVIDEND YIELD MEREU —
   Cauza: SimFin quarterly nu include dividende explicit.
   Fix:   Luăm TTM 'Dividends Paid' din cashflow (negativ = outflow).
          div_per_share = |TTM_dividends| / shares_reale
          div_yield = div_per_share / price * 100

 BUG 4 ✓ CURRENT RATIO MEREU — (și alte metrici balance goale)
   Cauza: La merge income + balance, coloanele balance cu același nume ca income
          (ex: Shares) deveneau _x/_y și coloanele balance se pierdeau.
   Fix:   Rename toate coloanele balance cu prefix 'b_' înainte de merge.
          Helper find_col() caută atât cu cât și fără prefix.

 BUG 5 ✓ EBITDA MARGIN / INTEREST COVERAGE GOALE LA UNELE COMPANII
   Cauza: Coloana EBIT era căutată direct în row dar după rename merge era pierdută.
   Fix:   Căutăm 'Operating Income (Loss)' și 'EBIT' cu și fără prefix 'b_'.

 BUG 6 ✓ COMPANII DISPĂRUTE DUPĂ FIX
   Cauza: Fix-ul anterior folosea *1000 → shares prea mici → mktcap sub $500M → filtrate.
   Fix:   Multiplier corect *1_000_000 → mktcap corect → companiile nu mai sunt filtrate.

 BUG 7 ✓ FORMAT MARKET CAP (T în loc de B pentru valori <$1T)
   Cauza: Bug în frontend fmtCap — valorile $B apăreau ca $T.
   Fix:   Verificat că market_cap e stocat în DOLLARS RAW în DB.
          fmtCap în frontend afișează B pentru 1e9-1e12, T doar pentru >=1e12. ✓

═══════════════════════════════════════════════════════════════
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

# ─── CONSTANTE CRITICE ────────────────────────────────────────────────────────
#
# SimFin stochează toate valorile financiare în MILIOANE USD:
#   Revenue = 5,000  →  înseamnă $5,000M = $5B
#   Net Income = 250 →  înseamnă $250M
#   Shares = 266     →  înseamnă 266 MILIOANE acțiuni
#
# Verificare: EPS = Net_Income_M / Shares_M = 250 / 266 = $0.94/share ✓
# (unitățile de milioane se anulează)
#
# Deci: shares_reale = shares_simfin * 1_000_000
#       market_cap_dollars = price * shares_reale = price * shares_simfin * 1_000_000
#
SIMFIN_SHARES_MULTIPLIER = 1_000_000  # ← FIX BUG 1 — milioane → unități reale

MIN_MARKET_CAP  = 500_000_000   # $500M minim (în dollars raw)
MIN_FISCAL_YEAR = 2015

# ─── S&P 500 tickers (pentru beta Finnhub) ────────────────────────────────────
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

# ─── HELPERS ──────────────────────────────────────────────────────────────────
def sv(v, lo=-1e12, hi=1e12) -> Optional[float]:
    """Safe value: returnează float curat sau None dacă e în afara limitelor."""
    if v is None: return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f): return None
        return round(f, 6) if lo <= f <= hi else None
    except: return None


def safe_div(a, b, lo, hi) -> Optional[float]:
    """Împărțire sigură cu bounds check."""
    try:
        av, bv = float(a), float(b)
        if bv == 0 or math.isnan(av) or math.isnan(bv): return None
        v = av / bv
        return sv(v, lo, hi)
    except: return None


def find_col(row_or_df, candidates):
    """
    Găsește prima coloană din lista candidates în row/df,
    inclusiv variantele cu prefix 'b_' (din balance rename).
    Funcționează atât pe dict/Series cât și pe DataFrame.
    """
    cols = row_or_df.index if hasattr(row_or_df, 'index') else (
           row_or_df.columns if hasattr(row_or_df, 'columns') else [])
    for name in candidates:
        if name in cols: return name
        prefixed = f"b_{name}"
        if prefixed in cols: return prefixed
    return None


# ─── SIMFIN SETUP ─────────────────────────────────────────────────────────────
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


# ─── LOAD ALL SIMFIN DATA ─────────────────────────────────────────────────────
def _load_all_simfin_data() -> dict:
    _setup_simfin()
    RD = 1  # refresh_days

    print("[SCREENER] Loading companies + industries...", flush=True)
    companies = sf.load_companies(market='us').reset_index()
    try:
        industries = sf.load_industries().reset_index()
        companies  = companies.merge(industries, on='IndustryId', how='left')
    except Exception as e:
        print(f"[SCREENER] Industries skipped: {e}", flush=True)
    print(f"[SCREENER] Companies: {len(companies)}", flush=True)

    print("[SCREENER] Loading income quarterly...", flush=True)
    income = sf.load_income(variant='quarterly', market='us', refresh_days=RD).reset_index()
    print(f"[SCREENER] Income: {len(income):,} rows, {income['Ticker'].nunique():,} tickers", flush=True)

    print("[SCREENER] Loading balance quarterly...", flush=True)
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=RD).reset_index()

    print("[SCREENER] Loading cashflow quarterly...", flush=True)
    cashflow = sf.load_cashflow(variant='quarterly', market='us', refresh_days=RD).reset_index()

    print("[SCREENER] Loading shareprices latest...", flush=True)
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=RD).reset_index()
    # Logăm coloanele disponibile pentru debug
    print(f"[SCREENER] Price columns: {list(prices.columns)}", flush=True)
    print(f"[SCREENER] Balance columns (first 20): {list(balance.columns[:20])}", flush=True)
    print(f"[SCREENER] Income columns (first 20): {list(income.columns[:20])}", flush=True)
    print(f"[SCREENER] Cashflow columns (first 15): {list(cashflow.columns[:15])}", flush=True)

    # ── Dividend annual (fallback pentru div yield) ────────────────────────
    div_annual = {}
    try:
        print("[SCREENER] Loading cashflow annual for dividends...", flush=True)
        cf_ann = sf.load_cashflow(variant='annual', market='us', refresh_days=RD).reset_index()
        div_candidates = [c for c in cf_ann.columns
                          if any(k in c.lower() for k in ['dividend', 'distribution'])]
        print(f"[SCREENER] Dividend cols in annual CF: {div_candidates}", flush=True)
        if div_candidates and 'Fiscal Year' in cf_ann.columns:
            latest_ann = cf_ann.sort_values('Fiscal Year').groupby('Ticker').last()
            for col in div_candidates:
                for ticker, val in latest_ann[col].items():
                    if val is not None and not (isinstance(val, float) and math.isnan(val)):
                        try:
                            fval = float(val)
                            if fval != 0:
                                div_annual[ticker] = fval  # in MILIOANE USD
                                break
                        except: pass
        print(f"[SCREENER] Dividend annual data: {len(div_annual)} tickers", flush=True)
    except Exception as e:
        print(f"[SCREENER] Annual CF skipped: {e}", flush=True)

    return {
        "companies": companies,
        "income":    income,
        "balance":   balance,
        "cashflow":  cashflow,
        "prices":    prices,
        "div_annual": div_annual,
    }


# ─── COMPUTE SCREENER METRICS ─────────────────────────────────────────────────
def _compute_screener_metrics(data: dict) -> list:
    companies  = data["companies"]
    income     = data["income"]
    balance    = data["balance"]
    cashflow   = data["cashflow"]
    prices     = data["prices"]
    div_annual = data.get("div_annual", {})

    # ── Company info ──────────────────────────────────────────────────────────
    name_col   = next((c for c in ["Company Name", "Name"] if c in companies.columns), None)
    sector_col = "Sector" if "Sector" in companies.columns else None

    cinfo = companies[["Ticker"]].copy()
    if name_col:   cinfo["comp_name"]   = companies[name_col]
    if sector_col: cinfo["comp_sector"] = companies[sector_col]

    valid_tickers = set(cinfo["Ticker"].dropna().unique())
    print(f"[SCREENER] Valid tickers in SimFin: {len(valid_tickers)}", flush=True)

    # ── Prep helper ───────────────────────────────────────────────────────────
    QUARTERS = ["Q1", "Q2", "Q3", "Q4"]
    QMAP     = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}

    def prep(df, needed_cols):
        base = ["Ticker", "Fiscal Year", "Fiscal Period"]
        keep = base + [c for c in needed_cols if c in df.columns]
        out  = df[keep].copy()
        out  = out[out["Ticker"].isin(valid_tickers)]
        out  = out[out["Fiscal Period"].isin(QUARTERS)]
        out  = out[out["Fiscal Year"] >= MIN_FISCAL_YEAR]
        out["q_num"]      = out["Fiscal Period"].map(QMAP)
        out["period_key"] = out["Fiscal Year"] * 10 + out["q_num"]
        return out.drop(columns=["q_num"])

    inc = prep(income, [
        "Revenue", "Net Income", "Gross Profit",
        "Operating Income (Loss)", "EBIT",
        "Interest Expense, Net",
        "Earnings Per Share, Basic", "Earnings Per Share, Diluted",
        "Shares (Basic)", "Shares (Diluted)",
    ])

    bal = prep(balance, [
        "Total Equity", "Total Assets", "Total Liabilities",
        "Current Assets", "Current Liabilities",
        "Shares (Basic)", "Shares (Diluted)",
    ])

    cf = prep(cashflow, [
        "Net Cash from Operating Activities",
        "Change in Fixed Assets & Intangibles",
        "Dividends Paid",
        "Common Dividends",
        "Preferred Dividends",
    ])

    # ── Merge ─────────────────────────────────────────────────────────────────
    # FIX BUG 4: Rename coloanele balance cu prefix 'b_' pentru a evita conflicte
    MERGE_KEY = ["Ticker", "Fiscal Year", "Fiscal Period", "period_key"]

    bal_extra_cols = [c for c in bal.columns if c not in MERGE_KEY]
    bal_prefixed   = bal.copy()
    bal_prefixed   = bal_prefixed.rename(columns={c: f"b_{c}" for c in bal_extra_cols})

    df = inc.merge(
        bal_prefixed,
        on=MERGE_KEY,
        how="inner",   # inner: doar trimestrele unde avem ambele
    )

    cf_extra = [c for c in cf.columns if c not in MERGE_KEY + list(df.columns)]
    df = df.merge(cf[MERGE_KEY + cf_extra], on=MERGE_KEY, how="left")

    df = df.sort_values(["Ticker", "period_key"]).reset_index(drop=True)
    print(f"[SCREENER] Merged: {len(df):,} rows × {df['Ticker'].nunique():,} tickers", flush=True)

    # Debug: verifică coloanele disponibile
    share_cols_available = [c for c in df.columns if 'share' in c.lower() or 'Share' in c]
    print(f"[SCREENER] Share cols in merged: {share_cols_available}", flush=True)
    equity_cols_available = [c for c in df.columns if 'equity' in c.lower() or 'Equity' in c]
    print(f"[SCREENER] Equity cols in merged: {equity_cols_available}", flush=True)

    # ── Shares — FIX BUG 1 ────────────────────────────────────────────────────
    # Preferăm shares din income (mai frecvent actualizate), fallback balance
    # SimFin: Shares în MILIOANE → *1_000_000 pentru unități reale
    shares_col = find_col(df, ["Shares (Basic)", "Shares (Diluted)"])
    if shares_col:
        df["shares_M"]    = pd.to_numeric(df[shares_col], errors='coerce')
        df["shares_real"] = df["shares_M"] * SIMFIN_SHARES_MULTIPLIER
        print(f"[SCREENER] Using shares col: {shares_col}, "
              f"sample values (M): {df['shares_M'].dropna().head(3).tolist()}", flush=True)
    else:
        df["shares_M"]    = np.nan
        df["shares_real"] = np.nan
        print("[SCREENER] WARNING: No shares column found!", flush=True)

    # ── TTM (rolling 4 quarters sum) ──────────────────────────────────────────
    TTM_FLOW_COLS = [
        "Revenue", "Net Income", "Gross Profit",
        "Net Cash from Operating Activities",
        "Change in Fixed Assets & Intangibles",
        "Dividends Paid", "Common Dividends", "Preferred Dividends",
    ]
    for col in TTM_FLOW_COLS:
        if col in df.columns:
            df[f"ttm_{col}"] = (
                df.groupby("Ticker")[col]
                  .transform(lambda x: x.rolling(4, min_periods=4).sum())
            )

    # FCF = OCF + Capex (Capex negativ în SimFin)
    if "ttm_Net Cash from Operating Activities" in df.columns:
        capex = df.get("ttm_Change in Fixed Assets & Intangibles",
                       pd.Series(0.0, index=df.index)).fillna(0)
        df["ttm_FCF"] = df["ttm_Net Cash from Operating Activities"] + capex

    # ── EPS TTM ───────────────────────────────────────────────────────────────
    eps_src = next(
        (c for c in ["Earnings Per Share, Basic", "Earnings Per Share, Diluted"]
         if c in df.columns), None
    )
    if eps_src:
        df["ttm_EPS"] = (
            df.groupby("Ticker")[eps_src]
              .transform(lambda x: x.rolling(4, min_periods=4).sum())
        )
        print(f"[SCREENER] EPS src: {eps_src}", flush=True)
    else:
        # Fallback: calcul EPS din Net Income și Shares
        if "ttm_Net Income" in df.columns and "shares_M" in df.columns:
            df["ttm_EPS"] = df["ttm_Net Income"] / df["shares_M"].replace(0, np.nan)
            print("[SCREENER] EPS calculated from NI/Shares (fallback)", flush=True)
        else:
            df["ttm_EPS"] = np.nan
            print("[SCREENER] WARNING: No EPS data!", flush=True)

    # ── Growth rates ──────────────────────────────────────────────────────────
    if "ttm_Revenue" in df.columns:
        df["ttm_rev_4q_ago"]  = df.groupby("Ticker")["ttm_Revenue"].shift(4)
        df["ttm_rev_12q_ago"] = df.groupby("Ticker")["ttm_Revenue"].shift(12)
        df["rev_growth_yoy"]  = np.where(
            df["ttm_rev_4q_ago"] > 0,
            df["ttm_Revenue"] / df["ttm_rev_4q_ago"] - 1,
            np.nan
        )
        df["rev_cagr_3y"] = np.where(
            (df["ttm_rev_12q_ago"] > 0) & (df["ttm_Revenue"] > 0),
            (df["ttm_Revenue"] / df["ttm_rev_12q_ago"]) ** (1/3) - 1,
            np.nan
        )

    if "ttm_EPS" in df.columns:
        df["ttm_eps_4q_ago"]  = df.groupby("Ticker")["ttm_EPS"].shift(4)
        df["ttm_eps_20q_ago"] = df.groupby("Ticker")["ttm_EPS"].shift(20)  # FIX BUG 2

        df["eps_growth_yoy"] = np.where(
            df["ttm_eps_4q_ago"].abs() > 0.001,
            df["ttm_EPS"] / df["ttm_eps_4q_ago"].abs() - 1,
            np.nan
        )
        # FIX BUG 2: EPS CAGR 5Y (20 trimestre)
        df["eps_growth_5y"] = np.where(
            (df["ttm_eps_20q_ago"].abs() > 0.001) & (df["ttm_EPS"] > 0),
            (df["ttm_EPS"] / df["ttm_eps_20q_ago"].abs()) ** (1/5) - 1,
            np.nan
        )

    # ── Snapshot latest per ticker ────────────────────────────────────────────
    latest = df.groupby("Ticker").last().reset_index()
    print(f"[SCREENER] Latest snapshot: {len(latest)} tickers", flush=True)

    # ── Merge share prices ────────────────────────────────────────────────────
    price_col = next((c for c in ["Last Closing Price", "Close",
                                   "Adj. Close", "Price"] if c in prices.columns), None)
    high_col  = next((c for c in ["52 Week High", "Highest Price",
                                   "52W High"]           if c in prices.columns), None)
    low_col   = next((c for c in ["52 Week Low",  "Lowest Price",
                                   "52W Low"]            if c in prices.columns), None)

    if price_col:
        print(f"[SCREENER] Price col: {price_col}, High: {high_col}, Low: {low_col}", flush=True)

    px = prices.copy()
    if "Date" in px.columns:
        px = px.sort_values("Date")
    px_latest = px.groupby("Ticker").last().reset_index()
    px_keep   = ["Ticker"] + [c for c in [price_col, high_col, low_col] if c]
    latest    = latest.merge(px_latest[px_keep], on="Ticker", how="left")

    # ── Merge company info ────────────────────────────────────────────────────
    latest = latest.merge(cinfo, on="Ticker", how="left")

    # ── Compute per-company metrics ───────────────────────────────────────────
    rows    = []
    skipped = {"no_price": 0, "quality": 0, "mktcap": 0}

    for _, row in latest.iterrows():
        ticker = row.get("Ticker")
        if not isinstance(ticker, str) or not ticker.strip():
            continue

        # Name & sector
        name    = str(row.get("comp_name") or ticker)
        if name in ("nan", "None", ""): name = ticker
        sec_raw = str(row.get("comp_sector") or "Unknown")
        sector  = SECTOR_NORMALIZE.get(sec_raw, sec_raw) if sec_raw not in ("nan", "None") else "Unknown"

        # ── Price ────────────────────────────────────────────────────────────
        price = sv(row.get(price_col) if price_col else None, 0.01, 1_000_000)
        if not price:
            skipped["no_price"] += 1
            continue

        w52h = sv(row.get(high_col) if high_col else None, 0, 1_000_000)
        w52l = sv(row.get(low_col)  if low_col  else None, 0, 1_000_000)

        # ── Shares & Market Cap — FIX BUG 1 ──────────────────────────────────
        # shares_real = shares_milioane * 1_000_000 (calculat deja în df)
        shares_real = sv(row.get("shares_real"), 1, 1e13)
        if not shares_real:
            # Fallback: încearcă shares_M direct
            shares_m_raw = row.get("shares_M")
            if shares_m_raw and sv(shares_m_raw, 0.001, 1e7):
                shares_real = float(shares_m_raw) * SIMFIN_SHARES_MULTIPLIER
            else:
                skipped["quality"] += 1
                continue

        mktcap = price * shares_real  # în dollars

        # ── Quality filter ────────────────────────────────────────────────────
        revenue = row.get("ttm_Revenue")
        equity_col_name = find_col(row, ["Total Equity"])
        equity  = row.get(equity_col_name) if equity_col_name else None

        try:
            # Revenue în SimFin e în milioane → *1e6 pentru dollars
            # dar filtrul nostru MIN_MARKET_CAP e în dollars
            # Și market_cap e deja în dollars
            rev_ok = revenue is not None and float(revenue) * 1e6 > 0
            eq_ok  = equity  is not None and float(equity)         > 0
            cap_ok = mktcap  >= MIN_MARKET_CAP
        except:
            rev_ok = eq_ok = cap_ok = False

        if not (rev_ok and eq_ok and cap_ok):
            if not cap_ok: skipped["mktcap"] += 1
            else:          skipped["quality"] += 1
            continue

        # ── Balance sheet cols ────────────────────────────────────────────────
        def get_bal(candidates):
            col = find_col(row, candidates)
            if col: return row.get(col)
            return None

        equity_v  = get_bal(["Total Equity"])
        assets_v  = get_bal(["Total Assets"])
        liab_v    = get_bal(["Total Liabilities"])
        cur_a_v   = get_bal(["Current Assets"])
        cur_l_v   = get_bal(["Current Liabilities"])

        # ── TTM financials (în milioane SimFin) ───────────────────────────────
        ni_ttm  = row.get("ttm_Net Income")
        gp_ttm  = row.get("ttm_Gross Profit")
        rev_ttm = row.get("ttm_Revenue")
        eps_ttm = row.get("ttm_EPS")
        ocf_ttm = row.get("ttm_Net Cash from Operating Activities")
        fcf_ttm = row.get("ttm_FCF")

        # ── EBIT — FIX BUG 5 ─────────────────────────────────────────────────
        ebit_v = None
        for ebit_cand in ["Operating Income (Loss)", "EBIT",
                           "b_Operating Income (Loss)", "b_EBIT"]:
            v = row.get(ebit_cand)
            if v is not None:
                try:
                    fv = float(v)
                    if not math.isnan(fv):
                        ebit_v = fv
                        break
                except: pass

        int_exp_v = row.get("Interest Expense, Net")

        # ── Valuation ratios ──────────────────────────────────────────────────
        # shares_M = milioane de acțiuni (din SimFin)
        shares_m = row.get("shares_M")

        # revenue_per_share și book_per_share: revenue/equity în M, shares în M
        # → ratio în $, unitățile se anulează corect
        rev_ps  = safe_div(rev_ttm,    shares_m, 0,    1e8)
        book_ps = safe_div(equity_v,   shares_m, -1e8, 1e8)

        pe  = safe_div(price, eps_ttm,  -500, 5000) if eps_ttm else None
        pb  = safe_div(price, book_ps,  -100, 1000)
        ps  = safe_div(price, rev_ps,      0, 1000)

        # PEG
        peg = None
        eps_g_raw = row.get("eps_growth_yoy")
        if pe and eps_g_raw:
            try:
                eps_g_pct = float(eps_g_raw) * 100
                if eps_g_pct > 0:
                    peg = sv(pe / eps_g_pct, -50, 200)
            except: pass

        # ── Graham Intrinsic Value ────────────────────────────────────────────
        g_growth = 0.05
        g_raw = row.get("rev_growth_yoy")
        try:
            if g_raw is not None and not math.isnan(float(g_raw)):
                g_growth = max(-0.5, min(float(g_raw), 1.0))
        except: pass

        graham_iv = graham_up = None
        if eps_ttm and price:
            try:
                eps_f = float(eps_ttm)
                if eps_f > 0:
                    giv = eps_f * (8.5 + 2 * g_growth * 100) * (4.4 / 4.5)
                    if giv > 0:
                        graham_iv = sv(giv, 0, 1e6)
                        graham_up = sv((giv - price) / price * 100, -100, 5000)
            except: pass

        # ── Profitability (%) ─────────────────────────────────────────────────
        # ni/equity, ni/assets: ambele în M → ratio corect (M se anulează)
        roe = None
        if ni_ttm and equity_v:
            roe = sv(safe_div(ni_ttm, equity_v, -500, 500), -500, 500)
            if roe: roe = round(roe * 100, 4)

        roa = None
        if ni_ttm and assets_v:
            roa = sv(safe_div(ni_ttm, assets_v, -200, 200), -200, 200)
            if roa: roa = round(roa * 100, 4)

        gross_m = None
        if gp_ttm and rev_ttm:
            gross_m = sv(safe_div(gp_ttm, rev_ttm, -100, 100), -100, 100)
            if gross_m: gross_m = round(gross_m * 100, 4)

        net_m = None
        if ni_ttm and rev_ttm:
            net_m = sv(safe_div(ni_ttm, rev_ttm, -200, 100), -200, 100)
            if net_m: net_m = round(net_m * 100, 4)

        ebit_m = None
        if ebit_v is not None and rev_ttm:
            r = safe_div(ebit_v, rev_ttm, -200, 100)
            if r: ebit_m = round(r * 100, 4)

        # Interest coverage
        int_cov = None
        if ebit_v is not None and int_exp_v:
            try:
                ie = abs(float(int_exp_v))
                if ie > 0:
                    int_cov = sv(ebit_v / ie, -1000, 1000)
            except: pass

        # ── Liquidity & Leverage ──────────────────────────────────────────────
        # FIX BUG 4: cur_a_v și cur_l_v sunt acum corect preluate (prefix b_)
        cur_ratio = None
        if cur_a_v is not None and cur_l_v is not None:
            try:
                cav, clv = float(cur_a_v), float(cur_l_v)
                if clv > 0:
                    cur_ratio = sv(cav / clv, 0, 100)
            except: pass

        debt_eq = None
        if liab_v is not None and equity_v is not None:
            debt_eq = safe_div(liab_v, equity_v, -100, 1000)

        # ── Growth ────────────────────────────────────────────────────────────
        def pct(key, lo, hi):
            v = row.get(key)
            if v is None: return None
            try:
                f = float(v)
                return sv(f * 100, lo, hi) if not math.isnan(f) else None
            except: return None

        rev_g  = pct("rev_growth_yoy", -100, 1000)
        eps_g1 = pct("eps_growth_yoy", -500, 2000)
        eps_g5 = pct("eps_growth_5y",  -100, 2000)  # FIX BUG 2 ✓

        # ── Dividend Yield — FIX BUG 3 ───────────────────────────────────────
        # Dividends Paid în SimFin = milioane USD (negativ = plată)
        # div_per_share = |div_M| * 1e6 / shares_reale = |div_M| / shares_M
        # div_yield = div_per_share / price * 100
        div_yield = None
        if price and shares_m and float(shares_m) > 0:
            # Metoda 1: TTM dividends din cashflow trimestrial
            ttm_div_m = None
            for dcol in ["ttm_Dividends Paid", "ttm_Common Dividends"]:
                v = row.get(dcol)
                if v is not None:
                    try:
                        fv = float(v)
                        if not math.isnan(fv) and fv != 0:
                            ttm_div_m = fv
                            break
                    except: pass

            if ttm_div_m is not None and ttm_div_m < 0:
                # div_per_share = |div_M| / shares_M (unitățile se anulează)
                dps = abs(ttm_div_m) / float(shares_m)
                div_yield = sv(dps / price * 100, 0, 50)

            # Metoda 2: annual cashflow fallback
            if div_yield is None and ticker in div_annual:
                try:
                    ann_div_m = float(div_annual[ticker])
                    if ann_div_m < 0:
                        dps = abs(ann_div_m) / float(shares_m)
                        div_yield = sv(dps / price * 100, 0, 50)
                except: pass

        # ── 52W metrics ───────────────────────────────────────────────────────
        pfh = pfl = None
        if price and w52h and w52h > 0:
            pfh = sv((price / w52h - 1) * 100, -100, 50)
        if price and w52l and w52l > 0:
            pfl = sv((price / w52l - 1) * 100, 0, 5000)

        rows.append({
            "ticker":         ticker,
            "name":           name,
            "sector":         sector,
            "price":          sv(price,   0, 1_000_000),
            "market_cap":     sv(mktcap,  0, 1e15),      # în DOLLARS RAW
            "pe":             sv(pe,      -500, 5000),
            "pb":             sv(pb,      -100, 1000),
            "ps":             sv(ps,         0, 1000),
            "peg":            sv(peg,      -50,  200),
            "ev_ebitda":      None,
            "eps":            sv(eps_ttm, -1e5,   1e5),
            "rev_growth":     rev_g,
            "eps_growth1":    eps_g1,
            "eps_growth5":    eps_g5,
            "roe":            roe,
            "roa":            roa,
            "roic":           None,
            "gross_margin":   gross_m,
            "net_margin":     net_m,
            "ebitda_margin":  ebit_m,
            "div_yield":      div_yield,
            "debt_equity":    debt_eq,
            "current_ratio":  cur_ratio,
            "interest_cover": int_cov,
            "beta":           None,
            "week52_high":    w52h,
            "week52_low":     w52l,
            "pct_from_high":  pfh,
            "pct_from_low":   pfl,
            "graham_iv":      graham_iv,
            "graham_upside":  graham_up,
        })

    total = len(rows)
    skip_total = sum(skipped.values())
    print(f"[SCREENER] Built {total} rows, skipped {skip_total} "
          f"(no_price={skipped['no_price']}, quality={skipped['quality']}, "
          f"mktcap<500M={skipped['mktcap']})", flush=True)

    # Sanity check pe primele 5 companii
    top5 = sorted(rows, key=lambda r: r["market_cap"] or 0, reverse=True)[:5]
    for r in top5:
        mc = r['market_cap'] or 0
        if mc >= 1e12:
            mc_str = f"${mc/1e12:.2f}T"
        elif mc >= 1e9:
            mc_str = f"${mc/1e9:.1f}B"
        else:
            mc_str = f"${mc/1e6:.0f}M"
        print(f"[SCREENER] TOP: {r['ticker']:<6} price={r['price']} mktcap={mc_str}", flush=True)

    return rows


# ─── UPSERT ───────────────────────────────────────────────────────────────────
def upsert_screener_rows(db: Session, rows: list):
    if not rows: return
    stmt = pg_insert(models.ScreenerData).values(rows)
    update_cols = {
        c.name: c for c in stmt.excluded
        if c.name not in ("id", "ticker")
    }
    stmt = stmt.on_conflict_do_update(
        index_elements=["ticker"],
        set_=update_cols,
    )
    db.execute(stmt)
    db.commit()


# ─── FINNHUB BETA (S&P 500 only) ─────────────────────────────────────────────
_fh_sem  = asyncio.Semaphore(5)
_fh_last = 0.0


async def _fh_get_beta(client: httpx.AsyncClient, ticker: str) -> Optional[float]:
    global _fh_last
    async with _fh_sem:
        now  = time.monotonic()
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
    sp500 = [r for r in rows if r["ticker"] in SP500_TICKERS]
    print(f"[SCREENER] Fetching beta for {len(sp500)} S&P500 tickers...", flush=True)
    tickers = [r["ticker"] for r in sp500]
    async with httpx.AsyncClient(timeout=10) as client:
        results = await asyncio.gather(
            *[_fh_get_beta(client, t) for t in tickers],
            return_exceptions=True,
        )
    beta_map = {}
    for t, res in zip(tickers, results):
        if isinstance(res, (int, float)):
            try:
                b = float(res)
                if not math.isnan(b) and not math.isinf(b):
                    beta_map[t] = round(b, 4)
            except: pass
    for row in rows:
        if row["ticker"] in beta_map:
            row["beta"] = beta_map[row["ticker"]]
    print(f"[SCREENER] Beta: {len(beta_map)}/{len(sp500)} fetched", flush=True)
    return rows


# ─── BACKGROUND REFRESH ───────────────────────────────────────────────────────
async def do_refresh():
    global _refresh_running, _refresh_started_at
    _refresh_running    = True
    _refresh_started_at = time.time()
    t0 = time.time()

    def elapsed(): return f"{time.time()-t0:.0f}s"

    print(f"[SCREENER] Refresh START {datetime.now(timezone.utc).isoformat()}", flush=True)
    try:
        loop = asyncio.get_event_loop()

        print("[SCREENER] Step 1: SimFin download...", flush=True)
        data = await loop.run_in_executor(None, _load_all_simfin_data)
        print(f"[SCREENER] Download OK | {elapsed()}", flush=True)

        print("[SCREENER] Step 2: Computing metrics...", flush=True)
        rows = await loop.run_in_executor(None, lambda: _compute_screener_metrics(data))
        print(f"[SCREENER] Metrics: {len(rows)} rows | {elapsed()}", flush=True)

        print("[SCREENER] Step 3: Finnhub beta...", flush=True)
        rows = await _enrich_with_finnhub(rows)
        print(f"[SCREENER] Beta OK | {elapsed()}", flush=True)

        print("[SCREENER] Step 4: Upsert PostgreSQL...", flush=True)
        db = SessionLocal()
        try:
            total_saved = 0
            for i in range(0, len(rows), 200):
                upsert_screener_rows(db, rows[i:i+200])
                total_saved += len(rows[i:i+200])
            print(f"[SCREENER] SAVED {total_saved} rows | {elapsed()}", flush=True)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Refresh error: {e}", exc_info=True)
        print(f"[SCREENER] ERROR: {type(e).__name__}: {e}", flush=True)
    finally:
        _refresh_running    = False
        _refresh_started_at = None


# ─── ENDPOINTS ────────────────────────────────────────────────────────────────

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
            "message": "DB goală. Refresh pornit automat (~10-15 min).",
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
            d = res.json()
            c, pc = d.get("c"), d.get("pc")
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
                "message": f"Refresh în curs ({elapsed}s)."}
    background_tasks.add_task(do_refresh)
    return {"status": "started",
            "message": "Refresh pornit. Durată estimată ~10-15 minute."}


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
        "elapsed_seconds": round(time.time() - _refresh_started_at)
                           if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "status":          "syncing" if _refresh_running
                           else ("ready" if db_count > 0 else "empty"),
    }


@router.get("/refresh/status")
def refresh_status(current_user: models.User = Depends(auth.get_current_user)):
    db_count      = 0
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
        "elapsed_seconds": round(time.time() - _refresh_started_at)
                           if _refresh_running and _refresh_started_at else None,
        "companies_in_db": db_count,
        "last_updated":    latest_updated,
        "status_message":  "Sincronizare în curs..." if _refresh_running else (
            f"{db_count} companii" if db_count > 0 else "DB goală - apasă Refresh"
        ),
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(
        r[0] for r in rows if r[0] and r[0] not in ("Unknown", "None", "")
    ))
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


# ─── SAVED SCREENERS CRUD ─────────────────────────────────────────────────────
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
        raise HTTPException(status_code=404, detail="Screener negăsit")
    db.delete(s); db.commit()
    return {"deleted": True}