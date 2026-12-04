import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import {
  Search, Pill, Store, Info, UserRound, ArrowLeft, Pencil, MapPin, Phone, CheckCircle2, Clock,
  ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, ChevronDown, Loader2, CalendarDays, Moon,
} from 'lucide-react';
import { PharmacyFinder } from '../components/PharmacyFinder';

const API = process.env.REACT_APP_BACKEND_URL;
const PAGE_SIZE = 10;

const CrossIcon = ({ className = '' }) => (
  <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
    <path d="M24 6h16a4 4 0 0 1 4 4v10h10a4 4 0 0 1 4 4v16a4 4 0 0 1-4 4H44v10a4 4 0 0 1-4 4H24a4 4 0 0 1-4-4V44H10a4 4 0 0 1-4-4V24a4 4 0 0 1 4-4h10V10a4 4 0 0 1 4-4z" fill="#0f766e" />
  </svg>
);

const NAV = [
  { id: 'search', label: 'Recherche', icon: Search },
  { id: 'product', label: 'Produits', icon: Pill },
  { id: 'pharmacy', label: 'Pharmacies', icon: Store },
  { id: 'about', label: 'À propos', icon: Info },
];

// Pastille de statut « Fermé – Ouvre à 08:00 ⌄ » ; un clic ouvre la bulle « Nos horaires d'ouverture » au-dessus (design)
const StatusBadge = ({ ph }) => {
  const [open, setOpen] = useState(false);
  const ref = React.useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const onDoc = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [open]);

  if (ph.is_open_now == null) {
    return <span className="text-sm text-slate-500 italic" data-testid="result-no-hours">Horaires non renseignés</span>;
  }
  const isOpen = ph.is_open_now;
  const label = ph.on_duty ? 'De garde' : isOpen ? 'Ouvert' : 'Fermé';
  const detail = (ph.status_label || '').replace(/(\d{2})h(\d{2})/g, '$1:$2');
  const hasWeek = ph.hours_week?.length > 0;

  return (
    <div className="relative inline-block" ref={ref} data-testid="result-status">
      <button
        type="button"
        onClick={() => hasWeek && setOpen((o) => !o)}
        aria-expanded={open}
        title={hasWeek ? "Voir nos horaires d'ouverture" : undefined}
        className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-lg border text-sm transition-colors ${
          isOpen ? 'bg-green-50 border-green-200 text-green-800 hover:bg-green-100' : 'bg-rose-50 border-rose-200 text-rose-700 hover:bg-rose-100'
        } ${hasWeek ? 'cursor-pointer' : 'cursor-default'}`}
        data-testid="result-status-toggle"
      >
        <span className="font-bold">{label}</span>
        {detail && <span className="italic text-xs opacity-90">- {detail}</span>}
        {hasWeek && <ChevronDown className={`w-4 h-4 transition-transform ${open ? 'rotate-180' : ''}`} />}
      </button>

      {open && hasWeek && (
        <div className="absolute z-30 bottom-full mb-2 left-0 w-72 bg-white rounded-xl shadow-2xl border border-slate-200 overflow-hidden" data-testid="result-hours-popover">
          <p className="px-4 py-3 text-sm font-semibold text-slate-800 bg-slate-50 border-b border-slate-200">Nos horaires d'ouverture</p>
          <ul className="divide-y divide-slate-100">
            {ph.hours_week.map((d) => (
              <li key={d.day} className={`flex items-center justify-between px-4 py-2.5 text-sm ${d.today ? 'font-bold text-slate-900' : 'text-slate-700'}`} data-testid={`result-hours-${d.day}`}>
                <span>{d.day}</span>
                <span className={d.hours === 'Fermé' ? 'text-rose-600' : ''}>{d.hours}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

// Statut pharmacie (design) : pastille « Ouverte / Fermée / De garde » + ligne horloge « Ferme à 20h00 »
const PharmacyStatus = ({ ph }) => {
  if (ph.is_open_now == null) {
    return <span className="text-sm text-slate-500 italic" data-testid="result-no-hours">Horaires non renseignés</span>;
  }
  const duty = ph.on_duty;
  const isOpen = ph.is_open_now;
  const pill = duty
    ? 'bg-amber-100 text-amber-800'
    : isOpen ? 'bg-green-100 text-green-800' : 'bg-rose-100 text-rose-700';
  return (
    <div className="flex flex-col items-start gap-1.5" data-testid="result-status">
      <span className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-base font-bold ${pill}`} data-testid="result-status-pill">
        {duty ? <Moon className="w-4 h-4" /> : isOpen ? <CheckCircle2 className="w-5 h-5 fill-green-700 text-green-100" /> : <span className="w-3.5 h-3.5 rounded-full bg-rose-600" />}
        {duty ? 'De garde' : isOpen ? 'Ouverte' : 'Fermée'}
      </span>
      {ph.status_label && (
        <span className="inline-flex items-center gap-2 text-sm text-slate-700 pl-1" data-testid="result-status-detail">
          <Clock className="w-4 h-4 text-slate-500" /> {ph.status_label}
        </span>
      )}
    </div>
  );
};

// Panneau « Détails » (design) : horaires d'ouverture en pastilles sur fond vert foncé
const HoursPanel = ({ ph }) => (
  <div className="md:col-span-3 -mx-4 -mb-4 mt-1 px-5 py-4 rounded-b-2xl bg-gradient-to-r from-teal-900 to-emerald-900 text-white" data-testid="results-details-panel">
    <p className="flex items-center gap-2 text-lg font-bold" style={{ fontFamily: 'Manrope, sans-serif' }}>
      <Clock className="w-5 h-5" /> Horaires d'ouverture :
    </p>
    {ph.hours_groups?.length > 0 ? (
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <CalendarDays className="w-6 h-6 text-white/90 shrink-0" />
        {ph.hours_groups.map((g, i) => (
          <React.Fragment key={i}>
            {i > 0 && <span className="h-7 w-px bg-white/60" aria-hidden="true" />}
            <span
              className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full border text-base font-semibold ${
                g.hours === 'Fermé' ? 'bg-rose-700/70 border-rose-300 text-white' : 'bg-white/10 border-white/80 text-white'
              }`}
              data-testid={`results-hours-group-${i}`}
            >
              {g.days} : {g.hours}
            </span>
          </React.Fragment>
        ))}
      </div>
    ) : (
      <p className="mt-2 text-sm text-white/80 italic">Horaires non renseignés par la pharmacie.</p>
    )}
    {ph.on_duty && <p className="mt-3 inline-flex items-center gap-2 text-sm font-semibold text-amber-200"><Moon className="w-4 h-4" /> Pharmacie de garde — ouverte 24h/24</p>}
  </div>
);

const Identity = ({ ph, icon }) => (
  <div className="flex items-start gap-3 min-w-0">
    {icon && (
      <div className="w-12 h-12 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center shrink-0">
        <Store className="w-6 h-6 text-teal-700" strokeWidth={1.8} />
      </div>
    )}
    <div className="min-w-0">
      <p className="text-lg font-bold text-slate-900 leading-tight truncate" style={{ fontFamily: 'Manrope, sans-serif' }}>{ph.name}</p>
      {ph.address && <p className="flex items-center gap-1.5 text-sm text-slate-600 mt-1"><MapPin className="w-4 h-4 text-teal-700 shrink-0" />{ph.address}</p>}
      {ph.phone && (
        <a href={`tel:${ph.phone.replace(/\s+/g, '')}`} className="flex items-center gap-1.5 text-sm text-slate-700 hover:text-teal-800 hover:underline mt-0.5">
          <Phone className="w-4 h-4 text-teal-700 shrink-0" />{ph.phone}
        </a>
      )}
    </div>
  </div>
);

const Pagination = ({ page, totalPages, onChange }) => {
  const pages = useMemo(() => {
    const set = new Set([1, totalPages, page - 1, page, page + 1, 2, 3, 4, 5].filter((p) => p >= 1 && p <= totalPages));
    return [...set].sort((a, b) => a - b);
  }, [page, totalPages]);
  const btn = 'h-10 min-w-10 px-3 rounded-lg border text-sm font-semibold transition-colors disabled:opacity-40';
  return (
    <div className="flex items-center gap-1.5" data-testid="results-pagination">
      <button className={`${btn} border-slate-300 bg-white hover:bg-slate-50`} disabled={page <= 1} onClick={() => onChange(1)} aria-label="Première page"><ChevronsLeft className="w-4 h-4" /></button>
      <button className={`${btn} border-slate-300 bg-white hover:bg-slate-50`} disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Page précédente"><ChevronLeft className="w-4 h-4" /></button>
      {pages.map((p, i) => (
        <React.Fragment key={p}>
          {i > 0 && pages[i - 1] !== p - 1 && <span className="px-1 text-slate-500">…</span>}
          <button
            className={`${btn} ${p === page ? 'bg-teal-700 border-teal-700 text-white' : 'border-slate-300 bg-white hover:bg-slate-50'}`}
            onClick={() => onChange(p)}
            aria-current={p === page ? 'page' : undefined}
            data-testid={`results-page-${p}`}
          >
            {p}
          </button>
        </React.Fragment>
      ))}
      <button className={`${btn} border-slate-300 bg-white hover:bg-slate-50`} disabled={page >= totalPages} onClick={() => onChange(page + 1)} aria-label="Page suivante"><ChevronRight className="w-4 h-4" /></button>
      <button className={`${btn} border-slate-300 bg-white hover:bg-slate-50`} disabled={page >= totalPages} onClick={() => onChange(totalPages)} aria-label="Dernière page"><ChevronsRight className="w-4 h-4" /></button>
    </div>
  );
};

export default function PublicSearchResults() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const type = params.get('type') === 'pharmacy' ? 'pharmacy' : 'product';
  const q = params.get('q') || '';
  const location = params.get('location') || '';
  const page = Math.max(1, parseInt(params.get('page') || '1', 10));
  const hasQuery = type === 'product' ? q.length >= 3 : q.length >= 2 || location.length >= 2;

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(!hasQuery);
  const [about, setAbout] = useState(false);
  const [details, setDetails] = useState(null);

  useEffect(() => {
    if (!hasQuery) { setData(null); setEditing(true); return; }
    let cancelled = false;
    setLoading(true);
    setError('');
    const url = type === 'product' ? `${API}/api/public/pharmacies/search` : `${API}/api/public/pharmacies`;
    const query = type === 'product' ? { product: q, location: location || undefined } : { name: q || undefined, location: location || undefined };
    axios.get(url, { params: { ...query, page, page_size: PAGE_SIZE } })
      .then(({ data: d }) => { if (!cancelled) setData(d); })
      .catch((err) => {
        if (cancelled) return;
        const detail = err.response?.data?.detail;
        setError(typeof detail === 'string' ? detail : 'Recherche impossible pour le moment. Réessayez.');
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [type, q, location, page, hasQuery]);

  const setPage = (p) => { params.set('page', String(p)); setParams(params); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  const switchType = (t) => { setAbout(false); navigate(`/recherche?type=${t}`); setEditing(true); };

  const total = data?.total ?? 0;
  const totalPages = data?.total_pages ?? 1;
  const from = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, total);
  const title = type === 'product' ? 'Produit' : 'Pharmacie';

  return (
    <div className="min-h-screen bg-gradient-to-br from-teal-900 to-emerald-900" style={{ fontFamily: 'Inter, sans-serif' }} data-testid="public-search-results">
      {/* Barre de navigation */}
      <header className="bg-teal-950/80 backdrop-blur text-white border-b border-white/10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <Link to="/login" className="flex items-center gap-3 shrink-0" data-testid="results-brand">
            <span className="w-10 h-10 rounded-xl bg-white flex items-center justify-center"><CrossIcon className="w-7 h-7" /></span>
            <span className="text-xl sm:text-2xl font-extrabold tracking-tight" style={{ fontFamily: 'Manrope, sans-serif' }}>DynSoft Pharma</span>
          </Link>
          <nav className="hidden md:flex items-center gap-1" aria-label="Navigation publique">
            {NAV.map(({ id, label, icon: Icon }) => {
              const active = id === 'search' ? !about : id === 'about' ? about : false;
              const onClick = id === 'search' ? () => { setAbout(false); setEditing(true); } : id === 'about' ? () => setAbout(true) : () => switchType(id);
              return (
                <button key={id} type="button" onClick={onClick} className={`flex items-center gap-2 px-4 h-10 rounded-full text-sm font-semibold transition-colors ${active ? 'bg-teal-600 text-white' : 'text-teal-50 hover:bg-teal-800/70'}`} data-testid={`results-nav-${id}`}>
                  <Icon className="w-4 h-4" /> {label}
                </button>
              );
            })}
          </nav>
          <Link to="/login" className="flex items-center gap-2 text-sm font-semibold text-teal-50 hover:text-white" data-testid="results-login-link">
            <span className="w-9 h-9 rounded-full bg-teal-700 flex items-center justify-center"><UserRound className="w-5 h-5" /></span>
            <span className="hidden sm:inline">Connexion</span>
          </Link>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-5">
        <div className="flex items-center gap-4 text-white mb-4">
          <Link to="/login" className="inline-flex items-center gap-2 h-10 px-4 rounded-full bg-teal-950/60 hover:bg-teal-950 text-sm font-semibold" data-testid="results-home-link">
            <ArrowLeft className="w-4 h-4" /> Accueil
          </Link>
          <span className="h-8 w-px bg-white/30" />
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight" style={{ fontFamily: 'Manrope, sans-serif' }} data-testid="results-title">
            {about ? 'À propos' : `Résultats de recherche – ${title}`}
          </h1>
        </div>

        <div className="bg-white rounded-3xl shadow-xl p-4 sm:p-6">
          {about ? (
            <div className="prose prose-slate max-w-none" data-testid="results-about">
              <p className="text-slate-700">
                <strong>DynSoft Pharma</strong> est une solution de gestion de pharmacie. Cette recherche publique permet à toute personne de vérifier,
                sans connexion, quelles pharmacies partenaires ont un produit en stock et de consulter leurs coordonnées et horaires d'ouverture.
                Les informations sont fournies par les pharmacies elles-mêmes et mises à jour en continu.
              </p>
              <button type="button" onClick={() => setAbout(false)} className="mt-4 inline-flex items-center gap-2 h-10 px-4 rounded-full bg-teal-700 text-white text-sm font-semibold hover:bg-teal-800">
                <Search className="w-4 h-4" /> Revenir à la recherche
              </button>
            </div>
          ) : (
            <>
              {/* Résumé de la recherche */}
              {hasQuery && !editing && (
                <div className="flex items-center justify-between gap-4 rounded-2xl bg-teal-50 border-l-4 border-teal-600 px-4 py-3 mb-4" data-testid="results-summary">
                  <div className="flex items-center gap-4 min-w-0">
                    <span className="w-12 h-12 rounded-full bg-teal-100 flex items-center justify-center shrink-0">
                      {type === 'product' ? <Pill className="w-6 h-6 text-teal-700" /> : <Store className="w-6 h-6 text-teal-700" />}
                    </span>
                    <div className="min-w-0">
                      <p className="text-lg font-bold text-slate-900 truncate" data-testid="results-query">{q || (type === 'pharmacy' ? 'Toutes les pharmacies' : '')}</p>
                      <p className="text-sm text-slate-600">Résultats dans : <span className="font-medium text-slate-800">{location || 'Toutes les villes'}</span></p>
                    </div>
                  </div>
                  <button type="button" onClick={() => setEditing(true)} className="inline-flex items-center gap-2 h-10 px-4 rounded-full border-2 border-teal-700 text-teal-800 text-sm font-semibold hover:bg-teal-50 shrink-0" data-testid="results-edit-search">
                    <Pencil className="w-4 h-4" /> <span className="hidden sm:inline">Modifier la recherche</span><span className="sm:hidden">Modifier</span>
                  </button>
                </div>
              )}

              {editing && (
                <div className="mb-5" data-testid="results-edit-form">
                  <PharmacyFinder key={type} variant="light" initialTab={type} initialTerm={q} initialLocation={location} onClose={hasQuery ? () => setEditing(false) : undefined} />
                </div>
              )}

              {hasQuery && (
                <>
                  <p className="flex items-center gap-2 text-lg text-slate-800 mb-3" data-testid="results-count">
                    <Search className="w-5 h-5 text-slate-500" />
                    {loading ? 'Recherche en cours…' : (
                      <span>
                        <strong className="text-teal-700 text-xl">{total}</strong>{' '}
                        {type === 'product'
                          ? `pharmacie${total > 1 ? 's' : ''} propose${total > 1 ? 'nt' : ''} ce produit`
                          : `pharmacie${total > 1 ? 's' : ''} correspond${total > 1 ? 'ent' : ''} à votre recherche`}
                      </span>
                    )}
                  </p>

                  {error && <p className="text-sm text-red-600 mb-3" data-testid="results-error">{error}</p>}

                  {loading ? (
                    <div className="flex justify-center py-12"><Loader2 className="w-8 h-8 animate-spin text-teal-700" /></div>
                  ) : (
                    <div className="space-y-3">
                      {(data?.pharmacies || []).map((ph, i) => {
                        const expanded = details === i;
                        return (
                        <div key={i} className={`rounded-2xl border bg-white p-4 shadow-sm grid grid-cols-1 md:grid-cols-[1.2fr_1fr_1fr] md:divide-x divide-slate-200 gap-4 transition-colors ${expanded ? 'border-teal-700' : 'border-slate-200'}`} data-testid="results-row">
                          <Identity ph={ph} icon={type === 'pharmacy'} />
                          {type === 'product' ? (
                            <div className="md:px-5" data-testid="results-row-stock">
                              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-green-100 text-green-800 text-sm font-bold">
                                <CheckCircle2 className="w-4 h-4" /> En stock
                              </span>
                              <p className="mt-2 font-bold text-slate-900 uppercase">{ph.products?.[0]}</p>
                              {ph.total_matches > 1 && <p className="text-sm text-slate-600">+{ph.total_matches - 1} autre{ph.total_matches > 2 ? 's' : ''} produit{ph.total_matches > 2 ? 's' : ''} correspondant{ph.total_matches > 2 ? 's' : ''}</p>}
                            </div>
                          ) : (
                            <div className="md:px-5 flex items-center"><PharmacyStatus ph={ph} /></div>
                          )}
                          {type === 'product' ? (
                            <div className="md:px-5 flex items-center"><StatusBadge ph={ph} /></div>
                          ) : (
                            <div className="md:px-5 flex items-center justify-end">
                              <button
                                type="button"
                                onClick={() => setDetails(expanded ? null : i)}
                                aria-expanded={expanded}
                                className={`inline-flex items-center gap-2 h-10 px-5 rounded-full border-2 border-teal-700 text-sm font-semibold transition-colors ${expanded ? 'bg-teal-700 text-white' : 'text-teal-800 hover:bg-teal-50'}`}
                                data-testid="results-details-btn"
                              >
                                <Info className="w-4 h-4" /> Détails
                              </button>
                            </div>
                          )}
                          {expanded && type === 'pharmacy' && <HoursPanel ph={ph} />}
                        </div>
                        );
                      })}
                      {data && total === 0 && (
                        <p className="text-center text-slate-600 py-10" data-testid="results-empty">
                          {type === 'product' ? `Aucune pharmacie n'a « ${q} » en stock${location ? ` à ${location}` : ''}.` : `Aucune pharmacie trouvée${location ? ` à ${location}` : ''}.`}
                        </p>
                      )}
                    </div>
                  )}

                  {data && total > 0 && (
                    <div className="flex flex-col sm:flex-row items-center justify-between gap-3 mt-5 pt-4 border-t border-slate-200">
                      <p className="text-sm text-slate-600" data-testid="results-range">Affichage de {from} à {to} sur {total} résultat{total > 1 ? 's' : ''}</p>
                      <Pagination page={page} totalPages={totalPages} onChange={setPage} />
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
