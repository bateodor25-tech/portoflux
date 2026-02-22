import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar.jsx';
import { portfolioService } from '../services/api.js';

// ─── MODAL: CREARE PORTOFOLIU ────────────────────────────────
function CreatePortfolioModal({ onClose, onCreated }) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await portfolioService.create({ name, description });
      onCreated();
      onClose();
    } catch (err) {
      setError(err.response?.data?.detail || 'Eroare la creare');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 px-4">
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 w-full max-w-md">
        <h3 className="text-lg font-semibold text-white mb-4">Portofoliu nou</h3>
        {error && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm text-gray-400 mb-1">Nume</label>
            <input type="text" value={name} onChange={(e) => setName(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: Portofoliu principal" required />
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Descriere (optional)</label>
            <input type="text" value={description} onChange={(e) => setDescription(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: Actiuni tech pe termen lung" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-lg transition text-sm">Anuleaza</button>
            <button type="submit" disabled={loading} className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-800 text-white py-2.5 rounded-lg transition text-sm font-medium">
              {loading ? 'Se creeaza...' : 'Creeaza'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ─── MODAL: ADAUGA TRANZACTIE ────────────────────────────────
function AddTransactionModal({ portfolioId, onClose, onAdded }) {
  const [ticker, setTicker] = useState('');
  const [type, setType] = useState('buy');
  const [shares, setShares] = useState('');
  const [price, setPrice] = useState('');
  const [date, setDate] = useState(new Date().toISOString().split('T')[0]);
  const [fees, setFees] = useState('0');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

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
      setError(err.response?.data?.detail || 'Eroare la adaugare');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 px-4">
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 w-full max-w-md">
        <h3 className="text-lg font-semibold text-white mb-4">Adauga tranzactie</h3>
        {error && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Ticker</label>
              <input type="text" value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition uppercase"
                placeholder="AAPL" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Tip</label>
              <select value={type} onChange={(e) => setType(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition">
                <option value="buy">Cumparare</option>
                <option value="sell">Vanzare</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Actiuni</label>
              <input type="number" value={shares} onChange={(e) => setShares(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
                placeholder="10" min="0" step="0.001" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Pret/actiune ($)</label>
              <input type="number" value={price} onChange={(e) => setPrice(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
                placeholder="150.00" min="0" step="0.01" required />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Data</label>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Comision ($)</label>
              <input type="number" value={fees} onChange={(e) => setFees(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
                placeholder="0" min="0" step="0.01" />
            </div>
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-lg transition text-sm">Anuleaza</button>
            <button type="submit" disabled={loading}
              className={`flex-1 ${type === 'buy' ? 'bg-green-600 hover:bg-green-700' : 'bg-red-600 hover:bg-red-700'} disabled:opacity-50 text-white py-2.5 rounded-lg transition text-sm font-medium`}>
              {loading ? 'Se adauga...' : type === 'buy' ? 'Cumpara' : 'Vinde'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ─── HOLDINGS TABLE ──────────────────────────────────────────
function HoldingsTable({ portfolioId }) {
  const [holdings, setHoldings] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);

  const fetchHoldings = async () => {
    setLoading(true);
    try {
      const res = await portfolioService.getHoldings(portfolioId);
      setHoldings(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchHoldings(); }, [portfolioId]);

  if (loading) return <p className="text-gray-500 text-sm py-4">Se incarca holdings...</p>;

  return (
    <div>
      {/* Totaluri */}
      {holdings && (
        <div className="grid grid-cols-3 gap-4 mb-4">
          <div className="bg-gray-800 rounded-xl p-4">
            <p className="text-gray-400 text-xs mb-1">Valoare totala</p>
            <p className="text-white font-semibold">${holdings.total_value?.toLocaleString('en-US', { minimumFractionDigits: 2 })}</p>
          </div>
          <div className="bg-gray-800 rounded-xl p-4">
            <p className="text-gray-400 text-xs mb-1">Cost total</p>
            <p className="text-white font-semibold">${holdings.total_cost?.toLocaleString('en-US', { minimumFractionDigits: 2 })}</p>
          </div>
          <div className="bg-gray-800 rounded-xl p-4">
            <p className="text-gray-400 text-xs mb-1">P&L Total</p>
            <p className={`font-semibold ${holdings.total_pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
              {holdings.total_pnl >= 0 ? '+' : ''}${holdings.total_pnl?.toFixed(2)}
              <span className="text-sm ml-1">({holdings.total_pnl_percent >= 0 ? '+' : ''}{holdings.total_pnl_percent?.toFixed(2)}%)</span>
            </p>
          </div>
        </div>
      )}

      {/* Tabel holdings */}
      {holdings?.holdings?.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-gray-500 border-b border-gray-800">
                <th className="text-left pb-3 font-medium">Ticker</th>
                <th className="text-right pb-3 font-medium">% Portof.</th>
                <th className="text-right pb-3 font-medium">Actiuni</th>
                <th className="text-right pb-3 font-medium">Pret mediu</th>
                <th className="text-right pb-3 font-medium">Pret curent</th>
                <th className="text-right pb-3 font-medium">Valoare</th>
                <th className="text-right pb-3 font-medium">P&L</th>
                <th className="text-right pb-3 font-medium">P&L %</th>
              </tr>
            </thead>
            <tbody>
            {[...holdings.holdings].sort((a, b) => b.current_value - a.current_value).map((h) => {
                const portfolioPct = holdings.total_value > 0
                  ? (h.current_value / holdings.total_value * 100).toFixed(1)
                  : '0.0';
                return (
                  <tr key={h.ticker} className="border-b border-gray-800/50 hover:bg-gray-800/30 transition">
                    <td className="py-3 font-semibold">
                      <Link to={`/stock/${h.ticker}`} className="text-blue-400 hover:text-blue-300 transition">
                        {h.ticker}
                      </Link>
                    </td>
                    <td className="py-3 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <div className="w-16 bg-gray-700 rounded-full h-1.5">
                          <div
                            className="bg-blue-500 h-1.5 rounded-full"
                            style={{ width: `${Math.min(parseFloat(portfolioPct), 100)}%` }}
                          />
                        </div>
                        <span className="text-gray-400 text-xs w-10 text-right">{portfolioPct}%</span>
                      </div>
                    </td>
                    <td className="py-3 text-right text-gray-300">{h.shares}</td>
                    <td className="py-3 text-right text-gray-300">${h.avg_buy_price?.toFixed(2)}</td>
                    <td className="py-3 text-right text-gray-300">${h.current_price?.toFixed(2)}</td>
                    <td className="py-3 text-right text-white">${h.current_value?.toLocaleString('en-US', { minimumFractionDigits: 2 })}</td>
                    <td className={`py-3 text-right ${h.pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {h.pnl >= 0 ? '+' : ''}${h.pnl?.toFixed(2)}
                    </td>
                    <td className={`py-3 text-right ${h.pnl_percent >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {h.pnl_percent != null ? `${h.pnl_percent >= 0 ? '+' : ''}${h.pnl_percent.toFixed(2)}%` : 'N/A'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-gray-500 text-sm py-4">Nu ai holdings. Adauga prima tranzactie!</p>
      )}

      <button onClick={() => setShowAddModal(true)}
        className="mt-4 bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-2 rounded-lg transition">
        + Adauga tranzactie
      </button>

      {showAddModal && (
        <AddTransactionModal portfolioId={portfolioId} onClose={() => setShowAddModal(false)} onAdded={fetchHoldings} />
      )}
    </div>
  );
}

// ─── DASHBOARD PRINCIPAL ─────────────────────────────────────
export default function Dashboard() {
  const [portfolios, setPortfolios] = useState([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [loading, setLoading] = useState(true);

  const fetchPortfolios = async () => {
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

  useEffect(() => { fetchPortfolios(); }, []);

  const handleDeletePortfolio = async (id) => {
    if (!confirm('Stergi acest portofoliu?')) return;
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
      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">Portofoliile mele</h1>
          <button onClick={() => setShowCreateModal(true)}
            className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-2 rounded-lg transition font-medium">
            + Portofoliu nou
          </button>
        </div>

        {loading ? (
          <p className="text-gray-500">Se incarca...</p>
        ) : portfolios.length === 0 ? (
          <div className="bg-gray-900 rounded-2xl p-12 border border-gray-800 text-center">
            <p className="text-gray-400 text-lg mb-4">Nu ai niciun portofoliu inca.</p>
            <button onClick={() => setShowCreateModal(true)}
              className="bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-lg transition font-medium">
              Creeaza primul portofoliu
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
            {/* Sidebar */}
            <div className="lg:col-span-1 space-y-2">
              {portfolios.map((p) => (
                <div key={p.id} onClick={() => setSelectedPortfolio(p)}
                  className={`cursor-pointer rounded-xl p-4 border transition ${
                    selectedPortfolio?.id === p.id
                      ? 'bg-blue-600/20 border-blue-500/50 text-white'
                      : 'bg-gray-900 border-gray-800 text-gray-300 hover:border-gray-700'
                  }`}>
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-medium text-sm">{p.name}</p>
                      {p.description && <p className="text-xs text-gray-500 mt-0.5">{p.description}</p>}
                    </div>
                    <button onClick={(e) => { e.stopPropagation(); handleDeletePortfolio(p.id); }}
                      className="text-gray-600 hover:text-red-400 transition text-xs">✕</button>
                  </div>
                </div>
              ))}
            </div>

            {/* Holdings panel */}
            <div className="lg:col-span-3 bg-gray-900 rounded-2xl p-6 border border-gray-800">
              {selectedPortfolio ? (
                <>
                  <h2 className="text-lg font-semibold text-white mb-4">{selectedPortfolio.name}</h2>
                  <HoldingsTable portfolioId={selectedPortfolio.id} />
                </>
              ) : (
                <p className="text-gray-500">Selecteaza un portofoliu din stanga.</p>
              )}
            </div>
          </div>
        )}
      </div>

      {showCreateModal && (
        <CreatePortfolioModal onClose={() => setShowCreateModal(false)} onCreated={fetchPortfolios} />
      )}
    </div>
  );
}