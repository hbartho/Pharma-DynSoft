import React, { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import { queryClient } from './lib/queryClient';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { ConfirmProvider } from './components/ConfirmDialog';
import { OfflineProvider } from './contexts/OfflineContext';
import { SettingsProvider, useSettings } from './contexts/SettingsContext';

const PharmacyOnly = ({ children }) => {
  const { isShop } = useSettings();
  return isShop ? <Navigate to="/" replace /> : children;
};
import { Toaster } from './components/ui/sonner';
import { initDB } from './services/indexedDB';
import { autoSync } from './services/syncService';

import Login from './pages/Login';
import PublicSearchResults from './pages/PublicSearchResults';
import Register from './pages/Register';
import Dashboard from './pages/Dashboard';
import Products from './pages/Products';
import Sales from './pages/Sales';
import Customers from './pages/Customers';
import Suppliers from './pages/Suppliers';
import Supplies from './pages/Supplies';
import Reports from './pages/Reports';
import Users from './pages/Users';
import Settings from './pages/Settings';
import PriceManagement from './pages/PriceManagement';
import PaymentMethods from './pages/PaymentMethods';
import Debts from './pages/Debts';
import SupplierDebts from './pages/SupplierDebts';
import Expenses from './pages/Expenses';
import Payroll from './pages/Payroll';
import Insurance from './pages/Insurance';
import InsuranceClaims from './pages/InsuranceClaims';
import ShiftsHistory from './pages/ShiftsHistory';
import ShiftSchedules from './pages/ShiftSchedules';
import StockLosses from './pages/StockLosses';
import Inventory from './pages/Inventory';
import StockMovements from './pages/StockMovements';
import PromoCodes from './pages/PromoCodes';
import DiscountRules from './pages/DiscountRules';
import DiscountHistory from './pages/DiscountHistory';
import PlatformAdmin from './pages/PlatformAdmin';
import PWAInstallPrompt from './components/PWAInstallPrompt';
import { hasPageAccess, firstAccessiblePath } from './config/pagesAccess';
import SetupWizard from './pages/SetupWizard';
import api from './services/api';

// Garde d'accès par page : respecte les permissions personnalisées de l'utilisateur
const PermissionGate = ({ children }) => {
  const { user } = useAuth();
  const location = useLocation();

  if (!user || user.role === 'super_admin') return children;
  if (hasPageAccess(user, location.pathname)) return children;

  const fallback = firstAccessiblePath(user);
  if (fallback && fallback !== location.pathname) {
    return <Navigate to={fallback} replace />;
  }
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50">
      <p className="text-slate-600">Aucun accès configuré pour votre compte. Contactez votre administrateur.</p>
    </div>
  );
};

const ProtectedRoute = ({ children }) => {
  const { isAuthenticated, loading, user } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-teal-700 mx-auto mb-4"></div>
          <p className="text-slate-600" style={{ fontFamily: 'Inter, sans-serif' }}>
            Chargement...
          </p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" />;
  }

  if (user?.role === 'super_admin') {
    return <Navigate to="/platform" />;
  }

  return <PermissionGate>{children}</PermissionGate>;
};

// Role-based protected route
const RoleProtectedRoute = ({ children, allowedRoles }) => {
  const { isAuthenticated, loading, user } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-teal-700 mx-auto mb-4"></div>
          <p className="text-slate-600" style={{ fontFamily: 'Inter, sans-serif' }}>
            Chargement...
          </p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" />;
  }

  if (allowedRoles && !allowedRoles.includes(user?.role)) {
    return <Navigate to="/dashboard" />;
  }

  if (user?.role !== 'super_admin') {
    return <PermissionGate>{children}</PermissionGate>;
  }

  return children;
};

// Serveur local non installé : l'assistant d'installation remplace toute l'application
const SetupGate = ({ children }) => {
  const [status, setStatus] = useState(undefined);
  const [stopped, setStopped] = useState('');
  const load = React.useCallback(async () => {
    try {
      const res = await api.get('/setup/status');
      setStatus(res.data);
      setStopped('');
    } catch (e) {
      setStatus((s) => s || null);
      setStopped(e.response?.data?.maintenance ? e.response.data.detail : '');
    }
  }, []);
  useEffect(() => { load(); }, [load]);
  // Serveur arrêté par une mise à jour en échec : on revérifie chaque minute, la caisse hors ligne reste utilisable
  useEffect(() => {
    if (!stopped) return undefined;
    const id = setInterval(load, 60000);
    return () => clearInterval(id);
  }, [stopped, load]);
  if (status === undefined) {
    return <div className="min-h-screen flex items-center justify-center bg-slate-50"><div className="animate-spin rounded-full h-10 w-10 border-b-2 border-teal-700" /></div>;
  }
  if (status?.needs_setup) return <SetupWizard status={status} onInstalled={() => { setStatus(null); window.location.href = '/login'; }} />;
  return (
    <>
      {stopped && (
        <div role="alert" className="sticky top-0 z-[100] bg-red-700 px-4 py-3 text-center text-sm font-medium text-white" data-testid="server-stopped-banner">{stopped}</div>
      )}
      {children}
    </>
  );
};

const AppRoutes = () => {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/recherche" element={<PublicSearchResults />} />
      <Route path="/register" element={<Register />} />
      <Route
        path="/platform"
        element={
          <RoleProtectedRoute allowedRoles={['super_admin']}>
            <PlatformAdmin />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <Dashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/products"
        element={
          <RoleProtectedRoute allowedRoles={['admin', 'pharmacien']}>
            <Products />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/sales"
        element={
          <ProtectedRoute>
            <Sales />
          </ProtectedRoute>
        }
      />
      <Route
        path="/customers"
        element={
          <ProtectedRoute>
            <Customers />
          </ProtectedRoute>
        }
      />
      <Route
        path="/suppliers"
        element={
          <RoleProtectedRoute allowedRoles={['admin', 'pharmacien']}>
            <Suppliers />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/supplies"
        element={
          <RoleProtectedRoute allowedRoles={['admin', 'pharmacien', 'caissier']}>
            <Supplies />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/reports"
        element={
          <RoleProtectedRoute allowedRoles={['admin', 'pharmacien']}>
            <Reports />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/users"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <Users />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/settings"
        element={
          <RoleProtectedRoute allowedRoles={['admin', 'super_admin']}>
            <Settings />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/price-management"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <PriceManagement />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/payment-methods"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <PaymentMethods />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/debts"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <Debts />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/supplier-debts"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <SupplierDebts />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/expenses"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <Expenses />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/payroll"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <Payroll />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/insurance"
        element={
          <RoleProtectedRoute allowedRoles={['admin', 'pharmacien', 'caissier']}>
            <PharmacyOnly><Insurance /></PharmacyOnly>
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/insurance-claims"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <PharmacyOnly><InsuranceClaims /></PharmacyOnly>
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/shifts"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <ShiftsHistory />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/shift-schedules"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <ShiftSchedules />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/stock-losses"
        element={
          <ProtectedRoute>
            <StockLosses />
          </ProtectedRoute>
        }
      />
      <Route
        path="/inventory"
        element={
          <ProtectedRoute>
            <Inventory />
          </ProtectedRoute>
        }
      />
      <Route
        path="/stock-movements"
        element={
          <ProtectedRoute>
            <StockMovements />
          </ProtectedRoute>
        }
      />
      <Route
        path="/promo-codes"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <PromoCodes />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/discount-rules"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <DiscountRules />
          </RoleProtectedRoute>
        }
      />
      <Route
        path="/discount-history"
        element={
          <RoleProtectedRoute allowedRoles={['admin']}>
            <DiscountHistory />
          </RoleProtectedRoute>
        }
      />
      <Route path="/" element={<Navigate to="/dashboard" />} />
      <Route path="*" element={<Navigate to="/dashboard" />} />
    </Routes>
  );
};

function App() {
  useEffect(() => {
    // Initialize IndexedDB
    initDB();
    
    // Start auto-sync
    autoSync();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <SettingsProvider>
          <OfflineProvider>
            <BrowserRouter>
              <ConfirmProvider>
                <SetupGate>
                  <AppRoutes />
                </SetupGate>
                <Toaster position="top-right" richColors />
                <PWAInstallPrompt />
              </ConfirmProvider>
            </BrowserRouter>
          </OfflineProvider>
        </SettingsProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;