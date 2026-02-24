import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { userService } from '../services/api.js';

// ─── SECTIUNE: INFORMATII PROFIL ────────────────────────────
function ProfileSection({ user, onUpdate }) {
  const [fullName, setFullName] = useState(user.full_name || '');
  const [username, setUsername] = useState(user.username || '');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setSuccess('');
    setError('');
    try {
      await onUpdate({ full_name: fullName, username });
      setSuccess('Profilul a fost actualizat!');
    } catch (err) {
      setError(err.response?.data?.detail || 'Eroare la actualizare');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
      <h2 className="text-lg font-semibold text-white mb-5">Informatii profil</h2>

      {/* Avatar cu initiale */}
      <div className="flex items-center gap-4 mb-6">
        <div className="w-16 h-16 rounded-full bg-blue-600 flex items-center justify-center text-white text-2xl font-bold select-none">
          {(user.full_name || user.username || '?')[0].toUpperCase()}
        </div>
        <div>
          <p className="text-white font-medium">{user.full_name || user.username}</p>
          <p className="text-gray-500 text-sm">{user.email}</p>
        </div>
      </div>

      {success && (
        <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded-lg mb-4 text-sm">
          {success}
        </div>
      )}
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">Nume complet</label>
          <input
            type="text"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="ex: Ion Popescu"
          />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Username</label>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            required
          />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Email</label>
          <input
            type="text"
            value={user.email}
            disabled
            className="w-full bg-gray-800/50 border border-gray-700 rounded-lg px-4 py-2.5 text-gray-500 cursor-not-allowed"
          />
          <p className="text-xs text-gray-600 mt-1">Email-ul nu poate fi schimbat</p>
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Cont creat la</label>
          <input
            type="text"
            value={new Date(user.created_at).toLocaleDateString('ro-RO', { day: '2-digit', month: 'long', year: 'numeric' })}
            disabled
            className="w-full bg-gray-800/50 border border-gray-700 rounded-lg px-4 py-2.5 text-gray-500 cursor-not-allowed"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-5 py-2.5 rounded-lg transition text-sm font-medium"
        >
          {loading ? 'Se salveaza...' : 'Salveaza modificarile'}
        </button>
      </form>
    </div>
  );
}

// ─── SECTIUNE: PREFERINTE ────────────────────────────────────
function PreferencesSection({ user, onUpdate }) {
  const [language, setLanguage] = useState(user.language || 'en');
  const [currency, setCurrency] = useState(user.currency || 'USD');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setSuccess('');
    setError('');
    try {
      await onUpdate({ language, currency });
      setSuccess('Preferintele au fost salvate!');
    } catch (err) {
      setError(err.response?.data?.detail || 'Eroare la salvare');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
      <h2 className="text-lg font-semibold text-white mb-5">Preferinte</h2>

      {success && (
        <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded-lg mb-4 text-sm">
          {success}
        </div>
      )}
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">Limba interfetei</label>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
          >
            <option value="en">English</option>
            <option value="ro">Romana</option>
          </select>
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Moneda de afisare</label>
          <select
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
          >
            <option value="USD">USD ($)</option>
            <option value="EUR">EUR (€)</option>
            <option value="RON">RON (lei)</option>
          </select>
          <p className="text-xs text-gray-600 mt-1">Afecteaza afisarea valorilor in portfolio</p>
        </div>
        <button
          type="submit"
          disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-5 py-2.5 rounded-lg transition text-sm font-medium"
        >
          {loading ? 'Se salveaza...' : 'Salveaza preferintele'}
        </button>
      </form>
    </div>
  );
}

// ─── SECTIUNE: SCHIMBA PAROLA ────────────────────────────────
function ChangePasswordSection() {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setError('Parolele noi nu coincid');
      return;
    }
    if (newPassword.length < 6) {
      setError('Parola noua trebuie sa aiba minim 6 caractere');
      return;
    }
    setLoading(true);
    setSuccess('');
    setError('');
    try {
      await userService.changePassword({ current_password: currentPassword, new_password: newPassword });
      setSuccess('Parola a fost schimbata cu succes!');
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Eroare la schimbarea parolei');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
      <h2 className="text-lg font-semibold text-white mb-5">Securitate</h2>

      {success && (
        <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded-lg mb-4 text-sm">
          {success}
        </div>
      )}
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">Parola actuala</label>
          <input
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="••••••••"
            required
          />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Parola noua</label>
          <input
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="••••••••"
            required
          />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">Confirma parola noua</label>
          <input
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="••••••••"
            required
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-5 py-2.5 rounded-lg transition text-sm font-medium"
        >
          {loading ? 'Se schimba...' : 'Schimba parola'}
        </button>
      </form>
    </div>
  );
}

// ─── SECTIUNE: ZONA DE PERICOL ───────────────────────────────
function DangerZoneSection({ onLogout }) {
  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-red-900/40">
      <h2 className="text-lg font-semibold text-red-400 mb-5">Zona de pericol</h2>
      <div className="flex items-center justify-between">
        <div>
          <p className="text-white text-sm font-medium">Deconectare</p>
          <p className="text-gray-500 text-xs mt-0.5">Esti deconectat de pe toate dispozitivele</p>
        </div>
        <button
          onClick={onLogout}
          className="bg-red-600/20 hover:bg-red-600/30 border border-red-600/40 text-red-400 px-4 py-2 rounded-lg transition text-sm"
        >
          Logout
        </button>
      </div>
    </div>
  );
}

// ─── PAGINA PRINCIPALA ───────────────────────────────────────
export default function Profile() {
  const { user, updateUser, logout } = useAuth();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState('profile');

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const tabs = [
    { id: 'profile', label: 'Profil' },
    { id: 'preferences', label: 'Preferinte' },
    { id: 'security', label: 'Securitate' },
  ];

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="max-w-3xl mx-auto px-6 py-8">
        <h1 className="text-2xl font-bold text-white mb-6">Setarile contului</h1>

        {/* Tabs */}
        <div className="flex gap-1 bg-gray-900 rounded-xl p-1 border border-gray-800 mb-6 w-fit">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-5 py-2 rounded-lg text-sm font-medium transition ${
                activeTab === tab.id
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-400 hover:text-white'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Continut tab activ */}
        <div className="space-y-4">
          {activeTab === 'profile' && (
            <>
              <ProfileSection user={user} onUpdate={updateUser} />
              <DangerZoneSection onLogout={handleLogout} />
            </>
          )}
          {activeTab === 'preferences' && (
            <PreferencesSection user={user} onUpdate={updateUser} />
          )}
          {activeTab === 'security' && (
            <ChangePasswordSection />
          )}
        </div>
      </div>
    </div>
  );
}