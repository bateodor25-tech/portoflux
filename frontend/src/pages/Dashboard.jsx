import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar.jsx';
import AnimatedCard from '../components/AnimatedCard.jsx';
import { ScrollReveal, StaggerContainer } from '../components/ScrollReveal.jsx';
import AnimatedNumber from '../components/AnimatedNumber.jsx';
import { portfolioService } from '../services/api.js';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { DEMO_PORTFOLIO } from '../App.jsx';
import { 
  Wallet, TrendingUp, TrendingDown, DollarSign, 
  PieChart, Activity, Plus, Trash2, Package,
  ArrowUpRight, ArrowDownRight
} from 'lucide-react';

function CreatePortfolioModal({ onClose, onCreated, t }) {
  const [name, setName]               = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading]         = useState(false);
  const [error, setError]             = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await portfolioService.create({ name, description });
      onCreated();
      onClose();
    } catch (err) {
      setError(err.response?.data?.detail || t('dashboard.errorCreate'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 px-4 
      animate-in fade-in duration-200">
      <div className="bg-gray-900/95 backdrop-blur-xl rounded-2xl p-6 border border-gray-700/50 w-full max-w-md 
        shadow-2xl animate-in zoom-in-95 duration-200">
        <h3 className="text-lg font-semibold text-white mb-4">{t('dashboard.newPortfolioTitle')}</h3>
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">
            {error}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('dashboard.portfolioName')}</label>
            <input type="text" value={name} onChange={(e) => setName(e.target.value)}
              className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white placeholder-gray-500 
                focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all"
              placeholder={t('dashboard.namePlaceholder')} required />
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('dashboard.description')}</label>
            <input type="text" value={description} onChange={(e) => setDescription(e.target.value)}
              className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white placeholder-gray-500 
                focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all"
              placeholder={t('dashboard.descPlaceholder')} />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose}
              className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-xl transition-all duration-200 text-sm">
              {t('dashboard.cancel')}
            </button>
            <button type="submit" disabled={loading}
              className="flex-1 bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                disabled:opacity-50 text-white py-2.5 rounded-xl transition-all duration-200 text-sm font-medium
                shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40">
              {loading ? t('dashboard.creating') : t('dashboard.create')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function AddTransactionModal({ portfolioId, onClose, onAdded, t }) {
  const [ticker, setTicker] = useState('');
  const [type, setType]     = useState('buy');
  const [shares, setShares] = useState('');
  const [price, setPrice]   = useState('');
  const [date, setDate]     = useState(new Date().toISOString().split('T')[0]);
  const [fees, setFees]     = useState('0');
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await portfolioService.addTransaction(portfolioId, {
        ticker: ticker.toUpperCase(),
        transaction_type: type,
        shares: parseFloat(shares),
        price_per_share: parseFloat(price),
        date,
        fees: parseFloat(fees),
      });
      onAdded();
      onClose();
    } catch (err) {
      setError(err.response?.data?.detail || t('dashboard.errorAdd'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 px-4
      animate-in fade-in duration-200">
      <div className="bg-gray-900/95 backdrop-blur-xl rounded-2xl p-6 border border-gray-700/50 w-full max-w-md
        shadow-2xl animate-in zoom-in-95 duration-200">
        <h3 className="text-lg font-semibold text-white mb-4">{t('dashboard.addTransactionTitle')}</h3>
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">
            {error}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('dashboard.ticker')}</label>
              <input type="text" value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white placeholder-gray-500 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all uppercase"
                placeholder="AAPL" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('dashboard.type')}</label>
              <select value={type} onChange={(e) => setType(e.target.value)}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all">
                <option value="buy">{t('dashboard.buy')}</option>
                <option value="sell">{t('dashboard.sell')}</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('dashboard.shares')}</label>
              <input type="number" value={shares} onChange={(e) => setShares(e.target.value)}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white placeholder-gray-500 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all"
                placeholder="10" min="0" step="0.001" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('dashboard.pricePerShare')} ($)</label>
              <input type="number" value={price} onChange={(e) => setPrice(e.target.value)}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white placeholder-gray-500 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all"
                placeholder="150.00" min="0" step="0.01" required />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('dashboard.date')}</label>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('dashboard.fee')}</label>
              <input type="number" value={fees} onChange={(e) => setFees(e.target.value)}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-2.5 text-white placeholder-gray-500 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 transition-all"
                placeholder="0" min="0" step="0.01" />
            </div>
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose}
              className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-xl transition-all duration-200 text-sm">
              {t('dashboard.cancel')}
            </button>
            <button type="submit" disabled={loading}
              className={`flex-1 ${type === 'buy' 
                ? 'bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 shadow-lg shadow-emerald-500/20' 
                : 'bg-gradient-to-r from-rose-600 to-rose-500 hover:from-rose-500 hover:to-rose-400 shadow-lg shadow-rose-500/20'} 
                disabled:opacity-50 text-white py-2.5 rounded-xl transition-all duration-200 text-sm font-medium`}>
              {loading ? t('dashboard.adding') : type === 'buy' ? t('dashboard.buying') : t('dashboard.selling')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function SummaryCards({ holdings, t }) {
  if (!holdings) return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
      {[1, 2, 3].map(i => (
        <div key={i} className="bg-gray-800/50 border border-gray-700/50 rounded-2xl p-6 skeleton h-28" />
      ))}
    </div>
  );

  const totalValue  = holdings.total_value       ?? 0;
  const totalCost   = holdings.total_cost        ?? 0;
  const totalPnl    = holdings.total_pnl         ?? 0;
  const totalPnlPct = holdings.total_pnl_percent ?? 0;
  const pos         = totalPnl >= 0;

  // Format currency helper
  const fmtCurrency = (val) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(val);
  };

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
      <AnimatedCard
        title={t('dashboard.totalValue')}
        value={fmtCurrency(totalValue)}
        icon={Wallet}
        variant="neutral"
        className="border-white/10"
        enable3D={false}
      />
      <AnimatedCard
        title={t('dashboard.totalCost')}
        value={fmtCurrency(totalCost)}
        icon={DollarSign}
        variant="neutral"
        className="border-white/10"
        enable3D={false}
      />
      <AnimatedCard
        title={t('dashboard.totalPnl')}
        value={
          <span className={pos ? 'text-emerald-400' : 'text-rose-400'}>
            {pos ? '+' : ''}{fmtCurrency(totalPnl)}
          </span>
        }
        change={totalPnlPct}
        icon={pos ? TrendingUp : TrendingDown}
        variant={pos ? 'positive' : 'negative'}
        className={pos ? 'border-emerald-500/30' : 'border-rose-500/30'}
        glowOnPositive={pos}
        enable3D={false}
      />
    </div>
  );
}

function HoldingsTable({ portfolioId, t, isDemoMode }) {
  const [holdings, setHoldings]         = useState(null);
  const [loading, setLoading]           = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);

  const fetchHoldings = async () => {
    setLoading(true);
    // If in demo mode, use DEMO_PORTFOLIO directly instead of API call
    if (isDemoMode || portfolioId === 'demo') {
      setHoldings(DEMO_PORTFOLIO);
      setLoading(false);
      return;
    }
    try {
      const res = await portfolioService.getHoldings(portfolioId);
      setHoldings(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchHoldings(); }, [portfolioId, isDemoMode]);

  if (loading) return (
    <div className="space-y-4">
      <div className="h-10 bg-gray-800/50 rounded-xl skeleton" />
      {[1, 2, 3, 4].map(i => (
        <div key={i} className="h-14 bg-gray-800/30 rounded-xl skeleton" />
      ))}
    </div>
  );

  return (
    <div>
      <SummaryCards holdings={holdings} t={t} />

      {holdings?.holdings?.length > 0 ? (
        <ScrollReveal animation="fade">
          <div className="overflow-x-auto -mx-4 sm:mx-0 px-4 sm:px-0 rounded-2xl border border-gray-700/50 bg-gray-900/50 backdrop-blur-sm">
            <table className="w-full text-sm min-w-[800px] sm:min-w-0">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800 bg-gray-800/50">
                  <th className="text-left pb-4 pt-4 px-4 font-medium">{t('dashboard.ticker')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.portfolioPct')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.shares')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.avgPrice')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.currentPrice')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.value')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.pnl')}</th>
                  <th className="text-right pb-4 pt-4 px-4 font-medium">{t('dashboard.pnlPercent')}</th>
                </tr>
              </thead>
              <tbody>
                {[...holdings.holdings]
                  .sort((a, b) => b.current_value - a.current_value)
                  .map((h, idx) => {
                    const pct = holdings.total_value > 0
                      ? (h.current_value / holdings.total_value * 100).toFixed(1)
                      : '0.0';
                    const pos = h.pnl >= 0;
                    return (
                      <tr key={h.ticker} 
                        className="border-b border-gray-800/50 hover:bg-white/5 transition-colors group"
                        style={{ animationDelay: `${idx * 50}ms` }}>
                        <td className="py-4 px-4 font-semibold">
                          <Link to={`/stock/${h.ticker}`} 
                            className="text-blue-400 hover:text-blue-300 transition-colors flex items-center gap-2">
                            {h.ticker}
                            <ArrowUpRight className="w-3 h-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                          </Link>
                        </td>
                        <td className="py-4 px-4 text-right">
                          <div className="flex items-center justify-end gap-3">
                            <div className="w-16 bg-gray-700 rounded-full h-1.5 overflow-hidden">
                              <div className="bg-gradient-to-r from-blue-500 to-blue-400 h-full rounded-full transition-all duration-500"
                                style={{ width: `${Math.min(parseFloat(pct), 100)}%` }} />
                            </div>
                            <span className="text-gray-400 text-xs w-10 text-right">{pct}%</span>
                          </div>
                        </td>
                        <td className="py-4 px-4 text-right text-gray-300">{h.shares}</td>
                        <td className="py-4 px-4 text-right text-gray-300">${h.avg_buy_price?.toFixed(2)}</td>
                        <td className="py-4 px-4 text-right text-gray-300">${h.current_price?.toFixed(2)}</td>
                        <td className="py-4 px-4 text-right text-white font-medium">
                          ${h.current_value?.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                        </td>
                        <td className={`py-4 px-4 text-right font-medium ${pos ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {pos ? '+' : ''}${h.pnl?.toFixed(2)}
                        </td>
                        <td className={`py-4 px-4 text-right ${pos ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {h.pnl_percent != null ? `${pos ? '+' : ''}${h.pnl_percent.toFixed(2)}%` : 'N/A'}
                        </td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        </ScrollReveal>
      ) : (
        <div className="text-center py-12 bg-gray-900/50 rounded-2xl border border-gray-800 border-dashed">
          <Package className="w-12 h-12 text-gray-600 mx-auto mb-4" />
          <p className="text-gray-500 text-sm">{t('dashboard.noHoldings')}</p>
        </div>
      )}

      <button onClick={() => setShowAddModal(true)}
        className="mt-6 w-full sm:w-auto bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
          text-white text-sm px-6 py-3 rounded-xl transition-all duration-200 font-medium
          shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 hover:scale-105 flex items-center justify-center gap-2">
        <Plus className="w-4 h-4" />
        {t('dashboard.addTransaction')}
      </button>

      {showAddModal && (
        <AddTransactionModal portfolioId={portfolioId} onClose={() => setShowAddModal(false)} onAdded={fetchHoldings} t={t} />
      )}
    </div>
  );
}

export default function Dashboard() {
  const { t }                                     = useTranslation();
  const { user, loading: authLoading }            = useAuth();
  const [portfolios, setPortfolios]               = useState([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState(null);
  const [showCreateModal, setShowCreateModal]     = useState(false);
  const [loading, setLoading]                     = useState(true);
  
  // Only determine demo mode after auth has finished loading
  const isDemoMode = !authLoading && !user;

  const fetchPortfolios = async () => {
    // Wait for auth to finish loading
    if (authLoading) return;
    
    // If not logged in, use demo portfolio
    if (!user) {
      setPortfolios([DEMO_PORTFOLIO]);
      setSelectedPortfolio(DEMO_PORTFOLIO);
      setLoading(false);
      return;
    }
    
    setLoading(true);
    try {
      const res = await portfolioService.getAll();
      setPortfolios(res.data);
      if (res.data.length > 0 && !selectedPortfolio) {
        setSelectedPortfolio(res.data[0]);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchPortfolios(); }, [user, authLoading]);

  const handleDeletePortfolio = async (id) => {
    // Don't allow deleting demo portfolio
    if (id === 'demo') {
      alert('This is a demo portfolio. Create an account to manage your own portfolios!');
      return;
    }
    if (!confirm(t('dashboard.deletePortfolio'))) return;
    try {
      await portfolioService.delete(id);
      setSelectedPortfolio(null);
      fetchPortfolios();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {/* Demo Mode Banner */}
        {isDemoMode && (
          <div className="mb-6 bg-blue-500/10 border border-blue-500/20 rounded-xl p-4 flex items-center justify-between">
            <div>
              <p className="text-blue-400 font-medium">Demo Mode</p>
              <p className="text-gray-400 text-sm">This is a sample portfolio. Create an account to build your own!</p>
            </div>
            <Link to="/register"
              className="bg-blue-600 hover:bg-blue-500 text-white text-sm px-4 py-2 rounded-lg transition-all duration-200 font-medium">
              {t('auth.signUpFree')}
            </Link>
          </div>
        )}
        
        <ScrollReveal animation="slide-up">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6 sm:mb-8">
            <div>
              <h1 className="text-2xl sm:text-3xl font-bold text-white">{t('dashboard.title')}</h1>
              <p className="text-gray-500 text-sm mt-1">{t('dashboard.subtitle')}</p>
            </div>
            {!isDemoMode && (
              <button onClick={() => setShowCreateModal(true)}
                className="bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                  text-white text-sm px-4 sm:px-6 py-2.5 sm:py-3 rounded-xl transition-all duration-200 font-medium
                  shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 hover:scale-105 flex items-center justify-center gap-2">
                <Plus className="w-4 h-4" />
                <span className="hidden sm:inline">{t('dashboard.newPortfolio')}</span>
                <span className="sm:hidden">{t('dashboard.new')}</span>
              </button>
            )}
          </div>
        </ScrollReveal>

        {loading ? (
          <div className="flex items-center gap-3 text-gray-500 py-12">
            <div className="w-5 h-5 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            <span>{t('dashboard.loading')}</span>
          </div>
        ) : portfolios.length === 0 ? (
          <ScrollReveal animation="scale">
            <div className="bg-gray-900/50 rounded-3xl p-16 border border-gray-800 border-dashed text-center">
              <PieChart className="w-16 h-16 text-gray-600 mx-auto mb-6" />
              <p className="text-gray-400 text-lg mb-6">{t('dashboard.noPortfolios')}</p>
              <button onClick={() => setShowCreateModal(true)}
                className="bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                  text-white px-8 py-4 rounded-xl transition-all duration-200 font-medium
                  shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 hover:scale-105">
                {t('dashboard.createFirst')}
              </button>
            </div>
          </ScrollReveal>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-4 gap-4 sm:gap-6">
            {/* Portfolio List */}
            <ScrollReveal animation="slide-right" className="lg:col-span-1 order-2 lg:order-1">
              <div className="bg-gray-900/50 backdrop-blur-sm rounded-2xl border border-gray-700/50 p-4 lg:sticky lg:top-24">
                <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
                  <Package className="w-4 h-4 text-emerald-400" />
                  {t('dashboard.portfolios')}
                </h2>
                <div className="space-y-2">
                  {portfolios.map((p, idx) => (
                    <div key={p.id} onClick={() => setSelectedPortfolio(p)}
                      className={`cursor-pointer rounded-xl p-4 border transition-all duration-200 group ${
                        selectedPortfolio?.id === p.id
                          ? 'bg-emerald-500/10 border-emerald-500/30 text-white shadow-lg shadow-emerald-500/10'
                          : 'bg-gray-800/30 border-gray-700/50 text-gray-300 hover:border-gray-600 hover:bg-gray-800/50'
                      }`}
                      style={{ animationDelay: `${idx * 50}ms` }}>
                      <div className="flex items-center justify-between">
                        <div className="flex-1 min-w-0">
                          <p className="font-medium text-sm truncate">{p.name}</p>
                          {p.description && (
                            <p className="text-xs text-gray-500 mt-0.5 truncate">{p.description}</p>
                          )}
                        </div>
                        <button onClick={(e) => { e.stopPropagation(); handleDeletePortfolio(p.id); }}
                          className="text-gray-600 hover:text-rose-400 transition-colors p-1 rounded-lg hover:bg-rose-500/10">
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </ScrollReveal>

            {/* Holdings Table */}
            <ScrollReveal animation="slide-up" delay={100} className="lg:col-span-3">
              <div className="bg-gray-900/50 backdrop-blur-sm rounded-2xl p-6 border border-gray-700/50">
                {selectedPortfolio ? (
                  <>
                    <div className="flex items-center justify-between mb-6">
                      <div>
                        <h2 className="text-xl font-semibold text-white">{selectedPortfolio.name}</h2>
                        {selectedPortfolio.description && (
                          <p className="text-gray-500 text-sm mt-0.5">{selectedPortfolio.description}</p>
                        )}
                      </div>
                      <Activity className="w-5 h-5 text-emerald-400" />
                    </div>
                    <HoldingsTable portfolioId={selectedPortfolio.id} t={t} isDemoMode={isDemoMode} />
                  </>
                ) : (
                  <div className="text-center py-12 text-gray-500">
                    {t('dashboard.selectPortfolio')}
                  </div>
                )}
              </div>
            </ScrollReveal>
          </div>
        )}
      </div>

      {showCreateModal && (
        <CreatePortfolioModal onClose={() => setShowCreateModal(false)} onCreated={fetchPortfolios} t={t} />
      )}
    </div>
  );
}
