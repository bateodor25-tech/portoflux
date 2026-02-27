import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useTranslation } from '../context/LanguageContext.jsx';
import Navbar from '../components/Navbar.jsx';
import FluxScore from '../components/FluxScore.jsx';
import StockChart from '../components/StockChart.jsx';  // ← NOU
import { stockService, watchlistService } from '../services/api.js';
import { useCurrency } from '../hooks/useCurrency.js';

function StatCard({ label, value, sub }) {
  return (
    <div className="bg-gray-800 rounded-xl p-4">
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className="text-white font-semibold text-sm">{value ?? 'N/A'}</p>
      {sub && <p className="text-gray-500 text-xs mt-0.5">{sub}</p>}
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [inWatchlist, setInWatchlist] = useState(false);
  const [watchlistLoading, setWatchlistLoading] = useState(false);
  const [watchlistMsg, setWatchlistMsg] = useState('');

  useEffect(() => { fetchData(); }, [ticker]);
  useEffect(() => { checkWatchlist(); }, [ticker]);

  const fetchData = async () => {
    setLoading(true);
    setError('');
    try {
      const infoRes = await stockService.getInfo(ticker);
      setInfo(infoRes.data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Ticker negasit sau eroare la incarcare.');
    } finally {
      setLoading(false);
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
            {/* ── Header ─────────────────────────────────── */}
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

            {/* ── Chart (NOU — inlocuieste vechiul chart + signals) ── */}
            <StockChart ticker={ticker} />

            {/* ── Flux Score ─────────────────────────────── */}
            <FluxScore ticker={ticker} />

            {/* ── Fundamentals ───────────────────────────── */}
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

            {/* ── Description ────────────────────────────── */}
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