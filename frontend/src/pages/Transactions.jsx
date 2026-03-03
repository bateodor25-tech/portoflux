import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import Navbar from '../components/Navbar.jsx';
import { portfolioService } from '../services/api.js';
import { useCurrency } from '../hooks/useCurrency.js';
import { Receipt } from 'lucide-react';

function EditTransactionModal({ transaction, portfolioId, onClose, onSaved }) {
  const { t } = useTranslation();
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
    try {
      await portfolioService.updateTransaction(Number(portfolioId), Number(transaction.id), {
        ticker: ticker.toUpperCase(),
        transaction_type: type,
        shares: parseFloat(shares),
        price_per_share: parseFloat(price),
        date: String(date).split('T')[0],
        fees: parseFloat(fees),
        notes: notes || null,
      });
      onSaved();
      onClose();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(Array.isArray(detail) ? detail.map(d => d.msg).join(', ') : detail || t('transactions.errorEdit'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 px-4">
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 w-full max-w-md">
        <h3 className="text-lg font-semibold text-white mb-4">{t('transactions.editTitle')}</h3>
        {error && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('transactions.ticker')}</label>
              <input type="text" value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('transactions.type')}</label>
              <select value={type} onChange={(e) => setType(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition">
                <option value="buy">{t('transactions.buy')}</option>
                <option value="sell">{t('transactions.sell')}</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('transactions.shares')}</label>
              <input type="number" value={shares} onChange={(e) => setShares(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
                min="0" step="0.001" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('transactions.pricePerShare')}</label>
              <input type="number" value={price} onChange={(e) => setPrice(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
                min="0" step="0.01" required />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('transactions.date')}</label>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition" required />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">{t('transactions.fee')}</label>
              <input type="number" value={fees} onChange={(e) => setFees(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
                min="0" step="0.01" />
            </div>
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('transactions.notes')}</label>
            <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="optional" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose}
              className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-lg transition text-sm">{t('transactions.cancel')}</button>
            <button type="submit" disabled={loading}
              className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white py-2.5 rounded-lg transition text-sm font-medium">
              {loading ? t('transactions.saving') : t('transactions.save')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function Transactions() {
  const { t } = useTranslation();
  const { format } = useCurrency();
  const { user, loading: authLoading } = useAuth();
  const [portfolios, setPortfolios] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [editingTransaction, setEditingTransaction] = useState(null);
  const isDemoMode = !authLoading && !user;

  useEffect(() => {
    // Skip API call in demo mode
    if (isDemoMode) return;
    portfolioService.getAll().then(res => {
      setPortfolios(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  // Demo mode UI
  if (isDemoMode) {
    return (
      <div className="min-h-screen bg-gray-950">
        <Navbar />
        <div className="h-20" />
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
          <div className="flex items-center justify-between mb-6">
            <h1 className="text-2xl font-bold text-white">{t('transactions.title')}</h1>
          </div>
          <div className="bg-gray-900/50 backdrop-blur-sm rounded-3xl p-16 border border-gray-800 border-dashed text-center">
            <Receipt className="w-16 h-16 text-gray-600 mx-auto mb-6" />
            <p className="text-gray-400 text-lg mb-4">Transaction history is available after login</p>
            <p className="text-gray-500 text-sm mb-6">Create an account to track all your buy and sell transactions</p>
            <Link to="/register"
              className="bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                text-white px-8 py-4 rounded-xl transition-all duration-200 font-medium
                shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 hover:scale-105 inline-block">
              {t('auth.signUpFree')}
            </Link>
          </div>
        </div>
      </div>
    );
  }

  useEffect(() => {
    if (!selectedId) return;
    setLoading(true);
    portfolioService.getTransactions(selectedId)
      .then(res => setTransactions(res.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [selectedId]);

  const handleDelete = async (transactionId) => {
    if (!confirm(t('transactions.confirmDelete'))) return;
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
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">{t('transactions.title')}</h1>
          <select value={selectedId ?? ''} onChange={(e) => setSelectedId(Number(e.target.value))}
            className="bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white text-sm focus:outline-none focus:border-blue-500">
            {portfolios.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>

        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-gray-400 text-xs mb-1">{t('transactions.total')}</p>
            <p className="text-white font-semibold text-lg">{transactions.length}</p>
          </div>
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-gray-400 text-xs mb-1">{t('transactions.totalBought')}</p>
            <p className="text-green-400 font-semibold text-lg">{format(totalBuy)}</p>
          </div>
          <div className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-gray-400 text-xs mb-1">{t('transactions.totalSold')}</p>
            <p className="text-red-400 font-semibold text-lg">{format(totalSell)}</p>
          </div>
        </div>

        {loading ? (
          <p className="text-gray-500">{t('transactions.loading')}</p>
        ) : transactions.length === 0 ? (
          <div className="bg-gray-900 rounded-2xl p-12 border border-gray-800 text-center">
            <p className="text-gray-400">{t('transactions.noTransactions')}</p>
          </div>
        ) : (
          <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800">
                  <th className="text-left px-6 py-4 font-medium">{t('transactions.ticker')}</th>
                  <th className="text-center px-6 py-4 font-medium">{t('transactions.type')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('transactions.shares')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('transactions.pricePerShare')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('transactions.totalValue')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('transactions.fee')}</th>
                  <th className="text-center px-6 py-4 font-medium">{t('transactions.date')}</th>
                  <th className="text-left px-6 py-4 font-medium">{t('transactions.notes')}</th>
                  <th className="px-6 py-4"></th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((tx) => (
                  <tr key={tx.id} className="border-b border-gray-800/50 hover:bg-gray-800/30 transition">
                    <td className="px-6 py-4 font-semibold text-white">{tx.ticker}</td>
                    <td className="px-6 py-4 text-center">
                      <span className={`text-xs px-2 py-1 rounded-full ${tx.transaction_type === 'buy' ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'}`}>
                        {tx.transaction_type === 'buy' ? t('transactions.buy') : t('transactions.sell')}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right text-gray-300">{tx.shares}</td>
                    <td className="px-6 py-4 text-right text-gray-300">{format(tx.price_per_share)}</td>
                    <td className="px-6 py-4 text-right text-white font-medium">{format(tx.shares * tx.price_per_share)}</td>
                    <td className="px-6 py-4 text-right text-gray-500">{format(tx.fees)}</td>
                    <td className="px-6 py-4 text-center text-gray-400">{String(tx.date).split('T')[0]}</td>
                    <td className="px-6 py-4 text-gray-500 text-xs">{tx.notes ?? '-'}</td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex gap-3 justify-end">
                        <button onClick={() => setEditingTransaction(tx)}
                          className="text-gray-500 hover:text-blue-400 transition text-xs">{t('transactions.edit')}</button>
                        <button onClick={() => handleDelete(tx.id)}
                          className="text-gray-500 hover:text-red-400 transition text-xs">{t('transactions.delete')}</button>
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
