import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useTranslation } from '../context/LanguageContext';
import { ScrollReveal } from '../components/ScrollReveal.jsx';
import { Mail, Lock, User, ArrowRight, Loader2, TrendingUp, Shield } from 'lucide-react';

// Google icon component
const GoogleIcon = () => (
  <svg className="w-5 h-5" viewBox="0 0 24 24">
    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
    <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
  </svg>
);

export default function Register() {
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const { register, login, googleLogin } = useAuth();
  const { t } = useTranslation();
  const navigate = useNavigate();

  const handleGoogleSignUp = async () => {
    setGoogleLoading(true);
    setError('');
    try {
      await googleLogin();
      navigate('/dashboard');
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Google sign up failed');
    } finally {
      setGoogleLoading(false);
    }
  };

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
                    placeholder="email@example.com"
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

            {/* Divider */}
            <div className="flex items-center gap-4 my-6">
              <div className="flex-1 h-px bg-gray-700" />
              <span className="text-gray-500 text-xs">or</span>
              <div className="flex-1 h-px bg-gray-700" />
            </div>

            {/* Google Sign Up */}
            <button
              onClick={handleGoogleSignUp}
              disabled={googleLoading}
              className="w-full bg-white hover:bg-gray-100 disabled:opacity-50 disabled:cursor-not-allowed 
                text-gray-700 font-medium py-3.5 rounded-xl transition-all duration-200 
                flex items-center justify-center gap-3 shadow-lg hover:shadow-xl
                hover:scale-[1.02] active:scale-[0.98]"
            >
              {googleLoading ? (
                <Loader2 className="w-5 h-5 animate-spin" />
              ) : (
                <>
                  <GoogleIcon />
                  Continue with Google
                </>
              )}
            </button>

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
