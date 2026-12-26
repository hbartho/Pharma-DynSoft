import React, { createContext, useState, useContext, useEffect, useCallback, useRef } from 'react';
import { toast } from 'sonner';
import { useAutoLogout } from '../hooks/useAutoLogout';
import { queryClient } from '../lib/queryClient';
import { getUserData, saveUserData, clearUserData } from '../services/indexedDB';
import { syncData, forceFullSync } from '../services/syncService';
import api from '../services/api';

const AuthContext = createContext();
const DEVICE_TOKEN_KEY = 'dynsoft_trusted_device';

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const loggingOut = useRef(false);
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncProgress, setSyncProgress] = useState(null);

  useEffect(() => {
    loadUserData();
  }, []);

  const loadUserData = async () => {
    try {
      const userData = await getUserData();
      if (userData) {
        setUser(userData.user);
        setToken(userData.token);
      }
    } catch (error) {
      console.error('Error loading user data:', error);
    } finally {
      setLoading(false);
    }
  };

  // Synchronisation automatique après connexion
  const performLoginSync = async () => {
    if (!navigator.onLine) {
      console.log('Offline - skipping login sync');
      return { success: false, message: 'Offline' };
    }

    setIsSyncing(true);
    setSyncProgress({ phase: 'starting', message: 'Synchronisation des données...' });

    try {
      // Force une synchronisation complète pour avoir toutes les données
      const result = await forceFullSync();
      
      if (result.success) {
        setSyncProgress({ phase: 'complete', message: `Synchronisation terminée! (${result.pulled} éléments)` });
        console.log('Sync completed:', result);
      } else {
        setSyncProgress({ phase: 'error', message: result.message || 'Erreur de synchronisation' });
      }

      // Effacer le message après un court délai
      setTimeout(() => {
        setSyncProgress(null);
        setIsSyncing(false);
      }, 1500);

      return result;
    } catch (error) {
      console.error('Login sync error:', error);
      setSyncProgress({ phase: 'error', message: 'Erreur de synchronisation' });
      setTimeout(() => {
        setSyncProgress(null);
        setIsSyncing(false);
      }, 2000);
      return { success: false, message: error.message };
    }
  };

  const completeLogin = async (data) => {
    const { access_token, user: userData } = data;
    queryClient.clear();
    await saveUserData(userData, access_token);
    setUser(userData);
    setToken(access_token);
    sessionStorage.removeItem('adminShiftModalDismissed');
    setTimeout(() => { performLoginSync(); }, 500);
    return { success: true, user: userData };
  };

  // Second facteur (code SMS) : échange le code contre le jeton
  const verifyTwoFactor = async (challengeId, code, rememberDevice = false) => {
    try {
      const response = await api.post('/auth/2fa/verify', { challenge_id: challengeId, code, remember_device: rememberDevice });
      if (response.data?.device_token) {
        localStorage.setItem(DEVICE_TOKEN_KEY, response.data.device_token);
      }
      return await completeLogin(response.data);
    } catch (error) {
      return { success: false, status: error.response?.status, message: error.response?.data?.detail || 'Code invalide' };
    }
  };

  const resendTwoFactor = async (challengeId) => {
    try {
      const response = await api.post('/auth/2fa/resend', { challenge_id: challengeId });
      return { success: true, ...response.data };
    } catch (error) {
      return { success: false, status: error.response?.status, message: error.response?.data?.detail || 'Envoi impossible' };
    }
  };

  const login = async (email, password) => {
    try {
      const response = await api.post('/auth/login', { email, password, device_token: localStorage.getItem(DEVICE_TOKEN_KEY) || null });
      if (response.data?.two_factor_required) {
        return { success: false, twoFactor: response.data };
      }
      const { access_token, user: userData } = response.data;
      
      queryClient.clear();
      await saveUserData(userData, access_token);
      setUser(userData);
      setToken(access_token);
      sessionStorage.removeItem('adminShiftModalDismissed');
      
      // Déclencher la synchronisation après connexion (en arrière-plan)
      // Ne pas bloquer le login, la sync se fait en parallèle
      setTimeout(() => {
        performLoginSync();
      }, 500);
      
      return { success: true, user: userData };
    } catch (error) {
      return { success: false, status: error.response?.status, message: error.response?.data?.detail || 'Login failed' };
    }
  };

  // Après un changement de mot de passe : l'ancien jeton est refusé, cette session continue avec le nouveau
  const replaceToken = useCallback(async (newToken) => {
    if (!newToken || !user) return;
    await saveUserData(user, newToken);
    setToken(newToken);
  }, [user]);

  const register = async (userData) => {
    try {
      await api.post('/auth/register', userData);
      return { success: true };
    } catch (error) {
      return { success: false, message: error.response?.data?.detail || 'Registration failed' };
    }
  };

  const logout = useCallback(async (opts = {}) => {
    // Ferme la session côté serveur (jeton refusé ensuite) ; sans réponse sous 2 s, on continue
    if (!loggingOut.current) {
      loggingOut.current = true;
      try {
        await Promise.race([api.post('/auth/logout'), new Promise((r) => setTimeout(r, 2000))]);
      } catch (e) { /* hors ligne ou session déjà fermée */ }
      loggingOut.current = false;
    }
    await clearUserData();
    queryClient.clear();
    sessionStorage.removeItem('adminShiftModalDismissed');
    setUser(null);
    setToken(null);
    setIsSyncing(false);
    setSyncProgress(null);
    if (opts.auto) {
      toast.info('Session fermée automatiquement', { description: `Déconnexion pour ${opts.reason}. Veuillez vous reconnecter.`, duration: 8000 });
    }
  }, []);

  // Déconnexion auto : mise en veille du PC (fermeture d'onglet = session vidée)
  useAutoLogout(!!user, logout);

  const value = {
    user,
    token,
    loading,
    login,
    verifyTwoFactor,
    resendTwoFactor,
    register,
    replaceToken,
    logout,
    isAuthenticated: !!user,
    isSyncing,
    syncProgress,
    performLoginSync,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};