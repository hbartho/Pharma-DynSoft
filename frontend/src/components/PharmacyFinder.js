import React, { useState } from 'react';
import axios from 'axios';
import { useNavigate } from 'react-router-dom';
import { Search, MapPin, Loader2, Store, Pill, LocateFixed, ShoppingBag } from 'lucide-react';

const API = process.env.REACT_APP_BACKEND_URL;

const TABS = {
  pharmacy: [
    { id: 'product', label: 'Rechercher un produit', icon: Pill },
    { id: 'pharmacy', label: 'Rechercher une pharmacie', icon: Store },
  ],
  shop: [
    { id: 'product', label: 'Rechercher un article', icon: ShoppingBag },
    { id: 'pharmacy', label: 'Rechercher une boutique', icon: Store },
  ],
};

const SHOP_COPY = {
  product: {
    title: 'Trouver un article près de chez vous',
    subtitle: "Consultez la disponibilité d'un article dans les boutiques autour de vous.",
    placeholder: 'Article (ex. Riz 25kg, Huile, Savon...)',
  },
  pharmacy: {
    title: 'Trouver une boutique',
    subtitle: 'Cherchez par nom, ou indiquez seulement une ville / un quartier pour voir toutes ses boutiques.',
    placeholder: 'Nom de la boutique (optionnel si lieu renseigné)',
  },
};

const COPY = {
  product: {
    title: 'Trouver un produit près de chez vous',
    subtitle: "Consultez la disponibilité d'un médicament dans les pharmacies autour de vous.",
    placeholder: 'Produit (ex. Paracétamol 500mg, Ibuprofène...)',
  },
  pharmacy: {
    title: 'Trouver une pharmacie',
    subtitle: 'Cherchez par nom, ou indiquez seulement une ville / un quartier pour voir toutes ses pharmacies.',
    placeholder: 'Nom de la pharmacie (optionnel si lieu renseigné)',
  },
};

// Formulaire de recherche publique (sans connexion) ; les résultats s'affichent sur la page /recherche
export const PharmacyFinder = ({ variant = 'dark', business = 'pharmacy', initialTab = 'product', initialTerm = '', initialLocation = '', onClose }) => {
  const isShop = business === 'shop';
  const navigate = useNavigate();
  const [tab, setTab] = useState(initialTab);
  const [term, setTerm] = useState(initialTerm);
  const [location, setLocation] = useState(initialLocation);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState('');

  const copy = (isShop ? SHOP_COPY : COPY)[tab];
  const inputCls = 'w-full h-12 pl-11 pr-3 rounded-xl border border-slate-200 bg-white text-slate-900 text-sm placeholder:text-slate-400 outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20 transition-colors';

  const switchTab = (id) => {
    setTab(id);
    setTerm('');
    setError('');
  };

  const useMyPosition = () => {
    if (!navigator.geolocation) {
      setError("La géolocalisation n'est pas disponible sur cet appareil");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      async ({ coords }) => {
        try {
          const { data } = await axios.get('https://nominatim.openstreetmap.org/reverse', {
            params: { format: 'jsonv2', lat: coords.latitude, lon: coords.longitude, 'accept-language': 'fr' },
          });
          const a = data.address || {};
          const place = a.suburb || a.neighbourhood || a.quarter || a.city_district || a.town || a.city || a.village || a.county || '';
          if (place) setLocation(place);
          else setError('Impossible de déterminer votre quartier, saisissez-le manuellement');
        } catch {
          setError('Impossible de déterminer votre position, saisissez votre ville ou quartier');
        } finally {
          setLocating(false);
        }
      },
      () => {
        setLocating(false);
        setError('Accès à la position refusé : saisissez votre ville ou quartier');
      },
      { timeout: 8000 }
    );
  };

  const search = (e) => {
    e.preventDefault();
    const q = term.trim();
    const loc = location.trim();
    if (tab === 'product' && q.length < 3) {
      setError(`Saisissez au moins 3 caractères du nom ${isShop ? "de l'article" : 'du produit'}`);
      return;
    }
    if (tab === 'pharmacy' && q.length < 2 && loc.length < 2) {
      setError(`Indiquez un nom de ${isShop ? 'boutique' : 'pharmacie'} ou une ville / un quartier`);
      return;
    }
    setError('');
    const params = new URLSearchParams({ type: tab });
    if (isShop) params.set('biz', 'shop');
    if (q) params.set('q', q);
    if (loc) params.set('location', loc);
    navigate(`/recherche?${params.toString()}`);
    onClose?.();
  };

  return (
    <div className={`w-full ${isShop ? 'theme-shop' : ''}`} data-testid="pharmacy-finder">
      {/* Onglets */}
      <div className="flex gap-1 sm:gap-2 px-3 sm:px-0 sm:pl-6" role="tablist">
        {TABS[business === 'shop' ? 'shop' : 'pharmacy'].map(({ id, label, icon: Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => switchTab(id)}
              className={`flex flex-1 sm:flex-none min-w-0 items-center justify-center gap-1.5 sm:gap-2.5 px-2 sm:px-7 py-3 rounded-t-2xl text-sm sm:text-base font-semibold transition-colors ${
                active ? 'bg-teal-700 text-white shadow-md' : 'bg-white/90 text-slate-800 hover:bg-white'
              }`}
              data-testid={`pharmacy-finder-tab-${id}`}
            >
              <Icon className="w-5 h-5 shrink-0" strokeWidth={2} />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      {/* Carte de recherche */}
      <div className={`bg-white rounded-3xl shadow-xl p-5 sm:p-7 ${variant === 'light' ? 'border border-slate-200' : ''}`}>
        <div className="flex items-start gap-4 mb-5">
          <div className="w-14 h-14 rounded-full bg-teal-100 flex items-center justify-center shrink-0">
            <Search className="w-7 h-7 text-teal-700" strokeWidth={2.2} />
          </div>
          <div>
            <h3 className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight" style={{ fontFamily: 'Manrope, sans-serif' }} data-testid="pharmacy-finder-title">
              {copy.title}
            </h3>
            <p className="text-sm sm:text-base text-slate-600 mt-1">{copy.subtitle}</p>
          </div>
        </div>

        <form onSubmit={search} className="space-y-3" data-testid="pharmacy-finder-form">
          <div className="relative">
            {tab === 'product' ? (
              <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
            ) : (
              <Store className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
            )}
            <input
              value={term}
              onChange={(e) => setTerm(e.target.value)}
              placeholder={copy.placeholder}
              maxLength={100}
              className={inputCls}
              data-testid={tab === 'product' ? 'pharmacy-finder-product-input' : 'pharmacy-finder-name-input'}
            />
          </div>
          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1 flex items-center rounded-xl border border-slate-200 bg-white focus-within:border-teal-600 focus-within:ring-2 focus-within:ring-teal-600/20 transition-colors">
              <MapPin className="absolute left-4 w-5 h-5 text-slate-500 pointer-events-none" />
              <input
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="Ville ou quartier (optionnel)"
                maxLength={100}
                className="flex-1 min-w-0 h-12 pl-11 pr-2 bg-transparent text-slate-900 text-sm placeholder:text-slate-400 outline-none"
                data-testid="pharmacy-finder-location-input"
              />
              <button
                type="button"
                onClick={useMyPosition}
                disabled={locating}
                title="Utiliser ma position"
                className="h-12 px-3.5 border-l border-slate-200 text-slate-600 hover:text-teal-700 hover:bg-teal-50 rounded-r-xl transition-colors disabled:opacity-50"
                data-testid="pharmacy-finder-locate"
              >
                {locating ? <Loader2 className="w-5 h-5 animate-spin" /> : <LocateFixed className="w-5 h-5" />}
              </button>
            </div>
            <button
              type="submit"
              className="h-12 px-7 rounded-xl bg-teal-700 hover:bg-teal-800 text-white font-semibold text-base flex items-center justify-center gap-2.5 transition-all active:scale-95"
              data-testid="pharmacy-finder-submit"
            >
              <Search className="w-5 h-5" strokeWidth={2.4} />
              Rechercher
            </button>
            {onClose && (
              <button type="button" onClick={onClose} className="h-12 px-4 rounded-xl border border-slate-300 text-slate-700 text-sm font-medium hover:bg-slate-50" data-testid="pharmacy-finder-cancel">
                Annuler
              </button>
            )}
          </div>
        </form>

        {error && <p className="mt-3 text-sm text-red-600" data-testid="pharmacy-finder-error">{error}</p>}
      </div>
    </div>
  );
};
