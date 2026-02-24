import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useTranslation } from '../context/LanguageContext.jsx';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis,
  Tooltip, CartesianGrid
} from 'recharts';
import Navbar from '../components/Navbar.jsx';
import FluxScore from '../components/FluxScore.jsx';
import { stockService, watchlistService } from '../services/api.js';
import { useCurrency } from '../hooks/useCurrency.js';

const PERIODS = ['1mo', '3mo', '6mo', '1y', '2y', '5y'];

function StatCard({ label, value, sub }) {
  return (
    <div className="bg-gray-800 rounded-xl p-4">
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className="text-white font-semibold text-sm">{value ?? 'N/A'}</p>
      {sub && <p className="text-gray-500 text-xs mt-0.5">{sub}</p>}
    </div>
  );
}

function SignalBadge({ signal }) {
  const colors = {
    bullish: 'bg-green-500/20 text-green-400',
    oversold: 'bg-green-500/20 text-green-400',
    bearish: 'bg-red-500/20 text-red-400',
    overbought: 'bg-red-500/20 text-red-400',
    neutral: 'bg-gray-700 text-gray-400',
  };
  return (
    <span className={`text-xs px-2 py-1 rounded-full ${colors[signal] ?? 'bg-gray-700 text-gray-400'}`}>
      {signal ?? 'N/A'}
    </span>
  );
}

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs">
      <p className="text-gray-400 mb-1">{label}</p>
      <p className="text-white font-semibold">${payload[0]?.value?.toFixed(2) ?? "N/A"}</p>
    </div>
  );
}

function DescriptionText({ text }) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  return (
    <div>
      <p className={`text-gray-400 text-sm leading-relaxed ${!expanded ? 'line-clamp-4' : ''}`}>{text}</p>
      <button onClick={() => setExpanded(!expanded)} className="text-blue-400 hover:text-blue-300 text-sm mt-2 transition">
        {expanded ? t('stock.showLess') : t('stock.showMore')}
      </button>
    </div>
  );
}

export default function Stock() {
  const { ticker } = useParams();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { format, formatLarge } = useCurrency();
  const [info, setInfo] = useState(null);
  const [history, setHistory] = useState(null);
  const [period, setPeriod] = useState('1y');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [inWatchlist, setInWatchlist] = useState(false);
  const [watchlistLoading, setWatchlistLoading] = useState(false);
  const [watchlistMsg, setWatchlistMsg] = useState('');

  useEffect(() => { fetchData(); }, [ticker]);
  useEffect(() => { if (info) fetchHistory(period); }, [period]);
  useEffect(() => { checkWatchlist(); }, [ticker]);

  const fetchData = async () => {
    setLoading(true);
    setError('');
    try {
      const [infoRes, histRes] = await Promise.all([
        stockService.getInfo(ticker),
        stockService.getHistory(ticker, period),
      ]);
      setInfo(infoRes.data);
      setHistory(histRes.data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Ticker negasit sau eroare la incarcare.');
    } finally {
      setLoading(false);
    }
  };

  const fetchHistory = async (p) => {
    try {
      const histRes = await stockService.getHistory(ticker, p);
      setHistory(histRes.data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Eroare la incarcarea istoricului.');
    }
  };

  const checkWatchlist = async () => {
    try {
      const res = await watchlistService.getAll();
      setInWatchlist(res.data.some(item => item.ticker === ticker.toUpperCase()));
    } catch {}
  };

  const handleWatchlist = async () => {
    setWatchlistLoading(true);
    setWatchlistMsg('');
    try {
      if (inWatchlist) {
        const res = await watchlistService.getAll();
        const item = res.data.find(i => i.ticker === ticker.toUpperCase());
        if (item) { await watchlistService.remove(item.id); setInWatchlist(false); }
      } else {
        await watchlistService.add({ ticker: ticker.toUpperCase() });
        setInWatchlist(true);
        setWatchlistMsg(t('watchlist.addTitle'));
      }
    } catch (err) {
      setWatchlistMsg(err?.response?.data?.detail || 'Eroare watchlist');
    } finally {
      setWatchlistLoading(false);
      setTimeout(() => setWatchlistMsg(''), 3000);
    }
  };

  const fmt = (val, decimals = 2) => val != null ? Number(val).toFixed(decimals) : 'N/A';

  const fmtRevenue = (val) => {
    if (val == null) return 'N/A';
    if (val < 10000) return `${format(val)}/share`;
    return formatLarge(val);
  };

  const fmtGrowth = (val) => {
    if (val == null) return null;
    const num = Number(val);
    const pct = Math.abs(num) > 10 ? num : num * 100;
    return `${t('stock.growth')}: ${pct.toFixed(2)}%`;
  };

  const priceChange = info ? ((info.current_price - info.previous_close) / info.previous_close * 100) : null;

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-7xl mx-auto px-6 py-8">

        <button onClick={() => navigate(-1)} className="text-gray-400 hover:text-white text-sm mb-6 transition">
          {t('stock.back')}
        </button>

        {loading && <p className="text-gray-500">{t('stock.loading')} {ticker}...</p>}
        {error && <p className="text-red-400">{error}</p>}

        {!loading && !error && info && (
          <>
            <div className="flex items-start justify-between mb-6">
              <div>
                <h1 className="text-3xl font-bold text-white">{ticker}</h1>
                <p className="text-gray-400 mt-1">{info.name}</p>
                <p className="text-gray-500 text-sm">{info.sector}</p>
                {info.website && (
                  <a href={info.website} target="_blank" rel="noopener noreferrer"
                    className="text-blue-400 hover:text-blue-300 text-xs mt-1 inline-block transition">
                    {info.website} ↗
                  </a>
                )}
              </div>
              <div className="flex flex-col items-end gap-3">
                <div className="text-right">
                  <p className="text-3xl font-bold text-white">{format(info.current_price)}</p>
                  <p className={`text-sm mt-1 ${priceChange >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                    {priceChange >= 0 ? '+' : ''}{fmt(priceChange)}% {t('stock.today')}
                  </p>
                  <p className="text-gray-500 text-xs mt-0.5">
                    {t('stock.high')}: {format(info.day_high)} · {t('stock.low')}: {format(info.day_low)}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <button onClick={handleWatchlist} disabled={watchlistLoading}
                    className={`flex items-center gap-2 text-sm px-4 py-2 rounded-lg border transition font-medium disabled:opacity-50 ${
                      inWatchlist
                        ? 'bg-yellow-500/20 text-yellow-400 border-yellow-500/40 hover:bg-red-500/10 hover:text-red-400 hover:border-red-500/40'
                        : 'bg-gray-800 text-gray-300 border-gray-700 hover:bg-yellow-500/10 hover:text-yellow-400 hover:border-yellow-500/40'
                    }`}>
                    <span className="text-base">{inWatchlist ? '★' : '☆'}</span>
                    <span>{watchlistLoading ? '...' : inWatchlist ? t('stock.inWatchlist') : t('stock.addWatchlist')}</span>
                  </button>
                  {watchlistMsg && <p className="text-xs text-green-400">{watchlistMsg}</p>}
                </div>
              </div>
            </div>

            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-white">{t('stock.historicPrice')}</h2>
                <div className="flex gap-2">
                  {PERIODS.map((p) => (
                    <button key={p} onClick={() => setPeriod(p)}
                      className={`text-xs px-3 py-1.5 rounded-lg transition ${period === p ? 'bg-blue-600 text-white' : 'bg-gray-800 text-gray-400 hover:text-white'}`}>
                      {p}
                    </button>
                  ))}
                </div>
              </div>
              {history?.data && (
                <ResponsiveContainer width="100%" height={300}>
                  <AreaChart data={history.data}>
                    <defs>
                      <linearGradient id="colorClose" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="date" tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={(d) => d.slice(5)} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} domain={['auto', 'auto']} tickFormatter={(v) => `$${v}`} />
                    <Tooltip content={<CustomTooltip />} />
                    <Area type="monotone" dataKey="close" stroke="#3b82f6" strokeWidth={2} fill="url(#colorClose)" />
                  </AreaChart>
                </ResponsiveContainer>
              )}
            </div>

            {history?.signals && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">{t('stock.technicalSignals')}</h2>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-2">RSI (14)</p>
                    <p className="text-white font-semibold mb-1">{fmt(history.signals.rsi?.value)}</p>
                    <SignalBadge signal={history.signals.rsi?.signal} />
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-2">MACD</p>
                    <p className="text-white font-semibold mb-1">{fmt(history.signals.macd?.value, 4)}</p>
                    <SignalBadge signal={history.signals.macd?.signal} />
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-2">Bollinger Bands</p>
                    <p className="text-white font-semibold mb-1">-</p>
                    <SignalBadge signal={history.signals.bollinger?.signal} />
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-2">SMA 200</p>
                    <p className="text-white font-semibold mb-1">-</p>
                    <SignalBadge signal={history.signals.sma200?.signal} />
                  </div>
                </div>
              </div>
            )}

            {/* Flux Score */}
            <FluxScore ticker={ticker} />

            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <h2 className="text-lg font-semibold text-white mb-4">{t('stock.fundamentals')}</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatCard label={t('stock.marketCap')} value={formatLarge(info.market_cap)} />
                <StatCard label={t('stock.peRatio')} value={fmt(info.pe_ratio)} />
                <StatCard label={t('stock.forwardPE')} value={fmt(info.forward_pe)} />
                <StatCard label={t('stock.pbRatio')} value={fmt(info.pb_ratio)} />
                <StatCard label={t('stock.eps')} value={format(info.eps)} />
                <StatCard label={t('stock.revenue')} value={fmtRevenue(info.revenue)} sub={fmtGrowth(info.revenue_growth)} />
                <StatCard label={t('stock.profitMargin')} value={info.profit_margin != null ? `${fmt(info.profit_margin)}%` : 'N/A'} />
                <StatCard label={t('stock.roe')} value={info.roe != null ? `${fmt(info.roe)}%` : 'N/A'} />
                <StatCard label={t('stock.beta')} value={fmt(info.beta)} />
                <StatCard label={t('stock.dividend')} value={info.dividend_yield ? `${fmt(info.dividend_yield)}%` : 'N/A'} />
                <StatCard label={t('stock.week52High')} value={format(info.week_52_high)} />
                <StatCard label={t('stock.week52Low')} value={format(info.week_52_low)} />
              </div>
            </div>

            {info.description && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                <h2 className="text-lg font-semibold text-white mb-3">{t('stock.about')}</h2>
                <DescriptionText text={info.description} />
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}