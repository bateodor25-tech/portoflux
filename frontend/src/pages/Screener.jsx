import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar.jsx';
import { screenerService, stockService } from '../services/api.js';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';

const ADMIN_EMAIL = 'gimihex@gmail.com';

// ─── ALL AVAILABLE COLUMNS DEFINITION ────────────────────────
const ALL_COLUMNS = [
  { key: 'price',        label: 'Pret',         fmt: (v, row) => {
    if (v == null) return '—';
    const chg = row?._change_pct;
    const chgEl = chg != null ? (
      <span className={`ml-1 text-xs ${chg >= 0 ? 'text-green-400' : 'text-red-400'}`}>
        {chg >= 0 ? '+' : ''}{chg.toFixed(2)}%
      </span>
    ) : null;
    return <span>${Number(v).toFixed(2)}{chgEl}</span>;
  }, sortable: true },
  { key: 'market_cap',   label: 'Mkt Cap',       fmt: fmtCap,                                              sortable: true },
  { key: 'pe',           label: 'P/E',           fmt: v => fmt2(v),   color: v => v < 15 ? 'green' : v > 40 ? 'red' : 'gray', sortable: true },
  { key: 'pb',           label: 'P/B',           fmt: v => fmt2(v),   color: v => v < 2 ? 'green' : v > 8 ? 'red' : 'gray',  sortable: true },
  { key: 'ps',           label: 'P/S',           fmt: v => fmt2(v),   color: v => v < 3 ? 'green' : v > 15 ? 'red' : 'gray', sortable: true },
  { key: 'peg',          label: 'PEG',           fmt: v => fmt2(v),   color: v => v < 1 ? 'green' : v > 2 ? 'red' : 'gray',  sortable: true },
  { key: 'eps',          label: 'EPS',           fmt: v => fmt2(v),   color: v => v > 0 ? 'green' : 'red', sortable: true },
  { key: 'eps_growth1',  label: 'EPS G1Y',       fmt: v => fmtPct(v), color: v => v > 10 ? 'green' : v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'eps_growth5',  label: 'EPS G5Y',       fmt: v => fmtPct(v), color: v => v > 10 ? 'green' : v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'rev_growth',   label: 'Rev Growth',    fmt: v => fmtPct(v), color: v => v > 10 ? 'green' : v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'roe',          label: 'ROE',           fmt: v => fmtPct(v), color: v => v > 15 ? 'green' : v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'roa',          label: 'ROA',           fmt: v => fmtPct(v), color: v => v > 5 ? 'green' : v < 0 ? 'red' : 'gray',  sortable: true },
  { key: 'gross_margin', label: 'Gross Margin',  fmt: v => fmtPct(v), color: v => v > 40 ? 'green' : v < 10 ? 'red' : 'gray', sortable: true },
  { key: 'net_margin',   label: 'Net Margin',    fmt: v => fmtPct(v), color: v => v > 10 ? 'green' : v < 0 ? 'red' : 'gray',  sortable: true },
  { key: 'div_yield',    label: 'Dividend',      fmt: v => v ? `${fmt2(v)}%` : '—', sortable: true },
  { key: 'beta',         label: 'Beta',          fmt: v => fmt2(v),   sortable: true },
  { key: 'debt_equity',  label: 'Debt/Equity',   fmt: v => fmt2(v),   color: v => v < 1 ? 'green' : v > 3 ? 'red' : 'gray',  sortable: true },
  { key: 'current_ratio',label: 'Current Ratio', fmt: v => fmt2(v),   color: v => v > 1.5 ? 'green' : v < 1 ? 'red' : 'gray', sortable: true },
  { key: 'pct_from_high',label: '% vs 52W High', fmt: v => v != null ? `${Number(v).toFixed(1)}%` : '—', color: v => v > -5 ? 'green' : v < -30 ? 'red' : 'gray', sortable: true },
  { key: 'pct_from_low', label: '% vs 52W Low',  fmt: v => v != null ? `+${Number(v).toFixed(1)}%` : '—', sortable: true },
  { key: 'graham_upside',label: 'Graham Upside', fmt: fmtGraham,      sortable: true },
];

const DEFAULT_COLUMNS = ['price', 'market_cap', 'pe', 'rev_growth', 'div_yield', 'graham_upside'];

// ─── FORMAT HELPERS ──────────────────────────────────────────
function fmt2(v)   { return v != null ? Number(v).toFixed(2) : '—'; }
function fmtPct(v) { return v != null ? `${Number(v).toFixed(1)}%` : '—'; }
function fmtCap(v) {
  if (v == null) return '—';
  if (v >= 1000000) return `$${(v / 1000000).toFixed(1)}T`;
  if (v >= 1000)    return `$${(v / 1000).toFixed(1)}B`;
  return `$${Number(v).toFixed(0)}M`;
}
function fmtGraham(v) {
  if (v == null) return '—';
  return (
    <div>
      <span className={v > 20 ? 'text-green-400 font-semibold' : v > 0 ? 'text-green-300' : 'text-red-400'}>
        {v > 0 ? '+' : ''}{Number(v).toFixed(1)}%
      </span>
    </div>
  );
}

const COLOR_CLASS = { green: 'text-green-400', red: 'text-red-400', gray: 'text-gray-300' };

const BADGE_COLORS = {
  'Strong Buy': 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  'Bullish':    'bg-green-500/20 text-green-400 border-green-500/30',
  'Neutral':    'bg-gray-500/20 text-gray-400 border-gray-500/30',
  'Bearish':    'bg-orange-500/20 text-orange-400 border-orange-500/30',
  'Avoid':      'bg-red-500/20 text-red-400 border-red-500/30',
};

// ─── FLUX SCORE CELL ─────────────────────────────────────────
function FluxCell({ ticker, fluxScores, loadingFlux, onCalculate, t }) {
  const score   = fluxScores[ticker];
  const loading = loadingFlux[ticker];
  if (loading) return (
    <div className="flex items-center gap-1.5">
      <div className="w-3 h-3 border border-purple-500 border-t-transparent rounded-full animate-spin" />
      <span className="text-gray-500 text-xs">...</span>
    </div>
  );
  if (score?.flux_score != null) {
    const cls = BADGE_COLORS[score.badge?.label] ?? BADGE_COLORS['Neutral'];
    return (
      <div className="flex items-center gap-1.5">
        <span className="text-white font-semibold text-sm">{score.flux_score.toFixed(0)}</span>
        <span className={`text-xs px-1.5 py-0.5 rounded border ${cls}`}>{score.badge?.label}</span>
      </div>
    );
  }
  return (
    <button onClick={e => { e.stopPropagation(); onCalculate(ticker); }}
      className="text-xs text-purple-400 hover:text-purple-300 border border-purple-500/30 hover:border-purple-400/50 px-2 py-1 rounded-lg transition whitespace-nowrap">
      {t('screener.calculate')}
    </button>
  );
}

// ─── COLUMN PICKER MODAL ─────────────────────────────────────
function ColumnPicker({ visible, activeKeys, onToggle, onClose, t }) {
  if (!visible) return null;
  const groups = [
    { label: t('screener.colGroups.priceSize'), keys: ['price', 'market_cap', 'beta', 'pct_from_high', 'pct_from_low'] },
    { label: t('screener.colGroups.value'), keys: ['pe', 'pb', 'ps', 'peg', 'ev_ebitda', 'eps', 'graham_upside'] },
    { label: t('screener.colGroups.growth'), keys: ['rev_growth', 'eps_growth1', 'eps_growth5'] },
    { label: t('screener.colGroups.profitability'), keys: ['roe', 'roa', 'roic', 'gross_margin', 'net_margin', 'ebitda_margin'] },
    { label: t('screener.colGroups.financial'), keys: ['debt_equity', 'current_ratio', 'interest_cover', 'div_yield'] },
  ];
  return (
    <div className="absolute right-0 top-12 z-50 bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl p-4 w-72">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-white text-sm font-semibold">Coloane vizibile</h3>
        <button onClick={onClose} className="text-gray-500 hover:text-white text-lg leading-none">×</button>
      </div>
      <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
        {groups.map(g => (
          <div key={g.label}>
            <p className="text-gray-600 text-xs uppercase tracking-wider mb-1.5">{g.label}</p>
            <div className="space-y-1">
              {g.keys.map(k => {
                const col = ALL_COLUMNS.find(c => c.key === k);
                if (!col) return null;
                const active = activeKeys.includes(k);
                return (
                  <label key={k} className="flex items-center gap-2 cursor-pointer group">
                    <input type="checkbox" checked={active} onChange={() => onToggle(k)}
                      className="w-3.5 h-3.5 accent-blue-500" />
                    <span className={`text-xs ${active ? 'text-white' : 'text-gray-500'} group-hover:text-gray-300`}>
                      {col.label}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <p className="text-gray-600 text-xs mt-3 pt-3 border-t border-gray-800">
        {activeKeys.length} coloane active
      </p>
    </div>
  );
}

// ─── SAVE SCREENER MODAL ─────────────────────────────────────
function SaveModal({ visible, onSave, onClose, t }) {
  const [name, setName] = useState('');
  if (!visible) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl p-6 w-80">
        <h3 className="text-white font-semibold mb-4">{t('screener.saveModalTitle')}</h3>
        <input
          autoFocus
          value={name}
          onChange={e => setName(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && name.trim() && onSave(name.trim())}
          placeholder={t('screener.saveModalPlaceholder')}
          className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 mb-4"
        />
        <div className="flex gap-2">
          <button onClick={() => name.trim() && onSave(name.trim())}
            disabled={!name.trim()}
            className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm py-2 rounded-lg transition">
            Salveaza
          </button>
          <button onClick={onClose}
            className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 text-sm py-2 rounded-lg transition">
            Anuleaza
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── FILTER RANGE INPUT ──────────────────────────────────────
function FilterRange({ label, min, max, onMin, onMax }) {
  return (
    <div>
      <label className="text-gray-400 text-xs block mb-1">{label}</label>
      <div className="flex gap-1">
        <input type="number" value={min} onChange={e => onMin(e.target.value)} placeholder="Min"
          className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
        <input type="number" value={max} onChange={e => onMax(e.target.value)} placeholder="Max"
          className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
      </div>
    </div>
  );
}

// ─── ADMIN REFRESH BUTTON ────────────────────────────────────
function AdminRefreshButton({ onRefresh, refreshing, dbCount, elapsed }) {
  const [toast, setToast] = useState('');

  const handleClick = async () => {
    if (refreshing) return;
    try {
      await onRefresh();
      setToast('Refresh pornit!');
      setTimeout(() => setToast(''), 3000);
    } catch {
      setToast('Eroare la refresh.');
      setTimeout(() => setToast(''), 3000);
    }
  };

  return (
    <div className="relative">
      <button
        onClick={handleClick}
        disabled={refreshing}
        className={`flex items-center gap-2 text-sm px-3 py-2 rounded-lg border transition ${
          refreshing
            ? 'bg-orange-500/10 border-orange-500/30 text-orange-400 cursor-not-allowed'
            : 'bg-red-500/10 border-red-500/30 text-red-400 hover:bg-red-500/20 hover:border-red-400/50'
        }`}
        title="Admin only — Force refresh date SimFin"
      >
        {refreshing ? (
          <>
            <div className="w-3.5 h-3.5 border border-orange-400 border-t-transparent rounded-full animate-spin" />
            <span>
              Sync... {dbCount > 0 ? `${dbCount.toLocaleString()} companii` : ''}
              {elapsed ? ` · ${Math.floor(elapsed / 60)}m${elapsed % 60}s` : ''}
            </span>
          </>
        ) : (
          <>
            <span>⚡</span>
            <span>Force Refresh</span>
          </>
        )}
      </button>
      {toast && (
        <div className="absolute top-11 right-0 bg-gray-800 border border-gray-700 text-white text-xs px-3 py-1.5 rounded-lg shadow-xl whitespace-nowrap z-50">
          {toast}
        </div>
      )}
    </div>
  );
}

// ─── MAIN COMPONENT ──────────────────────────────────────────
const FILTERS_INITIAL = {
  search: '', sector: '',
  peMin: '', peMax: '', pbMin: '', pbMax: '', psMin: '', psMax: '',
  pegMin: '', pegMax: '', capMin: '', capMax: '',
  revMin: '', revMax: '', epsG5Min: '', epsG5Max: '',
  roeMin: '', roeMax: '', roaMin: '', roaMax: '',
  netMarginMin: '', netMarginMax: '', grossMarginMin: '', grossMarginMax: '',
  betaMin: '', betaMax: '', deMin: '', deMax: '',
  grahamMin: '', grahamMax: '',
  onlyDiv: false, onlyPositiveEps: false, onlyUnderGraham: false,
};

export default function Screener() {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { user } = useAuth();

  const isAdmin = user?.email === ADMIN_EMAIL;

  const [stocks, setStocks]         = useState([]);
  const [loading, setLoading]       = useState(true);
  const [error, setError]           = useState('');
  const [cached, setCached]         = useState(false);
  const [lastUpdate, setLastUpdate] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [dbCount, setDbCount]       = useState(0);
  const [elapsed, setElapsed]       = useState(null);
  const [isStale, setIsStale]       = useState(false);
  const [updatedAt, setUpdatedAt]   = useState(null);
  const [sectors, setSectors]       = useState([]);

  // Columns
  const [activeColumns, setActiveColumns] = useState(() => {
    try { return JSON.parse(localStorage.getItem('screener_cols')) || DEFAULT_COLUMNS; }
    catch { return DEFAULT_COLUMNS; }
  });
  const [showColPicker, setShowColPicker] = useState(false);

  // Saved screeners
  const [savedScreeners, setSavedScreeners] = useState([]);
  const [showSaveModal, setShowSaveModal]   = useState(false);
  const [showSavedList, setShowSavedList]   = useState(false);

  // Filters
  const [filters, setFilters] = useState(FILTERS_INITIAL);

  // Sort
  const [sortCol, setSortCol] = useState('market_cap');
  const [sortDir, setSortDir] = useState('desc');

  // Flux scores
  const [fluxScores, setFluxScores]   = useState({});
  const [loadingFlux, setLoadingFlux] = useState({});

  // Live prices
  const [livePrices, setLivePrices] = useState({});

  const pickerRef = useRef(null);

  // ── Poll refresh status ───────────────────────────────────
  useEffect(() => {
    if (!refreshing) return;
    const interval = setInterval(async () => {
      try {
        const res = await screenerService.getRefreshStatus();
        const s = res.data;
        setDbCount(s.companies_in_db || 0);
        setElapsed(s.elapsed_seconds || null);
        if (!s.running && s.companies_in_db > 0) {
          setRefreshing(false);
          setElapsed(null);
          clearInterval(interval);
          // Reload stocks
          screenerService.getStocks().then(r => {
            setStocks(r.data.stocks || []);
            setDbCount(r.data.count || 0);
            setSectors([...new Set((r.data.stocks || []).map(x => x.sector).filter(Boolean))].sort());
            setUpdatedAt(r.data.updated_at);
          });
        }
      } catch {}
    }, 5000);
    return () => clearInterval(interval);
  }, [refreshing]);

  // ── Load data ─────────────────────────────────────────────
  useEffect(() => {
    setLoading(true);
    screenerService.getStocks()
      .then(res => {
        const data = res.data.stocks || [];
        setStocks(data);
        setCached(res.data.cached);
        setLastUpdate(new Date());
        setRefreshing(res.data.refreshing || false);
        setDbCount(res.data.count || 0);
        setIsStale(res.data.is_stale || false);
        setUpdatedAt(res.data.updated_at);
        setSectors([...new Set(data.map(s => s.sector).filter(Boolean))].sort());
      })
      .catch(() => setError('Eroare la incarcare. Incearca din nou.'))
      .finally(() => setLoading(false));

    screenerService.getSaved()
      .then(res => setSavedScreeners(res.data))
      .catch(() => {});
  }, []);

  // ── Persist columns ───────────────────────────────────────
  useEffect(() => {
    localStorage.setItem('screener_cols', JSON.stringify(activeColumns));
  }, [activeColumns]);

  // ── Fetch live prices (Finnhub) ───────────────────────────
  useEffect(() => {
    if (stocks.length === 0) return;
    const tickers = stocks.map(s => s.ticker);
    const BATCH = 50;
    const fetchBatch = async (batch) => {
      try {
        const token = localStorage.getItem('token');
        const res = await fetch(
          `${import.meta.env.VITE_API_URL}/screener/prices-live?tickers=${batch.join(',')}`,
          { headers: { Authorization: `Bearer ${token}` } }
        );
        if (!res.ok) return;
        const data = await res.json();
        setLivePrices(prev => ({ ...prev, ...data.prices }));
      } catch {}
    };
    const batches = [];
    for (let i = 0; i < tickers.length; i += BATCH) batches.push(tickers.slice(i, i + BATCH));
    batches.forEach((b, i) => setTimeout(() => fetchBatch(b), i * 200));
  }, [stocks]);

  // ── Close picker on outside click ────────────────────────
  useEffect(() => {
    const handler = e => {
      if (pickerRef.current && !pickerRef.current.contains(e.target))
        setShowColPicker(false);
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  // ── Handlers ─────────────────────────────────────────────
  const handleRefresh = async () => {
    await screenerService.triggerRefresh();
    setRefreshing(true);
  };

  const toggleColumn = (key) => {
    setActiveColumns(prev =>
      prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]
    );
  };

  const setFilter = (key, val) => setFilters(f => ({ ...f, [key]: val }));
  const resetFilters = () => setFilters(FILTERS_INITIAL);

  const calculateFlux = useCallback(async (ticker) => {
    setLoadingFlux(p => ({ ...p, [ticker]: true }));
    try {
      const res = await stockService.getFluxScore(ticker);
      setFluxScores(p => ({ ...p, [ticker]: res.data }));
    } catch {
      setFluxScores(p => ({ ...p, [ticker]: { error: true } }));
    } finally {
      setLoadingFlux(p => ({ ...p, [ticker]: false }));
    }
  }, []);

  const handleSort = col => {
    if (sortCol === col) setSortDir(d => d === 'asc' ? 'desc' : 'asc');
    else { setSortCol(col); setSortDir('desc'); }
  };

  const handleSaveScreener = async (name) => {
    try {
      await screenerService.saveScreener({ name, filters, columns: activeColumns });
      const res = await screenerService.getSaved();
      setSavedScreeners(res.data);
      setShowSaveModal(false);
    } catch {}
  };

  const handleLoadScreener = (s) => {
    setFilters({ ...FILTERS_INITIAL, ...s.filters });
    setActiveColumns(s.columns.length ? s.columns : DEFAULT_COLUMNS);
    setShowSavedList(false);
  };

  const handleDeleteScreener = async (id) => {
    try {
      await screenerService.deleteScreener(id);
      setSavedScreeners(p => p.filter(s => s.id !== id));
    } catch {}
  };

  // ── Filter logic ──────────────────────────────────────────
  const passRange = (val, min, max) => {
    if (min === '' && max === '') return true;
    if (val == null) return false;
    if (min !== '' && val < Number(min)) return false;
    if (max !== '' && val > Number(max)) return false;
    return true;
  };

  const stocksWithLivePrices = useMemo(() => {
    if (Object.keys(livePrices).length === 0) return stocks;
    return stocks.map(s => {
      const live = livePrices[s.ticker];
      if (!live) return s;
      const price = live.price;
      const pct_from_high = s.week52_high ? Math.round((price / s.week52_high - 1) * 10000) / 100 : s.pct_from_high;
      const pct_from_low  = s.week52_low  ? Math.round((price / s.week52_low  - 1) * 10000) / 100 : s.pct_from_low;
      return { ...s, price, pct_from_high, pct_from_low, _change_pct: live.change_pct };
    });
  }, [stocks, livePrices]);

  const filtered = useMemo(() => {
    const f = filters;
    return stocksWithLivePrices.filter(s => {
      if (f.search) {
        const q = f.search.toUpperCase();
        if (!s.ticker.includes(q) && !s.name?.toLowerCase().includes(f.search.toLowerCase())) return false;
      }
      if (f.sector && s.sector !== f.sector) return false;
      if (!passRange(s.pe, f.peMin, f.peMax)) return false;
      if (!passRange(s.pb, f.pbMin, f.pbMax)) return false;
      if (!passRange(s.ps, f.psMin, f.psMax)) return false;
      if (!passRange(s.peg, f.pegMin, f.pegMax)) return false;
      if (!passRange(s.market_cap, f.capMin !== '' ? f.capMin * 1000 : '', f.capMax !== '' ? f.capMax * 1000 : '')) return false;
      if (!passRange(s.rev_growth, f.revMin, f.revMax)) return false;
      if (!passRange(s.eps_growth5, f.epsG5Min, f.epsG5Max)) return false;
      if (!passRange(s.roe, f.roeMin, f.roeMax)) return false;
      if (!passRange(s.roa, f.roaMin, f.roaMax)) return false;
      if (!passRange(s.net_margin, f.netMarginMin, f.netMarginMax)) return false;
      if (!passRange(s.gross_margin, f.grossMarginMin, f.grossMarginMax)) return false;
      if (!passRange(s.beta, f.betaMin, f.betaMax)) return false;
      if (!passRange(s.debt_equity, f.deMin, f.deMax)) return false;
      if (!passRange(s.graham_upside, f.grahamMin, f.grahamMax)) return false;
      if (f.onlyDiv && !(s.div_yield > 0)) return false;
      if (f.onlyPositiveEps && !(s.eps > 0)) return false;
      if (f.onlyUnderGraham && !(s.graham_upside > 0)) return false;
      return true;
    });
  }, [stocks, filters]);

  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      const av = a[sortCol], bv = b[sortCol];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return sortDir === 'asc' ? av - bv : bv - av;
    });
  }, [filtered, sortCol, sortDir]);

  const activeFiltersCount = Object.entries(filters).filter(([k, v]) => {
    if (typeof v === 'boolean') return v;
    return v !== '' && v !== FILTERS_INITIAL[k];
  }).length;

  const visibleCols = ALL_COLUMNS
    .filter(c => activeColumns.includes(c.key))
    .map(c => ({ ...c, label: t(`screener.colLabels.${c.key}`) || c.label }));

  const SortTH = ({ col, label, className = '' }) => (
    <th className={`px-3 py-3 text-left text-xs font-medium text-gray-400 uppercase tracking-wider cursor-pointer hover:text-white select-none whitespace-nowrap ${className}`}
      onClick={() => handleSort(col)}>
      {label}
      <span className={`ml-1 ${sortCol === col ? 'text-blue-400' : 'text-gray-700'}`}>
        {sortCol === col ? (sortDir === 'asc' ? '↑' : '↓') : '↕'}
      </span>
    </th>
  );

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {showSaveModal && (
        <SaveModal visible onSave={handleSaveScreener} onClose={() => setShowSaveModal(false)} t={t} />
      )}

      <div className="max-w-screen-2xl mx-auto px-6 py-8">
        {/* ── HEADER ─────────────────────────────────── */}
        <div className="flex items-center justify-between mb-6 flex-wrap gap-3">
          <div>
            <h1 className="text-2xl font-bold text-white">{t('screener.title')}</h1>
            <p className="text-gray-500 text-sm mt-0.5">
              {stocks.length > 0 ? `${stocks.length} ${t('screener.subtitle')}` : 'Se incarca...'}
              {Object.keys(livePrices).length > 0 && (
                <span className="text-green-600 ml-2">
                  · {t('screener.livePrices', { count: Object.keys(livePrices).length })}
                </span>
              )}
              {Object.keys(livePrices).length === 0 && cached && lastUpdate && (
                <span className="text-yellow-600 ml-2">
                  · {t('screener.cacheTime')} {lastUpdate.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
              )}
              {updatedAt && (
                <span className="text-gray-600 ml-2">
                  · Date din {new Date(updatedAt).toLocaleDateString('ro-RO', { day: '2-digit', month: 'short', year: 'numeric' })}
                </span>
              )}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {/* Saved screeners */}
            <div className="relative">
              <button onClick={() => setShowSavedList(p => !p)}
                className="bg-gray-800 hover:bg-gray-700 border border-gray-700 text-gray-300 text-sm px-3 py-2 rounded-lg transition flex items-center gap-1.5">
                {t('screener.saved')} {savedScreeners.length > 0 && <span className="text-blue-400">({savedScreeners.length})</span>}
              </button>
              {showSavedList && (
                <div className="absolute right-0 top-11 z-50 bg-gray-900 border border-gray-700 rounded-xl shadow-2xl w-64 p-2">
                  {savedScreeners.length === 0 ? (
                    <p className="text-gray-500 text-xs p-2">{t('screener.noSaved')}</p>
                  ) : savedScreeners.map(s => (
                    <div key={s.id} className="flex items-center gap-1 p-1.5 rounded-lg hover:bg-gray-800 group">
                      <button onClick={() => handleLoadScreener(s)}
                        className="flex-1 text-left text-sm text-gray-300 hover:text-white truncate">
                        {s.name}
                      </button>
                      <button onClick={() => handleDeleteScreener(s.id)}
                        className="text-gray-600 hover:text-red-400 text-xs opacity-0 group-hover:opacity-100 transition px-1">
                        ✕
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <button onClick={() => setShowSaveModal(true)}
              className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-3 py-2 rounded-lg transition flex items-center gap-1.5">
              {t('screener.saveScreener')}
            </button>

            {/* Admin only — Force Refresh */}
            {isAdmin && (
              <AdminRefreshButton
                onRefresh={handleRefresh}
                refreshing={refreshing}
                dbCount={dbCount}
                elapsed={elapsed}
              />
            )}
          </div>
        </div>

        <div className="flex gap-5">
          {/* ── FILTER PANEL ───────────────────────── */}
          <div className="w-60 shrink-0">
            <div className="bg-gray-900 rounded-2xl border border-gray-800 p-4 sticky top-6 max-h-[calc(100vh-120px)] overflow-y-auto">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-white">{t('screener.filters')}</h2>
                {activeFiltersCount > 0 && (
                  <button onClick={resetFilters} className="text-xs text-red-400 hover:text-red-300">
                    {t('screener.resetFilters')} ({activeFiltersCount})
                  </button>
                )}
              </div>

              <div className="space-y-4">
                <div>
                  <label className="text-gray-400 text-xs block mb-1">{t('screener.search')}</label>
                  <input type="text" value={filters.search} onChange={e => setFilter('search', e.target.value)}
                    placeholder={t('screener.searchPlaceholder')}
                    className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500" />
                </div>

                <div>
                  <label className="text-gray-400 text-xs block mb-1">{t('screener.sector')}</label>
                  <select value={filters.sector} onChange={e => setFilter('sector', e.target.value)}
                    className="w-full bg-gray-800 border border-gray-700 rounded px-2 py-1.5 text-white text-xs focus:outline-none focus:border-blue-500">
                    <option value="">{t('screener.allSectors')}</option>
                    {sectors.map(s => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>

                <p className="text-gray-600 text-xs uppercase tracking-wider pt-1">{t('screener.size')}</p>
                <FilterRange label="Market Cap ($B)" min={filters.capMin} max={filters.capMax}
                  onMin={v => setFilter('capMin', v)} onMax={v => setFilter('capMax', v)} />
                <FilterRange label="Beta" min={filters.betaMin} max={filters.betaMax}
                  onMin={v => setFilter('betaMin', v)} onMax={v => setFilter('betaMax', v)} />

                <p className="text-gray-600 text-xs uppercase tracking-wider pt-1">{t('screener.valuation')}</p>
                <FilterRange label="P/E" min={filters.peMin} max={filters.peMax}
                  onMin={v => setFilter('peMin', v)} onMax={v => setFilter('peMax', v)} />
                <FilterRange label="P/B" min={filters.pbMin} max={filters.pbMax}
                  onMin={v => setFilter('pbMin', v)} onMax={v => setFilter('pbMax', v)} />
                <FilterRange label="P/S" min={filters.psMin} max={filters.psMax}
                  onMin={v => setFilter('psMin', v)} onMax={v => setFilter('psMax', v)} />
                <FilterRange label="PEG" min={filters.pegMin} max={filters.pegMax}
                  onMin={v => setFilter('pegMin', v)} onMax={v => setFilter('pegMax', v)} />
                <FilterRange label="Graham Upside (%)" min={filters.grahamMin} max={filters.grahamMax}
                  onMin={v => setFilter('grahamMin', v)} onMax={v => setFilter('grahamMax', v)} />

                <p className="text-gray-600 text-xs uppercase tracking-wider pt-1">{t('screener.growth2')}</p>
                <FilterRange label="Revenue Growth (%)" min={filters.revMin} max={filters.revMax}
                  onMin={v => setFilter('revMin', v)} onMax={v => setFilter('revMax', v)} />
                <FilterRange label="EPS Growth 5Y (%)" min={filters.epsG5Min} max={filters.epsG5Max}
                  onMin={v => setFilter('epsG5Min', v)} onMax={v => setFilter('epsG5Max', v)} />

                <p className="text-gray-600 text-xs uppercase tracking-wider pt-1">{t('screener.profitability2')}</p>
                <FilterRange label="ROE (%)" min={filters.roeMin} max={filters.roeMax}
                  onMin={v => setFilter('roeMin', v)} onMax={v => setFilter('roeMax', v)} />
                <FilterRange label="ROA (%)" min={filters.roaMin} max={filters.roaMax}
                  onMin={v => setFilter('roaMin', v)} onMax={v => setFilter('roaMax', v)} />
                <FilterRange label="Net Margin (%)" min={filters.netMarginMin} max={filters.netMarginMax}
                  onMin={v => setFilter('netMarginMin', v)} onMax={v => setFilter('netMarginMax', v)} />
                <FilterRange label="Gross Margin (%)" min={filters.grossMarginMin} max={filters.grossMarginMax}
                  onMin={v => setFilter('grossMarginMin', v)} onMax={v => setFilter('grossMarginMax', v)} />

                <p className="text-gray-600 text-xs uppercase tracking-wider pt-1">{t('screener.financialHealth')}</p>
                <FilterRange label="Debt/Equity" min={filters.deMin} max={filters.deMax}
                  onMin={v => setFilter('deMin', v)} onMax={v => setFilter('deMax', v)} />

                <p className="text-gray-600 text-xs uppercase tracking-wider pt-1">{t('screener.quickFilters')}</p>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={filters.onlyDiv} onChange={e => setFilter('onlyDiv', e.target.checked)}
                    className="w-3.5 h-3.5 accent-blue-500" />
                  <span className="text-gray-400 text-xs">{t('screener.onlyDiv')}</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={filters.onlyPositiveEps} onChange={e => setFilter('onlyPositiveEps', e.target.checked)}
                    className="w-3.5 h-3.5 accent-blue-500" />
                  <span className="text-gray-400 text-xs">{t('screener.onlyPositiveEps')}</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={filters.onlyUnderGraham} onChange={e => setFilter('onlyUnderGraham', e.target.checked)}
                    className="w-3.5 h-3.5 accent-blue-500" />
                  <span className="text-gray-400 text-xs">{t('screener.onlyUnderGraham')}</span>
                </label>
              </div>

              <div className="mt-4 pt-4 border-t border-gray-800">
                <p className="text-gray-500 text-xs">
                  <span className="text-white font-semibold">{sorted.length}</span> rezultate
                  {activeFiltersCount > 0 && <span className="text-gray-600"> din {stocks.length}</span>}
                </p>
              </div>
            </div>
          </div>

          {/* ── TABLE ─────────────────────────────── */}
          <div className="flex-1 min-w-0">
            {/* Column picker */}
            <div className="flex items-center justify-end mb-3 relative" ref={pickerRef}>
              <button onClick={() => setShowColPicker(p => !p)}
                className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border transition ${showColPicker ? 'bg-blue-600 border-blue-500 text-white' : 'bg-gray-900 border-gray-700 text-gray-400 hover:text-white hover:border-gray-600'}`}>
                {t('screener.columns')} ({activeColumns.length})
              </button>
              <ColumnPicker
                visible={showColPicker}
                activeKeys={activeColumns}
                onToggle={toggleColumn}
                onClose={() => setShowColPicker(false)}
                t={t}
              />
            </div>

            {/* Banner refresh in curs */}
            {refreshing && (
              <div className="bg-yellow-500/10 border border-yellow-500/20 rounded-xl p-3 mb-3 flex items-center gap-3">
                <div className="w-4 h-4 border-2 border-yellow-400 border-t-transparent rounded-full animate-spin shrink-0" />
                <div>
                  <p className="text-yellow-300 text-sm font-medium">
                    Se sincronizeaza datele...
                    {dbCount > 0 ? ` (${dbCount.toLocaleString()} companii salvate)` : ''}
                    {elapsed ? ` · ${Math.floor(elapsed / 60)}m${elapsed % 60}s` : ''}
                  </p>
                  <p className="text-yellow-500/70 text-xs">Pagina se actualizeaza automat la finalizare.</p>
                </div>
              </div>
            )}

            {loading && stocks.length === 0 && (
              <div className="bg-gray-900 rounded-2xl border border-gray-800 p-16 flex flex-col items-center gap-4">
                <div className="w-10 h-10 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                <p className="text-gray-400 text-sm">{t('screener.loading')}</p>
                <p className="text-gray-600 text-xs">{t('screener.loadingNote')}</p>
              </div>
            )}

            {error && <p className="text-red-400 bg-red-500/10 rounded-xl p-4 border border-red-500/20">{error}</p>}

            {!loading && !error && (
              <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead className="bg-gray-800/50 border-b border-gray-800">
                      <tr>
                        <th className="px-3 py-3 text-left text-xs font-medium text-gray-400 uppercase tracking-wider sticky left-0 bg-gray-800/80 backdrop-blur z-10 whitespace-nowrap min-w-[140px]">
                          Ticker
                        </th>
                        {visibleCols.map(col => (
                          <SortTH key={col.key} col={col.key} label={col.label} />
                        ))}
                        <th className="px-3 py-3 text-left text-xs font-medium text-purple-400 uppercase tracking-wider whitespace-nowrap">
                          {t('screener.fluxScore')}
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-800">
                      {sorted.length === 0 ? (
                        <tr>
                          <td colSpan={visibleCols.length + 2} className="px-4 py-16 text-center text-gray-500">
                            {t('screener.noResults')}
                          </td>
                        </tr>
                      ) : sorted.map(s => (
                        <tr key={s.ticker}
                          onClick={() => navigate(`/stock/${s.ticker}`)}
                          className="hover:bg-gray-800/50 cursor-pointer transition group">

                          <td className="px-3 py-3 sticky left-0 bg-gray-900 group-hover:bg-gray-800/50 transition z-10 min-w-[140px]">
                            <p className="text-white font-semibold text-sm">{s.ticker}</p>
                            <p className="text-gray-500 text-xs truncate max-w-[130px]">{s.name !== s.ticker ? s.name : ''}</p>
                            <p className="text-blue-400/70 text-xs">{s.sector !== 'Unknown' ? s.sector : ''}</p>
                          </td>

                          {visibleCols.map(col => {
                            const val       = s[col.key];
                            const formatted = col.fmt(val, s);
                            const colorKey  = col.color ? col.color(val) : 'gray';
                            const cls       = COLOR_CLASS[colorKey] || 'text-gray-300';

                            if (col.key === 'graham_upside') {
                              return (
                                <td key={col.key} className="px-3 py-3 text-sm whitespace-nowrap">
                                  {val != null ? (
                                    <div>
                                      <span className={val > 20 ? 'text-green-400 font-semibold' : val > 0 ? 'text-green-300' : 'text-red-400'}>
                                        {val > 0 ? '+' : ''}{Number(val).toFixed(1)}%
                                      </span>
                                      {s.graham_iv && <p className="text-gray-600 text-xs">IV: ${Number(s.graham_iv).toFixed(2)}</p>}
                                    </div>
                                  ) : <span className="text-gray-600">—</span>}
                                </td>
                              );
                            }

                            return (
                              <td key={col.key} className={`px-3 py-3 text-sm whitespace-nowrap ${typeof formatted === 'string' ? cls : ''}`}>
                                {formatted}
                              </td>
                            );
                          })}

                          <td className="px-3 py-3 whitespace-nowrap" onClick={e => e.stopPropagation()}>
                            <FluxCell ticker={s.ticker} fluxScores={fluxScores}
                              loadingFlux={loadingFlux} onCalculate={calculateFlux} t={t} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {sorted.length > 0 && (
                  <div className="px-4 py-3 border-t border-gray-800 text-xs text-gray-600 flex justify-between">
                    <span>{sorted.length} rezultate{activeFiltersCount > 0 ? ` (filtrat din ${stocks.length})` : ''}</span>
                    <span>{t('screener.footer')}</span>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}