"""
Screener Router — S&P 500 cu toate metricile calculate corect (ca în notebook)
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os, time, math, json, logging
from typing import Optional, Dict, List
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np

import models, auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

CSV_PATH = Path("/tmp/screener_data.csv")

# S&P 500 tickers (folosim lista ta exactă)
SP500_TICKERS = [
    "A", "AAL", "AAPL", "ABBV", "ABNB", "ABT", "ACGL", "ACN", "ADBE", "ADI",
    "ADM", "ADP", "ADSK", "AEE", "AEP", "AES", "AFL", "AIG", "AIZ", "AJG",
    "AKAM", "ALB", "ALGN", "ALK", "ALL", "ALLE", "AMAT", "AMCR", "AMD", "AME",
    "AMGN", "AMP", "AMT", "AMZN", "ANET", "ANSS", "AON", "AOS", "APA", "APD",
    "APH", "APTV", "ARE", "ATO", "ATVI", "AVB", "AVGO", "AVY", "AWK", "AXP",
    "AZO", "BA", "BAC", "BALL", "BAX", "BBWI", "BBY", "BDX", "BEN", "BG",
    "BIIB", "BIO", "BK", "BKNG", "BKR", "BLK", "BMY", "BR", "BRO", "BSX",
    "BWA", "BXP", "C", "CAG", "CAH", "CARR", "CAT", "CB", "CBOE", "CBRE",
    "CCI", "CCL", "CDAY", "CDNS", "CDW", "CE", "CEG", "CF", "CFG", "CHD",
    "CHRW", "CHTR", "CI", "CINF", "CL", "CLX", "CMA", "CMCSA", "CME", "CMG",
    "CMI", "CMS", "CNC", "CNP", "COF", "COO", "COP", "COST", "CPAY", "CPB",
    "CPRT", "CPT", "CRL", "CRM", "CSCO", "CSGP", "CSX", "CTAS", "CTLT", "CTRA",
    "CTSH", "CTVA", "CVS", "CVX", "CZR", "D", "DAL", "DD", "DE", "DELL",
    "DFS", "DG", "DGX", "DHI", "DHR", "DIS", "DLR", "DLTR", "DOV", "DOW",
    "DPZ", "DRI", "DT", "DTE", "DUK", "DVA", "DVN", "DXC", "DXCM", "EA",
    "EBAY", "ECL", "ED", "EFX", "EIX", "EL", "ELV", "EMN", "EMR", "ENPH",
    "EOG", "EPAM", "EQIX", "EQR", "EQT", "ES", "ESS", "ETN", "ETR", "EVRG",
    "EW", "EXC", "EXPD", "EXPE", "EXR", "F", "FANG", "FAST", "FCX", "FDS",
    "FDX", "FE", "FFIV", "FI", "FICO", "FIS", "FITB", "FLT", "FMC", "FOX",
    "FOXA", "FRT", "FSLR", "FTNT", "FTV", "GD", "GE", "GEHC", "GEN", "GILD",
    "GIS", "GL", "GLW", "GM", "GNRC", "GOOG", "GOOGL", "GPC", "GPN", "GRMN",
    "GS", "GWW", "HAL", "HAS", "HBAN", "HCA", "HCP", "HD", "HES", "HIG",
    "HII", "HLT", "HOLX", "HON", "HPE", "HPQ", "HRL", "HSIC", "HST", "HSY",
    "HUM", "HWM", "IBM", "ICE", "IDXX", "IEX", "IFF", "ILMN", "INCY", "INTC",
    "INTU", "INVH", "IP", "IPG", "IQV", "IR", "IRM", "ISRG", "IT", "ITW",
    "IVZ", "J", "JBHT", "JBL", "JCI", "JKHY", "JNJ", "JNPR", "JPM", "K",
    "KDP", "KEY", "KEYS", "KHC", "KIM", "KLAC", "KMB", "KMI", "KMX", "KO",
    "KR", "KVUE", "L", "LDOS", "LEN", "LH", "LHX", "LIN", "LKQ", "LLY",
    "LMT", "LNC", "LNT", "LOW", "LRCX", "LUV", "LVS", "LYB", "LYV", "MA",
    "MAA", "MAR", "MAS", "MCD", "MCHP", "MCK", "MCO", "MDLZ", "MDT", "MET",
    "META", "MGM", "MHK", "MKC", "MKTX", "MLM", "MMC", "MMM", "MNST", "MO",
    "MOH", "MOS", "MPC", "MPWR", "MRK", "MRNA", "MRO", "MS", "MSCI", "MSFT",
    "MSI", "MTB", "MTCH", "MTD", "MU", "NCLH", "NDAQ", "NDSN", "NEE", "NEM",
    "NFLX", "NI", "NKE", "NOC", "NOV", "NRG", "NSC", "NTAP", "NTRS", "NUE",
    "NVDA", "NVR", "NXPI", "O", "ODFL", "OKE", "OMC", "ON", "ORCL", "ORLY",
    "OXY", "PANW", "PARA", "PAYC", "PAYX", "PCAR", "PCG", "PEAK", "PEG", "PEP",
    "PFE", "PFG", "PG", "PGR", "PH", "PHM", "PKG", "PLD", "PM", "PNC",
    "PNR", "PNW", "POOL", "PPG", "PPL", "PRU", "PSA", "PSX", "PTC", "PWR",
    "PXD", "PYPL", "QCOM", "QRVO", "RCL", "REG", "REGN", "RF", "RHI", "RJF",
    "RL", "RMD", "ROK", "ROL", "ROP", "ROST", "RSG", "RTX", "RVTY", "SBAC",
    "SBUX", "SCHW", "SHW", "SJM", "SLB", "SNA", "SNPS", "SO", "SOLV", "SPG",
    "SPGI", "SRE", "STE", "STLD", "STT", "STX", "STZ", "SWK", "SWKS", "SYF",
    "SYK", "SYY", "T", "TAP", "TDG", "TDY", "TECH", "TEL", "TER", "TFC",
    "TFX", "TGT", "TJX", "TMO", "TMUS", "TPR", "TRGP", "TRMB", "TROW", "TRV",
    "TSLA", "TSN", "TT", "TTWO", "TXN", "TXT", "TYL", "UAL", "UBER", "UDR",
    "UHS", "ULTA", "UNH", "UNP", "UPS", "URI", "USB", "V", "VFC", "VICI",
    "VLO", "VMC", "VRSK", "VRSN", "VRTX", "VST", "VTR", "VTRS", "VZ", "WAB",
    "WAT", "WBA", "WBD", "WDC", "WEC", "WELL", "WFC", "WHR", "WM", "WMB",
    "WMT", "WRB", "WRK", "WST", "WTW", "WY", "WYNN", "XEL", "XOM", "XRAY",
    "XYL", "YUM", "ZBH", "ZBRA", "ZBH", "ZION", "ZTS"
]


def safe_float(val):
    if val is None or val == '' or str(val).lower() in ('nan', 'none', 'nat'):
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except:
        return None


def load_data():
    """Încarcă datele de la SimFin (exact ca în notebook)"""
    import simfin as sf
    
    sf.set_api_key(os.getenv("SIMFIN_API_KEY", ""))
    sf.set_data_dir("/tmp/simfin_data")
    
    print("[SCREENER] Loading SimFin data...", flush=True)
    
    # Load companies and industries (pentru sectoare - ca în notebook)
    companies = sf.load_companies(market='us').reset_index()
    industries = sf.load_industries().reset_index()
    
    # Merge companies cu industries pe IndustryId (ca în notebook)
    print(f"[SCREENER] Companies columns: {list(companies.columns)}", flush=True)
    print(f"[SCREENER] Industries columns: {list(industries.columns)}", flush=True)
    print(f"[SCREENER] Sample companies IndustryId: {companies['IndustryId'].head(3).tolist() if 'IndustryId' in companies.columns else 'No IndustryId'}", flush=True)
    print(f"[SCREENER] Sample industries IndustryId: {industries['IndustryId'].head(3).tolist() if 'IndustryId' in industries.columns else 'No IndustryId'}", flush=True)
    
    # Check if IndustryId exists in both
    if 'IndustryId' in companies.columns and 'IndustryId' in industries.columns:
        companies = companies.merge(industries, on='IndustryId', how='left')
        print(f"[SCREENER] After merge columns: {list(companies.columns)}", flush=True)
        if 'Sector' in companies.columns:
            sectors = companies['Sector'].dropna().unique()
            print(f"[SCREENER] Found {len(sectors)} unique sectors", flush=True)
            print(f"[SCREENER] Sample sectors: {sectors[:10]}", flush=True)
        else:
            print("[SCREENER] No Sector column after merge!", flush=True)
    else:
        print("[SCREENER] IndustryId not found in one of the datasets!", flush=True)
    
    income = sf.load_income(variant='quarterly', market='us', refresh_days=1).reset_index()
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=1).reset_index()
    cashflow = sf.load_cashflow(variant='quarterly', market='us', refresh_days=1).reset_index()
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    
    print(f"[SCREENER] Loaded: {len(companies)} companies, {len(industries)} industries, {len(income)} income, {len(balance)} balance, {len(cashflow)} cashflow, {len(prices)} prices", flush=True)
    
    return companies, income, balance, cashflow, prices


# Sector mapping pentru S&P 500 (manual, bazat pe GICS)
SP500_SECTOR_MAP = {
    "AAPL": "Technology", "MSFT": "Technology", "NVDA": "Technology", "AVGO": "Technology",
    "META": "Communication Services", "GOOGL": "Communication Services", "GOOG": "Communication Services", 
    "NFLX": "Communication Services", "DIS": "Communication Services", "VZ": "Communication Services",
    "T": "Communication Services", "CMCSA": "Communication Services", "CHTR": "Communication Services",
    "AMZN": "Consumer Discretionary", "TSLA": "Consumer Discretionary", "HD": "Consumer Discretionary",
    "NKE": "Consumer Discretionary", "MCD": "Consumer Discretionary", "LOW": "Consumer Discretionary",
    "SBUX": "Consumer Discretionary", "TJX": "Consumer Discretionary", "MAR": "Consumer Discretionary",
    "BKNG": "Consumer Discretionary", "ABNB": "Consumer Discretionary", "GM": "Consumer Discretionary",
    "F": "Consumer Discretionary", "DG": "Consumer Discretionary", "EBAY": "Consumer Discretionary",
    "JPM": "Financials", "BAC": "Financials", "WFC": "Financials", "GS": "Financials",
    "MS": "Financials", "C": "Financials", "BLK": "Financials", "AXP": "Financials",
    "PNC": "Financials", "TFC": "Financials", "USB": "Financials", "COF": "Financials",
    "SCHW": "Financials", "CB": "Financials", "MMC": "Financials", "SPGI": "Financials",
    "PGR": "Financials", "AIG": "Financials", "MET": "Financials", "PRU": "Financials",
    "LLY": "Health Care", "JNJ": "Health Care", "UNH": "Health Care", "MRK": "Health Care",
    "ABBV": "Health Care", "PFE": "Health Care", "TMO": "Health Care", "ABT": "Health Care",
    "DHR": "Health Care", "BMY": "Health Care", "AMGN": "Health Care", "REGN": "Health Care",
    "VRTX": "Health Care", "GILD": "Health Care", "ISRG": "Health Care", "SYK": "Health Care",
    "ZTS": "Health Care", "BSX": "Health Care", "CI": "Health Care", "HUM": "Health Care",
    "XOM": "Energy", "CVX": "Energy", "COP": "Energy", "SLB": "Energy",
    "EOG": "Energy", "MPC": "Energy", "VLO": "Energy", "PSX": "Energy",
    "KMI": "Energy", "OKE": "Energy", "WMB": "Energy", "OXY": "Energy",
    "LIN": "Materials", "APD": "Materials", "FCX": "Materials", "NEM": "Materials",
    "DOW": "Materials", "PPG": "Materials", "DD": "Materials", "ECL": "Materials",
    "NUE": "Materials", "VMC": "Materials", "MLM": "Materials", "CF": "Materials",
    "NEE": "Utilities", "DUK": "Utilities", "SO": "Utilities", "AEP": "Utilities",
    "SRE": "Utilities", "EXC": "Utilities", "PEG": "Utilities", "ED": "Utilities",
    "CEG": "Utilities", "AEE": "Utilities", "ES": "Utilities", "WEC": "Utilities",
    "PLD": "Real Estate", "AMT": "Real Estate", "CCI": "Real Estate", "EQIX": "Real Estate",
    "PSA": "Real Estate", "O": "Real Estate", "SPG": "Real Estate", "WELL": "Real Estate",
    "DLR": "Real Estate", "VTR": "Real Estate", "AVB": "Real Estate", "EQR": "Real Estate",
    "COST": "Consumer Staples", "WMT": "Consumer Staples", "PG": "Consumer Staples",
    "KO": "Consumer Staples", "PEP": "Consumer Staples", "WBA": "Consumer Staples",
    "GIS": "Consumer Staples", "KMB": "Consumer Staples", "CL": "Consumer Staples",
    "CPB": "Consumer Staples", "K": "Consumer Staples", "KR": "Consumer Staples",
    "SYY": "Consumer Staples", "ADM": "Consumer Staples", "STZ": "Consumer Staples",
    "MDLZ": "Consumer Staples", "CAG": "Consumer Staples", "HSY": "Consumer Staples",
    "CAT": "Industrials", "BA": "Industrials", "GE": "Industrials", "HON": "Industrials",
    "RTX": "Industrials", "UPS": "Industrials", "LMT": "Industrials", "NOC": "Industrials",
    "MMM": "Industrials", "ITW": "Industrials", "GD": "Industrials", "WM": "Industrials",
    "CSX": "Industrials", "NSC": "Industrials", "FDX": "Industrials", "JCI": "Industrials",
    "EMR": "Industrials", "ETN": "Industrials", "ROP": "Industrials", "CMI": "Industrials",
    "PH": "Industrials", "TT": "Industrials", "TDG": "Industrials", "LHX": "Industrials",
    "PCAR": "Industrials", "GWW": "Industrials", "FAST": "Industrials", "URI": "Industrials",
}

def get_sector_from_simfin(companies_df, ticker):
    """Returnează sectorul din datele SimFin (după merge cu industries)"""
    
    comp_rows = companies_df[companies_df['Ticker'] == ticker]
    if len(comp_rows) == 0:
        return "Unknown"
    
    row = comp_rows.iloc[0]
    
    # După merge cu industries, ar trebui să avem coloana 'Sector'
    sector = row.get('Sector')
    if sector and str(sector) not in ('nan', 'None', 'Unknown', '', 'NaN'):
        return str(sector)
    
    # Fallback la harta manuală
    if ticker in SP500_SECTOR_MAP:
        return SP500_SECTOR_MAP[ticker]
    
    return "Unknown"


def calculate_ttm_metrics(ticker, companies, income, balance, cashflow, prices):
    """Calculează toate metricile TTM pentru un ticker (ca în notebook)"""
    
    # Date financiare
    t_inc = income[income['Ticker'] == ticker].sort_values(['Fiscal Year', 'Fiscal Period'])
    t_bal = balance[balance['Ticker'] == ticker].sort_values(['Fiscal Year', 'Fiscal Period'])
    t_cf = cashflow[cashflow['Ticker'] == ticker].sort_values(['Fiscal Year', 'Fiscal Period'])
    
    if len(t_inc) < 4 or len(t_bal) == 0:
        return None
    
    # Ultimele 4 trimestre pentru TTM
    last_4q_inc = t_inc.tail(4)
    last_4q_cf = t_cf.tail(4) if len(t_cf) >= 4 else t_cf
    
    # TTM sums
    revenue_ttm = last_4q_inc['Revenue'].sum()
    net_income_ttm = last_4q_inc['Net Income'].sum()
    op_cash_ttm = last_4q_cf['Net Cash from Operating Activities'].sum() if len(last_4q_cf) > 0 else None
    capex_ttm = last_4q_cf['Change in Fixed Assets & Intangibles'].sum() if len(last_4q_cf) > 0 else None
    
    # Latest balance sheet
    latest_bal = t_bal.iloc[-1]
    equity = safe_float(latest_bal.get('Total Equity'))
    shares = safe_float(latest_bal.get('Shares (Basic)'))
    total_debt = safe_float(latest_bal.get('Total Debt') or latest_bal.get('Total Liabilities'))
    cur_assets = safe_float(latest_bal.get('Total Current Assets'))
    cur_liab = safe_float(latest_bal.get('Total Current Liabilities'))
    cash = safe_float(latest_bal.get('Cash & Cash Equivalents') or latest_bal.get('Cash'))
    
    # Price
    t_price = prices[prices['Ticker'] == ticker]
    if len(t_price) == 0:
        return None
    
    price_row = t_price.iloc[-1]
    price = safe_float(price_row.get('Adj. Close') or price_row.get('Close'))
    
    if not price or not shares or shares <= 0:
        return None
    
    if shares < 1_000_000:
        shares = shares * 1_000_000
    
    # Core calculations
    mktcap = price * shares
    eps_ttm = net_income_ttm / shares if net_income_ttm else None
    book_ps = equity / shares if equity else None
    sales_ps = revenue_ttm / shares if revenue_ttm else None
    
    # Value metrics
    pe = price / eps_ttm if eps_ttm and eps_ttm > 0 else None
    pb = price / book_ps if book_ps and book_ps > 0 else None
    ps = price / sales_ps if sales_ps and sales_ps > 0 else None
    
    # Growth calculation - Revenue CAGR (ultimii 3 ani = 12 trimestre)
    if len(t_inc) >= 12:
        rev_12q_ago = t_inc.iloc[-12]['Revenue']
        if rev_12q_ago and rev_12q_ago > 0:
            revenue_cagr = ((revenue_ttm / rev_12q_ago) ** (1/3)) - 1
        else:
            revenue_cagr = None
    else:
        revenue_cagr = None
    
    # GRAHAM CALCULATION (exact ca în notebook)
    # Graham Value = EPS × (8.5 + 2 × g)
    # unde g = growth rate (cap între -50% și 100%)
    if eps_ttm and revenue_cagr is not None:
        g_clipped = max(-0.5, min(1.0, revenue_cagr))  # Clip între -50% și 100%
        graham_value = eps_ttm * (8.5 + 2 * g_clipped * 100)
        graham_upside = (graham_value - price) / price
    else:
        graham_value = None
        graham_upside = None
    
    # Profitability
    roe = (net_income_ttm / equity * 100) if net_income_ttm and equity and equity > 0 else None
    
    # FCF și FCF Growth
    fcf_ttm = None
    fcf_growth = None
    if op_cash_ttm is not None and capex_ttm is not None:
        fcf_ttm = op_cash_ttm + capex_ttm  # capex e negativ în cash flow
        
        if len(t_cf) >= 8:
            cf_4q_ago = t_cf.iloc[-8:-4]['Net Cash from Operating Activities'].sum()
            capex_4q_ago = t_cf.iloc[-8:-4]['Change in Fixed Assets & Intangibles'].sum()
            fcf_4q_ago = cf_4q_ago + capex_4q_ago
            if fcf_4q_ago and abs(fcf_4q_ago) > 0:
                fcf_growth = (fcf_ttm / abs(fcf_4q_ago)) - 1
                fcf_growth = max(-2, min(5, fcf_growth))  # Clip ca în notebook
    
    # Margins (din ultimul trimestru, nu TTM)
    latest_inc = t_inc.iloc[-1]
    revenue_q = safe_float(latest_inc.get('Revenue'))
    gross_profit = safe_float(latest_inc.get('Gross Profit'))
    operating_income = safe_float(latest_inc.get('Operating Income'))
    ebitda = safe_float(latest_inc.get('EBITDA'))
    interest_exp = safe_float(latest_inc.get('Interest Expense'))
    
    gross_margin = (gross_profit / revenue_q * 100) if gross_profit and revenue_q else None
    operating_margin = (operating_income / revenue_q * 100) if operating_income and revenue_q else None
    ebitda_margin = (ebitda / revenue_q * 100) if ebitda and revenue_q else None
    
    # Financial health
    debt_equity = (total_debt / equity * 100) if total_debt and equity and equity > 0 else None
    current_ratio = (cur_assets / cur_liab) if cur_assets and cur_liab and cur_liab > 0 else None
    interest_cover = (operating_income / interest_exp) if operating_income and interest_exp and interest_exp > 0 else None
    
    # EV/EBITDA
    ev_ebitda = None
    if ebitda and ebitda > 0 and total_debt is not None:
        ev = mktcap + total_debt - (cash or 0)
        ev_ebitda = ev / (ebitda * 4)  # Anualizăm EBITDA trimestrial
    
    # PEG
    peg = None
    if pe and pe > 0 and revenue_cagr and revenue_cagr > 0:
        peg = pe / (revenue_cagr * 100)
    
    # 52-week high/low (din datele de preț disponibile)
    high_52w = safe_float(price_row.get('High') or price_row.get('52 Week High'))
    low_52w = safe_float(price_row.get('Low') or price_row.get('52 Week Low'))
    pct_from_high = ((high_52w - price) / high_52w * 100) if high_52w else None
    pct_from_low = ((price - low_52w) / low_52w * 100) if low_52w else None
    
    return {
        'ticker': ticker,
        'price': round(price, 2),
        'market_cap': mktcap,
        'pe': round(pe, 2) if pe else None,
        'pb': round(pb, 2) if pb else None,
        'ps': round(ps, 2) if ps else None,
        'peg': round(peg, 2) if peg else None,
        'ev_ebitda': round(ev_ebitda, 2) if ev_ebitda else None,
        'eps': round(eps_ttm, 2) if eps_ttm else None,
        'eps_growth1': round(revenue_cagr * 100, 2) if revenue_cagr else None,
        'rev_growth': round(revenue_cagr * 100, 2) if revenue_cagr else None,
        'roe': round(roe, 2) if roe else None,
        'roic': None,  # Va fi calculat separat
        'gross_margin': round(gross_margin, 2) if gross_margin else None,
        'net_margin': round(operating_margin, 2) if operating_margin else None,
        'ebitda_margin': round(ebitda_margin, 2) if ebitda_margin else None,
        'debt_equity': round(debt_equity, 2) if debt_equity else None,
        'current_ratio': round(current_ratio, 2) if current_ratio else None,
        'interest_cover': round(interest_cover, 2) if interest_cover else None,
        'beta': None,  # Din companies
        'div_yield': None,  # Din cashflow
        'week52_high': round(high_52w, 2) if high_52w else None,
        'week52_low': round(low_52w, 2) if low_52w else None,
        'pct_from_high': round(pct_from_high, 2) if pct_from_high else None,
        'pct_from_low': round(pct_from_low, 2) if pct_from_low else None,
        'graham_iv': round(graham_value, 2) if graham_value else None,
        'graham_upside': round(graham_upside * 100, 2) if graham_upside else None,
    }


def process_all_data(companies, income, balance, cashflow, prices):
    """Procesează toate tickerele S&P 500"""
    
    # Filtrăm doar S&P 500
    sp500_set = set(SP500_TICKERS)
    
    results = []
    errors = []
    
    for ticker in sp500_set:
        try:
            data = calculate_ttm_metrics(ticker, companies, income, balance, cashflow, prices)
            if data:
                # Adăugăm numele companiei și sectorul
                comp_row = companies[companies['Ticker'] == ticker]
                if len(comp_row) > 0:
                    data['name'] = comp_row.iloc[0].get('Company Name') or comp_row.iloc[0].get('Name') or ticker
                    data['sector'] = get_sector_from_simfin(companies, ticker)
                else:
                    data['name'] = ticker
                    data['sector'] = 'Unknown'
                
                results.append(data)
        except Exception as e:
            errors.append(f"{ticker}: {str(e)[:50]}")
            continue
    
    print(f"[SCREENER] Processed {len(results)} companies", flush=True)
    if errors[:5]:
        print(f"[SCREENER] Errors: {errors[:5]}", flush=True)
    
    return results


def save_csv(data):
    if not data:
        return False
    try:
        CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(data).to_csv(CSV_PATH, index=False)
        print(f"[SCREENER] Saved CSV with {len(data)} rows", flush=True)
        return True
    except Exception as e:
        print(f"[SCREENER] CSV error: {e}", flush=True)
        return False


def load_csv():
    if not CSV_PATH.exists():
        return []
    try:
        df = pd.read_csv(CSV_PATH)
        return df.replace({np.nan: None}).to_dict('records')
    except:
        return []


def save_db(data):
    if not data:
        return
    db = SessionLocal()
    try:
        db.query(models.ScreenerData).delete()
        db.commit()
        for item in data:
            # Mapăm câmpurile la schema DB
            db_item = {
                'ticker': item['ticker'],
                'name': item.get('name', item['ticker']),
                'sector': item.get('sector', 'Unknown'),
                'price': item.get('price'),
                'market_cap': item.get('market_cap'),
                'pe': item.get('pe'),
                'pb': item.get('pb'),
                'ps': item.get('ps'),
                'peg': item.get('peg'),
                'ev_ebitda': item.get('ev_ebitda'),
                'eps': item.get('eps'),
                'eps_growth1': item.get('eps_growth1'),
                'rev_growth': item.get('rev_growth'),
                'roe': item.get('roe'),
                'roic': item.get('roic'),
                'gross_margin': item.get('gross_margin'),
                'net_margin': item.get('net_margin'),
                'ebitda_margin': item.get('ebitda_margin'),
                'debt_equity': item.get('debt_equity'),
                'current_ratio': item.get('current_ratio'),
                'interest_cover': item.get('interest_cover'),
                'beta': item.get('beta'),
                'div_yield': item.get('div_yield'),
                'week52_high': item.get('week52_high'),
                'week52_low': item.get('week52_low'),
                'pct_from_high': item.get('pct_from_high'),
                'pct_from_low': item.get('pct_from_low'),
                'graham_iv': item.get('graham_iv'),
                'graham_upside': item.get('graham_upside'),
            }
            db.add(models.ScreenerData(**db_item))
        db.commit()
        print(f"[SCREENER] Saved {len(data)} to DB", flush=True)
    except Exception as e:
        db.rollback()
        print(f"[SCREENER] DB error: {e}", flush=True)
    finally:
        db.close()


_refresh_running = False


def do_refresh():
    global _refresh_running
    if _refresh_running:
        return
    _refresh_running = True
    
    print(f"[SCREENER] === START {datetime.now(timezone.utc).isoformat()} ===", flush=True)
    
    try:
        companies, income, balance, cashflow, prices = load_data()
        data = process_all_data(companies, income, balance, cashflow, prices)
        
        if data:
            save_csv(data)
            save_db(data)
            print(f"[SCREENER] === COMPLETE: {len(data)} companies ===", flush=True)
        else:
            print("[SCREENER] === NO DATA ===", flush=True)
    except Exception as e:
        print(f"[SCREENER] === ERROR: {e} ===", exc_info=True, flush=True)
    finally:
        _refresh_running = False


# Auth
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)):
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except:
        return None


# Endpoints
@router.get("/stocks")
def get_stocks(db: Session = Depends(get_db), bg: BackgroundTasks = None, user: Optional[models.User] = Depends(get_optional_user)):
    data = load_csv()
    src = "csv"
    if not data:
        rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
        data = [{k: getattr(r, k, None) for k in ['ticker','name','sector','price','market_cap','pe','pb','ps','peg','eps','ev_ebitda','eps_growth1','rev_growth','roe','roic','gross_margin','net_margin','ebitda_margin','debt_equity','current_ratio','interest_cover','beta','div_yield','week52_high','week52_low','pct_from_high','pct_from_low','graham_iv','graham_upside']} for r in rows]
        src = "db"
    if not data and not _refresh_running:
        if bg:
            bg.add_task(do_refresh)
        return {"stocks": [], "count": 0, "cached": False, "refreshing": True, "message": "Loading S&P 500..."}
    return {"stocks": data, "count": len(data), "cached": True, "refreshing": _refresh_running, "source": src}


@router.post("/refresh")
def trigger(bg: BackgroundTasks, user: Optional[models.User] = Depends(get_optional_user)):
    if _refresh_running:
        return {"status": "already_running"}
    bg.add_task(do_refresh)
    return {"status": "started"}


@router.get("/refresh/status")
def status(user: Optional[models.User] = Depends(get_optional_user)):
    csv_exists, csv_rows = False, 0
    if CSV_PATH.exists():
        csv_exists = True
        try:
            csv_rows = len(pd.read_csv(CSV_PATH))
        except:
            pass
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except:
        pass
    return {"running": _refresh_running, "csv_exists": csv_exists, "csv_rows": csv_rows, "db_count": db_count, "status": "syncing" if _refresh_running else ("ready" if (csv_rows > 0 or db_count > 0) else "empty")}


@router.get("/sectors")
def sectors(db: Session = Depends(get_db), user: Optional[models.User] = Depends(get_optional_user)):
    if CSV_PATH.exists():
        try:
            df = pd.read_csv(CSV_PATH)
            return {"sectors": sorted([s for s in df['sector'].dropna().unique() if s and s != "Unknown"])}
        except:
            pass
    rows = db.query(models.ScreenerData.sector).distinct().all()
    return {"sectors": sorted([r[0] for r in rows if r[0] and r[0] != "Unknown"])}


class SaveReq(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved(db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    rows = db.query(models.SavedScreener).filter(models.SavedScreener.user_id == user.id).order_by(models.SavedScreener.created_at.desc()).all()
    return [{"id": s.id, "name": s.name, "filters": json.loads(s.filters) if s.filters else {}, "columns": json.loads(s.columns) if s.columns else []} for s in rows]

@router.post("/saved")
def save_scr(payload: SaveReq, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    s = models.SavedScreener(user_id=user.id, name=payload.name, filters=json.dumps(payload.filters), columns=json.dumps(payload.columns))
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{id}")
def del_scr(id: int, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    s = db.query(models.SavedScreener).filter(models.SavedScreener.id == id, models.SavedScreener.user_id == user.id).first()
    if not s:
        raise HTTPException(404, "Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}
