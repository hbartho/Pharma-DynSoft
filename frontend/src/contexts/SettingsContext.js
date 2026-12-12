import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import api from '../services/api';
import { useAuth } from './AuthContext';
import { formatCurrency, getCurrencySymbol } from '../services/currencyService';
import { setAppTimezone } from '../services/dateService';
import { getVocabulary, getRoleLabel, isFeatureEnabled, getAppName } from '../config/businessVocabulary';

const SettingsContext = createContext();

// Default settings pour utilisation hors contexte
const DEFAULT_SETTINGS = {
  currency: 'GNF',
  stock_valuation_method: 'weighted_average',
  pharmacy_name: '',
  low_stock_threshold: 10,
  timezone: 'Africa/Conakry',
  business_type: 'pharmacy',
  allow_decimal_qty: false,
};

export const useSettings = () => {
  const context = useContext(SettingsContext);
  if (!context) {
    // Retourner des valeurs par défaut si le contexte n'est pas disponible
    const vocab = getVocabulary('pharmacy');
    return {
      settings: DEFAULT_SETTINGS,
      loading: false,
      initialized: false,
      formatAmount: (amount) => formatCurrency(amount, DEFAULT_SETTINGS.currency),
      currencySymbol: getCurrencySymbol(DEFAULT_SETTINGS.currency),
      currency: DEFAULT_SETTINGS.currency,
      stockValuationMethod: DEFAULT_SETTINGS.stock_valuation_method,
      pharmacyName: DEFAULT_SETTINGS.pharmacy_name,
      lowStockThreshold: DEFAULT_SETTINGS.low_stock_threshold,
      refreshSettings: () => {},
      updateSettings: async () => false,
      // Nouvelles propriétés pour boutiques
      businessType: 'pharmacy',
      isShop: false,
      isPharmacy: true,
      allowDecimalQty: false,
      vocabulary: vocab,
      getRoleLabel: (role) => getRoleLabel(role, 'pharmacy'),
      isFeatureEnabled: (feature) => isFeatureEnabled(feature, 'pharmacy'),
      appName: 'DynPharma',
    };
  }
  return context;
};

export const SettingsProvider = ({ children }) => {
  // Initialiser avec les valeurs du cache localStorage si disponibles
  const [settings, setSettings] = useState(() => {
    const cached = localStorage.getItem('app_settings');
    if (cached) {
      try {
        const parsed = JSON.parse(cached);
        return { ...DEFAULT_SETTINGS, ...parsed };
      } catch (e) {
        return DEFAULT_SETTINGS;
      }
    }
    return DEFAULT_SETTINGS;
  });
  const [loading, setLoading] = useState(true);
  const [initialized, setInitialized] = useState(false);
  const [lastFetchTime, setLastFetchTime] = useState(null);

  // Cache duration in milliseconds (5 minutes)
  const CACHE_DURATION = 5 * 60 * 1000;

  const loadSettings = useCallback(async (forceRefresh = false) => {
    // Vérifier le cache si pas de force refresh
    if (!forceRefresh && lastFetchTime && (Date.now() - lastFetchTime) < CACHE_DURATION) {
      setLoading(false);
      return;
    }
    
    try {
      const response = await api.get('/settings');
      const newSettings = {
        stock_valuation_method: response.data.stock_valuation_method || 'weighted_average',
        currency: response.data.currency || 'GNF',
        pharmacy_name: response.data.pharmacy_name || response.data.shop_name || '',
        low_stock_threshold: response.data.low_stock_threshold || 10,
        timezone: response.data.timezone || 'Africa/Conakry',
        business_type: response.data.business_type || 'pharmacy',
        allow_decimal_qty: response.data.allow_decimal_qty || false,
      };
      setSettings(newSettings);
      setAppTimezone(newSettings.timezone);
      setLastFetchTime(Date.now());
      setInitialized(true);
      
      // Sauvegarder dans localStorage pour persistance
      localStorage.setItem('app_settings', JSON.stringify(newSettings));
    } catch (error) {
      // Si erreur 401 (non authentifié), c'est normal - pas de settings à charger
      if (error.response?.status === 401) {
        setLoading(false);
        return;
      }
      console.error('Error loading settings:', error);
      // Essayer de charger depuis localStorage en cas d'erreur
      const cached = localStorage.getItem('app_settings');
      if (cached) {
        try {
          const parsed = JSON.parse(cached);
          setSettings(parsed);
          setAppTimezone(parsed.timezone);
          setInitialized(true);
        } catch (e) {
          // Garder les valeurs par défaut
        }
      }
    } finally {
      setLoading(false);
    }
  }, [lastFetchTime, CACHE_DURATION]);

  const updateSettings = useCallback(async (newSettings) => {
    try {
      await api.put('/settings', newSettings);
      setSettings(prev => {
        const updated = { ...prev, ...newSettings };
        localStorage.setItem('app_settings', JSON.stringify(updated));
        setAppTimezone(updated.timezone);
        return updated;
      });
      setLastFetchTime(Date.now());
      return true;
    } catch (error) {
      console.error('Error updating settings:', error);
      return false;
    }
  }, []);

  const refreshSettings = useCallback(() => {
    loadSettings(true); // Force refresh
  }, [loadSettings]);

  // Fonction utilitaire pour formater les montants avec la devise actuelle - mémoïsée
  const formatAmount = useCallback((amount) => {
    return formatCurrency(amount || 0, settings.currency);
  }, [settings.currency]);

  // Fonction pour obtenir le symbole de la devise actuelle - mémoïsée
  const currencySymbol = useMemo(() => 
    getCurrencySymbol(settings.currency), 
    [settings.currency]
  );

  // Valeurs dérivées mémoïsées
  const derivedValues = useMemo(() => {
    const businessType = settings.business_type || 'pharmacy';
    const vocab = getVocabulary(businessType);
    return {
      currency: settings.currency,
      stockValuationMethod: settings.stock_valuation_method,
      pharmacyName: settings.pharmacy_name,
      lowStockThreshold: settings.low_stock_threshold,
      // Nouvelles propriétés pour boutiques
      businessType,
      isShop: businessType === 'shop',
      isPharmacy: businessType === 'pharmacy',
      allowDecimalQty: settings.allow_decimal_qty || false,
      vocabulary: vocab,
      appName: getAppName(businessType),
    };
  }, [settings]);

  const { user } = useAuth();
  const userKey = user ? `${user.id || user.email}-${user.tenant_id || user.tenant_slug || ''}` : null;

  // Recharger les settings à chaque connexion / changement de compte
  useEffect(() => {
    if (userKey) {
      loadSettings(true);
    } else {
      localStorage.removeItem('app_settings');
      setSettings(DEFAULT_SETTINGS);
      setLastFetchTime(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userKey]);

  // Thème couleur : bleu ciel pour les boutiques connectées
  useEffect(() => {
    document.documentElement.classList.toggle('theme-shop', !!userKey && settings.business_type === 'shop');
  }, [userKey, settings.business_type]);

  useEffect(() => {
    
    // Écouter les changements de storage (login/logout)
    const handleStorageChange = (e) => {
      if (e.key === 'token') {
        loadSettings(true);
      }
    };
    window.addEventListener('storage', handleStorageChange);
    
    // Écouter l'événement custom de login
    const handleLogin = () => {
      loadSettings(true);
    };
    window.addEventListener('user-login', handleLogin);
    
    return () => {
      window.removeEventListener('storage', handleStorageChange);
      window.removeEventListener('user-login', handleLogin);
    };
  }, [loadSettings]);

  // Fonctions utilitaires pour le type de business
  const getRoleLabelFn = useCallback((role) => {
    return getRoleLabel(role, settings.business_type || 'pharmacy');
  }, [settings.business_type]);

  const isFeatureEnabledFn = useCallback((feature) => {
    return isFeatureEnabled(feature, settings.business_type || 'pharmacy');
  }, [settings.business_type]);

  // Valeur du contexte mémoïsée pour éviter les re-renders inutiles
  const contextValue = useMemo(() => ({
    settings,
    loading,
    initialized,
    updateSettings,
    refreshSettings,
    formatAmount,
    currencySymbol,
    ...derivedValues,
    getRoleLabel: getRoleLabelFn,
    isFeatureEnabled: isFeatureEnabledFn,
  }), [settings, loading, initialized, updateSettings, refreshSettings, formatAmount, currencySymbol, derivedValues, getRoleLabelFn, isFeatureEnabledFn]);

  return (
    <SettingsContext.Provider value={contextValue}>
      {children}
    </SettingsContext.Provider>
  );
};

export default SettingsContext;
