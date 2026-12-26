import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { useQuery } from '@tanstack/react-query';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '../components/ui/dialog';
import { Building2, KeyRound, Eye, EyeOff, AlertCircle, Mail, Lock, LogIn, Zap, Wifi, MapPin, Pill, Store, Scale, Tag, Package, ShoppingBag, BarChart3, Users } from 'lucide-react';
import { toast } from 'sonner';
import api from '../services/api';
import loginBg from '../images/pharmacy-login-bg.jpg';
import shopBg from '../images/shop-login-bg.jpg';
import { PharmacyFinder } from '../components/PharmacyFinder';
import { TwoFactorStep } from '../components/TwoFactorStep';
import pkg from '../../package.json';

const InstalledVersion = () => {
  const [installedAt, setInstalledAt] = useState('');
  useEffect(() => {
    fetch('/version.txt', { cache: 'no-store' }).then((r) => (r.ok ? r.text() : '')).then((t) => {
      const m = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})\d{2}$/.exec((t || '').trim());
      if (m) setInstalledAt(`${m[3]}/${m[2]}/${m[1]} à ${m[4]}:${m[5]}`);
    }).catch(() => {});
  }, []);
  return (
    <p className="mt-6 text-center text-xs text-slate-400" data-testid="login-app-version">
      Version {pkg.version}{installedAt && ` · installée le ${installedAt}`}
    </p>
  );
};

// Features pour le mode Pharmacie
const PHARMACY_FEATURES = [
  { icon: Zap, title: 'Recherche rapide', text: 'Trouvez un médicament en quelques secondes.' },
  { icon: Wifi, title: 'Fonctionne offline', text: 'Accédez aux informations même sans connexion.' },
  { icon: MapPin, title: 'Pharmacies de garde', text: 'Trouvez les pharmacies ouvertes près de vous.' },
  { icon: Pill, title: 'Disponibilité', text: 'Vérifiez le stock en temps réel.' },
];

// Features pour le mode Boutique
const SHOP_FEATURES = [
  { icon: Scale, title: 'Vente au poids', text: 'Gérez les quantités décimales facilement.' },
  { icon: Tag, title: 'Étiquettes', text: 'Imprimez vos étiquettes avec code-barres.' },
  { icon: Package, title: 'Gestion rayons', text: 'Organisez vos articles par département.' },
  { icon: BarChart3, title: 'Rapports', text: 'Suivez vos ventes et votre stock en temps réel.' },
];

// Configuration des thèmes
const THEMES = {
  pharmacy: {
    name: 'DynPharma',
    tagline: 'Gestion moderne de pharmacie avec fonctionnement offline',
    loginTagline: 'Accédez à votre compte DynPharma',
    bgGradient: 'from-teal-900/90 to-emerald-900/90',
    bgColor: 'bg-teal-900',
    primaryColor: 'bg-teal-600',
    accentColor: 'text-teal-700',
    buttonColor: 'bg-teal-600 hover:bg-teal-700',
    featureBg: 'bg-teal-600',
    textMuted: 'text-teal-50',
    iconFill: '#16a34a',
    switchActiveText: 'text-teal-700',
    features: PHARMACY_FEATURES,
  },
  shop: {
    name: 'DynShop',
    tagline: 'Gestion complète de votre commerce avec fonctionnement offline',
    loginTagline: 'Accédez à votre compte DynShop',
    bgGradient: 'from-sky-950/85 via-sky-900/70 to-blue-900/60',
    bgColor: 'bg-sky-900',
    primaryColor: 'bg-sky-500',
    accentColor: 'text-sky-600',
    buttonColor: 'bg-sky-500 hover:bg-sky-600',
    featureBg: 'bg-sky-500',
    textMuted: 'text-sky-50',
    iconFill: '#0ea5e9',
    switchActiveText: 'text-sky-700',
    features: SHOP_FEATURES,
  },
};

// Croix de pharmacie
const PharmacyCross = ({ className = '', fill = '#16a34a' }) => (
  <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
    <path
      d="M24 6h16a4 4 0 0 1 4 4v10h10a4 4 0 0 1 4 4v16a4 4 0 0 1-4 4H44v10a4 4 0 0 1-4 4H24a4 4 0 0 1-4-4V44H10a4 4 0 0 1-4-4V24a4 4 0 0 1 4-4h10V10a4 4 0 0 1 4-4z"
      fill={fill}
    />
  </svg>
);

// Icône Boutique
const ShopIcon = ({ className = '', fill = '#0ea5e9' }) => (
  <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
    <path
      d="M8 24h48v4H8zM12 28v24h40V28H12zm4 4h12v10H16V32zm20 0h12v10H36V32z"
      fill={fill}
    />
    <path
      d="M10 12h44l4 12H6l4-12z"
      fill={fill}
    />
  </svg>
);

// Composant Brand adaptatif avec animation au survol
const Brand = ({ size = 'lg', mode = 'pharmacy' }) => {
  const theme = THEMES[mode];
  const isLarge = size === 'lg';
  
  return (
    <div className="flex items-center gap-4 group">
      <div 
        className={`
          ${isLarge ? 'w-20 h-20 rounded-3xl' : 'w-16 h-16 rounded-2xl'} 
          bg-white shadow-lg flex items-center justify-center shrink-0
          transition-all duration-300 ease-out
          group-hover:scale-110 group-hover:shadow-xl group-hover:rotate-3
        `} 
        data-testid="login-brand-icon"
      >
        {mode === 'pharmacy' ? (
          <PharmacyCross 
            className={`${isLarge ? 'w-14 h-14' : 'w-11 h-11'} transition-transform duration-300 group-hover:scale-110`} 
            fill={theme.iconFill} 
          />
        ) : (
          <Store 
            className={`${isLarge ? 'w-14 h-14' : 'w-11 h-11'} transition-transform duration-300 group-hover:scale-110`} 
            style={{ color: theme.iconFill }} 
            strokeWidth={1.5} 
          />
        )}
      </div>
      <div>
        <h1 
          className={`${isLarge ? 'text-4xl sm:text-5xl lg:text-6xl text-white' : 'text-4xl sm:text-5xl text-slate-900'} font-extrabold leading-none tracking-tight transition-transform duration-300 group-hover:translate-x-1`} 
          style={{ fontFamily: 'Manrope, sans-serif' }}
        >
          {theme.name}
        </h1>
        {isLarge && (
          <p className={`text-base md:text-lg ${theme.textMuted} mt-2 transition-opacity duration-300 group-hover:opacity-80`}>
            {theme.tagline}
          </p>
        )}
      </div>
    </div>
  );
};

// Composant Switch Pharma/Boutique
const ModeSwitch = ({ mode, onChange }) => {
  return (
    <div className="inline-flex items-center bg-white/10 backdrop-blur-sm rounded-full p-1 shadow-lg" data-testid="mode-switch">
      <button
        onClick={() => onChange('pharmacy')}
        className={`flex items-center gap-2 px-4 py-2 rounded-full text-sm font-semibold transition-all duration-300 ${
          mode === 'pharmacy' 
            ? 'bg-white text-teal-700 shadow-md scale-105' 
            : 'text-white/80 hover:text-white hover:bg-white/10'
        }`}
        data-testid="switch-pharmacy"
      >
        <PharmacyCross className="w-5 h-5 transition-transform duration-200" fill={mode === 'pharmacy' ? '#0f766e' : '#ffffff'} />
        Pharmacie
      </button>
      <button
        onClick={() => onChange('shop')}
        className={`flex items-center gap-2 px-4 py-2 rounded-full text-sm font-semibold transition-all duration-300 ${
          mode === 'shop' 
            ? 'bg-white text-sky-600 shadow-md scale-105' 
            : 'text-white/80 hover:text-white hover:bg-white/10'
        }`}
        data-testid="switch-shop"
      >
        <Store className="w-5 h-5 transition-transform duration-200" strokeWidth={2} />
        Boutique
      </button>
    </div>
  );
};

// Composant Statistiques Publiques
const PublicStats = ({ mode }) => {
  const { data: stats, isLoading } = useQuery({
    queryKey: ['public-stats'],
    queryFn: async () => {
      const response = await api.get('/public/stats');
      return response.data;
    },
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: false,
  });

  if (isLoading || !stats) return null;

  const theme = THEMES[mode];
  const count = mode === 'pharmacy' ? stats.pharmacies : stats.shops;
  const label = mode === 'pharmacy' ? 'pharmacies partenaires' : 'boutiques partenaires';
  const totalLabel = 'commerces sur la plateforme';

  return (
    <div className="flex items-center gap-6 text-white/90" data-testid="public-stats">
      <div className="flex items-center gap-2">
        <div className={`w-10 h-10 rounded-full ${theme.featureBg} flex items-center justify-center`}>
          {mode === 'pharmacy' ? (
            <PharmacyCross className="w-5 h-5" fill="#ffffff" />
          ) : (
            <Store className="w-5 h-5 text-white" strokeWidth={2} />
          )}
        </div>
        <div>
          <p className="text-2xl font-bold leading-none">{count}</p>
          <p className="text-xs text-white/70">{label}</p>
        </div>
      </div>
      <div className="w-px h-10 bg-white/20" />
      <div className="flex items-center gap-2">
        <div className="w-10 h-10 rounded-full bg-white/20 flex items-center justify-center">
          <Users className="w-5 h-5 text-white" strokeWidth={2} />
        </div>
        <div>
          <p className="text-2xl font-bold leading-none">{stats.total}</p>
          <p className="text-xs text-white/70">{totalLabel}</p>
        </div>
      </div>
    </div>
  );
};

const Login = () => {
  const navigate = useNavigate();
  const { login, verifyTwoFactor, resendTwoFactor } = useAuth();
  
  // Mode Pharmacie ou Boutique (persisté dans localStorage)
  const [mode, setMode] = useState(() => {
    return localStorage.getItem('loginMode') || 'pharmacy';
  });
  
  const theme = THEMES[mode];
  
  const [formData, setFormData] = useState({
    email: '',
    password: '',
  });
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  
  // État pour le dialogue de changement de mot de passe
  const [showPasswordDialog, setShowPasswordDialog] = useState(false);
  const [passwordChangeData, setPasswordChangeData] = useState({
    email: '',
    currentPassword: '',
    newPassword: '',
    confirmPassword: '',
  });
  const [changingPassword, setChangingPassword] = useState(false);
  const [showCurrentPassword, setShowCurrentPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);

  const [loginError, setLoginError] = useState('');
  const [twoFactor, setTwoFactor] = useState(null);

  // Sauvegarder le mode dans localStorage
  const handleModeChange = (newMode) => {
    setMode(newMode);
    localStorage.setItem('loginMode', newMode);
  };

  const friendlyLoginError = (message, status) => {
    if (!status) return 'Connexion au serveur impossible. Vérifiez votre réseau.';
    if (status >= 500) return 'Serveur indisponible (démarrage ou mise à jour en cours ?). Réessayez dans une minute ; si cela persiste, consultez le journal du serveur.';
    if (/incorrect email or password/i.test(message || '')) return 'Email ou mot de passe incorrect';
    if (/login failed/i.test(message || '')) return 'Erreur de connexion';
    return message || 'Erreur de connexion';
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    setLoading(true);
    setLoginError('');

    const result = await login(formData.email, formData.password);
    
    if (result.success) {
      toast.success('Connexion réussie!');
      navigate(result.user?.role === 'super_admin' ? '/platform' : '/dashboard');
    } else if (result.twoFactor) {
      setTwoFactor(result.twoFactor);
      toast.info('Code de vérification envoyé par SMS');
    } else {
      const msg = friendlyLoginError(result.message, result.status);
      setLoginError(msg);
      toast.error(msg);
    }
    
    setLoading(false);
  };

  const handleTwoFactorVerify = async (code) => {
    const result = await verifyTwoFactor(twoFactor.challenge_id, code);
    if (result.success) {
      toast.success('Connexion réussie!');
      navigate(result.user?.role === 'super_admin' ? '/platform' : '/dashboard');
    } else {
      toast.error(result.message || 'Code invalide');
      throw new Error(result.message);
    }
  };

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
    setLoginError('');
  };

  const handlePasswordChangeSubmit = async (e) => {
    e.preventDefault();
    
    if (passwordChangeData.newPassword !== passwordChangeData.confirmPassword) {
      toast.error('Les mots de passe ne correspondent pas');
      return;
    }
    
    if (passwordChangeData.newPassword.length < 8) {
      toast.error('Le nouveau mot de passe doit contenir au moins 8 caractères');
      return;
    }
    
    setChangingPassword(true);
    
    try {
      // Le changement demande une session : on l'ouvre avec le mot de passe actuel, puis on la referme
      const { data: session } = await api.post('/auth/login', {
        email: passwordChangeData.email,
        password: passwordChangeData.currentPassword,
      });
      if (session.two_factor_required) {
        toast.info('Connectez-vous avec le code reçu par SMS, puis changez le mot de passe depuis le menu.');
        return;
      }
      const isPlatform = session.user?.role === 'super_admin';
      const { data: changed } = await api.request({
        url: isPlatform ? '/platform/change-password' : '/auth/change-password',
        method: isPlatform ? 'post' : 'put',
        headers: { Authorization: `Bearer ${session.access_token}` },
        data: { current_password: passwordChangeData.currentPassword, new_password: passwordChangeData.newPassword },
      });
      await api.post('/auth/logout', null, { headers: { Authorization: `Bearer ${changed.access_token}` } }).catch(() => {});
      
      toast.success('Mot de passe changé avec succès');
      setShowPasswordDialog(false);
      setPasswordChangeData({
        email: '',
        currentPassword: '',
        newPassword: '',
        confirmPassword: '',
      });
    } catch (error) {
      const message = error.response?.data?.detail || 'Erreur lors du changement de mot de passe';
      toast.error(message);
    } finally {
      setChangingPassword(false);
    }
  };

  return (
    <div className={`min-h-screen flex ${theme.bgColor} transition-colors duration-500`} style={{ fontFamily: 'Inter, sans-serif' }}>
      {/* Panneau gauche : image + recherche publique (Pharmacie) ou présentation (Boutique) */}
      <div className="hidden lg:flex lg:w-[61%] relative bg-cover bg-center" style={{ backgroundImage: `url(${mode === 'shop' ? shopBg : loginBg})` }}>
        <div className={`absolute inset-0 bg-gradient-to-br ${theme.bgGradient} transition-all duration-500`} />
        <div className="relative z-10 flex flex-col justify-between w-full px-10 xl:px-14 py-10 text-white">
          {/* Header avec switch et stats */}
          <div className="flex items-start justify-between">
            <div className="space-y-4">
              <Brand size="lg" mode={mode} />
              <PublicStats mode={mode} />
            </div>
            <ModeSwitch mode={mode} onChange={handleModeChange} />
          </div>

          {/* Contenu central */}
          <div className="my-8 w-full max-w-5xl">
            <PharmacyFinder key={mode} variant="dark" business={mode} />
          </div>

          {/* Features en bas */}
          <div className="grid grid-cols-4 divide-x divide-white/25" data-testid="login-features">
            {theme.features.map(({ icon: Icon, title, text }) => (
              <div key={title} className="flex flex-col items-center text-center px-4">
                <div className={`w-14 h-14 rounded-full ${theme.featureBg} shadow-lg flex items-center justify-center mb-3 transition-colors duration-300`}>
                  <Icon className="w-7 h-7 text-white" strokeWidth={2} />
                </div>
                <p className="font-bold text-base md:text-lg" style={{ fontFamily: 'Manrope, sans-serif' }}>{title}</p>
                <p className={`text-sm ${theme.textMuted}/90 mt-1.5 leading-snug`}>{text}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Panneau droit : connexion */}
      <div className="flex-1 min-w-0 flex items-start lg:items-center justify-center px-4 sm:px-10 py-6 sm:py-10 bg-slate-50 lg:rounded-l-[2.5rem] lg:-ml-10 relative z-20 shadow-2xl">
        <div className="w-full max-w-lg">
          {/* Switch mobile */}
          <div className="lg:hidden flex justify-center mb-6 [&_[data-testid=mode-switch]]:bg-slate-800">
            <ModeSwitch mode={mode} onChange={handleModeChange} />
          </div>
          
          <div className="mb-10">
            <Brand size="sm" mode={mode} />
          </div>

          {/* Recherche publique sur mobile/tablette (uniquement pour pharmacie) */}
          <div className="lg:hidden mb-10" data-testid="pharmacy-finder-mobile">
            <PharmacyFinder key={mode} variant="light" business={mode} />
          </div>


          <div className="bg-white rounded-3xl shadow-sm border border-slate-100 p-5 sm:p-9">
            {twoFactor ? (
              <TwoFactorStep
                challenge={twoFactor}
                onVerify={handleTwoFactorVerify}
                onResend={() => resendTwoFactor(twoFactor.challenge_id)}
                onBack={() => setTwoFactor(null)}
              />
            ) : (
            <>
            <div className="mb-8">
              <h2 className="text-3xl sm:text-4xl font-extrabold text-slate-900 mb-2 tracking-tight" style={{ fontFamily: 'Manrope, sans-serif' }}>
                Connexion
              </h2>
              <p className="text-base md:text-lg text-slate-600">{theme.loginTagline}</p>
              {window.location.protocol === 'http:' && !['localhost', '127.0.0.1'].includes(window.location.hostname) && (
                <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900" data-testid="http-warning">
                  Connexion non protégée : le mot de passe circule en clair sur le réseau. Utilisez l'adresse https de ce serveur, à demander à l'administrateur.
                </p>
              )}
            </div>

            <form onSubmit={handleSubmit} className="space-y-6" data-testid="login-form">
              <div>
                <Label htmlFor="email" className={`flex items-center gap-2 text-base font-semibold text-slate-800`}>
                  <Mail className={`w-5 h-5 ${theme.accentColor}`} /> Email
                </Label>
                <Input
                  id="email"
                  name="email"
                  type="email"
                  value={formData.email}
                  onChange={handleChange}
                  required
                  data-testid="email-input"
                  className="mt-2 h-12 rounded-xl text-base px-4"
                  placeholder="votre@email.com"
                />
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <Label htmlFor="password" className={`flex items-center gap-2 text-base font-semibold text-slate-800`}>
                    <Lock className={`w-5 h-5 ${theme.accentColor}`} /> Mot de passe
                  </Label>
                  <button
                    type="button"
                    onClick={() => setShowPasswordDialog(true)}
                    className={`text-sm ${theme.accentColor} hover:underline flex items-center gap-1`}
                  >
                    <KeyRound className="w-3.5 h-3.5" /> Changer ?
                  </button>
                </div>
                <div className="relative">
                  <Input
                    id="password"
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    value={formData.password}
                    onChange={handleChange}
                    required
                    data-testid="password-input"
                    className="mt-2 h-12 rounded-xl text-base px-4 pr-12"
                    placeholder="••••••••"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-4 top-1/2 -translate-y-1/2 mt-1 text-slate-400 hover:text-slate-600"
                    tabIndex={-1}
                  >
                    {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
              </div>

              {loginError && (
                <div className="flex items-center gap-2 text-red-600 text-sm bg-red-50 p-3 rounded-xl" data-testid="login-error">
                  <AlertCircle className="w-5 h-5 shrink-0" />
                  <span>{loginError}</span>
                </div>
              )}

              <Button
                type="submit"
                className={`w-full h-14 text-lg font-semibold rounded-xl ${theme.buttonColor} text-white transition-all duration-300`}
                disabled={loading}
                data-testid="login-button"
              >
                {loading ? (
                  <span className="flex items-center gap-2">
                    <span className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    Connexion en cours...
                  </span>
                ) : (
                  <span className="flex items-center gap-2">
                    <LogIn className="w-5 h-5" /> Se connecter
                  </span>
                )}
              </Button>
            </form>
            </>
            )}
          </div>
          <InstalledVersion />

          {/* Lien vers la recherche publique (desktop uniquement, mode boutique) */}
          {mode === 'shop' && (
            <p className="text-center text-sm text-slate-500 mt-6 hidden lg:block">
              Vous êtes une pharmacie ?{' '}
              <button onClick={() => handleModeChange('pharmacy')} className="text-teal-600 hover:underline font-medium">
                Passez en mode Pharmacie
              </button>
            </p>
          )}
          
          {mode === 'pharmacy' && (
            <p className="text-center text-sm text-slate-500 mt-6 hidden lg:block">
              Vous gérez une boutique ?{' '}
              <button onClick={() => handleModeChange('shop')} className="text-sky-600 hover:underline font-medium">
                Passez en mode Boutique
              </button>
            </p>
          )}
        </div>
      </div>

      {/* Dialog changement de mot de passe */}
      <Dialog open={showPasswordDialog} onOpenChange={setShowPasswordDialog}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-xl">
              <KeyRound className={`w-5 h-5 ${theme.accentColor}`} />
              Changer votre mot de passe
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={handlePasswordChangeSubmit} className="space-y-4 py-4">
            <div>
              <Label htmlFor="change-email">Email du compte</Label>
              <Input
                id="change-email"
                type="email"
                value={passwordChangeData.email}
                onChange={(e) => setPasswordChangeData({ ...passwordChangeData, email: e.target.value })}
                required
                className="mt-1"
                placeholder="votre@email.com"
              />
            </div>
            <div>
              <Label htmlFor="current-password">Mot de passe actuel</Label>
              <div className="relative">
                <Input
                  id="current-password"
                  type={showCurrentPassword ? 'text' : 'password'}
                  value={passwordChangeData.currentPassword}
                  onChange={(e) => setPasswordChangeData({ ...passwordChangeData, currentPassword: e.target.value })}
                  required
                  className="mt-1 pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShowCurrentPassword(!showCurrentPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 mt-0.5 text-slate-400"
                >
                  {showCurrentPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div>
              <Label htmlFor="new-password">Nouveau mot de passe</Label>
              <div className="relative">
                <Input
                  id="new-password"
                  type={showNewPassword ? 'text' : 'password'}
                  value={passwordChangeData.newPassword}
                  onChange={(e) => setPasswordChangeData({ ...passwordChangeData, newPassword: e.target.value })}
                  required
                  className="mt-1 pr-10"
                  minLength={8}
                />
                <button
                  type="button"
                  onClick={() => setShowNewPassword(!showNewPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 mt-0.5 text-slate-400"
                >
                  {showNewPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div>
              <Label htmlFor="confirm-password">Confirmer le nouveau mot de passe</Label>
              <Input
                id="confirm-password"
                type="password"
                value={passwordChangeData.confirmPassword}
                onChange={(e) => setPasswordChangeData({ ...passwordChangeData, confirmPassword: e.target.value })}
                required
                className="mt-1"
                minLength={8}
              />
            </div>
            <DialogFooter className="pt-4">
              <Button type="button" variant="outline" onClick={() => setShowPasswordDialog(false)}>
                Annuler
              </Button>
              <Button type="submit" className={theme.buttonColor} disabled={changingPassword}>
                {changingPassword ? 'Changement...' : 'Changer le mot de passe'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default Login;
