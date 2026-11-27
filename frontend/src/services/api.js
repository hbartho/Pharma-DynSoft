import axios from 'axios';
import { getUserData, clearUserData } from './indexedDB';
import { toast } from 'sonner';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const api = axios.create({
  baseURL: API,
  headers: {
    'Cache-Control': 'no-cache',
    'Pragma': 'no-cache',
    'Expires': '0'
  }
});

// Request interceptor to add token
api.interceptors.request.use(
  async (config) => {
    const userData = await getUserData();
    if (userData && userData.token) {
      config.headers.Authorization = `Bearer ${userData.token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor for error handling
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 423) {
      toast.warning('Consultation seule', {
        id: 'mirror-readonly',
        description: 'Cette pharmacie est synchronisée depuis son serveur local : les modifications se font sur place.',
      });
    }
    if (error.response?.status === 403 && String(error.response?.data?.detail || '').startsWith('TENANT_DISABLED')) {
      await clearUserData();
      toast.error('Pharmacie désactivée', { id: 'tenant-disabled', description: 'Cette pharmacie est désactivée. Contactez DynSoft.' });
      setTimeout(() => { window.location.href = '/login'; }, 1500);
    }
    if (error.response?.status === 401 && !error.config?.url?.includes('/auth/login') && !error.config?.url?.includes('/auth/2fa/')) {
      const errorDetail = error.response?.data?.detail || '';
      
      // Vérifier si c'est une session invalidée (connexion depuis un autre appareil)
      if (errorDetail.includes('SESSION_INVALIDATED')) {
        // Effacer les données locales
        await clearUserData();
        
        // Afficher un message et rediriger
        toast.error('Session fermée', { description: 'Vous vous êtes connecté depuis un autre appareil.' });
        setTimeout(() => { window.location.href = '/login'; }, 1200);
      } else {
        // Token expiré ou invalide - rediriger simplement
        await clearUserData();
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;