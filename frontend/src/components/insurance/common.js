export const formatGNF = (amount) => {
  if (amount === null || amount === undefined) return '0 GNF';
  return new Intl.NumberFormat('fr-GN', { minimumFractionDigits: 0, maximumFractionDigits: 0 }).format(amount) + ' GNF';
};

export const CLAIM_STATUS = {
  pending: { label: 'En attente', cls: 'bg-amber-100 text-amber-800' },
  submitted: { label: 'Sur bordereau', cls: 'bg-blue-100 text-blue-800' },
  paid: { label: 'Réglée', cls: 'bg-emerald-100 text-emerald-800' },
  rejected: { label: 'Rejetée', cls: 'bg-red-100 text-red-800' },
  cancelled: { label: 'Annulée (retour)', cls: 'bg-slate-100 text-slate-600' },
};

export const STATEMENT_STATUS = {
  draft: { label: 'Brouillon', cls: 'bg-slate-100 text-slate-700' },
  sent: { label: 'Envoyé', cls: 'bg-blue-100 text-blue-800' },
  partial: { label: 'Partiellement réglé', cls: 'bg-amber-100 text-amber-800' },
  paid: { label: 'Soldé', cls: 'bg-emerald-100 text-emerald-800' },
};

export const RELATIONSHIPS = [
  { value: 'conjoint', label: 'Conjoint(e)' },
  { value: 'enfant', label: 'Enfant' },
  { value: 'autre', label: 'Autre' },
];

export const StatusBadge = ({ map, status }) => {
  const s = map[status] || { label: status, cls: 'bg-slate-100 text-slate-700' };
  return <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${s.cls}`}>{s.label}</span>;
};

export const apiError = (e, fallback = 'Une erreur est survenue') => {
  const d = e?.response?.data?.detail;
  if (!d) return fallback;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((x) => x?.msg || JSON.stringify(x)).join(' ; ');
  return JSON.stringify(d);
};
