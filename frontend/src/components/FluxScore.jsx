import { useState, useEffect } from 'react';
import { stockService } from '../services/api.js';

const BADGE_STYLES = {
  'Strong Buy': { bg: 'bg-emerald-500/20', text: 'text-emerald-400', border: 'border-emerald-500/40', dot: 'bg-emerald-400' },
  'Bullish':    { bg: 'bg-green-500/20',   text: 'text-green-400',   border: 'border-green-500/40',   dot: 'bg-green-400' },
  'Neutral':    { bg: 'bg-gray-500/20',    text: 'text-gray-400',    border: 'border-gray-500/40',    dot: 'bg-gray-400' },
  'Bearish':    { bg: 'bg-orange-500/20',  text: 'text-orange-400',  border: 'border-orange-500/40',  dot: 'bg-orange-400' },
  'Avoid':      { bg: 'bg-red-500/20',     text: 'text-red-400',     border: 'border-red-500/40',     dot: 'bg-red-400' },
};

function ScoreArc({ score }) {
  const radius = 54;
  const cx = 64;
  const cy = 64;
  const startAngle = -210;
  const totalAngle = 240;
  const angle = startAngle + (score / 100) * totalAngle;
  const toRad = (deg) => (deg * Math.PI) / 180;
  const arcPath = (start, end, r) => {
    const s = { x: cx + r * Math.cos(toRad(start)), y: cy + r * Math.sin(toRad(start)) };
    const e = { x: cx + r * Math.cos(toRad(end)),   y: cy + r * Math.sin(toRad(end)) };
    const large = end - start > 180 ? 1 : 0;
    return `M ${s.x} ${s.y} A ${r} ${r} 0 ${large} 1 ${e.x} ${e.y}`;
  };
  const getColor = (s) => {
    if (s >= 80) return '#10b981';
    if (s >= 60) return '#22c55e';
    if (s >= 40) return '#6b7280';
    if (s >= 20) return '#f97316';
    return '#ef4444';
  };
  return (
    <svg width="128" height="100" viewBox="0 0 128 100">
      <path d={arcPath(startAngle, startAngle + totalAngle, radius)}
        fill="none" stroke="#374151" strokeWidth="8" strokeLinecap="round" />
      {score > 0 && (
        <path d={arcPath(startAngle, angle, radius)}
          fill="none" stroke={getColor(score)} strokeWidth="8" strokeLinecap="round" />
      )}
      <text x={cx} y={cy + 6} textAnchor="middle" fill="white" fontSize="22" fontWeight="bold">
        {score.toFixed(0)}
      </text>
      <text x={cx} y={cy + 22} textAnchor="middle" fill="#6b7280" fontSize="9">/ 100</text>
    </svg>
  );
}

function RankBar({ label, value }) {
  // value poate fi null daca nu avem date
  const hasData = value != null;
  const display = hasData ? value.toFixed(0) : '—';
  const color = !hasData ? 'bg-gray-600' : value >= 70 ? 'bg-emerald-500' : value >= 40 ? 'bg-blue-500' : 'bg-red-500';
  const width = hasData ? `${value}%` : '0%';
  return (
    <div className="flex items-center gap-3">
      <span className="text-gray-400 text-xs w-28 shrink-0">{label}</span>
      <div className="flex-1 bg-gray-700 rounded-full h-1.5 relative">
        <div className={`${color} h-1.5 rounded-full transition-all`} style={{ width }} />
        {!hasData && (
          <span className="absolute inset-0 flex items-center">
            <span className="h-px w-full border-t border-dashed border-gray-600" />
          </span>
        )}
      </div>
      <span className={`text-xs w-8 text-right ${hasData ? 'text-gray-300' : 'text-gray-600'}`}>
        {display}
      </span>
    </div>
  );
}

export default function FluxScore({ ticker }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (!ticker) return;
    setLoading(true);
    setError('');
    stockService.getFluxScore(ticker)
      .then(res => setData(res.data))
      .catch(err => setError(err?.response?.data?.detail || 'Eroare la calcul Flux Score'))
      .finally(() => setLoading(false));
  }, [ticker]);

  if (loading) {
    return (
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
        <div className="flex items-center gap-3 mb-3">
          <div className="w-2 h-2 rounded-full bg-blue-400 animate-pulse" />
          <h2 className="text-lg font-semibold text-white">Flux Score</h2>
        </div>
        <div className="flex items-center gap-3 text-gray-500 text-sm">
          <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin shrink-0" />
          Se analizeaza {ticker} fata de peers din sector... (15-30s)
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
        <h2 className="text-lg font-semibold text-white mb-2">Flux Score</h2>
        <p className="text-red-400 text-sm">{error}</p>
      </div>
    );
  }

  if (!data) return null;

  const badge = BADGE_STYLES[data.badge?.label] ?? BADGE_STYLES['Neutral'];

  // Numar metrice cu date reale (nu null)
  const ranksWithData = Object.values(data.ranks).filter(v => v != null).length;
  const totalRanks = Object.values(data.ranks).length;
  const dataQuality = Math.round((ranksWithData / totalRanks) * 100);

  return (
    <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden mb-6">
      {/* Header */}
      <div className="px-6 pt-6 pb-4">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-blue-400" />
            <h2 className="text-lg font-semibold text-white">Flux Score</h2>
            <span className="text-gray-600 text-xs">vs {data.peers_count} peers</span>
            {dataQuality < 100 && (
              <span className="text-yellow-600 text-xs bg-yellow-500/10 px-2 py-0.5 rounded-full">
                {dataQuality}% date disponibile
              </span>
            )}
          </div>
          <span className={`text-xs px-3 py-1 rounded-full border font-medium flex items-center gap-1.5 ${badge.bg} ${badge.text} ${badge.border}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${badge.dot}`} />
            {data.badge?.label}
          </span>
        </div>

        {/* Arc + subscoruri */}
        <div className="flex items-center gap-8">
          <ScoreArc score={data.flux_score} />
          <div className="flex-1 space-y-3">
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-gray-400 text-xs">VALUE</span>
                <span className="text-white text-sm font-semibold">{data.value_score.toFixed(1)}</span>
              </div>
              <div className="bg-gray-700 rounded-full h-2">
                <div className="bg-blue-500 h-2 rounded-full" style={{ width: `${data.value_score}%` }} />
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-gray-400 text-xs">GROWTH</span>
                <span className="text-white text-sm font-semibold">{data.growth_score.toFixed(1)}</span>
              </div>
              <div className="bg-gray-700 rounded-full h-2">
                <div className="bg-emerald-500 h-2 rounded-full" style={{ width: `${data.growth_score}%` }} />
              </div>
            </div>
            <p className="text-gray-600 text-xs mt-1">
              Scor sector-relativ bazat pe formula Graham-Value + Growth
            </p>
          </div>
        </div>
      </div>

      {/* Toggle detalii */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full px-6 py-3 border-t border-gray-800 text-gray-500 hover:text-gray-300 text-xs flex items-center justify-between transition hover:bg-gray-800/30"
      >
        <span>Detalii calcul</span>
        <span>{expanded ? '▲' : '▼'}</span>
      </button>

      {expanded && (
        <div className="px-6 py-4 border-t border-gray-800 space-y-5">

          {/* VALUE ranks */}
          <div>
            <p className="text-xs font-medium text-blue-400 mb-3 uppercase tracking-wider">
              VALUE — Percentile fata de peers
            </p>
            <div className="space-y-2">
              <RankBar label="Graham Upside" value={data.ranks.graham_upside} />
              <RankBar label="P/B (inv)"     value={data.ranks.pb_inv} />
              <RankBar label="P/S (inv)"     value={data.ranks.ps_inv} />
            </div>
          </div>

          {/* GROWTH ranks */}
          <div>
            <p className="text-xs font-medium text-emerald-400 mb-3 uppercase tracking-wider">
              GROWTH — Percentile fata de peers
            </p>
            <div className="space-y-2">
              <RankBar label="Revenue CAGR" value={data.ranks.revenue_cagr} />
              <RankBar label="EPS Growth"   value={data.ranks.eps_growth} />
              <RankBar label="ROIC"         value={data.ranks.roic} />
              <RankBar label="Momentum"     value={data.ranks.momentum} />
            </div>
          </div>

          {/* Valori brute */}
          <div className="border-t border-gray-800 pt-4">
            <p className="text-xs font-medium text-gray-500 mb-3 uppercase tracking-wider">Valori brute</p>
            <div className="grid grid-cols-2 gap-2 text-xs">
              {[
                { label: 'Graham Upside', val: data.breakdown.graham_upside, suffix: '%' },
                { label: 'P/B',           val: data.breakdown.pb },
                { label: 'P/S',           val: data.breakdown.ps },
                { label: 'EPS',           val: data.breakdown.eps, prefix: '$' },
                { label: 'Revenue CAGR',  val: data.breakdown.revenue_cagr,  suffix: '%' },
                { label: 'EPS Growth',    val: data.breakdown.eps_growth,    suffix: '%' },
                { label: 'ROIC',          val: data.breakdown.roic,          suffix: '%' },
                { label: 'Momentum 6M',   val: data.breakdown.momentum_6m,   suffix: '%' },
                { label: 'Momentum 12M',  val: data.breakdown.momentum_12m,  suffix: '%' },
              ].map(({ label, val, suffix = '', prefix = '' }) => (
                <div key={label} className="bg-gray-800 rounded-lg px-3 py-2 flex justify-between items-center">
                  <span className="text-gray-500">{label}</span>
                  <span className={`font-medium ${val != null ? 'text-gray-200' : 'text-gray-600'}`}>
                    {val != null ? `${prefix}${Number(val).toFixed(2)}${suffix}` : '—'}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Legenda */}
          <div className="border-t border-gray-800 pt-3">
            <p className="text-gray-600 text-xs leading-relaxed">
              <strong className="text-gray-500">Metodologie:</strong> Fiecare metrica e transformata in percentila (0-100)
              fata de companiile din acelasi sector. Score 100 = cea mai buna companie din sector.
              P/B si P/S sunt inversate (valori mai mici = mai bun). Metricele marcate cu — nu au date disponibile si sunt excluse din calcul.
              EPS Growth inlocuieste FCF CAGR (disponibil pentru toti peers via Finnhub).
            </p>
          </div>

        </div>
      )}
    </div>
  );
}