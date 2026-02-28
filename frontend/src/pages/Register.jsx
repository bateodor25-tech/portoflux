import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useTranslation } from '../context/LanguageContext';
import { ScrollReveal } from '../components/ScrollReveal.jsx';
import { Mail, Lock, User, ArrowRight, Loader2, TrendingUp, Shield } from 'lucide-react';

export default function Register() {
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { register, login } = useAuth();
  const { t } = useTranslation();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (password !== confirmPassword) {
      setError(t('auth.errorPasswordMatch'));
      return;
    }
    if (password.length < 6) {
      setError(t('auth.errorPasswordShort'));
      return;
    }

    setLoading(true);
    try {
      await register(email, username, password);
      await login(email, password);
      navigate('/dashboard');
    } catch (err) {
      setError(err.response?.data?.detail || t('auth.errorRegister'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-950 flex items-start sm:items-center justify-center px-4 py-8 sm:py-0 relative overflow-hidden">
      {/* Background Effects */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-emerald-500/10 rounded-full blur-3xl animate-pulse" />
        <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-blue-500/10 rounded-full blur-3xl animate-pulse" style={{ animationDelay: '1s' }} />
      </div>

      <div className="w-full max-w-md relative z-10">
        {/* ── Logo + Nume ── */}
        <ScrollReveal animation="slide-up">
          <div className="text-center mb-8">
            <div className="flex items-center justify-center gap-3 mb-4">
              <div className="relative">
                <img src="/LOGO.png" alt="PortoFlux" className="w-12 h-12 object-contain relative z-10" />
                <div className="absolute inset-0 bg-emerald-500/30 blur-xl rounded-full" />
              </div>
              <span className="text-4xl font-bold text-white tracking-tight">
                Porto<span className="text-emerald-400">Flux</span>
              </span>
            </div>
            <p className="text-gray-400 text-sm flex items-center justify-center gap-2">
              <Shield className="w-4 h-4 text-emerald-400" />
              {t('auth.registerSubtitle')}
            </p>
          </div>
        </ScrollReveal>

        {/* ── Card ── */}
        <ScrollReveal animation="slide-up" delay={100}>
          <div className="bg-gray-900/80 backdrop-blur-xl rounded-3xl p-8 border border-gray-700/50 shadow-2xl">
            <h2 className="text-2xl font-bold text-white mb-6 text-center">{t('auth.registerTitle')}</h2>

            {error && (
              <div className="bg-rose-500/10 border border-rose-500/30 text-rose-400 px-4 py-3 rounded-xl mb-6 text-sm flex items-center gap-2">
                <span className="w-1.5 h-1.5 bg-rose-400 rounded-full" />
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="group">
                <label className="block text-sm text-gray-400 mb-2 font-medium">{t('auth.email')}</label>
                <div className="relative">
                  <Mail className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500 group-focus-within:text-emerald-400 transition-colors" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full bg-gray-800/60 border border-gray-700 rounded-xl pl-12 pr-4 py-3 text-white 
                      placeholder-gray-500 focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 
                      transition-all duration-200"
                    placeholder="email@exemplu.com"
                    required
                  />
                </div>
              </div>

              <div className="group">
                <label className="block text-sm text-gray-400 mb-2 font-medium">{t('auth.username')}</label>
                <div className="relative">
                  <User className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500 group-focus-within:text-emerald-400 transition-colors" />
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full bg-gray-800/60 border border-gray-700 rounded-xl pl-12 pr-4 py-3 text-white 
                      placeholder-gray-500 focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 
                      transition-all duration-200"
                    placeholder="username"
                    required
                  />
                </div>
              </div>

              <div className="group">
                <label className="block text-sm text-gray-400 mb-2 font-medium">{t('auth.password')}</label>
                <div className="relative">
                  <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500 group-focus-within:text-emerald-400 transition-colors" />
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full bg-gray-800/60 border border-gray-700 rounded-xl pl-12 pr-4 py-3 text-white 
                      placeholder-gray-500 focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 
                      transition-all duration-200"
                    placeholder={t('auth.passwordMin')}
                    required
                  />
                </div>
              </div>

              <div className="group">
                <label className="block text-sm text-gray-400 mb-2 font-medium">{t('auth.confirmPassword')}</label>
                <div className="relative">
                  <Lock className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-500 group-focus-within:text-emerald-400 transition-colors" />
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full bg-gray-800/60 border border-gray-700 rounded-xl pl-12 pr-4 py-3 text-white 
                      placeholder-gray-500 focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 
                      transition-all duration-200"
                    placeholder={t('auth.passwordDots')}
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                  disabled:opacity-50 disabled:cursor-not-allowed text-white font-semibold py-4 rounded-xl transition-all duration-200 
                  mt-4 flex items-center justify-center gap-2 shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 
                  hover:scale-[1.02] active:scale-[0.98]"
              >
                {loading ? (
                  <Loader2 className="w-5 h-5 animate-spin" />
                ) : (
                  <>
                    {t('auth.registerBtn')}
                    <ArrowRight className="w-5 h-5" />
                  </>
                )}
              </button>
            </form>

            <p className="text-center text-gray-500 text-sm mt-8">
              {t('auth.toLogin')}{' '}
              <Link to="/login" className="text-emerald-400 hover:text-emerald-300 transition-colors font-medium">
                {t('auth.toLoginLink')}
              </Link>
            </p>
          </div>
        </ScrollReveal>

        {/* Features */}
        <ScrollReveal animation="fade" delay={200}>
          <div className="flex items-center justify-center gap-6 mt-8 text-gray-500 text-xs">
            <span className="flex items-center gap-1.5">
              <TrendingUp className="w-3.5 h-3.5 text-emerald-500" />
              {t('auth.feature4')}
            </span>
            <span className="flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-blue-500" />
              {t('auth.feature5')}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3.5 h-3.5 bg-purple-500 rounded-full flex items-center justify-center text-[8px] text-white">AI</span>
              {t('auth.feature6')}
            </span>
          </div>
        </ScrollReveal>
      </div>
    </div>
  );
}
