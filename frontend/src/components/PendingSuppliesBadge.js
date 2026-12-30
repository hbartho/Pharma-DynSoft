import React, { useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useQuery } from '@tanstack/react-query';
import api from '../services/api';

const KINDS = {
  supplies: { path: '/supplies', url: '/supplies/pending-count', one: 'Nouvel approvisionnement à valider', many: 'nouveaux approvisionnements à valider', label: 'approvisionnement(s)' },
  inventory: { path: '/inventory', url: '/inventory/sessions/pending-count', one: 'Nouvel inventaire à valider', many: 'nouveaux inventaires à valider', label: 'inventaire(s)' },
};

// Pastille : nombre d'éléments en attente de validation (administrateur)
const usePendingCount = (kind, enabled) => useQuery({
  queryKey: [kind, 'pending-count'],
  queryFn: async () => (await api.get(KINDS[kind].url)).data.count,
  enabled, refetchInterval: 30000, staleTime: 15000, retry: 0,
});

const beep = () => {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [880, 1175].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = freq;
      osc.connect(gain); gain.connect(ctx.destination);
      const t = ctx.currentTime + i * 0.18;
      gain.gain.setValueAtTime(0.15, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.16);
      osc.start(t); osc.stop(t + 0.17);
    });
    setTimeout(() => ctx.close(), 800);
  } catch (e) { /* son indisponible : la notification reste affichée */ }
};

// Notification + son quand un nouvel élément arrive à valider (administrateur)
const PendingAlert = ({ kind, enabled }) => {
  const { path, one, many } = KINDS[kind];
  const { data } = usePendingCount(kind, enabled);
  const previous = useRef(null);
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    if (!enabled || typeof data !== 'number') return;
    const before = previous.current;
    previous.current = data;
    // pas d'alerte au premier chargement, ni sur l'écran concerné (l'admin y voit déjà ce qui attend)
    if (before === null || data <= before || location.pathname === path) return;
    beep();
    const added = data - before;
    toast.info(added > 1 ? `${added} ${many}` : one, {
      id: `pending-${kind}-alert`, duration: 20000,
      description: `${data} en attente de validation au total.`,
      action: { label: 'Voir', onClick: () => navigate(path) },
    });
  }, [data, enabled]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
};

const PendingBadge = ({ kind, enabled, dot = false, testId = `pending-${kind}-badge` }) => {
  const { data } = usePendingCount(kind, enabled);
  if (!enabled || !data) return null;
  if (dot) return <span data-testid={testId} className="absolute top-1.5 right-1.5 w-2.5 h-2.5 rounded-full bg-amber-500 ring-2 ring-white" />;
  return (
    <span data-testid={testId} title={`${data} ${KINDS[kind].label} en attente de validation`}
      className="ml-auto min-w-5 h-5 px-1.5 inline-flex items-center justify-center rounded-full bg-amber-500 text-white text-xs font-semibold">
      {data > 99 ? '99+' : data}
    </span>
  );
};

export const PendingSuppliesAlert = (props) => <PendingAlert kind="supplies" {...props} />;
export const PendingSuppliesBadge = (props) => <PendingBadge kind="supplies" {...props} />;
export const PendingInventoryAlert = (props) => <PendingAlert kind="inventory" {...props} />;
export const PendingInventoryBadge = (props) => <PendingBadge kind="inventory" {...props} />;
