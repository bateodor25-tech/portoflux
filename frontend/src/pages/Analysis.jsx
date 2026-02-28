import { useState, useEffect } from 'react';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis,
  Tooltip, CartesianGrid, PieChart, Pie, Cell, Legend,
  ScatterChart, Scatter, ReferenceLine, BarChart, Bar,
} from 'recharts';
import Navbar from '../components/Navbar.jsx';
import { portfolioService, analysisService } from '../services/api.js';
import { useTranslation } from '../context/LanguageContext.jsx';

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316'];

// ─── METRIC CARD ────────────────────────────────────────────
function MetricCard({ label, value, interpretation, positive }) {
  return (
    <div className="bg-gray-800 rounded-xl p-4">
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className="text-white font-semibold text-lg">{value ?? 'N/A'}</p>
      {interpretation && (
        <p className={`text-xs mt-1 ${positive === true ? 'text-green-400' : positive === false ? 'text-red-400' : 'text-gray-500'}`}>
          {interpretation}
        </p>
      )}
    </div>
  );
}

// ─── TOOLTIPS ────────────────────────────────────────────────
function EvoTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs">
      <p className="text-gray-400 mb-1">{label}</p>
      <p className="text-white font-semibold">{(payload[0]?.value * 100 - 100).toFixed(2)}% return</p>
    </div>
  );
}

function MCTooltip({ active, payload, dayLabel }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs space-y-1">
      <p className="text-gray-400">{dayLabel} {payload[0]?.payload?.day}</p>
      {payload.map((p) => (
        <p key={p.dataKey} style={{ color: p.color }}>
          {p.name}: ${Number(p.value).toLocaleString('en-US', { maximumFractionDigits: 0 })}
        </p>
      ))}
    </div>
  );
}

function ScatterTooltip({ active, payload, volLabel }) {
  if (!active || !payload?.length) return null;
  const d = payload[0]?.payload;
  if (!d) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs">
      <p className="text-gray-300">Return: <span className="text-white font-semibold">{d.return?.toFixed(2)}%</span></p>
      <p className="text-gray-300">{volLabel}: <span className="text-white font-semibold">{d.volatility?.toFixed(2)}%</span></p>
      <p className="text-gray-300">Sharpe: <span className="text-white font-semibold">{d.sharpe?.toFixed(3)}</span></p>
    </div>
  );
}

// ─── CORRELATION MATRIX ──────────────────────────────────────
function CorrelationMatrix({ data, tickers, t }) {
  if (!data || tickers.length < 2) return null;
  const getColor = (val) => {
    if (val >= 0.7) return 'bg-red-500/60';
    if (val >= 0.4) return 'bg-orange-500/40';
    if (val >= 0)   return 'bg-blue-500/30';
    return 'bg-green-500/30';
  };
  return (
    <div className="overflow-x-auto">
      <table className="text-xs">
        <thead>
          <tr>
            <th className="w-16" />
            {tickers.map(tk => <th key={tk} className="text-gray-400 font-medium px-2 py-1 text-center w-16">{tk}</th>)}
          </tr>
        </thead>
        <tbody>
          {tickers.map(t1 => (
            <tr key={t1}>
              <td className="text-gray-400 font-medium px-2 py-1 text-right">{t1}</td>
              {tickers.map(t2 => {
                const cell = data.find(d => d.ticker1 === t1 && d.ticker2 === t2);
                const val = cell?.correlation ?? 0;
                return (
                  <td key={t2} className={`px-2 py-1 text-center rounded ${getColor(val)}`}>
                    <span className="text-white">{val?.toFixed(2)}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex gap-4 mt-3 text-xs text-gray-500">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-500/60 inline-block" /> {t('analysis.highCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-orange-500/40 inline-block" /> {t('analysis.medCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-blue-500/30 inline-block" /> {t('analysis.lowCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500/30 inline-block" /> {t('analysis.negCorr')}</span>
      </div>
    </div>
  );
}

// ─── WEIGHTS TABLE ────────────────────────────────────────────
function WeightsTable({ label, weights, color, tickers }) {
  if (!weights) return null;
  return (
    <div>
      <p className={`text-xs font-semibold mb-2 ${color}`}>{label}</p>
      <div className="space-y-1.5">
        {tickers.map(tk => (
          <div key={tk} className="flex items-center gap-2">
            <span className="text-gray-400 text-xs w-12 shrink-0">{tk}</span>
            <div className="flex-1 bg-gray-700 rounded-full h-1.5">
              <div className="bg-blue-500 h-1.5 rounded-full" style={{ width: `${weights[tk] ?? 0}%` }} />
            </div>
            <span className="text-gray-300 text-xs w-10 text-right">{(weights[tk] ?? 0).toFixed(1)}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ─── MAIN COMPONENT ──────────────────────────────────────────
export default function Analysis() {
  const { t } = useTranslation();

  const [portfolios, setPortfolios]       = useState([]);
  const [selectedId, setSelectedId]       = useState(null);
  const [stats, setStats]                 = useState(null);
  const [loading, setLoading]             = useState(false);
  const [error, setError]                 = useState('');

  const [mc, setMc]                       = useState(null);
  const [mcLoading, setMcLoading]         = useState(false);
  const [mcError, setMcError]             = useState('');
  const [mcSimulations, setMcSimulations] = useState(500);
  const [mcYears, setMcYears]             = useState(1);

  const [mkw, setMkw]                     = useState(null);
  const [mkwLoading, setMkwLoading]       = useState(false);
  const [mkwError, setMkwError]           = useState('');
  const [mkwMaxWeight, setMkwMaxWeight]   = useState(100);
  const [mkwMinWeight, setMkwMinWeight]   = useState(0);

  useEffect(() => {
    portfolioService.getAll().then(res => {
      setPortfolios(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setStats(null); setMc(null); setMkw(null);
    setError(''); setMcError(''); setMkwError('');

    setLoading(true);
    analysisService.getStatistics(selectedId)
      .then(res => setStats(res.data))
      .catch(() => setError(t('analysis.error')))
      .finally(() => setLoading(false));

    setMcLoading(true);
    analysisService.getMonteCarlo(selectedId, mcSimulations, Math.round(mcYears * 252))
      .then(res => setMc(res.data))
      .catch(err => setMcError(err?.response?.data?.detail || t('analysis.mc.error')))
      .finally(() => setMcLoading(false));

    setMkwLoading(true);
    analysisService.getMarkowitz(selectedId, mkwMaxWeight, mkwMinWeight)
      .then(res => setMkw(res.data))
      .catch(err => setMkwError(err?.response?.data?.detail || t('analysis.mkw.error')))
      .finally(() => setMkwLoading(false));
  }, [selectedId]);

  const fmt     = (val, decimals = 2) => val != null ? Number(val).toFixed(decimals) : 'N/A';
  const fmtMoney = (val) => val != null ? `$${Number(val).toLocaleString('en-US', { maximumFractionDigits: 0 })}` : 'N/A';

  const sectorData  = stats?.sector_allocation?.map(s => ({ name: s.sector, value: s.percentage })) ?? [];
  const weightsData = stats?.weights ? Object.entries(stats.weights).map(([ticker, pct]) => ({ name: ticker, value: pct })) : [];

  const renderCustomLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percent }) => {
    if (percent < 0.05) return null;
    const RADIAN = Math.PI / 180;
    const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
    const x = cx + radius * Math.cos(-midAngle * RADIAN);
    const y = cy + radius * Math.sin(-midAngle * RADIAN);
    return (
      <text x={x} y={y} fill="white" textAnchor="middle" dominantBaseline="central" fontSize={11}>
        {`${(percent * 100).toFixed(1)}%`}
      </text>
    );
  };

  // MC chart — use fixed English keys as dataKey, translated names shown via `name` prop
  const MC_KEYS = { p95: 'p95', p75: 'p75', p50: 'p50', p25: 'p25', p5: 'p5' };

  const mcChartData = mc ? mc.time_axis.map((day, i) => ({
    day,
    p95: mc.paths.p95[i],
    p75: mc.paths.p75[i],
    p50: mc.paths.p50[i],
    p25: mc.paths.p25[i],
    p5:  mc.paths.p5[i],
  })) : [];

  const mkwScatter = mkw?.scatter ?? [];

  const getScatterColor = (sharpe) => {
    if (sharpe > 1.5) return '#10b981';
    if (sharpe > 0.8) return '#3b82f6';
    if (sharpe > 0)   return '#f59e0b';
    return '#ef4444';
  };

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-7xl mx-auto px-6 py-8">

        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">{t('analysis.title')}</h1>
          <select
            value={selectedId ?? ''}
            onChange={(e) => setSelectedId(Number(e.target.value))}
            className="bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white text-sm focus:outline-none focus:border-blue-500"
          >
            {portfolios.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>

        {loading && <p className="text-gray-500">{t('analysis.loading')}</p>}
        {error   && <p className="text-red-400">{error}</p>}

        {/* ── STATISTICI DE BAZA ─────────────────────────── */}
        {!loading && !error && stats && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
              <MetricCard label={t('analysis.annualReturn')} value={`${fmt(stats.metrics.annual_return)}%`}
                interpretation={stats.metrics.annual_return > 0 ? t('analysis.positive') : t('analysis.negative')}
                positive={stats.metrics.annual_return > 0} />
              <MetricCard label={t('analysis.volatility')} value={`${fmt(stats.metrics.volatility)}%`}
                interpretation={stats.metrics.volatility < 20 ? t('analysis.low') : stats.metrics.volatility < 35 ? t('analysis.medium') : t('analysis.high')}
                positive={stats.metrics.volatility < 20} />
              <MetricCard label={t('analysis.sharpe')} value={fmt(stats.metrics.sharpe_ratio)}
                interpretation={stats.interpretations.sharpe} positive={stats.metrics.sharpe_ratio > 1} />
              <MetricCard label={t('analysis.beta')} value={fmt(stats.metrics.beta)}
                interpretation={stats.interpretations.beta} positive={null} />
              <MetricCard label={t('analysis.alpha')}
                value={stats.metrics.alpha != null ? `${fmt(stats.metrics.alpha)}%` : 'N/A'}
                interpretation={stats.metrics.alpha > 0 ? t('analysis.beatsMarket') : t('analysis.belowMarket')}
                positive={stats.metrics.alpha > 0} />
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
              <MetricCard label={t('analysis.sortino')} value={fmt(stats.metrics.sortino_ratio)}
                interpretation={stats.metrics.sortino_ratio > 1 ? t('analysis.good') : t('analysis.acceptable')}
                positive={stats.metrics.sortino_ratio > 1} />
              <MetricCard label={t('analysis.drawdown')} value={`${fmt(stats.metrics.max_drawdown)}%`}
                interpretation={stats.interpretations.max_drawdown}
                positive={Math.abs(stats.metrics.max_drawdown) < 10} />
              <MetricCard label={t('analysis.var')} value={`${fmt(stats.metrics.var_95)}%`}
                interpretation={stats.interpretations.var_95} positive={null} />
              <MetricCard label={t('analysis.calmar')} value={fmt(stats.metrics.calmar_ratio)}
                interpretation={stats.metrics.calmar_ratio > 1 ? t('analysis.good') : t('analysis.acceptable')}
                positive={stats.metrics.calmar_ratio > 1} />
            </div>

            {/* Evolutie portofoliu */}
            {stats.evolution?.length > 0 && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.evolution')}</h2>
                <ResponsiveContainer width="100%" height={250}>
                  <AreaChart data={stats.evolution}>
                    <defs>
                      <linearGradient id="colorEvo" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%"  stopColor="#10b981" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="date" tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={(d) => d.slice(5)} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={(v) => `${((v - 1) * 100).toFixed(0)}%`} domain={['auto', 'auto']} />
                    <Tooltip content={<EvoTooltip />} />
                    <Area type="monotone" dataKey="value" stroke="#10b981" strokeWidth={2} fill="url(#colorEvo)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* Ponderi + Sectoare */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.weights')}</h2>
                {weightsData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={250}>
                    <PieChart>
                      <Pie data={weightsData} cx="50%" cy="50%" innerRadius={60} outerRadius={90} dataKey="value" labelLine={false} label={renderCustomLabel}>
                        {weightsData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                      </Pie>
                      <Tooltip formatter={(v) => `${v.toFixed(2)}%`} />
                      <Legend formatter={(v) => <span className="text-gray-300 text-xs">{v}</span>} />
                    </PieChart>
                  </ResponsiveContainer>
                ) : <p className="text-gray-500 text-sm">{t('analysis.noData')}</p>}
              </div>

              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.sectors')}</h2>
                {sectorData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={250}>
                    <PieChart>
                      <Pie data={sectorData} cx="50%" cy="50%" innerRadius={60} outerRadius={90} dataKey="value" labelLine={false} label={renderCustomLabel}>
                        {sectorData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                      </Pie>
                      <Tooltip formatter={(v) => `${v.toFixed(2)}%`} />
                      <Legend formatter={(v) => <span className="text-gray-300 text-xs">{v}</span>} />
                    </PieChart>
                  </ResponsiveContainer>
                ) : <p className="text-gray-500 text-sm">{t('analysis.noData')}</p>}
              </div>
            </div>

            {/* Corelatie */}
            {stats.correlation_matrix?.length > 0 && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.correlation')}</h2>
                <CorrelationMatrix data={stats.correlation_matrix} tickers={stats.tickers} t={t} />
              </div>
            )}
          </>
        )}

        {/* ── MONTE CARLO ────────────────────────────────── */}
        <div className="bg-gray-900 rounded-2xl border border-gray-800 mb-6 overflow-hidden">
          <div className="px-6 py-5 border-b border-gray-800">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-purple-400" />
                <h2 className="text-lg font-semibold text-white">Monte Carlo Simulation</h2>
              </div>
              <div className="flex items-center gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mc.simulations')}:</label>
                  <select value={mcSimulations} onChange={e => setMcSimulations(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-purple-500">
                    <option value={200}>200</option>
                    <option value={500}>500</option>
                    <option value={1000}>1000</option>
                    <option value={2000}>2000</option>
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mc.horizon')}:</label>
                  <select value={mcYears} onChange={e => setMcYears(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-purple-500">
                    <option value={0.5}>{t('analysis.mc.6months')}</option>
                    <option value={1}>{t('analysis.mc.1year')}</option>
                    <option value={2}>{t('analysis.mc.2years')}</option>
                  </select>
                </div>
                <button
                  onClick={() => {
                    setMc(null); setMcError(''); setMcLoading(true);
                    analysisService.getMonteCarlo(selectedId, mcSimulations, Math.round(mcYears * 252))
                      .then(res => setMc(res.data))
                      .catch(err => setMcError(err?.response?.data?.detail || t('analysis.mc.error')))
                      .finally(() => setMcLoading(false));
                  }}
                  disabled={mcLoading || !selectedId}
                  className="bg-purple-600 hover:bg-purple-700 disabled:opacity-50 text-white text-xs px-3 py-1.5 rounded-lg transition">
                  {mcLoading ? t('analysis.calculating') : `▶ ${t('analysis.mc.run')}`}
                </button>
              </div>
            </div>
            <p className="text-gray-500 text-xs mt-2">{t('analysis.mc.subtitle')}</p>
          </div>

          <div className="p-6">
            {mcLoading && (
              <div className="flex items-center gap-3 text-gray-500 text-sm py-8 justify-center">
                <div className="w-5 h-5 border-2 border-purple-500 border-t-transparent rounded-full animate-spin" />
                {t('analysis.mc.running', { count: mcSimulations })}
              </div>
            )}
            {mcError && <p className="text-red-400 text-sm">{mcError}</p>}

            {mc && !mcLoading && (
              <>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">{t('analysis.mc.initialValue')}</p>
                    <p className="text-white font-semibold text-lg">{fmtMoney(mc.stats.initial_value)}</p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">{t('analysis.mc.expectedValue')}</p>
                    <p className="text-white font-semibold text-lg">{fmtMoney(mc.stats.expected_value)}</p>
                    <p className={`text-xs mt-1 ${mc.stats.expected_return_pct >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {mc.stats.expected_return_pct >= 0 ? '+' : ''}{mc.stats.expected_return_pct}%
                    </p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">{t('analysis.mc.probProfit')}</p>
                    <p className="text-green-400 font-semibold text-lg">{mc.stats.prob_profit}%</p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">{t('analysis.mc.var95')}</p>
                    <p className="text-red-400 font-semibold text-lg">{mc.stats.var_95_pct}%</p>
                    <p className="text-gray-500 text-xs mt-1">{t('analysis.mc.var95note')}</p>
                  </div>
                </div>

                <div className="mb-6">
                  <h3 className="text-sm font-medium text-gray-300 mb-3">{t('analysis.mc.distTitle')}</h3>
                  <ResponsiveContainer width="100%" height={280}>
                    <AreaChart data={mcChartData}>
                      <defs>
                        <linearGradient id="mcP95" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%"  stopColor="#8b5cf6" stopOpacity={0.15} />
                          <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="mcP75" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%"  stopColor="#3b82f6" stopOpacity={0.2} />
                          <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="mcP25" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%"  stopColor="#ef4444" stopOpacity={0.15} />
                          <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                      <XAxis dataKey="day" tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={(d) => `D${d}`} />
                      <YAxis tick={{ fill: '#6b7280', fontSize: 11 }}
                        tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`} domain={['auto', 'auto']} />
                      <Tooltip content={<MCTooltip dayLabel={t('analysis.mc.day')} />} />
                      <Area type="monotone" dataKey="p95" name={t('analysis.mc.p95legend')} stroke="#8b5cf6" strokeWidth={1} strokeDasharray="4 2" fill="url(#mcP95)" dot={false} />
                      <Area type="monotone" dataKey="p75" name={t('analysis.mc.p75legend')} stroke="#3b82f6" strokeWidth={1.5} fill="url(#mcP75)" dot={false} />
                      <Area type="monotone" dataKey="p50" name={t('analysis.mc.p50legend')} stroke="#10b981" strokeWidth={2.5} fill="none" dot={false} />
                      <Area type="monotone" dataKey="p25" name={t('analysis.mc.p25legend')} stroke="#f59e0b" strokeWidth={1.5} fill="url(#mcP25)" dot={false} />
                      <Area type="monotone" dataKey="p5"  name={t('analysis.mc.p5legend')}  stroke="#ef4444" strokeWidth={1} strokeDasharray="4 2" fill="none" dot={false} />
                      <ReferenceLine y={mc.stats.initial_value} stroke="#6b7280" strokeDasharray="6 3"
                        label={{ value: t('analysis.mc.initial'), fill: '#6b7280', fontSize: 10 }} />
                    </AreaChart>
                  </ResponsiveContainer>
                  <div className="flex flex-wrap gap-4 mt-2 text-xs text-gray-500 justify-center">
                    {[
                      { color: '#8b5cf6', key: 'p95legend' },
                      { color: '#3b82f6', key: 'p75legend' },
                      { color: '#10b981', key: 'p50legend' },
                      { color: '#f59e0b', key: 'p25legend' },
                      { color: '#ef4444', key: 'p5legend' },
                    ].map(({ color, key }) => (
                      <span key={key} className="flex items-center gap-1">
                        <span className="w-3 h-0.5 inline-block rounded" style={{ backgroundColor: color }} />
                        {t(`analysis.mc.${key}`)}
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-sm font-medium text-gray-300 mb-3">
                    {t('analysis.mc.histTitle', { days: mc.days })}
                  </h3>
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={mc.histogram} barCategoryGap="2%">
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />
                      <XAxis dataKey="range_low" tick={{ fill: '#6b7280', fontSize: 10 }}
                        tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`} />
                      <YAxis tick={{ fill: '#6b7280', fontSize: 10 }} tickFormatter={(v) => `${v}%`} />
                      <Tooltip
                        formatter={(v) => [`${v}%`, t('analysis.mc.frequency')]}
                        labelFormatter={(v) => `$${Number(v).toLocaleString()}`}
                      />
                      <Bar dataKey="pct" fill="#8b5cf6" opacity={0.8} radius={[2, 2, 0, 0]} />
                      <ReferenceLine x={mc.stats.initial_value} stroke="#6b7280" strokeDasharray="4 2" />
                    </BarChart>
                  </ResponsiveContainer>
                  <div className="mt-3 grid grid-cols-3 gap-3 text-xs">
                    <div className="bg-gray-800 rounded-lg px-3 py-2 text-center">
                      <p className="text-gray-500">{t('analysis.mc.scenarioPessimist')}</p>
                      <p className="text-red-400 font-semibold mt-0.5">{fmtMoney(mc.stats.p5_value)}</p>
                    </div>
                    <div className="bg-gray-800 rounded-lg px-3 py-2 text-center">
                      <p className="text-gray-500">{t('analysis.mc.scenarioMedian')}</p>
                      <p className="text-white font-semibold mt-0.5">{fmtMoney(mc.stats.median_value)}</p>
                    </div>
                    <div className="bg-gray-800 rounded-lg px-3 py-2 text-center">
                      <p className="text-gray-500">{t('analysis.mc.scenarioOptimist')}</p>
                      <p className="text-green-400 font-semibold mt-0.5">{fmtMoney(mc.stats.p95_value)}</p>
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>

        {/* ── MARKOWITZ ──────────────────────────────────── */}
        <div className="bg-gray-900 rounded-2xl border border-gray-800 mb-6 overflow-hidden">
          <div className="px-6 py-5 border-b border-gray-800">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-blue-400" />
                <h2 className="text-lg font-semibold text-white">Markowitz — {t('analysis.mkw.title')}</h2>
              </div>
              <div className="flex items-center gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mkw.maxPerAsset')}:</label>
                  <select value={mkwMaxWeight} onChange={e => setMkwMaxWeight(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-blue-500">
                    <option value={100}>{t('analysis.mkw.noLimit')}</option>
                    <option value={50}>{t('analysis.mkw.max', { pct: 50 })}</option>
                    <option value={40}>{t('analysis.mkw.max', { pct: 40 })}</option>
                    <option value={30}>{t('analysis.mkw.max', { pct: 30 })}</option>
                    <option value={25}>{t('analysis.mkw.max', { pct: 25 })}</option>
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mkw.minPerAsset')}:</label>
                  <select value={mkwMinWeight} onChange={e => setMkwMinWeight(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-blue-500">
                    <option value={0}>{t('analysis.mkw.noMin')}</option>
                    <option value={5}>{t('analysis.mkw.min', { pct: 5 })}</option>
                    <option value={10}>{t('analysis.mkw.min', { pct: 10 })}</option>
                    <option value={15}>{t('analysis.mkw.min', { pct: 15 })}</option>
                  </select>
                </div>
                <button
                  onClick={() => {
                    setMkw(null); setMkwError(''); setMkwLoading(true);
                    analysisService.getMarkowitz(selectedId, mkwMaxWeight, mkwMinWeight)
                      .then(res => setMkw(res.data))
                      .catch(err => setMkwError(err?.response?.data?.detail || t('analysis.mkw.error')))
                      .finally(() => setMkwLoading(false));
                  }}
                  disabled={mkwLoading || !selectedId}
                  className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs px-3 py-1.5 rounded-lg transition">
                  {mkwLoading ? t('analysis.calculating') : `▶ ${t('analysis.mkw.optimize')}`}
                </button>
              </div>
            </div>
            <p className="text-gray-500 text-xs mt-2">{t('analysis.mkw.subtitle')}</p>
          </div>

          <div className="p-6">
            {mkwLoading && (
              <div className="flex items-center gap-3 text-gray-500 text-sm py-8 justify-center">
                <div className="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                {t('analysis.mkw.calculating')}
              </div>
            )}
            {mkwError && <p className="text-red-400 text-sm">{mkwError}</p>}

            {mkw && !mkwLoading && (
              <>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
                  <div className="bg-gray-800 rounded-xl p-4 border-l-4 border-gray-500">
                    <p className="text-gray-400 text-xs mb-2 font-medium">📍 {t('analysis.mkw.current')}</p>
                    <p className="text-white text-sm">Return: <span className="font-semibold">{mkw.current_portfolio.return?.toFixed(2)}%</span></p>
                    <p className="text-white text-sm">Vol: <span className="font-semibold">{mkw.current_portfolio.volatility?.toFixed(2)}%</span></p>
                    <p className="text-blue-400 text-sm">Sharpe: <span className="font-semibold">{mkw.current_portfolio.sharpe?.toFixed(3)}</span></p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4 border-l-4 border-yellow-500">
                    <p className="text-yellow-400 text-xs mb-2 font-medium">⭐ {t('analysis.mkw.maxSharpe')}</p>
                    <p className="text-white text-sm">Return: <span className="font-semibold">{mkw.max_sharpe_portfolio.return?.toFixed(2)}%</span></p>
                    <p className="text-white text-sm">Vol: <span className="font-semibold">{mkw.max_sharpe_portfolio.volatility?.toFixed(2)}%</span></p>
                    <p className="text-yellow-400 text-sm">Sharpe: <span className="font-semibold">{mkw.max_sharpe_portfolio.sharpe?.toFixed(3)}</span></p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4 border-l-4 border-emerald-500">
                    <p className="text-emerald-400 text-xs mb-2 font-medium">🛡 {t('analysis.mkw.minVol')}</p>
                    <p className="text-white text-sm">Return: <span className="font-semibold">{mkw.min_vol_portfolio.return?.toFixed(2)}%</span></p>
                    <p className="text-white text-sm">Vol: <span className="font-semibold">{mkw.min_vol_portfolio.volatility?.toFixed(2)}%</span></p>
                    <p className="text-emerald-400 text-sm">Sharpe: <span className="font-semibold">{mkw.min_vol_portfolio.sharpe?.toFixed(3)}</span></p>
                  </div>
                </div>

                <div className="mb-6">
                  <h3 className="text-sm font-medium text-gray-300 mb-3">{t('analysis.mkw.riskReturn')}</h3>
                  <ResponsiveContainer width="100%" height={320}>
                    <ScatterChart margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                      <XAxis dataKey="volatility" type="number" domain={['auto', 'auto']}
                        tick={{ fill: '#6b7280', fontSize: 11 }}
                        tickFormatter={(v) => `${v.toFixed(1)}%`}
                        label={{ value: t('analysis.mkw.volAxis'), position: 'insideBottom', offset: -10, fill: '#6b7280', fontSize: 11 }} />
                      <YAxis dataKey="return" type="number" domain={['auto', 'auto']}
                        tick={{ fill: '#6b7280', fontSize: 11 }}
                        tickFormatter={(v) => `${v.toFixed(1)}%`}
                        label={{ value: t('analysis.mkw.retAxis'), angle: -90, position: 'insideLeft', fill: '#6b7280', fontSize: 11 }} />
                      <Tooltip content={<ScatterTooltip volLabel={t('analysis.volatility')} />} />

                      <Scatter data={mkwScatter} fill="#3b82f6" opacity={0.35}
                        shape={(props) => {
                          const color = getScatterColor(props.payload?.sharpe);
                          return <circle cx={props.cx} cy={props.cy} r={3} fill={color} opacity={0.4} />;
                        }}
                      />
                      <Scatter data={[mkw.current_portfolio]} fill="#6b7280"
                        shape={(props) => (
                          <g>
                            <circle cx={props.cx} cy={props.cy} r={8} fill="#6b7280" opacity={0.9} />
                            <text x={props.cx + 12} y={props.cy + 4} fill="#9ca3af" fontSize={10}>{t('analysis.mkw.currentLabel')}</text>
                          </g>
                        )}
                      />
                      <Scatter data={[mkw.max_sharpe_portfolio]} fill="#eab308"
                        shape={(props) => (
                          <g>
                            <circle cx={props.cx} cy={props.cy} r={10} fill="#eab308" opacity={0.9} />
                            <text x={props.cx} y={props.cy + 4} textAnchor="middle" fill="black" fontSize={10} fontWeight="bold">★</text>
                            <text x={props.cx + 14} y={props.cy + 4} fill="#eab308" fontSize={10}>{t('analysis.mkw.maxSharpeLabel')}</text>
                          </g>
                        )}
                      />
                      <Scatter data={[mkw.min_vol_portfolio]} fill="#10b981"
                        shape={(props) => (
                          <g>
                            <circle cx={props.cx} cy={props.cy} r={10} fill="#10b981" opacity={0.9} />
                            <text x={props.cx} y={props.cy + 4} textAnchor="middle" fill="white" fontSize={10} fontWeight="bold">▼</text>
                            <text x={props.cx + 14} y={props.cy + 4} fill="#10b981" fontSize={10}>{t('analysis.mkw.minVolLabel')}</text>
                          </g>
                        )}
                      />
                    </ScatterChart>
                  </ResponsiveContainer>

                  <div className="flex flex-wrap gap-4 mt-2 text-xs text-gray-500 justify-center">
                    {[
                      { color: '#10b981', key: 'sharpeExcellent' },
                      { color: '#3b82f6', key: 'sharpeGood' },
                      { color: '#f59e0b', key: 'sharpeAcceptable' },
                      { color: '#ef4444', key: 'sharpePoor' },
                    ].map(({ color, key }) => (
                      <span key={key} className="flex items-center gap-1">
                        <span className="w-2 h-2 rounded-full inline-block" style={{ backgroundColor: color }} />
                        {t(`analysis.mkw.${key}`)}
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-sm font-medium text-gray-300 mb-4">{t('analysis.mkw.weightsTitle')}</h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                    <WeightsTable label={`📍 ${t('analysis.mkw.current')}`}   weights={mkw.current_portfolio.weights}    color="text-gray-400"    tickers={mkw.tickers} />
                    <WeightsTable label={`⭐ ${t('analysis.mkw.maxSharpe')}`} weights={mkw.max_sharpe_portfolio.weights} color="text-yellow-400"  tickers={mkw.tickers} />
                    <WeightsTable label={`🛡 ${t('analysis.mkw.minVol')}`}    weights={mkw.min_vol_portfolio.weights}    color="text-emerald-400" tickers={mkw.tickers} />
                  </div>
                  <p className="text-gray-600 text-xs mt-4">{t('analysis.mkw.disclaimer')}</p>
                </div>
              </>
            )}
          </div>
        </div>

      </div>
    </div>
  );
}