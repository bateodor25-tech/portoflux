import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../context/AuthContext.jsx';

// Rate-urile se fetchuiesc live de la frankfurter.app (gratuit, fara API key)
// Cache in sessionStorage ca sa nu facem request la fiecare render
const CACHE_KEY = 'fx_rates';
const CACHE_TTL = 60 * 60 * 1000; // 1 ora

const CURRENCY_SYMBOLS = {
  USD: '$',
  EUR: '€',
  RON: 'lei',
};

const CURRENCY_LOCALES = {
  USD: 'en-US',
  EUR: 'de-DE',
  RON: 'ro-RO',
};

async function fetchRates() {
  // Verifica cache
  try {
    const cached = sessionStorage.getItem(CACHE_KEY);
    if (cached) {
      const { rates, timestamp } = JSON.parse(cached);
      if (Date.now() - timestamp < CACHE_TTL) return rates;
    }
  } catch {}

  // Fetch live
  const res = await fetch('https://api.frankfurter.app/latest?from=USD&to=EUR,RON');
  const data = await res.json();
  const rates = { USD: 1, EUR: data.rates.EUR, RON: data.rates.RON };

  try {
    sessionStorage.setItem(CACHE_KEY, JSON.stringify({ rates, timestamp: Date.now() }));
  } catch {}

  return rates;
}

export function useCurrency() {
  const { user } = useAuth();
  const currency = user?.currency || 'USD';
  const [rates, setRates] = useState({ USD: 1, EUR: 0.92, RON: 4.58 }); // fallback

  useEffect(() => {
    fetchRates().then(setRates).catch(() => {}); // foloseste fallback daca fetch esueaza
  }, []);

  // Converteste din USD la moneda selectata
  const convert = useCallback((usdValue) => {
    if (usdValue == null) return null;
    return usdValue * (rates[currency] ?? 1);
  }, [rates, currency]);

  // Formateaza valoarea deja convertita
  const format = useCallback((usdValue, decimals = 2) => {
    if (usdValue == null) return 'N/A';
    const converted = convert(usdValue);
    const symbol = CURRENCY_SYMBOLS[currency] ?? currency;

    if (currency === 'RON') {
      return `${converted.toLocaleString('ro-RO', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      })} ${symbol}`;
    }

    return `${symbol}${converted.toLocaleString(CURRENCY_LOCALES[currency] ?? 'en-US', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    })}`;
  }, [convert, currency]);

  // Formateaza sume mari (Market Cap etc.)
  const formatLarge = useCallback((usdValue) => {
    if (usdValue == null) return 'N/A';
    const converted = convert(usdValue);
    const symbol = CURRENCY_SYMBOLS[currency] ?? currency;
    const suffix = currency === 'RON' ? ` ${symbol}` : '';
    const prefix = currency !== 'RON' ? symbol : '';

    if (converted >= 1e12) return `${prefix}${(converted / 1e12).toFixed(2)}T${suffix}`;
    if (converted >= 1e9) return `${prefix}${(converted / 1e9).toFixed(2)}B${suffix}`;
    if (converted >= 1e6) return `${prefix}${(converted / 1e6).toFixed(2)}M${suffix}`;
    return format(usdValue);
  }, [convert, format, currency]);

  const symbol = CURRENCY_SYMBOLS[currency] ?? currency;

  return { format, formatLarge, convert, currency, symbol };
}