import { useState, useEffect } from 'react';
import Navbar from '../components/Navbar.jsx';
import { portfolioService } from '../services/api.js';

// ─── MODAL EDIT TRANZACTIE ───────────────────────────────────
function EditTransactionModal({ transaction, portfolioId, onClose, onSaved }) {
  const [ticker, setTicker] = useState(transaction.ticker);
  const [type, setType] = useState(
    typeof transaction.transaction_type === 'object' 
      ? transaction.transaction_type?.value 
      : transaction.transaction_type
  );
  const [shares, setShares] = useState(transaction.shares);
  const [price, setPrice] = useState(transaction.price_per_share);
  const [date, setDate] = useState(String(transaction.date).split('T')[0]);
  const [fees, setFees] = useState(transaction.fees ?? 0);
  const [notes, setNotes] = useState(transaction.notes ?? '');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    const pid = Number(portfolioId);
    const tid = Number(transaction.id);
    const payload = {
      ticker: ticker.toUpperCase(),
      transaction_type: type,
      shares: parseFloat(shares),
      price_per_share: parseFloat(price),
      date: String(date).split('T')[0],
      fees: parseFloat(fees),
      notes: notes || null,
    };

    console.log('PUT portfolioId:', pid, 'transactionId:', tid, 'payload:', payload);

    try {
      await portfolioService.updateTransaction(pid, tid, payload);
      onSaved();
      onClose();
    } catch (err) {
      console.error('Eroare update:', err.response?.data);
      const detail = err.response?.data?.detail;
      const msg = Array.isArray(detail)
        ? detail.map(d => d.msg || JSON.stringify(d)).join(', ')
        : detail || 'Eroare la editare';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 px-4">
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 w-full max-w-md">
        <h3 className="text-lg font-semibold text-white mb-4">Editeaza tranzactie</h3>
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Ticker</label>
              <input type="text" value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition" required />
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
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
                min="0" step="0.001" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Pret/actiune ($)</label>
              <input type="number" value={price} onChange={(e) => setPrice(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
                min="0" step="0.01" required />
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
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
                min="0" step="0.01" />
            </div>
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Note</label>
            <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="optional" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose}
              className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-lg transition text-sm">
              Anuleaza
            </button>
            <button type="submit" disabled={loading}
              className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white py-2.5 rounded-lg transition text-sm font-medium">
              {loading ? 'Se salveaza...' : 'Salveaza'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ─── TRANSACTIONS PAGE ───────────────────────────────────────
export default function Transactions() {
  const [portfolios, setPortfolios] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [editingTransaction, setEditingTransaction] = useState(null);

  useEffect(() => {
    portfolioService.getAll().then(res => {
      setPortfolios(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setLoading(true);
    portfolioService.getTransactions(selectedId)
      .then(res => setTransactions(res.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [selectedId]);

  const handleDelete = async (transactionId) => {
    if (!confirm('Stergi aceasta tranzactie?')) return;
    try {
      await portfolioService.deleteTransaction(Number(selectedId), Number(transactionId));
      setTransactions(prev => prev.filter(t => t.id !== transactionId));
    } catch (err) {
      console.error(err);
    }
  };

  const refreshTransactions = () => {
    portfolioService.getTransactions(selectedId).then(res => setTransactions(res.data));
  };

  const totalBuy = transactions.filter(t => t.transaction_type === 'buy')
    .reduce((sum, t) => sum + t.shares * t.price_per_share, 0);
  const totalSell = transactions.filter(t => t.transaction_type === 'sell')
    .reduce((sum, t) => sum + t.shares * t.price_per_share, 0);

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">Tranzactii</h1>
          <select value={selectedId ?? ''} onChange={(e) => setSelectedId(Number(e.target.value))}
            className="bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white text-sm focus:outline-none focus:border-blue-500">
            {portfolios.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>

        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-gray-400 text-xs mb-1">Total tranzactii</p>
            <p className="text-white font-semibold text-lg">{transactions.length}</p>
          </div>
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-gray-400 text-xs mb-1">Total cumparat</p>
            <p className="text-green-400 font-semibold text-lg">${totalBuy.toLocaleString('en-US', { minimumFractionDigits: 2 })}</p>
          </div>
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-gray-400 text-xs mb-1">Total vandut</p>
            <p className="text-red-400 font-semibold text-lg">${totalSell.toLocaleString('en-US', { minimumFractionDigits: 2 })}</p>
          </div>
        </div>

        {loading ? (
          <p className="text-gray-500">Se incarca...</p>
        ) : transactions.length === 0 ? (
          <div className="bg-gray-900 rounded-2xl p-12 border border-gray-800 text-center">
            <p className="text-gray-400">Nu exista tranzactii pentru acest portofoliu.</p>
          </div>
        ) : (
          <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800">
                  <th className="text-left px-6 py-4 font-medium">Ticker</th>
                  <th className="text-center px-6 py-4 font-medium">Tip</th>
                  <th className="text-right px-6 py-4 font-medium">Actiuni</th>
                  <th className="text-right px-6 py-4 font-medium">Pret/actiune</th>
                  <th className="text-right px-6 py-4 font-medium">Valoare totala</th>
                  <th className="text-right px-6 py-4 font-medium">Comision</th>
                  <th className="text-center px-6 py-4 font-medium">Data</th>
                  <th className="text-left px-6 py-4 font-medium">Note</th>
                  <th className="px-6 py-4"></th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((t) => (
                  <tr key={t.id} className="border-b border-gray-800/50 hover:bg-gray-800/30 transition">
                    <td className="px-6 py-4 font-semibold text-white">{t.ticker}</td>
                    <td className="px-6 py-4 text-center">
                      <span className={`text-xs px-2 py-1 rounded-full ${t.transaction_type === 'buy' ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'}`}>
                        {t.transaction_type === 'buy' ? 'Cumparare' : 'Vanzare'}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right text-gray-300">{t.shares}</td>
                    <td className="px-6 py-4 text-right text-gray-300">${t.price_per_share?.toFixed(2)}</td>
                    <td className="px-6 py-4 text-right text-white font-medium">${(t.shares * t.price_per_share).toFixed(2)}</td>
                    <td className="px-6 py-4 text-right text-gray-500">${t.fees?.toFixed(2)}</td>
                    <td className="px-6 py-4 text-center text-gray-400">{String(t.date).split('T')[0]}</td>
                    <td className="px-6 py-4 text-gray-500 text-xs">{t.notes ?? '-'}</td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex gap-3 justify-end">
                        <button onClick={() => setEditingTransaction(t)}
                          className="text-gray-500 hover:text-blue-400 transition text-xs">
                          Editeaza
                        </button>
                        <button onClick={() => handleDelete(t.id)}
                          className="text-gray-500 hover:text-red-400 transition text-xs">
                          Sterge
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {editingTransaction && (
        <EditTransactionModal
          transaction={editingTransaction}
          portfolioId={Number(selectedId)}
          onClose={() => setEditingTransaction(null)}
          onSaved={refreshTransactions}
        />
      )}
    </div>
  );
}