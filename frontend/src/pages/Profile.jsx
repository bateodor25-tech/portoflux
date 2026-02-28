import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useTranslation } from '../context/LanguageContext.jsx';
import Navbar from '../components/Navbar.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { userService } from '../services/api.js';

function ProfileSection({ user, onUpdate }) {
  const { t } = useTranslation();
  const [fullName, setFullName] = useState(user.full_name || '');
  const [username, setUsername] = useState(user.username || '');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true); setSuccess(''); setError('');
    try {
      await onUpdate({ full_name: fullName, username });
      setSuccess(t('profile.successProfile'));
    } catch (err) {
      setError(err.response?.data?.detail || t('common.error'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
      <h2 className="text-lg font-semibold text-white mb-5">{t('profile.tabProfile')}</h2>
      <div className="flex items-center gap-4 mb-6">
        <div className="w-16 h-16 rounded-full bg-blue-600 flex items-center justify-center text-white text-2xl font-bold select-none">
          {(user.full_name || user.username || '?')[0].toUpperCase()}
        </div>
        <div>
          <p className="text-white font-medium">{user.full_name || user.username}</p>
          <p className="text-gray-500 text-sm">{user.email}</p>
        </div>
      </div>
      {success && <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded-lg mb-4 text-sm">{success}</div>}
      {error   && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.fullName')}</label>
          <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder={t('profile.fullNamePlaceholder')} />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.username')}</label>
          <input type="text" value={username} onChange={(e) => setUsername(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition" required />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.email')}</label>
          <input type="text" value={user.email} disabled
            className="w-full bg-gray-800/50 border border-gray-700 rounded-lg px-4 py-2.5 text-gray-500 cursor-not-allowed" />
          <p className="text-xs text-gray-600 mt-1">{t('profile.emailNote')}</p>
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.createdAt')}</label>
          <input type="text"
            value={new Date(user.created_at).toLocaleDateString('ro-RO', { day: '2-digit', month: 'long', year: 'numeric' })}
            disabled className="w-full bg-gray-800/50 border border-gray-700 rounded-lg px-4 py-2.5 text-gray-500 cursor-not-allowed" />
        </div>
        <button type="submit" disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-5 py-2.5 rounded-lg transition text-sm font-medium">
          {loading ? t('profile.saving') : t('profile.save')}
        </button>
      </form>
    </div>
  );
}

function PreferencesSection({ user, onUpdate }) {
  const { t, i18n } = useTranslation();
  const [language, setLanguage] = useState(user.language || 'en');
  const [currency, setCurrency] = useState(user.currency || 'USD');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true); setSuccess(''); setError('');
    try {
      await onUpdate({ language, currency });
      i18n.changeLanguage(language);
      setSuccess(t('profile.successPrefs'));
    } catch (err) {
      setError(err.response?.data?.detail || t('common.error'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
      <h2 className="text-lg font-semibold text-white mb-5">{t('profile.tabPreferences')}</h2>
      {success && <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded-lg mb-4 text-sm">{success}</div>}
      {error   && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.language')}</label>
          <select value={language} onChange={(e) => setLanguage(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition">
            <option value="en">English</option>
            <option value="ro">Romana</option>
          </select>
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.currency')}</label>
          <select value={currency} onChange={(e) => setCurrency(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition">
            <option value="USD">USD ($)</option>
            <option value="EUR">EUR (€)</option>
            <option value="RON">RON (lei)</option>
          </select>
          <p className="text-xs text-gray-600 mt-1">{t('profile.currencyNote')}</p>
        </div>
        <button type="submit" disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-5 py-2.5 rounded-lg transition text-sm font-medium">
          {loading ? t('profile.savingPrefs') : t('profile.savePrefs')}
        </button>
      </form>
    </div>
  );
}

function ChangePasswordSection() {
  const { t } = useTranslation();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) { setError(t('profile.passwordMismatch')); return; }
    if (newPassword.length < 6) { setError(t('profile.passwordTooShort')); return; }
    setLoading(true); setSuccess(''); setError('');
    try {
      await userService.changePassword({ current_password: currentPassword, new_password: newPassword });
      setSuccess(t('profile.successPassword'));
      setCurrentPassword(''); setNewPassword(''); setConfirmPassword('');
    } catch (err) {
      setError(err.response?.data?.detail || t('common.error'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
      <h2 className="text-lg font-semibold text-white mb-5">{t('profile.securityTitle')}</h2>
      {success && <div className="bg-green-500/10 border border-green-500/30 text-green-400 px-3 py-2 rounded-lg mb-4 text-sm">{success}</div>}
      {error   && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.currentPassword')}</label>
          <input type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="••••••••" required />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.newPassword')}</label>
          <input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="••••••••" required />
        </div>
        <div>
          <label className="block text-sm text-gray-400 mb-1">{t('profile.confirmPassword')}</label>
          <input type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            placeholder="••••••••" required />
        </div>
        <button type="submit" disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-5 py-2.5 rounded-lg transition text-sm font-medium">
          {loading ? t('profile.changingPassword') : t('profile.changePassword')}
        </button>
      </form>
    </div>
  );
}

function DangerZoneSection({ onLogout }) {
  const { t } = useTranslation();
  return (
    <div className="bg-gray-900 rounded-2xl p-6 border border-red-900/40">
      <h2 className="text-lg font-semibold text-red-400 mb-5">{t('profile.dangerTitle')}</h2>
      <div className="flex items-center justify-between">
        <div>
          <p className="text-white text-sm font-medium">{t('profile.logout')}</p>
          <p className="text-gray-500 text-xs mt-0.5">{t('profile.logoutDesc')}</p>
        </div>
        <button onClick={onLogout}
          className="bg-red-600/20 hover:bg-red-600/30 border border-red-600/40 text-red-400 px-4 py-2 rounded-lg transition text-sm">
          {t('profile.logout')}
        </button>
      </div>
    </div>
  );
}

export default function Profile() {
  const { user, loading, updateUser, logout } = useAuth();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState('profile');

  const handleLogout = () => { logout(); navigate('/login'); };

  // Guard: asteapta sa se incarce user-ul
  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950">
        <Navbar />
        <div className="flex items-center justify-center h-64">
          <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        </div>
      </div>
    );
  }

  // Show login prompt for non-logged users
  if (!user) {
    return (
      <div className="min-h-screen bg-gray-950">
        <Navbar />
        {/* Spacer for fixed navbar */}
        <div className="h-20" />
        <div className="max-w-3xl mx-auto px-4 sm:px-6 py-6 sm:py-8 text-center">
          <h1 className="text-2xl font-bold text-white mb-4">{t('profile.title')}</h1>
          <p className="text-gray-400 mb-6">Sign in to view and manage your account settings.</p>
          <div className="flex gap-4 justify-center">
            <Link to="/login" className="bg-blue-600 hover:bg-blue-500 text-white px-6 py-3 rounded-xl font-medium transition-all">
              Sign In
            </Link>
            <Link to="/register" className="bg-gray-800 hover:bg-gray-700 text-white px-6 py-3 rounded-xl font-medium transition-all">
              Create Account
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const tabs = [
    { id: 'profile',     label: t('profile.tabProfile') },
    { id: 'preferences', label: t('profile.tabPreferences') },
    { id: 'security',    label: t('profile.tabSecurity') },
  ];

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        <h1 className="text-2xl font-bold text-white mb-6">{t('profile.title')}</h1>
        <div className="flex gap-1 bg-gray-900 rounded-xl p-1 border border-gray-800 mb-6 w-fit">
          {tabs.map((tab) => (
            <button key={tab.id} onClick={() => setActiveTab(tab.id)}
              className={`px-5 py-2 rounded-lg text-sm font-medium transition ${
                activeTab === tab.id ? 'bg-blue-600 text-white' : 'text-gray-400 hover:text-white'
              }`}>
              {tab.label}
            </button>
          ))}
        </div>
        <div className="space-y-4">
          {activeTab === 'profile'     && (<><ProfileSection user={user} onUpdate={updateUser} /><DangerZoneSection onLogout={handleLogout} /></>)}
          {activeTab === 'preferences' && <PreferencesSection user={user} onUpdate={updateUser} />}
          {activeTab === 'security'    && <ChangePasswordSection />}
        </div>
      </div>
    </div>
  );
}
