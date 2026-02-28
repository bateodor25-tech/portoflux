import { createContext, useContext, useState, useEffect } from 'react';
import { authService, userService } from '../services/api';
import api from '../services/api';
import { signInWithGoogle, firebaseSignOut } from '../services/firebase';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem('token');
    const savedUser = localStorage.getItem('user');
    if (token && savedUser) {
      try {
        // Handle case where savedUser is "undefined" string or invalid JSON
        if (savedUser === 'undefined' || savedUser === 'null') {
          throw new Error('Invalid user data');
        }
        const parsedUser = JSON.parse(savedUser);
        // Ensure parsed user is an object with id
        if (parsedUser && typeof parsedUser === 'object' && parsedUser.id) {
          setUser(parsedUser);
        } else {
          throw new Error('Invalid user object');
        }
      } catch (e) {
        // Invalid JSON in localStorage, clear it
        console.error('[Auth] Invalid user data in localStorage, clearing:', e);
        localStorage.removeItem('token');
        localStorage.removeItem('user');
      }
    }
    setLoading(false);
  }, []);

  const login = async (email, password) => {
    const response = await authService.login({ email, password });
    const { access_token } = response.data;
    localStorage.setItem('token', access_token);
    const userResponse = await authService.getMe();
    const userData = userResponse.data;
    
    if (!userData || !userData.id) {
      throw new Error('Failed to get user data');
    }
    
    localStorage.setItem('user', JSON.stringify(userData));
    setUser(userData);
    return userData;
  };

  const register = async (email, username, password) => {
    const response = await authService.register({ email, username, password });
    return response.data;
  };

  const logout = async () => {
    // Sign out from Firebase (in case of Google auth)
    await firebaseSignOut();
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
  };

  // Google Sign In
  const googleLogin = async () => {
    // Sign in with Firebase
    const firebaseResult = await signInWithGoogle();
    if (!firebaseResult.success) {
      throw new Error(firebaseResult.error || 'Google sign in failed');
    }

    // Send Firebase token to backend to verify and get/create user
    const response = await api.post('/auth/google', {
      id_token: firebaseResult.idToken,
    });
    
    const { access_token, user: userData } = response.data;
    
    if (!userData || !userData.id) {
      throw new Error('Invalid user data received from server');
    }
    
    localStorage.setItem('token', access_token);
    localStorage.setItem('user', JSON.stringify(userData));
    setUser(userData);
    return userData;
  };

  // Actualizeaza datele userului (profil + preferinte)
  const updateUser = async (data) => {
    const response = await userService.updateProfile(data);
    const updated = { ...user, ...response.data };
    localStorage.setItem('user', JSON.stringify(updated));
    setUser(updated);
    return updated;
  };

  return (
    <AuthContext.Provider value={{ user, login, register, logout, loading, updateUser, googleLogin }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth trebuie folosit in AuthProvider');
  return context;
};