"""
Screener Router — S&P 500 with SimFin BULK data, saved to CSV
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os, time, math, json, logging
from typing import Optional
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np

import models, auth
from database import get_db, SessionLocal

router = APIRouter(prefix="/screener", tags=["Screener"])
logger = logging.getLogger(__name__)

# Paths - use /tmp for Cloud Run
CSV_PATH = Path("/tmp/screener_data.csv")

# S&P 500 tickers with sectors (top 200 most common)
SP500_SECTORS = {
    "AAPL": "Technology", "MSFT": "Technology", "GOOGL": "Technology", "GOOG": "Technology",
    "AMZN": "Consumer Discretionary", "NVDA": "Technology", "META": "Technology",
    "TSLA": "Consumer Discretionary", "AVGO": "Technology", "BRK.B": "Financials",
    "WMT": "Consumer Staples", "LLY": "Health Care", "JPM": "Financials",
    "V": "Financials", "UNH": "Health Care", "XOM": "Energy", "MA": "Financials",
    "PG": "Consumer Staples", "JNJ": "Health Care", "HD": "Consumer Discretionary",
    "COST": "Consumer Staples", "ABBV": "Health Care", "BAC": "Financials",
    "KO": "Consumer Staples", "MRK": "Health Care", "CVX": "Energy",
    "PEP": "Consumer Staples", "ADBE": "Technology", "WFC": "Financials",
    "TMO": "Health Care", "CSCO": "Technology", "ACN": "Technology",
    "ABT": "Health Care", "MCD": "Consumer Discretionary", "CRM": "Technology",
    "LIN": "Materials", "NKE": "Consumer Discretionary", "DIS": "Communication Services",
    "TXN": "Technology", "VZ": "Communication Services", "NEE": "Utilities",
    "PM": "Consumer Staples", "RTX": "Industrials", "HON": "Industrials",
    "BMY": "Health Care", "QCOM": "Technology", "UNP": "Industrials",
    "LOW": "Consumer Discretionary", "SPGI": "Financials", "IBM": "Technology",
    "UPS": "Industrials", "INTC": "Technology", "GS": "Financials",
    "LMT": "Industrials", "AMGN": "Health Care", "ELV": "Health Care",
    "CAT": "Industrials", "SYK": "Health Care", "AMAT": "Technology",
    "T": "Communication Services", "BLK": "Financials", "GILD": "Health Care",
    "PLD": "Real Estate", "DUK": "Utilities", "MDT": "Health Care",
    "BA": "Industrials", "AXP": "Financials", "GE": "Industrials",
    "NOW": "Technology", "ISRG": "Health Care", "PFE": "Health Care",
    "MS": "Financials", "VRTX": "Health Care", "REGN": "Health Care",
    "SO": "Utilities", "MMC": "Financials", "ZTS": "Health Care",
    "CCI": "Real Estate", "BSX": "Health Care", "SLB": "Energy",
    "HUM": "Health Care", "MO": "Consumer Staples", "F": "Consumer Discretionary",
    "ETN": "Industrials", "CI": "Health Care", "MU": "Technology",
    "C": "Financials", "APD": "Materials", "ICE": "Financials",
    "PGR": "Financials", "TGT": "Consumer Discretionary", "PNC": "Financials",
    "TJX": "Consumer Discretionary", "USB": "Financials", "ITW": "Industrials",
    "CB": "Financials", "MDLZ": "Consumer Staples", "CL": "Consumer Staples",
    "CME": "Financials", "NSC": "Industrials", "ADP": "Technology",
    "ECL": "Materials", "GM": "Consumer Discretionary", "EW": "Health Care",
    "AON": "Financials", "BDX": "Health Care", "MNST": "Consumer Staples",
    "CSX": "Industrials", "AIG": "Financials", "EMR": "Industrials",
    "WM": "Industrials", "MET": "Financials", "COF": "Financials",
    "AJG": "Financials", "ROP": "Technology", "HCA": "Health Care",
    "MCO": "Financials", "FCX": "Materials", "PSA": "Real Estate",
    "SCHW": "Financials", "FDX": "Industrials", "NOC": "Industrials",
    "OXY": "Energy", "TFC": "Financials", "TRV": "Financials",
    "STZ": "Consumer Staples", "AEP": "Utilities", "MSI": "Technology",
    "DXCM": "Health Care", "D": "Utilities", "MAR": "Consumer Discretionary",
    "NEM": "Materials", "GPN": "Technology", "KMI": "Energy",
    "HSY": "Consumer Staples", "IDXX": "Health Care", "EXC": "Utilities",
    "KHC": "Consumer Staples", "LHX": "Industrials", "WELL": "Real Estate",
    "PEG": "Utilities", "YUM": "Consumer Discretionary", "PCAR": "Industrials",
    "CTVA": "Materials", "ROST": "Consumer Discretionary", "HLT": "Consumer Discretionary",
    "CNC": "Health Care", "VLO": "Energy", "ED": "Utilities", "SRE": "Utilities",
    "AVB": "Real Estate", "WEC": "Utilities", "KR": "Consumer Staples",
    "GIS": "Consumer Staples", "VST": "Utilities", "CAG": "Consumer Staples",
    "MCK": "Health Care", "WAB": "Industrials", "DHI": "Consumer Discretionary",
    "BIIB": "Health Care", "AMP": "Financials", "PPG": "Materials",
    "GLW": "Technology", "APTV": "Consumer Discretionary", "LYB": "Materials",
    "CPRT": "Industrials", "EBAY": "Consumer Discretionary", "IFF": "Materials",
    "WBD": "Communication Services", "MTD": "Health Care", "WAT": "Health Care",
    "STT": "Financials", "HES": "Energy", "CDW": "Technology",
    "KEYS": "Technology", "NUE": "Materials", "FITB": "Financials",
    "DAL": "Industrials", "WY": "Real Estate", "VRSN": "Technology",
    "WST": "Health Care", "TFX": "Health Care", "HPE": "Technology",
    "EQR": "Real Estate", "DOV": "Industrials", "OKE": "Energy",
    "CCL": "Consumer Discretionary", "HPQ": "Technology", "PCG": "Utilities",
    "VTR": "Real Estate", "AEE": "Utilities", "VRSK": "Industrials",
    "AWK": "Utilities", "WDC": "Technology", "WRB": "Financials",
    "BAX": "Health Care", "EXR": "Real Estate", "FE": "Utilities",
    "CNP": "Utilities", "HBAN": "Financials", "IRM": "Real Estate",
    "LUV": "Industrials", "RF": "Financials", "ATO": "Utilities",
    "HOLX": "Health Care", "NTRS": "Financials", "TYL": "Technology",
    "NVR": "Consumer Discretionary", "PPL": "Utilities", "MKC": "Consumer Staples",
    "CMS": "Utilities", "DTE": "Utilities", "ES": "Utilities",
    "FAST": "Industrials", "CTAS": "Industrials", "CDNS": "Technology",
    "DRI": "Consumer Discretionary", "PHM": "Consumer Discretionary",
    "RJF": "Financials", "TDG": "Industrials", "VMC": "Materials",
    "NDAQ": "Financials", "BBY": "Consumer Discretionary", "CEG": "Utilities",
    "EIX": "Utilities", "LH": "Health Care", "GRMN": "Technology",
    "LRCX": "Technology", "KMX": "Consumer Discretionary", "LW": "Consumer Staples",
    "CPT": "Real Estate", "RCL": "Consumer Discretionary", "CLX": "Consumer Staples",
    "EFX": "Industrials", "CFG": "Financials", "EPAM": "Technology",
    "HIG": "Financials", "MRO": "Energy", "NRG": "Utilities",
    "UDR": "Real Estate", "JKHY": "Technology", "SYF": "Financials",
    "IPG": "Communication Services", "AZO": "Consumer Discretionary",
    "DGX": "Health Care", "INCY": "Health Care", "K": "Consumer Staples",
    "ULTA": "Consumer Discretionary", "BKR": "Energy", "PAYC": "Technology",
    "ALLE": "Industrials", "RE": "Financials", "RSG": "Industrials",
    "TRMB": "Technology", "ETR": "Utilities", "AOS": "Industrials",
    "GPC": "Consumer Discretionary", "MGM": "Consumer Discretionary",
    "EVRG": "Utilities", "EXPE": "Consumer Discretionary", "CZR": "Consumer Discretionary",
    "FANG": "Energy", "NDSN": "Technology", "RL": "Consumer Discretionary",
    "HST": "Real Estate", "BXP": "Real Estate", "LNT": "Utilities",
    "AES": "Utilities", "MTCH": "Technology", "ALGN": "Health Care",
    "ANET": "Technology", "TTWO": "Communication Services", "ENPH": "Technology",
    "JBHT": "Industrials", "ILMN": "Health Care", "SJM": "Consumer Staples",
    "KEY": "Financials", "QRVO": "Technology", "JNPR": "Technology",
    "IP": "Materials", "FOXA": "Communication Services", "NI": "Utilities",
    "SNA": "Industrials", "REG": "Real Estate", "DVN": "Energy",
    "PFG": "Financials", "KIM": "Real Estate", "PKG": "Materials",
    "MAS": "Industrials", "LDOS": "Industrials", "CINF": "Financials",
    "WYNN": "Consumer Discretionary", "BEN": "Financials", "WRK": "Materials",
    "UHS": "Health Care", "CMA": "Financials", "FFIV": "Technology",
    "BWA": "Consumer Discretionary", "SWK": "Industrials", "EMN": "Materials",
    "RHI": "Industrials", "TAP": "Consumer Staples", "AAL": "Industrials",
    "TPR": "Consumer Discretionary", "CPB": "Consumer Staples", "IVZ": "Financials",
    "ROL": "Industrials", "FDS": "Technology", "CG": "Financials",
    "FRT": "Real Estate", "CBOE": "Financials", "OMC": "Communication Services",
    "APA": "Energy", "TXT": "Industrials", "HWM": "Industrials",
    "COLB": "Financials", "NWS": "Communication Services", "NWSA": "Communication Services",
    "BF.B": "Consumer Staples", "CPAY": "Technology", "SOLV": "Health Care",
    "VICI": "Real Estate", "FSLR": "Technology", "EXPD": "Industrials",
    "CHD": "Consumer Staples", "AMCR": "Materials", "MKTX": "Financials",
    "TER": "Technology", "MPWR": "Technology", "DVA": "Health Care",
    "FOX": "Communication Services", "BALL": "Materials", "LYV": "Communication Services",
    "BLDR": "Industrials", "MRNA": "Health Care", "VTRS": "Health Care",
    "HAS": "Consumer Discretionary", "INVH": "Real Estate", "WBA": "Consumer Staples",
    "MOS": "Materials", "SYY": "Consumer Discretionary", "DE": "Industrials",
    "AXP": "Financials", "CVS": "Health Care", "GS": "Financials",
    "C": "Financials", "PLTR": "Technology", "PANW": "Technology",
    "SBAC": "Real Estate",
}


def safe_float(val):
    """Convert to float safely"""
    if val is None or val == '' or str(val).lower() == 'nan':
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except:
        return None


def get_simfin_data():
    """Load SimFin bulk data using simfin library"""
    import simfin as sf
    
    sf.set_api_key(os.getenv("SIMFIN_API_KEY", ""))
    sf.set_data_dir("/tmp/simfin_data")
    
    print("[SCREENER] Loading SimFin bulk data...", flush=True)
    
    # Load all data
    companies = sf.load_companies(market='us').reset_index()
    income = sf.load_income(variant='ttm', market='us', refresh_days=1).reset_index()
    balance = sf.load_balance(variant='quarterly', market='us', refresh_days=1).reset_index()
    prices = sf.load_shareprices(variant='latest', market='us', refresh_days=1).reset_index()
    
    print(f"[SCREENER] Loaded: {len(companies)} companies, {len(income)} income, {len(balance)} balance, {len(prices)} prices", flush=True)
    
    return companies, income, balance, prices


def process_sp500_data(companies_df, income_df, balance_df, prices_df):
    """Process S&P 500 data and return list of dicts"""
    
    # Filter to S&P 500
    sp500_list = list(SP500_SECTORS.keys())
    companies_df = companies_df[companies_df['Ticker'].isin(sp500_list)].copy()
    print(f"[SCREENER] S&P 500 companies found: {len(companies_df)}", flush=True)
    
    # Get latest price per ticker
    latest_prices = prices_df.groupby('Ticker').last().reset_index()
    price_map = {}
    for _, row in latest_prices.iterrows():
        ticker = row['Ticker']
        price = safe_float(row.get('Adj. Close') or row.get('Close'))
        shares = safe_float(row.get('Shares Outstanding'))
        price_map[ticker] = {'price': price, 'shares': shares}
    
    results = []
    
    for ticker in companies_df['Ticker'].unique():
        try:
            # Get price data
            pdata = price_map.get(ticker, {})
            price = pdata.get('price')
            shares = pdata.get('shares')
            
            if not price or not shares or price <= 0 or shares <= 0:
                continue
            
            # Fix shares if in millions
            if shares < 1_000_000:
                shares = shares * 1_000_000
            
            mktcap = price * shares
            
            # Get company info from our sector map
            name = SP500_SECTORS.get(ticker, ticker)
            sector = SP500_SECTORS.get(ticker, "Unknown")
            
            # Also try to get better name from SimFin
            comp_rows = companies_df[companies_df['Ticker'] == ticker]
            if len(comp_rows) > 0:
                comp_row = comp_rows.iloc[0]
                sf_name = comp_row.get('Company Name') or comp_row.get('Name')
                if sf_name:
                    name = sf_name
            
            # Get TTM income data
            t_inc = income_df[income_df['Ticker'] == ticker]
            if len(t_inc) == 0:
                continue
            
            inc_row = t_inc.iloc[-1]
            net_income = safe_float(inc_row.get('Net Income'))
            revenue = safe_float(inc_row.get('Revenue'))
            
            # Get latest balance sheet
            t_bal = balance_df[balance_df['Ticker'] == ticker]
            if len(t_bal) == 0:
                continue
            
            bal_row = t_bal.iloc[-1]
            equity = safe_float(bal_row.get('Total Equity'))
            assets = safe_float(bal_row.get('Total Assets'))
            
            # Calculate ratios
            eps = net_income / shares if net_income and shares > 0 else None
            pe = price / eps if eps and eps > 0 else None
            pb = price / (equity / shares) if equity and equity > 0 else None
            ps = price / (revenue / shares) if revenue and revenue > 0 else None
            roe = (net_income / equity * 100) if net_income and equity and equity > 0 else None
            roa = (net_income / assets * 100) if net_income and assets and assets > 0 else None
            
            results.append({
                'ticker': ticker,
                'name': name,
                'sector': sector,
                'price': round(price, 2) if price else None,
                'market_cap': mktcap,
                'pe': round(pe, 2) if pe else None,
                'pb': round(pb, 2) if pb else None,
                'ps': round(ps, 2) if ps else None,
                'eps': round(eps, 2) if eps else None,
                'roe': round(roe, 2) if roe else None,
                'roa': round(roa, 2) if roa else None,
            })
            
        except Exception as e:
            print(f"[SCREENER ERROR] {ticker}: {e}", flush=True)
            continue
    
    print(f"[SCREENER] Processed {len(results)} companies with valid data", flush=True)
    
    # Report coverage
    pe_count = sum(1 for r in results if r['pe'])
    pb_count = sum(1 for r in results if r['pb'])
    ps_count = sum(1 for r in results if r['ps'])
    print(f"[SCREENER] Coverage: PE={pe_count}, PB={pb_count}, PS={ps_count}", flush=True)
    
    return results


def save_to_csv(data: list):
    """Save data to CSV file"""
    if not data:
        print("[SCREENER] No data to save to CSV", flush=True)
        return False
    
    try:
        df = pd.DataFrame(data)
        df.to_csv(CSV_PATH, index=False)
        print(f"[SCREENER] Saved {len(data)} companies to {CSV_PATH}", flush=True)
        return True
    except Exception as e:
        print(f"[SCREENER ERROR] Saving CSV: {e}", flush=True)
        return False


def load_from_csv() -> list:
    """Load data from CSV file"""
    if not CSV_PATH.exists():
        print(f"[SCREENER] CSV not found at {CSV_PATH}", flush=True)
        return []
    
    try:
        df = pd.read_csv(CSV_PATH)
        # Replace NaN with None
        df = df.replace({np.nan: None})
        data = df.to_dict('records')
        print(f"[SCREENER] Loaded {len(data)} companies from CSV", flush=True)
        return data
    except Exception as e:
        print(f"[SCREENER ERROR] Loading CSV: {e}", flush=True)
        return []


def save_to_database(data: list):
    """Save data to PostgreSQL database"""
    if not data:
        return
    
    db = SessionLocal()
    try:
        # Clear old data
        db.query(models.ScreenerData).delete()
        db.commit()
        
        # Insert new data
        for item in data:
            row = models.ScreenerData(
                ticker=item['ticker'],
                name=item['name'],
                sector=item['sector'],
                price=item['price'],
                market_cap=item['market_cap'],
                pe=item['pe'],
                pb=item['pb'],
                ps=item['ps'],
                eps=item['eps'],
                roe=item['roe'],
                roa=item['roa'],
            )
            db.add(row)
        
        db.commit()
        print(f"[SCREENER] Saved {len(data)} companies to database", flush=True)
    except Exception as e:
        db.rollback()
        print(f"[SCREENER ERROR] Database: {e}", flush=True)
    finally:
        db.close()


# Global flag
_refresh_running = False


def do_refresh_sync():
    """Synchronous refresh function"""
    global _refresh_running
    
    if _refresh_running:
        return
    
    _refresh_running = True
    print(f"[SCREENER] Starting refresh at {datetime.now(timezone.utc).isoformat()}", flush=True)
    
    try:
        # Get SimFin bulk data
        companies, income, balance, prices = get_simfin_data()
        
        # Process S&P 500 data
        data = process_sp500_data(companies, income, balance, prices)
        
        # Save to CSV
        csv_ok = save_to_csv(data)
        
        # Save to database (backup)
        save_to_database(data)
        
        if csv_ok:
            print(f"[SCREENER] Refresh complete: {len(data)} companies saved to CSV and DB", flush=True)
        else:
            print(f"[SCREENER] Refresh complete: {len(data)} companies (CSV failed, DB OK)", flush=True)
        
    except Exception as e:
        print(f"[SCREENER ERROR] Refresh failed: {e}", exc_info=True, flush=True)
    finally:
        _refresh_running = False


# Optional auth helper
from fastapi.security import OAuth2PasswordBearer
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_optional_user(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)) -> Optional[models.User]:
    if not token:
        return None
    try:
        return auth.get_current_user(token, db)
    except:
        return None


# API Endpoints
@router.get("/stocks")
def get_screener_stocks(
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = None,
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Get all S&P 500 stocks with metrics - reads from CSV first, falls back to DB"""
    
    # Try CSV first (fastest)
    data = load_from_csv()
    source = "csv"
    
    # Fall back to database
    if not data:
        print("[SCREENER] Falling back to database", flush=True)
        db_rows = db.query(models.ScreenerData).order_by(models.ScreenerData.market_cap.desc().nullslast()).all()
        data = [{
            "ticker": r.ticker,
            "name": r.name,
            "sector": r.sector,
            "price": r.price,
            "market_cap": r.market_cap,
            "pe": r.pe,
            "pb": r.pb,
            "ps": r.ps,
            "eps": r.eps,
            "roe": r.roe,
            "roa": r.roa,
        } for r in db_rows]
        source = "db"
    
    # Auto-refresh if empty and not already running
    if not data and not _refresh_running:
        if background_tasks:
            background_tasks.add_task(do_refresh_sync)
        return {
            "stocks": [],
            "count": 0,
            "cached": False,
            "refreshing": True,
            "message": "Loading S&P 500 data..."
        }
    
    return {
        "stocks": data,
        "count": len(data),
        "cached": True,
        "refreshing": _refresh_running,
        "source": source
    }


@router.post("/refresh")
def trigger_refresh(
    background_tasks: BackgroundTasks,
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Trigger manual refresh - uses SimFin bulk data"""
    if _refresh_running:
        return {"status": "already_running"}
    background_tasks.add_task(do_refresh_sync)
    return {"status": "started"}


@router.get("/refresh/status")
def refresh_status(current_user: Optional[models.User] = Depends(get_optional_user)):
    """Get refresh status"""
    csv_exists = CSV_PATH.exists()
    csv_rows = 0
    
    if csv_exists:
        try:
            df = pd.read_csv(CSV_PATH)
            csv_rows = len(df)
        except:
            pass
    
    db_count = 0
    try:
        db = SessionLocal()
        db_count = db.query(models.ScreenerData).count()
        db.close()
    except:
        pass
    
    return {
        "running": _refresh_running,
        "csv_exists": csv_exists,
        "csv_rows": csv_rows,
        "db_count": db_count,
        "status": "syncing" if _refresh_running else ("ready" if (csv_rows > 0 or db_count > 0) else "empty")
    }


@router.get("/sectors")
def get_sectors(
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_optional_user)
):
    """Get all unique sectors"""
    # Try CSV first
    if CSV_PATH.exists():
        try:
            df = pd.read_csv(CSV_PATH)
            sectors = sorted(df['sector'].dropna().unique())
            sectors = [s for s in sectors if s and s not in ("Unknown", "None", "")]
            return {"sectors": sectors}
        except:
            pass
    
    # Fall back to DB
    rows = db.query(models.ScreenerData.sector).distinct().all()
    sectors = sorted(set(r[0] for r in rows if r[0] and r[0] not in ("Unknown", "None", "")))
    return {"sectors": sectors}


# Saved screeners
class ScreenerSaveRequest(BaseModel):
    name: str
    filters: dict
    columns: list

@router.get("/saved")
def get_saved_screeners(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    rows = db.query(models.SavedScreener).filter(
        models.SavedScreener.user_id == current_user.id
    ).order_by(models.SavedScreener.created_at.desc()).all()
    return [{
        "id": s.id,
        "name": s.name,
        "filters": json.loads(s.filters) if s.filters else {},
        "columns": json.loads(s.columns) if s.columns else [],
    } for s in rows]

@router.post("/saved")
def save_screener(
    payload: ScreenerSaveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = models.SavedScreener(
        user_id=current_user.id,
        name=payload.name,
        filters=json.dumps(payload.filters),
        columns=json.dumps(payload.columns)
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name}

@router.delete("/saved/{screener_id}")
def delete_screener(
    screener_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    s = db.query(models.SavedScreener).filter(
        models.SavedScreener.id == screener_id,
        models.SavedScreener.user_id == current_user.id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(s)
    db.commit()
    return {"deleted": True}
