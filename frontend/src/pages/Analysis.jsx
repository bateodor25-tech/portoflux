import { useState, useEffect } from 'react';
import { useTranslation } from '../context/LanguageContext.jsx';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis,
  Tooltip, CartesianGrid, PieChart, Pie, Cell, Legend
} from 'recharts';
import Navbar from '../components/Navbar.jsx';
import { portfolioService, analysisService } from '../services/api.js';

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316'];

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

function EvoTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs">
      <p className="text-gray-400 mb-1">{label}</p>
      <p className="text-white font-semibold">{(payload[0]?.value * 100 - 100).toFixed(2)}% return</p>
    </div>
  );
}

function CorrelationMatrix({ data, tickers }) {
  const { t } = useTranslation();
  if (!data || tickers.length < 2) return null;
  const getColor = (val) => {
    if (val >= 0.7) return 'bg-red-500/60';
    if (val >= 0.4) return 'bg-orange-500/40';
    if (val >= 0) return 'bg-blue-500/30';
    return 'bg-green-500/30';
  };
  return (
    <div className="overflow-x-auto">
      <table className="text-xs">
        <thead>
          <tr>
            <th className="w-16"></th>
            {tickers.map(t => <th key={t} className="text-gray-400 font-medium px-2 py-1 text-center w-16">{t}</th>)}
          </tr>
        </thead>
        <tbody>
          {tickers.map(t1 => (
            <tr key={t1}>
              <td className="text-gray-400 font-medium pr-2 py-1">{t1}</td>
              {tickers.map(t2 => {
                const cell = data.find(d => d.ticker1 === t1 && d.ticker2 === t2);
                const val = cell?.correlation ?? 1;
                return (
                  <td key={t2} className={`text-center py-1 px-2 rounded ${getColor(val)}`}>
                    <span className="text-white">{val?.toFixed(2)}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex gap-4 mt-3 text-xs text-gray-500">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-500/60 inline-block"></span> {t('analysis.highCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-orange-500/40 inline-block"></span> {t('analysis.medCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-blue-500/30 inline-block"></span> {t('analysis.lowCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500/30 inline-block"></span> {t('analysis.negCorr')}</span>
      </div>
    </div>
  );
}

export default function Analysis() {
  const { t } = useTranslation();
  const [portfolios, setPortfolios] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    portfolioService.getAll().then(res => {
      setPortfolios(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setLoading(true);
    setError('');
    analysisService.getStatistics(selectedId)
      .then(res => setStats(res.data))
      .catch(() => setError(t('analysis.error')))
      .finally(() => setLoading(false));
  }, [selectedId]);

  const fmt = (val, decimals = 2) => val != null ? Number(val).toFixed(decimals) : 'N/A';

  const sectorData = stats?.sector_allocation?.map(s => ({ name: s.sector, value: s.percentage })) ?? [];
  const weightsData = stats?.weights ? Object.entries(stats.weights).map(([ticker, pct]) => ({ name: ticker, value: pct })) : [];

  const renderCustomLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percent }) => {
    if (percent < 0.05) return null;
    const RADIAN = Math.PI / 180;
    const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
    const x = cx + radius * Math.cos(-midAngle * RADIAN);
    const y = cy + radius * Math.sin(-midAngle * RADIAN);
    return <text x={x} y={y} fill="white" textAnchor="middle" dominantBaseline="central" fontSize={11}>{`${(percent * 100).toFixed(1)}%`}</text>;
  };

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">{t('analysis.title')}</h1>
          <select value={selectedId ?? ''} onChange={(e) => setSelectedId(Number(e.target.value))}
            className="bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white text-sm focus:outline-none focus:border-blue-500">
            {portfolios.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>

        {loading && <p className="text-gray-500">{t('analysis.loading')}</p>}
        {error && <p className="text-red-400">{error}</p>}

        {!loading && !error && stats && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
              <MetricCard label={t('analysis.annualReturn')} value={`${fmt(stats.metrics.annual_return)}%`} interpretation={stats.metrics.annual_return > 0 ? t('analysis.positive') : t('analysis.negative')} positive={stats.metrics.annual_return > 0} />
              <MetricCard label={t('analysis.volatility')} value={`${fmt(stats.metrics.volatility)}%`} interpretation={stats.metrics.volatility < 20 ? t('analysis.low') : stats.metrics.volatility < 35 ? t('analysis.medium') : t('analysis.high')} positive={stats.metrics.volatility < 20} />
              <MetricCard label={t('analysis.sharpe')} value={fmt(stats.metrics.sharpe_ratio)} interpretation={stats.interpretations.sharpe} positive={stats.metrics.sharpe_ratio > 1} />
              <MetricCard label={t('analysis.beta')} value={fmt(stats.metrics.beta)} interpretation={stats.interpretations.beta} positive={null} />
              <MetricCard label={t('analysis.alpha')} value={stats.metrics.alpha != null ? `${fmt(stats.metrics.alpha)}%` : 'N/A'} interpretation={stats.metrics.alpha > 0 ? t('analysis.beatsMarket') : t('analysis.belowMarket')} positive={stats.metrics.alpha > 0} />
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
              <MetricCard label={t('analysis.sortino')} value={fmt(stats.metrics.sortino_ratio)} interpretation={stats.metrics.sortino_ratio > 1 ? t('analysis.good') : t('analysis.acceptable')} positive={stats.metrics.sortino_ratio > 1} />
              <MetricCard label={t('analysis.drawdown')} value={`${fmt(stats.metrics.max_drawdown)}%`} interpretation={stats.interpretations.max_drawdown} positive={Math.abs(stats.metrics.max_drawdown) < 10} />
              <MetricCard label={t('analysis.var')} value={`${fmt(stats.metrics.var_95)}%`} interpretation={stats.interpretations.var_95} positive={null} />
              <MetricCard label={t('analysis.calmar')} value={fmt(stats.metrics.calmar_ratio)} interpretation={stats.metrics.calmar_ratio > 1 ? t('analysis.good') : t('analysis.acceptable')} positive={stats.metrics.calmar_ratio > 1} />
            </div>

            {stats.evolution?.length > 0 && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.evolution')}</h2>
                <ResponsiveContainer width="100%" height={250}>
                  <AreaChart data={stats.evolution}>
                    <defs>
                      <linearGradient id="colorEvo" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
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

            {stats.correlation_matrix?.length > 0 && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.correlation')}</h2>
                <CorrelationMatrix data={stats.correlation_matrix} tickers={stats.tickers} />
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}