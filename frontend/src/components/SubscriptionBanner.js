import { useSettings } from '../contexts/SettingsContext';
import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, CalendarClock } from 'lucide-react';
import api from '../services/api';

const fmtDate = (d) => (d ? new Date(d).toLocaleDateString('fr-FR') : '');

// Bandeau abonnement annuel (admins) : avertissement ≤ 30 j avant l'échéance, alerte après l'échéance
export const SubscriptionBanner = ({ role }) => {
  const { isShop } = useSettings();
  const biz = isShop ? 'boutique' : 'pharmacie';
  const isAdmin = role === 'admin' || role === 'super_admin';
  const { data } = useQuery({
    queryKey: ['subscription-status'],
    queryFn: async () => (await api.get('/subscription/status')).data,
    enabled: isAdmin, staleTime: 30 * 60 * 1000, retry: false,
  });
  if (!isAdmin || !data || !['expiring', 'expired', 'suspended'].includes(data.status)) return null;
  const expired = data.status !== 'expiring';
  const graceLeft = (data.grace_days ?? 30) + (data.days_left ?? 0);
  return (
    <div className={`mx-8 mt-4 flex items-start gap-3 rounded-lg border px-4 py-3 text-sm ${expired ? 'bg-red-50 border-red-300 text-red-900' : 'bg-amber-50 border-amber-300 text-amber-900'}`} data-testid="subscription-banner">
      {expired ? <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" /> : <CalendarClock className="w-5 h-5 shrink-0 mt-0.5" />}
      <div>
        {expired ? (
          <p><b>Abonnement DynSoft échu depuis le {fmtDate(data.paid_until)}.</b> {graceLeft > 0 ? <>La {biz} sera <b>désactivée automatiquement dans {graceLeft} jour{graceLeft > 1 ? 's' : ''}</b> si l'année {data.next_period} n'est pas réglée.</> : 'Contactez DynSoft pour régulariser.'}</p>
        ) : (
          <p><b>Abonnement DynSoft : échéance le {fmtDate(data.paid_until)}</b> (dans {data.days_left} jour{data.days_left > 1 ? 's' : ''}). Pensez à régler l'année {data.next_period} pour éviter toute interruption.</p>
        )}
      </div>
    </div>
  );
};
