import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis,
  Tooltip, CartesianGrid
} from 'recharts';
import Navbar from '../components/Navbar.jsx';
import { stockService } from '../services/api.js';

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
      <p className="text-white font-semibold">${payload[0]?.value?.toFixed(2)}</p>
    </div>
  );
}

function DescriptionText({ text }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div>
      <p className={`text-gray-400 text-sm leading-relaxed ${!expanded ? 'line-clamp-4' : ''}`}>
        {text}
      </p>
      <button
        onClick={() => setExpanded(!expanded)}
        className="text-blue-400 hover:text-blue-300 text-sm mt-2 transition"
      >
        {expanded ? 'Arata mai putin ↑' : 'Arata mai mult ↓'}
      </button>
    </div>
  );
}

export default function Stock() {
  const { ticker } = useParams();
  const navigate = useNavigate();
  const [info, setInfo] = useState(null);
  const [history, setHistory] = useState(null);
  const [period, setPeriod] = useState('1y');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => { fetchData(); }, [ticker]);
  useEffect(() => { if (info) fetchHistory(period); }, [period]);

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
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 429) {
        setError(detail || 'Limita API depasita. Asteapta 1 minut si incearca din nou.');
      } else {
        setError(detail || 'Ticker negasit sau eroare la incarcare.');
      }
    } finally {
      setLoading(false);
    }
  };

  const fetchHistory = async (p) => {
    setError('');
    try {
      const histRes = await stockService.getHistory(ticker, p);
      setHistory(histRes.data);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 429) {
        setError(detail || 'Limita API depasita pentru aceasta perioada. Incearca 1y sau mai putin.');
      } else {
        setError(detail || 'Eroare la incarcarea istoricului.');
      }
    }
  };

  const priceChange = info
    ? ((info.current_price - info.previous_close) / info.previous_close * 100)
    : null;

  const fmt = (val, decimals = 2) => val != null ? val.toFixed(decimals) : 'N/A';

  const fmtLarge = (val) => {
    if (val == null) return 'N/A';
    if (val >= 1e12) return `$${(val / 1e12).toFixed(2)}T`;
    if (val >= 1e9) return `$${(val / 1e9).toFixed(2)}B`;
    if (val >= 1e6) return `$${(val / 1e6).toFixed(2)}M`;
    return `$${val.toFixed(2)}`;
  };

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-7xl mx-auto px-6 py-8">

        <button onClick={() => navigate(-1)} className="text-gray-400 hover:text-white text-sm mb-6 transition">
          ← Inapoi
        </button>

        {loading && <p className="text-gray-500">Se incarca date pentru {ticker}...</p>}
        {error && <p className="text-red-400">{error}</p>}

        {!loading && !error && info && (
          <>
            {/* Header */}
            <div className="flex items-start justify-between mb-6">
              <div>
                <h1 className="text-3xl font-bold text-white">{ticker}</h1>
                <p className="text-gray-400 mt-1">{info.name}</p>
                <p className="text-gray-500 text-sm">{info.sector} · {info.industry}</p>
              </div>
              <div className="text-right">
                <p className="text-3xl font-bold text-white">${fmt(info.current_price)}</p>
                <p className={`text-sm mt-1 ${priceChange >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                  {priceChange >= 0 ? '+' : ''}{fmt(priceChange)}% azi
                </p>
              </div>
            </div>

            {/* Grafic */}
            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-white">Pret istoric</h2>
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

            {/* Semnale tehnice */}
            {history?.signals && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">Semnale tehnice</h2>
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

            {/* Fundamentale */}
            <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
              <h2 className="text-lg font-semibold text-white mb-4">Date fundamentale</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatCard label="Market Cap" value={fmtLarge(info.market_cap)} />
                <StatCard label="P/E Ratio" value={fmt(info.pe_ratio)} />
                <StatCard label="Forward P/E" value={fmt(info.forward_pe)} />
                <StatCard label="P/B Ratio" value={fmt(info.pb_ratio)} />
                <StatCard label="EPS" value={`$${fmt(info.eps)}`} />
                <StatCard label="Revenue" value={fmtLarge(info.revenue)} sub={info.revenue_growth != null ? `Crestere: ${fmt(info.revenue_growth * 100)}%` : null} />
                <StatCard label="Profit Margin" value={info.profit_margin != null ? `${fmt(info.profit_margin)}%` : 'N/A'} />
                <StatCard label="ROE" value={info.roe != null ? `${fmt(info.roe)}%` : 'N/A'} />
                <StatCard label="Beta" value={fmt(info.beta)} />
                <StatCard label="Dividend Yield" value={info.dividend_yield ? `${fmt(info.dividend_yield)}%` : 'N/A'} />
                <StatCard label="52W High" value={`$${fmt(info.week_52_high)}`} />
                <StatCard label="52W Low" value={`$${fmt(info.week_52_low)}`} />
              </div>
            </div>

            {/* Descriere */}
            {info.description && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                <h2 className="text-lg font-semibold text-white mb-3">Despre companie</h2>
                <DescriptionText text={info.description} />
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}