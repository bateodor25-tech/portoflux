import { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import Navbar from '../components/Navbar.jsx';
import FluxScore from '../components/FluxScore.jsx';
import LineChart from '../components/LineChart.jsx';
import { stockService, watchlistService } from '../services/api.js';
import { useCurrency } from '../hooks/useCurrency.js';

// ── Stat card ─────────────────────────────────────────────────
function StatCard({ label, value, sub, highlight }) {
  return (
    <div className={`rounded-xl p-4 ${highlight ? 'bg-blue-900/30 border border-blue-700/40' : 'bg-gray-800'}`}>
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className={`font-semibold text-sm ${highlight ? 'text-blue-300' : 'text-white'}`}>{value ?? 'N/A'}</p>
      {sub && <p className="text-gray-500 text-xs mt-0.5">{sub}</p>}
    </div>
  );
}

// ── 52-week range bar ─────────────────────────────────────────
function RangeBar({ low, high, current, format }) {
  if (low == null || high == null || current == null) return null;
  const range = high - low;
  const pct = range > 0 ? Math.max(0, Math.min(100, ((current - low) / range) * 100)) : 50;
  return (
    <div className="bg-gray-800 rounded-xl p-4 col-span-2 md:col-span-4">
      <p className="text-gray-400 text-xs mb-3">52-Week Range</p>
      <div className="relative h-2 bg-gray-700 rounded-full mx-1">
        <div
          className="absolute h-full bg-gradient-to-r from-red-500 via-yellow-400 to-green-500 rounded-full"
          style={{ width: '100%' }}
        />
        <div
          className="absolute w-3 h-3 bg-white rounded-full shadow -top-0.5 transition-all"
          style={{ left: `calc(${pct}% - 6px)` }}
        />
      </div>
      <div className="flex justify-between mt-2 text-xs">
        <span className="text-red-400 font-medium">{format(low)}</span>
        <span className="text-gray-400">Current: <span className="text-white font-semibold">{format(current)}</span> <span className="text-gray-500">({pct.toFixed(1)}%)</span></span>
        <span className="text-green-400 font-medium">{format(high)}</span>
      </div>
    </div>
  );
}

// ── Description with expand ───────────────────────────────────
function DescriptionText({ text }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div>
      <p className={`text-gray-400 text-sm leading-relaxed ${!expanded ? 'line-clamp-4' : ''}`}>{text}</p>
      <button
        onClick={() => setExpanded(!expanded)}
        className="text-blue-400 hover:text-blue-300 text-sm mt-2 transition"
      >
        {expanded ? 'Show less ↑' : 'Show more ↓'}
      </button>
    </div>
  );
}

// ── News card ─────────────────────────────────────────────────
function NewsCard({ item }) {
  const dt = item.datetime
    ? new Date(item.datetime * 1000).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
    : '';

  return (
    <a
      href={item.url}
      target="_blank"
      rel="noopener noreferrer"
      className="flex gap-3 p-4 bg-gray-800 rounded-xl hover:bg-gray-750 border border-transparent hover:border-gray-700 transition group"
    >
      {item.image && (
        <img
          src={item.image}
          alt=""
          className="w-16 h-16 object-cover rounded-lg flex-shrink-0 bg-gray-700"
          onError={e => { e.currentTarget.style.display = 'none'; }}
        />
      )}
      <div className="flex-1 min-w-0">
        <p className="text-white text-sm font-medium leading-snug group-hover:text-blue-300 transition line-clamp-2">
          {item.headline}
        </p>
        {item.summary && (
          <p className="text-gray-500 text-xs mt-1 line-clamp-2">{item.summary}</p>
        )}
        <div className="flex items-center gap-2 mt-2">
          <span className="text-gray-600 text-xs">{item.source}</span>
          {dt && <><span className="text-gray-700 text-xs">·</span><span className="text-gray-600 text-xs">{dt}</span></>}
        </div>
      </div>
    </a>
  );
}

// ── Main page ─────────────────────────────────────────────────
export default function Stock() {
  const { ticker } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { format, formatLarge } = useCurrency();
  const { user, loading: authLoading } = useAuth();
  const isDemoMode = !authLoading && !user;

  const [info, setInfo]               = useState(null);
  const [loading, setLoading]         = useState(true);
  const [error, setError]             = useState('');
  const [inWatchlist, setInWatchlist] = useState(false);
  const [wlLoading, setWlLoading]     = useState(false);
  const [wlMsg, setWlMsg]             = useState('');
  const [news, setNews]               = useState([]);
  const [newsLoading, setNewsLoading] = useState(false);
  const [showLoginPrompt, setShowLoginPrompt] = useState(false);

  useEffect(() => { fetchInfo();    }, [ticker]);
  useEffect(() => { fetchNews();    }, [ticker]);
  useEffect(() => { 
    if (!isDemoMode) checkWatchlist(); 
  }, [ticker, isDemoMode]);

  const fetchInfo = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await stockService.getInfo(ticker);
      setInfo(res.data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Ticker not found or load error.');
    } finally {
      setLoading(false);
    }
  };

  const fetchNews = async () => {
    setNewsLoading(true);
    try {
      const res = await stockService.getNews(ticker);
      setNews(res.data || []);
    } catch {
      setNews([]);
    } finally {
      setNewsLoading(false);
    }
  };

  const checkWatchlist = async () => {
    try {
      const res = await watchlistService.getAll();
      setInWatchlist(res.data.some(item => item.ticker === ticker.toUpperCase()));
    } catch {}
  };

  const handleWatchlist = async () => {
    setWlLoading(true);
    setWlMsg('');
    try {
      if (inWatchlist) {
        const res = await watchlistService.getAll();
        const item = res.data.find(i => i.ticker === ticker.toUpperCase());
        if (item) { await watchlistService.remove(item.id); setInWatchlist(false); }
      } else {
        await watchlistService.add({ ticker: ticker.toUpperCase() });
        setInWatchlist(true);
        setWlMsg('Added to watchlist');
      }
    } catch (err) {
      setWlMsg(err?.response?.data?.detail || 'Watchlist error');
    } finally {
      setWlLoading(false);
      setTimeout(() => setWlMsg(''), 3000);
    }
  };

  const fmt = (val, decimals = 2) => val != null ? Number(val).toFixed(decimals) : null;
  const fmtPct = (val) => val != null ? `${Number(val).toFixed(2)}%` : null;

  const fmtRevenue = (val) => {
    if (val == null) return null;
    if (val < 10000) return `${format(val)}/share`;
    return formatLarge(val);
  };

  const priceChange = info
    ? ((info.current_price - info.previous_close) / info.previous_close * 100)
    : null;

  const priceChangeAbs = info
    ? (info.current_price - info.previous_close)
    : null;

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">

        <button
          onClick={() => navigate(-1)}
          className="text-gray-400 hover:text-white text-sm mb-6 transition flex items-center gap-1"
        >
          ← Back
        </button>

        {loading && (
          <div className="flex items-center justify-center h-64">
            <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          </div>
        )}
        {error && <p className="text-red-400 text-sm">{error}</p>}

        {!loading && !error && info && (
          <>
            {/* ── Header ────────────────────────────────────── */}
            <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-6">
              <div>
                <div className="flex items-center gap-3">
                  <h1 className="text-3xl font-bold text-white">{ticker.toUpperCase()}</h1>
                  {info.exchange && (
                    <span className="text-xs text-gray-500 bg-gray-800 px-2 py-1 rounded-md">{info.exchange}</span>
                  )}
                </div>
                <p className="text-gray-300 mt-1 font-medium">{info.name}</p>
                <div className="flex items-center gap-2 mt-1 flex-wrap">
                  {info.sector && <span className="text-xs text-blue-400 bg-blue-900/30 px-2 py-0.5 rounded-full">{info.sector}</span>}
                  {info.country && <span className="text-xs text-gray-500">{info.country}</span>}
                  {info.ipo && <span className="text-xs text-gray-600">IPO: {info.ipo}</span>}
                </div>
                {info.website && (
                  <a
                    href={info.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-blue-400 hover:text-blue-300 text-xs mt-1 inline-block transition"
                  >
                    {info.website.replace(/^https?:\/\//, '')} ↗
                  </a>
                )}
              </div>

              <div className="flex flex-col items-end gap-2 sm:min-w-[180px]">
                <div className="text-right">
                  <p className="text-3xl font-bold text-white">{format(info.current_price)}</p>
                  <div className="flex items-center justify-end gap-2 mt-1">
                    <span className={`text-sm font-medium ${priceChange >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {priceChange >= 0 ? '+' : ''}{priceChangeAbs?.toFixed(2)} ({priceChange >= 0 ? '+' : ''}{priceChange?.toFixed(2)}%)
                    </span>
                  </div>
                  <p className="text-gray-500 text-xs mt-0.5">
                    H: {format(info.day_high)} · L: {format(info.day_low)}
                  </p>
                  <p className="text-gray-600 text-xs">
                    Prev close: {format(info.previous_close)}
                  </p>
                </div>

                {isDemoMode ? (
                  <>
                    <button
                      onClick={() => setShowLoginPrompt(true)}
                      className="flex items-center gap-2 text-sm px-4 py-2 rounded-lg border transition font-medium bg-gray-800 text-gray-300 border-gray-700 hover:bg-yellow-500/10 hover:text-yellow-400 hover:border-yellow-500/40"
                    >
                      <span>☆</span>
                      <span>Add to Watchlist</span>
                    </button>
                    {showLoginPrompt && (
                      <div className="absolute right-0 top-full mt-2 w-64 bg-gray-900/95 backdrop-blur-xl border border-gray-700 rounded-xl shadow-2xl z-50 p-4 animate-in fade-in slide-in-from-top-2 duration-200">
                        <p className="text-white text-sm font-medium mb-2">Sign in to use watchlist</p>
                        <p className="text-gray-500 text-xs mb-3">{t('auth.createAccountPrompt')}</p>
                        <div className="flex gap-2">
                          <Link to="/login" className="flex-1 bg-gray-800 hover:bg-gray-700 text-white text-xs px-3 py-2 rounded-lg transition text-center">
                            {t('auth.signIn')}
                          </Link>
                          <Link to="/register" className="flex-1 bg-emerald-600 hover:bg-emerald-500 text-white text-xs px-3 py-2 rounded-lg transition text-center">
                            {t('auth.signUp')}
                          </Link>
                        </div>
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <button
                      onClick={handleWatchlist}
                      disabled={wlLoading}
                      className={`flex items-center gap-2 text-sm px-4 py-2 rounded-lg border transition font-medium disabled:opacity-50 ${
                        inWatchlist
                          ? 'bg-yellow-500/20 text-yellow-400 border-yellow-500/40 hover:bg-red-500/10 hover:text-red-400 hover:border-red-500/40'
                          : 'bg-gray-800 text-gray-300 border-gray-700 hover:bg-yellow-500/10 hover:text-yellow-400 hover:border-yellow-500/40'
                      }`}
                    >
                      <span>{inWatchlist ? '★' : '☆'}</span>
                      <span>{wlLoading ? '...' : inWatchlist ? 'In Watchlist' : 'Add to Watchlist'}</span>
                    </button>
                    {wlMsg && <p className="text-xs text-green-400">{wlMsg}</p>}
                  </>
                )}
              </div>
            </div>

            {/* ── Line Chart ────────────────────────────────── */}
            <LineChart ticker={ticker} />

            {/* ── Flux Score ────────────────────────────────── */}
            <FluxScore ticker={ticker} />

            {/* ── Key Stats ─────────────────────────────────── */}
            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <h2 className="text-lg font-semibold text-white mb-4">{t('stock.keyStats')}</h2>

              {/* 52W range bar */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-3">
                <RangeBar
                  low={info.week_52_low}
                  high={info.week_52_high}
                  current={info.current_price}
                  format={format}
                />
              </div>

              {/* Primary metrics grid */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatCard label="Market Cap"         value={formatLarge(info.market_cap)} />
                <StatCard label="P/E Ratio (TTM)"    value={fmt(info.pe_ratio)} />
                <StatCard label="Forward P/E"        value={fmt(info.forward_pe)} />
                <StatCard label="P/B Ratio"          value={fmt(info.pb_ratio)} />
                <StatCard label="P/S Ratio"          value={fmt(info.ps_ratio)} />
                <StatCard label="EPS (TTM)"          value={info.eps != null ? format(info.eps) : null} />
                <StatCard label="Beta"               value={fmt(info.beta)} />
                <StatCard
                  label="Dividend Yield"
                  value={fmtPct(info.dividend_yield)}
                  sub={info.payout_ratio != null ? `Payout: ${fmt(info.payout_ratio)}%` : null}
                />
              </div>
            </div>

            {/* ── Financial Health ──────────────────────────── */}
            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <h2 className="text-lg font-semibold text-white mb-4">{t('stock.financialHealth')}</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatCard
                  label="Revenue"
                  value={fmtRevenue(info.revenue)}
                  sub={info.revenue_growth != null
                    ? `YoY: ${Number(info.revenue_growth) > 0 ? '+' : ''}${Number(info.revenue_growth).toFixed(1)}%`
                    : null}
                />
                <StatCard label="Profit Margin"      value={fmtPct(info.profit_margin)} />
                <StatCard label="Operating Margin"   value={fmtPct(info.operating_margin)} />
                <StatCard label="ROE"                value={fmtPct(info.roe)} />
                <StatCard label="ROA"                value={fmtPct(info.roa)} />
                {info.roic != null && <StatCard label="ROIC"     value={fmtPct(info.roic)} />}
                <StatCard label="Debt / Equity"      value={fmt(info.debt_to_equity)} />
                {info.current_ratio != null && <StatCard label="Current Ratio"  value={fmt(info.current_ratio)} />}
                {info.quick_ratio   != null && <StatCard label="Quick Ratio"    value={fmt(info.quick_ratio)} />}
                {info.free_cash_flow != null && (
                  <StatCard
                    label="Free Cash Flow"
                    value={info.free_cash_flow > 1000 ? formatLarge(info.free_cash_flow) : format(info.free_cash_flow)}
                  />
                )}
              </div>
            </div>

            {/* ── Trading Data ──────────────────────────────── */}
            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <h2 className="text-lg font-semibold text-white mb-4">{t('stock.tradingData')}</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatCard label="Open"              value={format(info.open)} />
                <StatCard label="Previous Close"    value={format(info.previous_close)} />
                <StatCard label="Day High"          value={format(info.day_high)} />
                <StatCard label="Day Low"           value={format(info.day_low)} />
                <StatCard label="52W High"          value={format(info.week_52_high)} />
                <StatCard label="52W Low"           value={format(info.week_52_low)} />
                {info.avg_volume_10d != null && (
                  <StatCard label="Avg Vol (10D)"   value={`${(info.avg_volume_10d * 1e6).toLocaleString()}`} />
                )}
                {info.avg_volume_3m != null && (
                  <StatCard label="Avg Vol (3M)"    value={`${(info.avg_volume_3m * 1e6).toLocaleString()}`} />
                )}
                {info.shares_outstanding != null && (
                  <StatCard label="Shares Outstanding" value={formatLarge(info.shares_outstanding * 1e6)} />
                )}
                <StatCard label="Currency"          value={info.currency} />
              </div>
            </div>

            {/* ── News ─────────────────────────────────────── */}
            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-white">{t('stock.latestNews')}</h2>
                <span className="text-xs text-gray-600">{t('stock.last30Days')}</span>
              </div>

              {newsLoading ? (
                <div className="flex items-center justify-center py-8">
                  <div className="w-6 h-6 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                </div>
              ) : news.length === 0 ? (
                <p className="text-gray-600 text-sm text-center py-6">{t('stock.noNews')}</p>
              ) : (
                <div className="space-y-2">
                  {news.map((item, i) => (
                    <NewsCard key={item.id ?? i} item={item} />
                  ))}
                </div>
              )}
            </div>

            {/* ── About / Description ──────────────────────── */}
            {info.description && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                <h2 className="text-lg font-semibold text-white mb-3">{t('stock.about')} {info.name}</h2>
                <DescriptionText text={info.description} />
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
