import { createContext, useContext, useState, useEffect } from 'react';
import { useAuth } from './AuthContext.jsx';
import en from '../locales/en.json';
import ro from '../locales/ro.json';

const translations = { en, ro };

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const { user } = useAuth();
  const [lang, setLang] = useState('en');

  useEffect(() => {
    if (user?.language) setLang(user.language);
  }, [user?.language]);

  // Suporta interpolari de tip {{variable}}
  const t = (key, vars = {}) => {
    const keys = key.split('.');
    let val = translations[lang];
    for (const k of keys) {
      val = val?.[k];
    }
    if (!val) return key;
    if (typeof val === 'string' && Object.keys(vars).length > 0) {
      return val.replace(/\{\{(\w+)\}\}/g, (_, k) => vars[k] ?? `{{${k}}}`);
    }
    return val;
  };

  const changeLanguage = (newLang) => setLang(newLang);

  return (
    <LanguageContext.Provider value={{ t, lang, changeLanguage }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useTranslation() {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error('useTranslation trebuie folosit in LanguageProvider');
  return { t: ctx.t, i18n: { language: ctx.lang, changeLanguage: ctx.changeLanguage } };
}