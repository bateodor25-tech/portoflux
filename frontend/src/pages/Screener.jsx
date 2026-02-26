import { useState, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar.jsx';
import { screenerService, stockService } from '../services/api.js';
import { useTranslation } from '../context/LanguageContext.jsx';

// ─── HELPERS ─────────────────────────────────────────────────
const fmt = (v, dec = 2) => v != null ? Number(v).toFixed(dec) : '—';
const fmtPct = (v) => v != null ? `${Number(v).toFixed(1)}%` : '—';
const fmtCap = (v) => {
  if (v == null) return '—';
  if (v >= 1000000) return `$${(v / 1000000).toFixed(1)}T`;
  if (v >= 1000)    return `$${(v / 1000).toFixed(1)}B`;
  return `$${v.toFixed(0)}M`;
};

const BADGE_COLORS = {
  'Strong Buy': 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  'Bullish':    'bg-green-500/20 text-green-400 border-green-500/30',
  'Neutral':    'bg-gray-500/20 text-gray-400 border-gray-500/30',
  'Bearish':    'bg-orange-500/20 text-orange-400 border-orange-500/30',
  'Avoid':      'bg-red-500/20 text-red-400 border-red-500/30',
};

function SortIcon({ col, sortCol, sortDir }) {
  if (sortCol !== col) return <span className="text-gray-700 ml-1">↕</span>;
  return <span className="text-blue-400 ml-1">{sortDir === 'asc' ? '↑' : '↓'}</span>;
}

function FilterRange({ label, min, max, onMin, onMax, placeholder = ['Min', 'Max'] }) {
  return (
    <div>
      <label className="text-gray-400 text-xs block mb-1.5">{label}</label>
      <div className="flex gap-2">
        <input type="number" value={min} onChange={e => onMin(e.target.value)} placeholder={placeholder[0]}
          className="w-full bg-gray-800 border border-gray-700 rounded-lg px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
        <input type="number" value={max} onChange={e => onMax(e.target.value)} placeholder={placeholder[1]}
          className="w-full bg-gray-800 border border-gray-700 rounded-lg px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
      </div>
    </div>
  );
}

// ─── FLUX SCORE CELL ─────────────────────────────────────────
function FluxCell({ ticker, fluxScores, loadingFlux, onCalculate }) {
  const score = fluxScores[ticker];
  const loading = loadingFlux[ticker];

  if (loading) {
    return (
      <div className="flex items-center gap-1.5">
        <div className="w-3 h-3 border border-purple-500 border-t-transparent rounded-full animate-spin" />
        <span className="text-gray-500 text-xs">...</span>
      </div>
    );
  }

  if (score) {
    const badgeClass = BADGE_COLORS[score.badge?.label] ?? BADGE_COLORS['Neutral'];
    return (
      <div className="flex items-center gap-2">
        <span className="text-white font-semibold text-sm">{score.flux_score?.toFixed(0)}</span>
        <span className={`text-xs px-1.5 py-0.5 rounded border ${badgeClass}`}>
          {score.badge?.label}
        </span>
      </div>
    );
  }

  return (
    <button
      onClick={(e) => { e.stopPropagation(); onCalculate(ticker); }}
      className="text-xs text-purple-400 hover:text-purple-300 border border-purple-500/30 hover:border-purple-400/50 px-2 py-1 rounded-lg transition whitespace-nowrap">
      Calculeaza
    </button>
  );
}

// ─── MAIN COMPONENT ──────────────────────────────────────────
export default function Screener() {
  const navigate = useNavigate();
  const { t } = useTranslation();

  const [stocks, setStocks]         = useState([]);
  const [loading, setLoading]       = useState(true);
  const [error, setError]           = useState('');
  const [cached, setCached]         = useState(false);
  const [lastUpdate, setLastUpdate] = useState(null);

  const [sectors, setSectors]       = useState([]);

  // Flux scores on-demand
  const [fluxScores, setFluxScores] = useState({});
  const [loadingFlux, setLoadingFlux] = useState({});

  // Sort
  const [sortCol, setSortCol]       = useState('market_cap');
  const [sortDir, setSortDir]       = useState('desc');

  // Filters
  const [filterSector, setFilterSector]         = useState('');
  const [filterPeMin, setFilterPeMin]           = useState('');
  const [filterPeMax, setFilterPeMax]           = useState('');
  const [filterPbMin, setFilterPbMin]           = useState('');
  const [filterPbMax, setFilterPbMax]           = useState('');
  const [filterCapMin, setFilterCapMin]         = useState('');
  const [filterCapMax, setFilterCapMax]         = useState('');
  const [filterRevGrowthMin, setFilterRevGrowthMin] = useState('');
  const [filterRevGrowthMax, setFilterRevGrowthMax] = useState('');
  const [filterPegMin, setFilterPegMin]         = useState('');
  const [filterPegMax, setFilterPegMax]         = useState('');
  const [filterGrahamMin, setFilterGrahamMin]   = useState('');
  const [filterGrahamMax, setFilterGrahamMax]   = useState('');
  const [filterDivYield, setFilterDivYield]     = useState('');
  const [searchQuery, setSearchQuery]           = useState('');

  // Load stocks
  useEffect(() => {
    setLoading(true);
    screenerService.getStocks()
      .then(res => {
        setStocks(res.data.stocks);
        setCached(res.data.cached);
        setLastUpdate(new Date());
        const uniqueSectors = [...new Set(res.data.stocks.map(s => s.sector).filter(Boolean))].sort();
        setSectors(uniqueSectors);
      })
      .catch(() => setError('Eroare la incarcarea datelor. Incearca din nou.'))
      .finally(() => setLoading(false));
  }, []);

  const handleRefresh = () => {
    setLoading(true);
    screenerService.getStocks(true)
      .then(res => {
        setStocks(res.data.stocks);
        setCached(false);
        setLastUpdate(new Date());
        const uniqueSectors = [...new Set(res.data.stocks.map(s => s.sector).filter(Boolean))].sort();
        setSectors(uniqueSectors);
      })
      .catch(() => setError('Eroare la reincarcarea datelor.'))
      .finally(() => setLoading(false));
  };

  const calculateFlux = useCallback(async (ticker) => {
    setLoadingFlux(prev => ({ ...prev, [ticker]: true }));
    try {
      const res = await stockService.getFluxScore(ticker);
      setFluxScores(prev => ({ ...prev, [ticker]: res.data }));
    } catch {
      setFluxScores(prev => ({ ...prev, [ticker]: { error: true } }));
    } finally {
      setLoadingFlux(prev => ({ ...prev, [ticker]: false }));
    }
  }, []);

  const handleSort = (col) => {
    if (sortCol === col) setSortDir(d => d === 'asc' ? 'desc' : 'asc');
    else { setSortCol(col); setSortDir('desc'); }
  };

  const resetFilters = () => {
    setFilterSector(''); setFilterPeMin(''); setFilterPeMax('');
    setFilterPbMin(''); setFilterPbMax(''); setFilterCapMin(''); setFilterCapMax('');
    setFilterRevGrowthMin(''); setFilterRevGrowthMax(''); setFilterPegMin(''); setFilterPegMax('');
    setFilterGrahamMin(''); setFilterGrahamMax(''); setFilterDivYield(''); setSearchQuery('');
  };

  const inRange = (val, min, max) => {
    if (val == null) return false;
    if (min !== '' && val < Number(min)) return false;
    if (max !== '' && val > Number(max)) return false;
    return true;
  };
  const passRange = (val, min, max) => {
    if (min === '' && max === '') return true;
    return inRange(val, min, max);
  };

  const filtered = useMemo(() => {
    return stocks.filter(s => {
      if (searchQuery && !s.ticker.includes(searchQuery.toUpperCase()) &&
          !s.name?.toLowerCase().includes(searchQuery.toLowerCase())) return false;
      if (filterSector && s.sector !== filterSector) return false;
      if (!passRange(s.pe, filterPeMin, filterPeMax)) return false;
      if (!passRange(s.pb, filterPbMin, filterPbMax)) return false;
      if (!passRange(s.market_cap, filterCapMin !== '' ? filterCapMin * 1000 : '', filterCapMax !== '' ? filterCapMax * 1000 : '')) return false;
      if (!passRange(s.rev_growth, filterRevGrowthMin, filterRevGrowthMax)) return false;
      if (!passRange(s.peg, filterPegMin, filterPegMax)) return false;
      if (!passRange(s.graham_upside, filterGrahamMin, filterGrahamMax)) return false;
      if (filterDivYield && !(s.div_yield > 0)) return false;
      return true;
    });
  }, [stocks, searchQuery, filterSector, filterPeMin, filterPeMax, filterPbMin, filterPbMax,
      filterCapMin, filterCapMax, filterRevGrowthMin, filterRevGrowthMax,
      filterPegMin, filterPegMax, filterGrahamMin, filterGrahamMax, filterDivYield]);

  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      const av = a[sortCol], bv = b[sortCol];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return sortDir === 'asc' ? av - bv : bv - av;
    });
  }, [filtered, sortCol, sortDir]);

  const activeFilters = [
    filterSector, filterPeMin, filterPeMax, filterPbMin, filterPbMax,
    filterCapMin, filterCapMax, filterRevGrowthMin, filterRevGrowthMax,
    filterPegMin, filterPegMax, filterGrahamMin, filterGrahamMax, filterDivYield
  ].filter(Boolean).length;

  const THCol = ({ col, label, className = '' }) => (
    <th
      className={`px-3 py-3 text-left text-xs font-medium text-gray-400 uppercase tracking-wider cursor-pointer hover:text-white select-none whitespace-nowrap ${className}`}
      onClick={() => handleSort(col)}>
      {label}<SortIcon col={col} sortCol={sortCol} sortDir={sortDir} />
    </th>
  );

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-screen-2xl mx-auto px-6 py-8">

        {/* Header */}
        <div className="flex items-center justify-between mb-6 flex-wrap gap-3">
          <div>
            <h1 className="text-2xl font-bold text-white">Stock Screener</h1>
            <p className="text-gray-500 text-sm mt-0.5">
              S&P 500 · {stocks.length} stocuri
              {cached && lastUpdate && (
                <span className="text-yellow-600 ml-2">
                  · Cache {lastUpdate.toLocaleTimeString('ro-RO', { hour: '2-digit', minute: '2-digit' })}
                </span>
              )}
            </p>
          </div>
          <button
            onClick={handleRefresh}
            disabled={loading}
            className="bg-gray-800 hover:bg-gray-700 border border-gray-700 text-gray-300 text-sm px-4 py-2 rounded-lg transition disabled:opacity-50 flex items-center gap-2">
            {loading ? <div className="w-3.5 h-3.5 border border-gray-400 border-t-transparent rounded-full animate-spin" /> : '↺'}
            Actualizeaza date
          </button>
        </div>

        <div className="flex gap-6">

          {/* ── FILTER PANEL ───────────────────────────── */}
          <div className="w-64 shrink-0">
            <div className="bg-gray-900 rounded-2xl border border-gray-800 p-4 sticky top-6">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-white">Filtre</h2>
                {activeFilters > 0 && (
                  <button onClick={resetFilters}
                    className="text-xs text-red-400 hover:text-red-300 flex items-center gap-1">
                    ✕ Reset ({activeFilters})
                  </button>
                )}
              </div>

              <div className="space-y-4">
                {/* Cautare */}
                <div>
                  <label className="text-gray-400 text-xs block mb-1.5">Cauta ticker / companie</label>
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={e => setSearchQuery(e.target.value)}
                    placeholder="AAPL, Apple..."
                    className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500"
                  />
                </div>

                {/* Sector */}
                <div>
                  <label className="text-gray-400 text-xs block mb-1.5">Sector</label>
                  <select value={filterSector} onChange={e => setFilterSector(e.target.value)}
                    className="w-full bg-gray-800 border border-gray-700 rounded-lg px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500">
                    <option value="">Toate sectoarele</option>
                    {sectors.map(s => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>

                {/* Market Cap */}
                <div>
                  <label className="text-gray-400 text-xs block mb-1.5">Market Cap ($B)</label>
                  <div className="flex gap-2">
                    <input type="number" value={filterCapMin} onChange={e => setFilterCapMin(e.target.value)} placeholder="Min"
                      className="w-full bg-gray-800 border border-gray-700 rounded-lg px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
                    <input type="number" value={filterCapMax} onChange={e => setFilterCapMax(e.target.value)} placeholder="Max"
                      className="w-full bg-gray-800 border border-gray-700 rounded-lg px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
                  </div>
                </div>

                <FilterRange label="P/E Ratio" min={filterPeMin} max={filterPeMax}
                  onMin={setFilterPeMin} onMax={setFilterPeMax} />

                <FilterRange label="P/B Ratio" min={filterPbMin} max={filterPbMax}
                  onMin={setFilterPbMin} onMax={setFilterPbMax} />

                <FilterRange label="Revenue Growth (%)" min={filterRevGrowthMin} max={filterRevGrowthMax}
                  onMin={setFilterRevGrowthMin} onMax={setFilterRevGrowthMax} />

                <FilterRange label="PEG Ratio" min={filterPegMin} max={filterPegMax}
                  onMin={setFilterPegMin} onMax={setFilterPegMax} />

                <FilterRange label="Graham Upside (%)" min={filterGrahamMin} max={filterGrahamMax}
                  onMin={setFilterGrahamMin} onMax={setFilterGrahamMax}
                  placeholder={['Min %', 'Max %']} />

                {/* Dividend filter */}
                <div>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" checked={filterDivYield === '1'} onChange={e => setFilterDivYield(e.target.checked ? '1' : '')}
                      className="w-3.5 h-3.5 accent-blue-500" />
                    <span className="text-gray-400 text-xs">Doar cu dividende</span>
                  </label>
                </div>
              </div>

              {/* Results count */}
              <div className="mt-4 pt-4 border-t border-gray-800">
                <p className="text-gray-500 text-xs">
                  <span className="text-white font-semibold">{sorted.length}</span> rezultate
                  {activeFilters > 0 && <span className="text-gray-600"> din {stocks.length}</span>}
                </p>
              </div>
            </div>
          </div>

          {/* ── TABLE ─────────────────────────────────── */}
          <div className="flex-1 min-w-0">
            {loading && (
              <div className="bg-gray-900 rounded-2xl border border-gray-800 p-12 flex flex-col items-center justify-center gap-4">
                <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                <p className="text-gray-400 text-sm">Se incarca datele pentru {SP500_TICKERS_COUNT} stocuri...</p>
                <p className="text-gray-600 text-xs">Prima incarcare dureaza 30-60s</p>
              </div>
            )}

            {error && <p className="text-red-400 bg-red-500/10 rounded-xl p-4 border border-red-500/20">{error}</p>}

            {!loading && !error && (
              <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead className="bg-gray-800/50 border-b border-gray-800">
                      <tr>
                        <th className="px-3 py-3 text-left text-xs font-medium text-gray-400 uppercase tracking-wider sticky left-0 bg-gray-800/80 backdrop-blur z-10 whitespace-nowrap">
                          Ticker
                        </th>
                        <THCol col="price"         label="Pret" />
                        <THCol col="market_cap"    label="Mkt Cap" />
                        <THCol col="pe"            label="P/E" />
                        <THCol col="pb"            label="P/B" />
                        <THCol col="peg"           label="PEG" />
                        <THCol col="rev_growth"    label="Rev Growth" />
                        <THCol col="eps_growth5"   label="EPS G5Y" />
                        <THCol col="div_yield"     label="Div Yield" />
                        <THCol col="graham_upside" label="Graham Upside" />
                        <th className="px-3 py-3 text-left text-xs font-medium text-purple-400 uppercase tracking-wider whitespace-nowrap">
                          Flux Score
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-800">
                      {sorted.length === 0 ? (
                        <tr>
                          <td colSpan={10} className="px-4 py-12 text-center text-gray-500">
                            Niciun rezultat pentru filtrele selectate.
                          </td>
                        </tr>
                      ) : sorted.map((s) => (
                        <tr
                          key={s.ticker}
                          onClick={() => navigate(`/stock/${s.ticker}`)}
                          className="hover:bg-gray-800/50 cursor-pointer transition group">
                          {/* Ticker + Name */}
                          <td className="px-3 py-3 sticky left-0 bg-gray-900 group-hover:bg-gray-800/50 transition z-10">
                            <div>
                              <p className="text-white font-semibold text-sm">{s.ticker}</p>
                              <p className="text-gray-500 text-xs truncate max-w-[120px]">{s.name}</p>
                              <p className="text-blue-400/70 text-xs">{s.sector}</p>
                            </div>
                          </td>
                          <td className="px-3 py-3 text-white font-medium text-sm whitespace-nowrap">${fmt(s.price)}</td>
                          <td className="px-3 py-3 text-gray-300 text-sm whitespace-nowrap">{fmtCap(s.market_cap)}</td>
                          <td className="px-3 py-3 text-sm whitespace-nowrap">
                            <span className={s.pe != null && s.pe < 20 ? 'text-green-400' : s.pe != null && s.pe > 40 ? 'text-red-400' : 'text-gray-300'}>
                              {fmt(s.pe)}
                            </span>
                          </td>
                          <td className="px-3 py-3 text-sm whitespace-nowrap">
                            <span className={s.pb != null && s.pb < 3 ? 'text-green-400' : s.pb != null && s.pb > 10 ? 'text-red-400' : 'text-gray-300'}>
                              {fmt(s.pb)}
                            </span>
                          </td>
                          <td className="px-3 py-3 text-sm whitespace-nowrap">
                            <span className={s.peg != null && s.peg < 1 ? 'text-green-400' : s.peg != null && s.peg > 2 ? 'text-red-400' : 'text-gray-300'}>
                              {fmt(s.peg)}
                            </span>
                          </td>
                          <td className="px-3 py-3 text-sm whitespace-nowrap">
                            <span className={s.rev_growth != null && s.rev_growth > 10 ? 'text-green-400' : s.rev_growth != null && s.rev_growth < 0 ? 'text-red-400' : 'text-gray-300'}>
                              {fmtPct(s.rev_growth)}
                            </span>
                          </td>
                          <td className="px-3 py-3 text-sm whitespace-nowrap">
                            <span className={s.eps_growth5 != null && s.eps_growth5 > 10 ? 'text-green-400' : s.eps_growth5 != null && s.eps_growth5 < 0 ? 'text-red-400' : 'text-gray-300'}>
                              {fmtPct(s.eps_growth5)}
                            </span>
                          </td>
                          <td className="px-3 py-3 text-gray-300 text-sm whitespace-nowrap">
                            {s.div_yield ? `${fmt(s.div_yield)}%` : '—'}
                          </td>
                          <td className="px-3 py-3 text-sm whitespace-nowrap">
                            {s.graham_upside != null ? (
                              <div>
                                <span className={s.graham_upside > 20 ? 'text-green-400 font-semibold' : s.graham_upside > 0 ? 'text-green-300' : 'text-red-400'}>
                                  {s.graham_upside > 0 ? '+' : ''}{fmt(s.graham_upside)}%
                                </span>
                                <p className="text-gray-600 text-xs">IV: ${fmt(s.graham_iv)}</p>
                              </div>
                            ) : <span className="text-gray-600">—</span>}
                          </td>
                          <td className="px-3 py-3" onClick={e => e.stopPropagation()}>
                            <FluxCell
                              ticker={s.ticker}
                              fluxScores={fluxScores}
                              loadingFlux={loadingFlux}
                              onCalculate={calculateFlux}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// Used for display only
const SP500_TICKERS_COUNT = 200;