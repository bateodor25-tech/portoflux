from pydantic import BaseModel, EmailStr
from datetime import datetime
from typing import Optional, List
from enum import Enum


class TransactionType(str, Enum):
    buy = "buy"
    sell = "sell"


# ─── USER SCHEMAS ───────────────────────────────────────────

class UserCreate(BaseModel):
    email: EmailStr
    username: str
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    username: Optional[str] = None
    language: Optional[str] = None    # "en" sau "ro"
    currency: Optional[str] = None    # "USD", "EUR", "RON"

class ChangePassword(BaseModel):
    current_password: str
    new_password: str

class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    full_name: Optional[str] = None
    language: str = "en"
    currency: str = "USD"
    created_at: datetime

    class Config:
        from_attributes = True


# ─── TOKEN SCHEMAS ──────────────────────────────────────────

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None


# ─── PORTFOLIO SCHEMAS ──────────────────────────────────────

class PortfolioCreate(BaseModel):
    name: str
    description: Optional[str] = None

class PortfolioResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    user_id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ─── TRANSACTION SCHEMAS ────────────────────────────────────

class TransactionCreate(BaseModel):
    ticker: str
    transaction_type: TransactionType
    shares: float
    price_per_share: float
    date: datetime
    fees: Optional[float] = 0.0
    notes: Optional[str] = None

class TransactionResponse(BaseModel):
    id: int
    portfolio_id: int
    ticker: str
    transaction_type: TransactionType
    shares: float
    price_per_share: float
    date: datetime
    fees: float
    notes: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# ─── WATCHLIST SCHEMAS ──────────────────────────────────────

class WatchlistCreate(BaseModel):
    ticker: str
    target_price: Optional[float] = None
    notes: Optional[str] = None

class WatchlistResponse(BaseModel):
    id: int
    user_id: int
    ticker: str
    target_price: Optional[float]
    notes: Optional[str]
    added_at: datetime

    class Config:
        from_attributes = True