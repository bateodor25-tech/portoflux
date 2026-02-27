"""
Screener Router — S&P 500 with SimFin BULK data, saved to CSV
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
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

# Paths
CSV_PATH = Path("/tmp/screener_data.csv")

# S&P 500 tickers
SP500_TICKERS = set([
    "AAPL","MSFT","GOOGL","GOOG","AMZN","NVDA","META","TSLA","AVGO","BRK.B",
    "WMT","LLY","JPM","V","UNH","XOM","MA","PG","JNJ","HD",
    "COST","ABBV","BAC","KO","MRK","CVX","PEP","ADBE","WFC","TMO",
    "CSCO","ACN","ABT","MCD","CRM","LIN","NKE","DIS","TXN","VZ",
    "NEE","PM","RTX","HON","BMY","QCOM","UNP","LOW","SPGI","IBM",
    "UPS","INTC","GS","LMT","AMGN","ELV","CAT","SYK","AMAT","T",
    "BLK","GILD","PLD","DUK","MDT","BA","AXP","GE","NOW","ISRG",
    "PFE","MS","VRTX","REGN","SO","MMC","ZTS","CCI","BSX","SLB",
    "HUM","MO","F","ETN","CI","MU","C","APD","ICE","PGR",
    "TGT","PNC","TJX","USB","ITW","CB","MDLZ","CL","CME","NSC",
    "ADP","ECL","GM","EW","AON","BDX","MNST","CSX","VRTX","AIG",
    "EMR","WM","MET","COF","AJG","ROP","HCA","MCO","FCX","PSA",
    "SCHW","FDX","NOC","OXY","TFC","TRV","STZ","AEP","MSI","DXCM",
    "D","MAR","NEM","GPN","KMI","HSY","IDXX","EXC","KHC","LHX",
    "WELL","PEG","YUM","PCAR","CTVA","ROST","HLT","CNC","VLO","ED",
    "SRE","AVB","WEC","KR","GIS","VST","CAG","MCK","WAB","DHI",
    "BIIB","AMP","PPG","GLW","APTV","LYB","CPRT","EBAY","IFF","WBD",
    "MTD","WAT","STT","HES","CDW","KEYS","NUE","FITB","DAL",
    "WY","VRSN","WST","TFX","HPE","EQR","DOV","OKE","CCL","HPQ",
    "PCG","VTR","AEE","VRSK","AWK","WDC","WRB","BAX","EXR","FE",
    "CNP","HBAN","IRM","LUV","RF","ATO","HOLX","NTRS","TYL",
    "NVR","PPL","MKC","CMS","DTE","ES","FAST","CTAS","CDNS",
    "DRI","PHM","RJF","TDG","VMC","NDAQ","BBY","CEG","EIX","LH",
    "GRMN","LRCX","KMX","LW","CPT","RCL","CLX","EFX","CFG",
    "EPAM","HIG","MRO","NRG","UDR","JKHY","SYF","IPG","AZO","DGX",
    "INCY","K","ULTA","BKR","PAYC","ALLE","RE","RSG","TRMB","ETR",
    "AOS","GPC","MGM","EVRG","EXPE","CZR","FANG","NDSN","RL",
    "HST","BXP","LNT","AES","MTCH","ALGN","ANET","TTWO","ENPH",
    "JBHT","ILMN","SJM","KEY","QRVO","JNPR","IP","FOXA","NI",
    "SNA","REG","DVN","PFG","KIM","PKG","MAS","LDOS","CINF","WYNN",
    "BEN","WRK","UHS","CMA","FFIV","BWA","SWK","EMN","RHI",
    "TAP","AAL","TPR","CPB","IVZ","ROL","FDS","CG","FRT",
    "CBOE","OMC","APA","TXT","HWM","COLB","NWS","NWSA","BF.B",
    "CPAY","SOLV","VICI","FSLR","EXPD","CHD","AMCR","MKTX","TER","MPWR",
    "DVA","FOX","BALL","LYV","BLDR","MRNA","VTRS","HAS","INVH","WBA",
    "MOS","SYY","DE","AXP","CVS","GS","C","PLTR","PANW","SBAC"
])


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
    
    # Debug: print available columns
    print(f"[SCREENER DEBUG] Companies columns: {list(companies_df.columns)}", flush=True)
    
    # Filter to S&P 500
    companies_df = companies_df[companies_df['Ticker'].isin(SP500_TICKERS)].copy()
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
            
            # Get company info - try multiple column names
            comp_row = companies_df[companies_df['Ticker'] == ticker].iloc[0]
            name = comp_row.get('Company Name') or comp_row.get('Name') or ticker
            
            # Try multiple possible sector/industry columns
            sector = 'Unknown'
            for col in ['Sector', 'Industry', 'GICS Sector', 'GICS Sub-Industry', 'industry', 'sector']:
                if col in comp_row.index:
                    val = comp_row.get(col)
                    if val and str(val) not in ('nan', 'None', '', 'Unknown'):
                        sector = str(val)
                        break
            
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
        return
    
    df = pd.DataFrame(data)
    df.to_csv(CSV_PATH, index=False)
    print(f"[SCREENER] Saved {len(data)} companies to {CSV_PATH}", flush=True)


def load_from_csv() -> list:
    """Load data from CSV file"""
    if not CSV_PATH.exists():
        return []
    
    try:
        df = pd.read_csv(CSV_PATH)
        # Replace NaN with None
        df = df.replace({np.nan: None})
        return df.to_dict('records')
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
        save_to_csv(data)
        
        # Save to database
        save_to_database(data)
        
        print(f"[SCREENER] Refresh complete: {len(data)} companies", flush=True)
        
    except Exception as e:
        print(f"[SCREENER ERROR] Refresh failed: {e}", exc_info=True, flush=True)
    finally:
        _refresh_running = False


# Global flag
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
    
    # Fall back to database
    if not data:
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
        "refreshing": _refresh_running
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
