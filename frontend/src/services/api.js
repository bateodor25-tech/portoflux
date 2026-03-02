import axios from 'axios';

const API_URL = 'https://portoflux-backend-307133156759.europe-west1.run.app';

const api = axios.create({
  baseURL: API_URL,
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) config.headers.Authorization = `Bearer ${token}`;
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      // Don't redirect automatically - let pages handle this
    }
    return Promise.reject(error);
  }
);

export const authService = {
  register: (data) => api.post('/auth/register', data),
  login: (data) => api.post('/auth/login', data),
  getMe: () => api.get('/auth/me'),
};

export const userService = {
  updateProfile: (data) => api.put('/auth/me', data),
  changePassword: (data) => api.put('/auth/me/password', data),
};

export const portfolioService = {
  getAll: () => api.get('/portfolio/'),
  create: (data) => api.post('/portfolio/', data),
  delete: (id) => api.delete(`/portfolio/${id}`),
  getHoldings: (id) => api.get(`/portfolio/${id}/holdings`),
  getTransactions: (id) => api.get(`/portfolio/${id}/transactions`),
  addTransaction: (id, data) => api.post(`/portfolio/${id}/transactions`, data),
  updateTransaction: (portfolioId, transactionId, data) =>
    api.put(`/portfolio/${portfolioId}/transactions/${transactionId}`, data),
  deleteTransaction: (portfolioId, transactionId) =>
    api.delete(`/portfolio/${portfolioId}/transactions/${transactionId}`),
};

export const screenerService = {
  getStocks:        () => api.get('/screener/stocks'),
  getSectors:       () => api.get('/screener/sectors'),
  triggerRefresh:   () => api.post('/screener/refresh'),
  getRefreshStatus: () => api.get('/screener/refresh/status'),
  getSaved:         () => api.get('/screener/saved'),
  saveScreener:     (payload) => api.post('/screener/saved', payload),
  deleteScreener:   (id) => api.delete(`/screener/saved/${id}`),
};

export const analysisService = {
  getStatistics:  (portfolioId) => api.get(`/analysis/${portfolioId}/statistics`),
  getMonteCarlo:  (portfolioId, simulations = 500, days = 252) => api.get(`/analysis/${portfolioId}/monte-carlo?simulations=${simulations}&days=${days}`),
  getMarkowitz:   (portfolioId, maxWeight = 100, minWeight = 0) => api.get(`/analysis/${portfolioId}/markowitz?max_weight=${maxWeight}&min_weight=${minWeight}&n_portfolios=10000`),
};

export const stockService = {
  getInfo:      (ticker) => api.get(`/stocks/${ticker}/info`),
  getHistory:   (ticker, period = '1y') => api.get(`/stocks/${ticker}/history?period=${period}`),
  getIntraday:  (ticker) => api.get(`/stocks/${ticker}/intraday`),
  getNews:      (ticker) => api.get(`/stocks/${ticker}/news`),
  search:       (query) => api.get(`/stocks/search/${query}`),
  getFluxScore: (ticker) => api.get(`/stocks/${ticker}/flux-score`),
  getCandles:   (ticker, resolution, days) => api.get(`/stocks/${ticker}/candles`, { params: { resolution, days } }),
  getBeta:      (ticker) => api.get(`/stocks/${ticker}/beta`),
};

export const watchlistService = {
  getAll: () => api.get('/watchlist/'),
  add: (data) => api.post('/watchlist/', data),
  update: (id, data) => api.patch(`/watchlist/${id}`, data),
  remove: (id) => api.delete(`/watchlist/${id}`),
};

export default api;