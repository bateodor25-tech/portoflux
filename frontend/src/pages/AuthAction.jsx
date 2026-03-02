import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useTranslation } from '../context/LanguageContext.jsx';

// This page handles Firebase auth redirects (password reset, email verification, etc.)
// and redirects to our custom pages
export default function AuthAction() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [error, setError] = useState('');

  useEffect(() => {
    const mode = searchParams.get('mode');
    const oobCode = searchParams.get('oobCode');
    const continueUrl = searchParams.get('continueUrl');

    if (!mode || !oobCode) {
      setError('Invalid or missing parameters');
      return;
    }

    // Handle different Firebase auth modes
    switch (mode) {
      case 'resetPassword':
        // Redirect to our custom reset password page with the code
        navigate(`/reset-password?oobCode=${oobCode}`, { replace: true });
        break;
      
      case 'verifyEmail':
        // For email verification, could redirect to a verify page
        navigate(`/verify-email?oobCode=${oobCode}`, { replace: true });
        break;
      
      default:
        // Unknown mode, redirect to login
        navigate('/login', { replace: true });
    }
  }, [searchParams, navigate]);

  if (error) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center px-4">
        <div className="text-center">
          <p className="text-red-400 mb-4">{error}</p>
          <button 
            onClick={() => navigate('/login')}
            className="text-emerald-400 hover:text-emerald-300"
          >
            {t('auth.goToLogin')}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center">
      <div className="flex flex-col items-center gap-4">
        <Loader2 className="w-8 h-8 text-emerald-500 animate-spin" />
        <p className="text-gray-400">Redirecting...</p>
      </div>
    </div>
  );
}
