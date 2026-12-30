import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Badge } from '../components/ui/badge';
import { Switch } from '../components/ui/switch';
import { Checkbox } from '../components/ui/checkbox';
import { OpeningHoursEditor, defaultOpeningHours } from '../components/OpeningHoursEditor';
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from '../components/ui/dialog';
import { toast } from 'sonner';
import {
  Building2, Plus, Users, LogOut, Trash2, ShieldCheck, KeyRound, Loader2, Store, TrendingUp, CloudUpload, Copy, RotateCcw, Search, Clock, MapPin, UserRound, Database, Eye, EyeOff, X, Save,
  Wallet,
  ShoppingBag, Settings as SettingsIcon,
} from 'lucide-react';
import { PharmacyResetDialog } from '../components/PharmacyResetDialog';
import { SubscriptionsPanel } from '../components/platform/SubscriptionsPanel';

const fmtGNF = (n) => `${Math.round(n || 0).toLocaleString('fr-FR')} GNF`;

const emptyForm = {
  name: '', slug: '', address: '', phone: '', email: '',
  admin_first_name: '', admin_last_name: '', admin_email: '', admin_password: '', admin_phone: '',
  import_products: false, source_slug: 'pharmacie_centrale',
  opening_hours: defaultOpeningHours(),
  business_type: 'pharmacy',  // 'pharmacy' ou 'shop'
};

export default function PlatformAdmin() {
  const { user, logout, replaceToken } = useAuth();
  const navigate = useNavigate();
  const [pharmacies, setPharmacies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState('');
  const [resetTarget, setResetTarget] = useState(null);
  const [hoursTarget, setHoursTarget] = useState(null);
  const [hoursForm, setHoursForm] = useState(null);
  const [savingHours, setSavingHours] = useState(false);
  const [resetForm, setResetForm] = useState({ email: '', new_password: '', phone: '' });
  const [showOwnPassword, setShowOwnPassword] = useState(false);
  const [tab, setTab] = useState('pharmacies');
  const [isLocalServer, setIsLocalServer] = useState(false);
  const [showAdminPw, setShowAdminPw] = useState(false);
  const [ownPwForm, setOwnPwForm] = useState({ current_password: '', new_password: '' });
  const [stats, setStats] = useState(null);
  const [syncTarget, setSyncTarget] = useState(null);
  const [syncToken, setSyncToken] = useState('');
  const [syncBusy, setSyncBusy] = useState(false);
  const [dataResetTarget, setDataResetTarget] = useState(null);

  const generateSyncToken = async () => {
    setSyncBusy(true);
    try {
      const res = await api.post(`/platform/pharmacies/${syncTarget.slug}/sync-token`);
      setSyncToken(res.data.token);
      toast.success('Jeton généré — la copie cloud passe en consultation seule');
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur');
    } finally { setSyncBusy(false); }
  };

  const revokeSyncToken = async () => {
    setSyncBusy(true);
    try {
      await api.delete(`/platform/pharmacies/${syncTarget.slug}/sync-token`);
      toast.success('Synchronisation désactivée');
      setSyncTarget(null); setSyncToken('');
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur');
    } finally { setSyncBusy(false); }
  };

  const loadStats = useCallback(async () => {
    try {
      const res = await api.get('/platform/pharmacies/stats');
      setStats(res.data.stats || {});
    } catch (e) {
      // stats non bloquantes
    }
  }, []);

  const loadPharmacies = useCallback(async () => {
    try {
      const res = await api.get('/platform/pharmacies');
      setPharmacies(res.data || []);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Erreur de chargement');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadPharmacies(); loadStats(); }, [loadPharmacies, loadStats]);
  useEffect(() => {
    api.get('/setup/local-config').then((r) => setIsLocalServer(!!r.data?.local_server)).catch(() => {});
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { ...form };
      if (!payload.slug) delete payload.slug;
      const res = await api.post('/platform/pharmacies', payload);
      toast.success(res.data.message);
      setShowCreate(false);
      setForm(emptyForm);
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur lors de la création');
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async (pharmacy) => {
    try {
      await api.put(`/platform/pharmacies/${pharmacy.slug}`, { is_active: !pharmacy.is_active });
      toast.success(`${(pharmacy.business_type === 'shop' ? 'Boutique' : 'Pharmacie')} ${pharmacy.is_active ? 'désactivée' : 'activée'}`);
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur');
    }
  };

  const saveHours = async (e) => {
    e.preventDefault();
    setSavingHours(true);
    try {
      await api.put(`/platform/pharmacies/${hoursTarget.slug}`, { opening_hours: hoursForm });
      toast.success(`Horaires de ${hoursTarget.name} enregistrés`);
      setHoursTarget(null);
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur lors de l\'enregistrement des horaires');
    } finally {
      setSavingHours(false);
    }
  };

  const togglePublicSearch = async (pharmacy) => {
    try {
      await api.put(`/platform/pharmacies/${pharmacy.slug}`, { public_search_enabled: !pharmacy.public_search_enabled });
      toast.success(`${(pharmacy.business_type === 'shop' ? 'Boutique' : 'Pharmacie')} ${pharmacy.public_search_enabled ? 'retirée de la recherche publique' : 'visible dans la recherche publique'}`);
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur');
    }
  };

  const handleDelete = async () => {
    try {
      await api.delete(`/platform/pharmacies/${deleteTarget.slug}`, { params: { confirm: deleteConfirm } });
      toast.success(`${deleteTarget.business_type === 'shop' ? 'Boutique' : 'Pharmacie'} supprimée définitivement`);
      setDeleteTarget(null);
      setDeleteConfirm('');
      loadPharmacies();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur de suppression');
    }
  };

  const handleResetPassword = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/platform/pharmacies/${resetTarget.slug}/reset-admin-password`, resetForm);
      toast.success('Mot de passe réinitialisé');
      setResetTarget(null);
      setResetForm({ email: '', new_password: '', phone: '' });
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur');
    }
  };

  const handleChangeOwnPassword = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post('/platform/change-password', ownPwForm);
      await replaceToken(data.access_token);
      toast.success(data.message);
      setShowOwnPassword(false);
      setOwnPwForm({ current_password: '', new_password: '' });
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Erreur');
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const listType = tab === 'shops' ? 'shop' : 'pharmacy';
  const caMonth = (type) => pharmacies.filter((p) => type === 'all' || (p.business_type || 'pharmacy') === type).reduce((s, p) => s + (stats?.[p.slug]?.ca_month || 0), 0);
  const isShopList = listType === 'shop';
  const listed = pharmacies.filter((p) => (p.business_type || 'pharmacy') === listType);
  const openCreate = () => { setForm({ ...emptyForm, business_type: listType }); setShowCreate(true); };

  return (
    <div className="min-h-screen bg-slate-50" data-testid="platform-admin-page">
      {/* Header */}
      <header className="bg-slate-900 text-white">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-teal-600 rounded-lg">
              <ShieldCheck className="w-5 h-5" strokeWidth={1.5} />
            </div>
            <div>
              <h1 className="text-lg font-bold" style={{ fontFamily: 'Manrope, sans-serif' }}>
                DynSoft — Administration Plateforme
              </h1>
              <p className="text-xs text-slate-400">Gestion des pharmacies et boutiques · {user?.email}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" className="text-slate-300 hover:text-white hover:bg-slate-800" onClick={() => setShowOwnPassword(true)} data-testid="change-own-password-button">
              <KeyRound className="w-4 h-4 mr-2" strokeWidth={1.5} />
              Mot de passe
            </Button>
            <Button variant="ghost" className="text-slate-300 hover:text-white hover:bg-slate-800" onClick={handleLogout} data-testid="platform-logout-button">
              <LogOut className="w-4 h-4 mr-2" strokeWidth={1.5} />
              Déconnexion
            </Button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-6 sm:py-8 space-y-6">
        {/* Stats */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="flex items-center gap-3">
              <Store className="w-5 h-5 text-teal-600" strokeWidth={1.5} />
              <div>
                <p className="text-2xl font-bold text-slate-900" data-testid="total-pharmacies-count">{pharmacies.filter((p) => (p.business_type || 'pharmacy') === 'pharmacy').length}</p>
                <p className="text-sm text-slate-500">Pharmacies · <span className="text-sky-700 font-semibold" data-testid="total-shops-count">{pharmacies.filter((p) => p.business_type === 'shop').length}</span> boutique{pharmacies.filter((p) => p.business_type === 'shop').length > 1 ? 's' : ''}</p>
              </div>
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="flex items-center gap-3">
              <Building2 className="w-5 h-5 text-emerald-600" strokeWidth={1.5} />
              <div>
                <p className="text-2xl font-bold text-slate-900">{pharmacies.filter(p => p.is_active).length}</p>
                <p className="text-sm text-slate-500">Actives</p>
              </div>
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="flex items-center gap-3">
              <Users className="w-5 h-5 text-blue-600" strokeWidth={1.5} />
              <div>
                <p className="text-2xl font-bold text-slate-900">{pharmacies.reduce((s, p) => s + (p.users_count || 0), 0)}</p>
                <p className="text-sm text-slate-500">Comptes utilisateurs</p>
              </div>
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="flex items-center gap-3">
              <TrendingUp className="w-5 h-5 text-amber-600" strokeWidth={1.5} />
              <div className="min-w-0">
                <p className="text-xl font-bold text-slate-900 truncate" data-testid="total-ca-month">
                  {stats ? fmtGNF(caMonth('all')) : '—'}
                </p>
                <p className="text-sm text-slate-500">CA du mois (total)</p>
                {stats && (
                  <div className="mt-1.5 space-y-0.5 text-xs" data-testid="ca-month-split">
                    <p className="text-teal-700 truncate">Pharmacies : <strong data-testid="ca-month-pharmacy">{fmtGNF(caMonth('pharmacy'))}</strong></p>
                    <p className="text-sky-700 truncate">Boutiques : <strong data-testid="ca-month-shop">{fmtGNF(caMonth('shop'))}</strong></p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Classeurs */}
        <div>
        <div className="flex gap-1 border-b border-slate-200" data-testid="platform-tabs">
          {[['pharmacies', 'Pharmacies', Store], ['shops', 'Boutiques', ShoppingBag], ['subscriptions', 'Abonnements', Wallet]].map(([k, l, Icon]) => (
            <button key={k} type="button" onClick={() => setTab(k)} data-testid={`platform-tab-${k}`}
              className={`inline-flex items-center gap-1.5 sm:gap-2 px-2 sm:px-5 py-2.5 text-xs sm:text-sm font-semibold rounded-t-lg border border-b-0 -mb-px transition-colors ${tab === k ? 'bg-white border-slate-200 text-teal-800' : 'bg-transparent border-transparent text-slate-500 hover:text-slate-800 hover:bg-slate-100'}`}>
              <Icon className="w-4 h-4" strokeWidth={1.5} /> {l}
            </button>
          ))}
        </div>

        {tab === 'subscriptions' && <SubscriptionsPanel />}

        {/* Liste */}
        <div className={`bg-white rounded-xl rounded-tl-none border border-slate-200 ${tab === 'subscriptions' ? 'hidden' : ''} ${isShopList ? 'theme-shop' : ''}`} data-testid={`platform-list-${listType}`}>
          <div className="p-4 sm:p-5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
              {isShopList ? 'Boutiques' : 'Pharmacies'}
            </h2>
            <Button className="bg-teal-600 hover:bg-teal-700" onClick={openCreate} data-testid={isShopList ? 'create-shop-button' : 'create-pharmacy-button'}>
              <Plus className="w-4 h-4 mr-2" strokeWidth={1.5} />
              {isShopList ? 'Nouvelle boutique' : 'Nouvelle pharmacie'}
            </Button>
          </div>

          {loading ? (
            <div className="p-10 text-center text-slate-500">
              <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2" />
              Chargement...
            </div>
          ) : listed.length === 0 ? (
            <div className="p-10 text-center text-slate-500" data-testid="no-pharmacies-message">
              {isShopList ? 'Aucune boutique. Créez la première !' : 'Aucune pharmacie. Créez la première !'}
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {listed.map((p) => (
                <div key={p.id} className="p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center gap-4" data-testid={`pharmacy-row-${p.slug}`}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <p className="font-semibold text-slate-900">{p.name}</p>
                      <Badge variant="outline" className="text-xs font-mono">{p.slug}</Badge>
                      {p.business_type === 'shop' ? (
                        <Badge className="bg-sky-100 text-sky-700 hover:bg-sky-100 flex items-center gap-1">
                          <Store className="w-3 h-3" /> Boutique
                        </Badge>
                      ) : (
                        <Badge className="bg-teal-100 text-teal-700 hover:bg-teal-100 flex items-center gap-1">
                          <ShieldCheck className="w-3 h-3" /> Pharmacie
                        </Badge>
                      )}
                      {p.is_active ? (
                        <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100">Active</Badge>
                      ) : (
                        <Badge className="bg-red-100 text-red-700 hover:bg-red-100">Désactivée</Badge>
                      )}
                    </div>
                    <p className="text-sm text-slate-500 mt-1">
                      {[p.address, p.phone, p.email].filter(Boolean).join(' · ') || '—'}
                    </p>
                    <p className="text-xs text-slate-400 mt-0.5">
                      {p.users_count || 0} compte(s) · créée le {p.created_at ? new Date(p.created_at).toLocaleDateString('fr-FR') : '—'}
                    </p>
                    {p.sync?.mode === 'mirror' && (
                      <p className="text-xs mt-1 flex flex-wrap items-center gap-1.5" data-testid={`sync-status-${p.slug}`}>
                        <CloudUpload className="w-3.5 h-3.5 text-sky-600" strokeWidth={1.5} />
                        <span className="text-sky-700 font-medium">Synchro locale → cloud</span>
                        <span className="text-slate-400">
                          · {p.sync.last_success_at ? `dernière réception ${new Date(p.sync.last_success_at).toLocaleString('fr-FR')}${p.sync.rows != null ? ` (${p.sync.rows} lignes)` : ''}` : 'en attente de la première synchronisation'}
                        </span>
                        {p.sync.last_error && <span className="text-red-600">· erreur : {p.sync.last_error.slice(0, 60)}</span>}
                      </p>
                    )}
                    {stats?.[p.slug] && !stats[p.slug].error && (
                      <div className="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-xs" data-testid={`pharmacy-stats-${p.slug}`}>
                        <span className="text-slate-600">
                          Aujourd'hui : <strong className="text-slate-900">{fmtGNF(stats[p.slug].ca_today)}</strong>
                          <span className="text-slate-400"> ({stats[p.slug].sales_today} vente{stats[p.slug].sales_today > 1 ? 's' : ''})</span>
                        </span>
                        <span className="text-slate-600">
                          Ce mois : <strong className="text-teal-700">{fmtGNF(stats[p.slug].ca_month)}</strong>
                          <span className="text-slate-400"> ({stats[p.slug].sales_month})</span>
                        </span>
                        <span className="text-slate-600">
                          Total : <strong className="text-slate-900">{fmtGNF(stats[p.slug].ca_total)}</strong>
                          <span className="text-slate-400"> ({stats[p.slug].sales_total})</span>
                        </span>
                      </div>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="flex items-center gap-2">
                      <Switch checked={p.is_active} onCheckedChange={() => toggleActive(p)} data-testid={`toggle-active-${p.slug}`} />
                      <span className="text-xs text-slate-500">Active</span>
                    </div>
                    <div className="flex items-center gap-2" title="Apparaît dans la recherche publique de produits (page de connexion)">
                      <Switch checked={p.public_search_enabled !== false} onCheckedChange={() => togglePublicSearch(p)} data-testid={`toggle-public-search-${p.slug}`} />
                      <span className="text-xs text-slate-500 flex items-center gap-1"><Search className="w-3 h-3" /> Recherche</span>
                    </div>
                    {/* Commerce relié à un serveur local : ses paramètres se modifient sur ce serveur, pas sur le cloud */}
                    {(isLocalServer || p.sync?.mode !== 'mirror') && (
                      <Button variant="outline" size="sm" onClick={() => navigate(`/settings?commerce=${encodeURIComponent(p.slug)}`)} title="Paramètres" data-testid={`settings-${p.slug}`}>
                        <SettingsIcon className="w-4 h-4 mr-1.5" strokeWidth={1.5} /> Paramètres
                      </Button>
                    )}
                    {p.slug !== 'pharmacie_centrale' && (
                      <Button variant="outline" size="sm" className={p.sync?.mode === 'mirror' ? 'text-sky-700 border-sky-200 bg-sky-50 hover:bg-sky-100' : ''} onClick={() => { setSyncTarget(p); setSyncToken(''); }} title="Synchronisation serveur local" data-testid={`sync-token-${p.slug}`}>
                        <CloudUpload className="w-4 h-4" strokeWidth={1.5} />
                      </Button>
                    )}
                    <Button variant="outline" size="sm" className={p.opening_hours ? '' : 'text-amber-700 border-amber-200 bg-amber-50 hover:bg-amber-100'} onClick={() => { setHoursTarget(p); setHoursForm(p.opening_hours || defaultOpeningHours()); }} title={p.opening_hours ? "Horaires d'ouverture" : 'Horaires non renseignés'} data-testid={`edit-hours-${p.slug}`}>
                      <Clock className="w-4 h-4" strokeWidth={1.5} />
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => { setResetTarget(p); setResetForm({ email: '', new_password: '', phone: '' }); }} data-testid={`reset-password-${p.slug}`}>
                      <KeyRound className="w-4 h-4" strokeWidth={1.5} />
                    </Button>
                    <Button variant="outline" size="sm" className="text-amber-700 hover:text-amber-800 hover:bg-amber-50" onClick={() => setDataResetTarget(p)} title="Réinitialiser les données (ventes, stock, appros...)" data-testid={`reset-data-${p.slug}`}>
                      <RotateCcw className="w-4 h-4" strokeWidth={1.5} />
                    </Button>
                    {p.slug !== 'pharmacie_centrale' && (
                      <Button variant="outline" size="sm" className="text-red-600 hover:text-red-700 hover:bg-red-50" onClick={() => { setDeleteTarget(p); setDeleteConfirm(''); }} data-testid={`delete-pharmacy-${p.slug}`}>
                        <Trash2 className="w-4 h-4" strokeWidth={1.5} />
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
        </div>
      </main>

      {/* Dialog synchronisation locale → cloud */}
      <Dialog open={!!syncTarget} onOpenChange={(o) => { if (!o) { setSyncTarget(null); setSyncToken(''); } }}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2"><CloudUpload className="w-5 h-5 text-sky-600" strokeWidth={1.5} /> Synchronisation — {syncTarget?.name}</DialogTitle>
            <DialogDescription>
              Le serveur local de la pharmacie remonte chaque nuit son schéma <code className="font-mono">{syncTarget?.schema}</code> vers le cloud.
              Tant que la synchronisation est active, la version cloud est en consultation seule.
            </DialogDescription>
          </DialogHeader>
          {syncToken ? (
            <div className="space-y-3" data-testid="sync-token-result">
              <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md p-2">Copiez ce jeton maintenant : il ne sera plus affiché.</p>
              <div className="flex gap-2">
                <Input readOnly value={syncToken} className="font-mono text-xs" data-testid="sync-token-value" />
                <Button variant="outline" onClick={() => { navigator.clipboard?.writeText(syncToken); toast.success('Jeton copié'); }} data-testid="copy-sync-token"><Copy className="w-4 h-4" /></Button>
              </div>
              <div className="text-xs text-slate-600 bg-slate-50 rounded-md p-3 font-mono whitespace-pre-wrap">{`# À coller dans deploy/local/.env du serveur de la pharmacie
CLOUD_SYNC_URL=${window.location.origin}
CLOUD_SYNC_SLUG=${syncTarget?.slug}
CLOUD_SYNC_TOKEN=${syncToken}
CLOUD_SYNC_HOUR=2`}</div>
            </div>
          ) : (
            <div className="text-sm text-slate-600 space-y-2">
              {syncTarget?.sync?.mode === 'mirror' ? (
                <p>Synchronisation <strong className="text-sky-700">active</strong>. {syncTarget?.sync?.last_success_at ? `Dernière réception : ${new Date(syncTarget.sync.last_success_at).toLocaleString('fr-FR')}.` : 'Aucune réception pour le moment.'} Vous pouvez régénérer le jeton (l'ancien cessera de fonctionner) ou désactiver la synchronisation.</p>
              ) : (
                <p>Générez un jeton, puis collez-le dans le fichier <code className="font-mono">.env</code> du serveur local (voir guide §9). Les ventes, stocks et toutes les données de la pharmacie remonteront automatiquement chaque nuit dès qu'Internet est disponible.</p>
              )}
            </div>
          )}
          <DialogFooter className="gap-2">
            {syncTarget?.sync?.mode === 'mirror' && !syncToken && (
              <Button variant="outline" className="text-red-600" onClick={revokeSyncToken} disabled={syncBusy} data-testid="revoke-sync-token">Désactiver la synchro</Button>
            )}
            {!syncToken && (
              <Button onClick={generateSyncToken} disabled={syncBusy} className="bg-sky-600 hover:bg-sky-700" data-testid="generate-sync-token">
                {syncBusy ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <KeyRound className="w-4 h-4 mr-2" strokeWidth={1.5} />}
                {syncTarget?.sync?.mode === 'mirror' ? 'Régénérer le jeton' : 'Générer le jeton'}
              </Button>
            )}
            {syncToken && <Button onClick={() => { setSyncTarget(null); setSyncToken(''); }} data-testid="close-sync-dialog">Fermer</Button>}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog création */}
      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent className={`max-w-6xl max-h-[92vh] overflow-y-auto p-0 ${form.business_type === 'shop' ? 'theme-shop' : ''}`}>
          <form onSubmit={handleCreate}>
            <div className="px-6 pt-6 pb-4 flex items-center gap-3">
              <div className="w-12 h-12 rounded-full bg-teal-600 flex items-center justify-center shrink-0">
                <Store className="w-6 h-6 text-white" />
              </div>
              <DialogHeader className="text-left space-y-0.5">
                <DialogTitle className="text-2xl font-bold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>{form.business_type === 'shop' ? 'Nouvelle boutique' : 'Nouvelle pharmacie'}</DialogTitle>
                <DialogDescription>Renseignez les informations de la {form.business_type === 'shop' ? 'boutique' : 'pharmacie'} et ses horaires d'ouverture.</DialogDescription>
              </DialogHeader>
            </div>

            <div className="px-6 grid grid-cols-1 lg:grid-cols-[1.2fr_1fr] gap-5">
              {/* Colonne gauche */}
              <div className="rounded-xl border border-slate-200 bg-white">
                <div className="flex items-center gap-2 px-4 py-3 border-b border-slate-100 bg-slate-50 rounded-t-xl text-slate-800 font-semibold">
                  <Building2 className="w-5 h-5 text-teal-700" /> Informations générales
                </div>
                <div className="p-4 space-y-3">
                  {/* Type de commerce */}
                  <div>
                    <Label>Type de commerce *</Label>
                    <div className="flex flex-col sm:flex-row gap-3 mt-2">
                      <label className={`flex-1 flex items-center gap-3 p-3 rounded-lg border-2 cursor-pointer transition-all ${form.business_type === 'pharmacy' ? 'border-teal-500 bg-teal-50' : 'border-slate-200 hover:border-slate-300'}`}>
                        <input
                          type="radio"
                          name="business_type"
                          value="pharmacy"
                          checked={form.business_type === 'pharmacy'}
                          onChange={(e) => setForm({ ...form, business_type: e.target.value })}
                          className="sr-only"
                        />
                        <div className={`w-10 h-10 shrink-0 rounded-lg flex items-center justify-center ${form.business_type === 'pharmacy' ? 'bg-teal-600 text-white' : 'bg-slate-100 text-slate-500'}`}>
                          <ShieldCheck className="w-5 h-5" />
                        </div>
                        <div>
                          <span className="font-medium text-slate-800 block">Pharmacie</span>
                          <span className="text-xs text-slate-500">Médicaments, assurances, ordonnances</span>
                        </div>
                      </label>
                      <label className={`flex-1 flex items-center gap-3 p-3 rounded-lg border-2 cursor-pointer transition-all ${form.business_type === 'shop' ? 'border-sky-500 bg-sky-50' : 'border-slate-200 hover:border-slate-300'}`}>
                        <input
                          type="radio"
                          name="business_type"
                          value="shop"
                          checked={form.business_type === 'shop'}
                          onChange={(e) => setForm({ ...form, business_type: e.target.value, import_products: false })}
                          className="sr-only"
                        />
                        <div className={`w-10 h-10 shrink-0 rounded-lg flex items-center justify-center ${form.business_type === 'shop' ? 'bg-sky-600 text-white' : 'bg-slate-100 text-slate-500'}`}>
                          <Store className="w-5 h-5" />
                        </div>
                        <div>
                          <span className="font-medium text-slate-800 block">Boutique</span>
                          <span className="text-xs text-slate-500">Commerce, vente au poids, rayons</span>
                        </div>
                      </label>
                    </div>
                  </div>
                  <div>
                    <Label htmlFor="ph-name">Nom {form.business_type === 'pharmacy' ? 'de la pharmacie' : 'de la boutique'} *</Label>
                    <Input id="ph-name" value={form.name} onChange={set('name')} required data-testid="pharmacy-name-input" placeholder={form.business_type === 'pharmacy' ? 'Pharmacie du Marché' : 'Ma Boutique'} />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label htmlFor="ph-phone">Téléphone *</Label>
                      <Input id="ph-phone" value={form.phone} onChange={set('phone')} required placeholder="+224 622 12 34 56" data-testid="pharmacy-phone-input" />
                    </div>
                    <div>
                      <Label htmlFor="ph-email">Email {form.business_type === 'shop' ? 'boutique' : 'pharmacie'}</Label>
                      <Input id="ph-email" type="email" value={form.email} onChange={set('email')} placeholder={form.business_type === 'shop' ? 'contact@maboutique.com' : 'contact@pharmaciedumarche.com'} />
                    </div>
                  </div>
                  <div>
                    <Label htmlFor="ph-address">Adresse *</Label>
                    <div className="relative">
                      <MapPin className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 pointer-events-none" />
                      <Input id="ph-address" value={form.address} onChange={set('address')} required className="pl-9" placeholder="Conakry, ..." data-testid="pharmacy-address-input" />
                    </div>
                  </div>

                  <div className="pt-2">
                    <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 text-slate-800 font-semibold text-sm mb-3">
                      <UserRound className="w-4 h-4 text-teal-700" /> Compte administrateur {form.business_type === 'pharmacy' ? 'de la pharmacie' : 'de la boutique'}
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <Label htmlFor="ad-fn">Prénom *</Label>
                        <Input id="ad-fn" value={form.admin_first_name} onChange={set('admin_first_name')} required data-testid="admin-firstname-input" placeholder="Mamadou" />
                      </div>
                      <div>
                        <Label htmlFor="ad-ln">Nom *</Label>
                        <Input id="ad-ln" value={form.admin_last_name} onChange={set('admin_last_name')} required data-testid="admin-lastname-input" placeholder="Diallo" />
                      </div>
                    </div>
                    <div className="mt-3">
                      <Label htmlFor="ad-email">Email admin *</Label>
                      <Input id="ad-email" type="email" value={form.admin_email} onChange={set('admin_email')} required data-testid="admin-email-input" placeholder={form.business_type === 'shop' ? 'admin@maboutique.com' : 'admin@pharmaciedumarche.com'} />
                    </div>
                    <div className="mt-3">
                      <Label htmlFor="ad-phone">Téléphone admin <span className="font-normal text-slate-500">(code SMS de connexion)</span></Label>
                      <Input id="ad-phone" type="tel" value={form.admin_phone} onChange={set('admin_phone')} data-testid="admin-phone-input" placeholder="620 00 00 00" />
                    </div>
                    <div className="mt-3">
                      <Label htmlFor="ad-pw">Mot de passe admin * <span className="font-normal text-slate-500">(min. 8 caractères)</span></Label>
                      <div className="relative">
                        <Input id="ad-pw" type={showAdminPw ? 'text' : 'password'} value={form.admin_password} onChange={set('admin_password')} required minLength={8} className="pr-10" data-testid="admin-password-input" />
                        <button type="button" onClick={() => setShowAdminPw(!showAdminPw)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600" aria-label="Afficher le mot de passe">
                          {showAdminPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                        </button>
                      </div>
                    </div>
                  </div>

                  <div className="pt-2">
                    <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 text-slate-800 font-semibold text-sm mb-3">
                      <Database className="w-4 h-4 text-teal-700" /> Données initiales
                    </div>
                    {form.business_type === 'pharmacy' ? (
                      <>
                        <label className="flex items-start gap-3 cursor-pointer p-3 rounded-lg border border-slate-200 hover:border-teal-300 transition-colors">
                          <Checkbox
                            checked={form.import_products}
                            onCheckedChange={(v) => setForm({ ...form, import_products: !!v })}
                            data-testid="import-products-checkbox"
                            className="mt-0.5"
                          />
                          <span className="text-sm">
                            <span className="font-medium text-slate-800">Importer le catalogue produits</span>
                            <span className="block text-xs text-slate-500 mt-0.5">
                              Copie les fiches produits, catégories et unités (avec les prix) — <strong>stock à zéro</strong> — ainsi que les règles de rabais et codes promo, <strong>importés désactivés</strong>. Ventes, stocks et autres données démarrent vides.
                            </span>
                          </span>
                        </label>
                        {form.import_products && (
                          <div className="mt-3">
                            <Label htmlFor="source-slug">Pharmacie source du catalogue</Label>
                            <select
                              id="source-slug"
                              value={form.source_slug}
                              onChange={(e) => setForm({ ...form, source_slug: e.target.value })}
                              data-testid="source-pharmacy-select"
                              className="mt-1 w-full h-10 px-3 rounded-md border border-slate-200 bg-white text-sm"
                            >
                              {pharmacies.filter(p => p.business_type === 'pharmacy').map((p) => (
                                <option key={p.slug} value={p.slug}>{p.name} ({p.slug})</option>
                              ))}
                            </select>
                          </div>
                        )}
                      </>
                    ) : (
                      <div className="p-3 rounded-lg border border-sky-200 bg-sky-50 text-sm text-sky-800">
                        <strong>Boutique vide :</strong> Les articles, catégories et rayons seront créés manuellement après la création. Les quantités décimales (vente au poids) sont activées par défaut.
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Colonne droite : horaires */}
              <OpeningHoursEditor value={form.opening_hours} onChange={(v) => setForm({ ...form, opening_hours: v })} business={form.business_type} />
            </div>

            <DialogFooter className="px-6 py-5 mt-2 flex-row justify-between sm:justify-between">
              <Button type="button" variant="outline" onClick={() => setShowCreate(false)} data-testid="cancel-create-pharmacy">
                <X className="w-4 h-4 mr-2" /> Annuler
              </Button>
              <Button type="submit" className={form.business_type === 'pharmacy' ? 'bg-green-700 hover:bg-green-800' : 'bg-sky-600 hover:bg-sky-700'} disabled={saving} data-testid="submit-create-pharmacy">
                {saving ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Save className="w-4 h-4 mr-2" />}
                Créer {form.business_type === 'pharmacy' ? 'la pharmacie' : 'la boutique'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Dialog réinitialisation des données */}
      <PharmacyResetDialog pharmacy={dataResetTarget} onClose={() => setDataResetTarget(null)} onDone={loadStats} />

      {/* Horaires d'ouverture d'une pharmacie existante */}
      <Dialog open={!!hoursTarget} onOpenChange={(o) => !o && setHoursTarget(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2"><Clock className="w-5 h-5 text-teal-700" /> Horaires — {hoursTarget?.name}</DialogTitle>
            <DialogDescription>Affichés dans la recherche publique. La pharmacie peut aussi les modifier dans ses Paramètres.</DialogDescription>
          </DialogHeader>
          {hoursForm && (
            <form onSubmit={saveHours} className="space-y-4">
              <OpeningHoursEditor value={hoursForm} onChange={setHoursForm} idPrefix={`pf-${hoursTarget?.slug}`} business={hoursTarget?.business_type || 'pharmacy'} />
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setHoursTarget(null)}>Annuler</Button>
                <Button type="submit" className="bg-teal-700 hover:bg-teal-800" disabled={savingHours} data-testid="save-hours-btn">
                  {savingHours ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <Save className="w-4 h-4 mr-2" />} Enregistrer
                </Button>
              </DialogFooter>
            </form>
          )}
        </DialogContent>
      </Dialog>

      {/* Dialog suppression */}
      <Dialog open={!!deleteTarget} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="text-red-600">Supprimer définitivement ?</DialogTitle>
            <DialogDescription>
              Toutes les données de « {deleteTarget?.name} » (ventes, stock, comptes...) seront détruites.
              Retapez le slug <strong className="font-mono">{deleteTarget?.slug}</strong> pour confirmer.
            </DialogDescription>
          </DialogHeader>
          <Input value={deleteConfirm} onChange={(e) => setDeleteConfirm(e.target.value)} placeholder={deleteTarget?.slug} data-testid="delete-confirm-input" />
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>Annuler</Button>
            <Button variant="destructive" disabled={deleteConfirm !== deleteTarget?.slug} onClick={handleDelete} data-testid="confirm-delete-pharmacy">
              <Trash2 className="w-4 h-4 mr-2" />
              Supprimer
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog changement de mot de passe super admin */}
      <Dialog open={showOwnPassword} onOpenChange={(o) => !o && setShowOwnPassword(false)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Changer mon mot de passe</DialogTitle>
            <DialogDescription>Stocké haché (bcrypt) en base de données.</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleChangeOwnPassword} className="space-y-4">
            <div>
              <Label htmlFor="own-current">Mot de passe actuel</Label>
              <Input id="own-current" type="password" value={ownPwForm.current_password} onChange={(e) => setOwnPwForm({ ...ownPwForm, current_password: e.target.value })} required data-testid="own-current-password-input" />
            </div>
            <div>
              <Label htmlFor="own-new">Nouveau mot de passe (min. 8 caractères)</Label>
              <Input id="own-new" type="password" value={ownPwForm.new_password} onChange={(e) => setOwnPwForm({ ...ownPwForm, new_password: e.target.value })} required minLength={8} data-testid="own-new-password-input" />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setShowOwnPassword(false)}>Annuler</Button>
              <Button type="submit" className="bg-teal-600 hover:bg-teal-700" data-testid="submit-own-password">Modifier</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Dialog reset password */}
      <Dialog open={!!resetTarget} onOpenChange={(o) => !o && setResetTarget(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Réinitialiser un mot de passe</DialogTitle>
            <DialogDescription>{resetTarget?.business_type === 'shop' ? 'Boutique' : 'Pharmacie'} : {resetTarget?.name}</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleResetPassword} className="space-y-4">
            <div>
              <Label htmlFor="rs-email">Email de l'utilisateur</Label>
              <Input id="rs-email" type="email" value={resetForm.email} onChange={(e) => setResetForm({ ...resetForm, email: e.target.value })} required data-testid="reset-email-input" />
            </div>
            <div>
              <Label htmlFor="rs-pw">Nouveau mot de passe (min. 8)</Label>
              <Input id="rs-pw" type="password" value={resetForm.new_password} onChange={(e) => setResetForm({ ...resetForm, new_password: e.target.value })} required minLength={8} data-testid="reset-password-input" />
            </div>
            <div>
              <Label htmlFor="rs-phone">Téléphone pour le code SMS (vide = inchangé)</Label>
              <Input id="rs-phone" type="tel" value={resetForm.phone} onChange={(e) => setResetForm({ ...resetForm, phone: e.target.value })} data-testid="reset-phone-input" />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setResetTarget(null)}>Annuler</Button>
              <Button type="submit" className="bg-teal-600 hover:bg-teal-700" data-testid="submit-reset-password">Réinitialiser</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
