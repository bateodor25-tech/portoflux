from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum, Date, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from database import Base


class TransactionType(enum.Enum):
    buy = "buy"
    sell = "sell"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    portfolios = relationship("Portfolio", back_populates="user")
    watchlist = relationship("Watchlist", back_populates="user")
    saved_screeners = relationship("SavedScreener", back_populates="user", cascade="all, delete-orphan")


class Portfolio(Base):
    __tablename__ = "portfolios"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="portfolios")
    transactions = relationship("Transaction", back_populates="portfolio", cascade="all, delete-orphan")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id"), nullable=False)
    ticker = Column(String, nullable=False)
    transaction_type = Column(Enum(TransactionType), nullable=False)
    shares = Column(Float, nullable=False)
    price_per_share = Column(Float, nullable=False)
    date = Column(Date, nullable=False)
    fees = Column(Float, default=0.0)
    notes = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    portfolio = relationship("Portfolio", back_populates="transactions")


class Watchlist(Base):
    __tablename__ = "watchlist"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    ticker = Column(String, nullable=False)
    target_price = Column(Float, nullable=True)
    alert_type = Column(String, default="below")  # "above" sau "below"
    notes = Column(String, nullable=True)
    added_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="watchlist")

class SavedScreener(Base):
    __tablename__ = "saved_screeners"

    id          = Column(Integer, primary_key=True, index=True)
    user_id     = Column(Integer, ForeignKey("users.id"), nullable=False)
    name        = Column(String, nullable=False)
    filters     = Column(Text, nullable=True)   # JSON string
    columns     = Column(Text, nullable=True)   # JSON string
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="saved_screeners")


class ScreenerData(Base):
    """Cache pentru datele screener-ului - populat de background refresh."""
    __tablename__ = "screener_data"

    id              = Column(Integer, primary_key=True, index=True)
    ticker          = Column(String(20), unique=True, index=True, nullable=False)
    name            = Column(String(255), nullable=True)
    sector          = Column(String(100), nullable=True)
    industry        = Column(String(150), nullable=True)
    market          = Column(String(20), nullable=True)

    # Pret & dimensiune
    price           = Column(Float, nullable=True)
    market_cap      = Column(Float, nullable=True)
    beta            = Column(Float, nullable=True)
    week52_high     = Column(Float, nullable=True)
    week52_low      = Column(Float, nullable=True)
    pct_from_high   = Column(Float, nullable=True)
    pct_from_low    = Column(Float, nullable=True)

    # Valoare
    pe              = Column(Float, nullable=True)
    pb              = Column(Float, nullable=True)
    ps              = Column(Float, nullable=True)
    peg             = Column(Float, nullable=True)
    ev_ebitda       = Column(Float, nullable=True)
    eps             = Column(Float, nullable=True)

    # Crestere
    rev_growth      = Column(Float, nullable=True)   # %
    eps_growth1     = Column(Float, nullable=True)   # %
    eps_growth5     = Column(Float, nullable=True)   # %

    # Profitabilitate
    roe             = Column(Float, nullable=True)   # %
    roa             = Column(Float, nullable=True)   # %
    roic            = Column(Float, nullable=True)   # %
    gross_margin    = Column(Float, nullable=True)   # %
    net_margin      = Column(Float, nullable=True)   # %
    ebitda_margin   = Column(Float, nullable=True)   # %

    # Sanatate financiara
    div_yield       = Column(Float, nullable=True)
    debt_equity     = Column(Float, nullable=True)
    current_ratio   = Column(Float, nullable=True)
    interest_cover  = Column(Float, nullable=True)

    # Graham
    graham_iv       = Column(Float, nullable=True)
    graham_upside   = Column(Float, nullable=True)   # %

    # Metadata
    updated_at      = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    price_updated_at = Column(DateTime(timezone=True), nullable=True)