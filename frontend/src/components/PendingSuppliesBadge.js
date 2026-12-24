import React, { useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useQuery } from '@tanstack/react-query';
import api from '../services/api';

// Pastille : nombre d'approvisionnements en attente de validation (administrateur)
const usePendingSupplies = (enabled) => useQuery({
  queryKey: ['supplies', 'pending-count'],
  queryFn: async () => (await api.get('/supplies/pending-count')).data.count,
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

// Notification + son quand un nouvel approvisionnement arrive à valider (administrateur)
export const PendingSuppliesAlert = ({ enabled }) => {
  const { data } = usePendingSupplies(enabled);
  const previous = useRef(null);
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    if (!enabled || typeof data !== 'number') return;
    const before = previous.current;
    previous.current = data;
    // pas d'alerte au premier chargement, ni sur l'écran Approvisionnements (l'admin y voit déjà la liste)
    if (before === null || data <= before || location.pathname === '/supplies') return;
    beep();
    const added = data - before;
    toast.info(added > 1 ? `${added} nouveaux approvisionnements à valider` : 'Nouvel approvisionnement à valider', {
      id: 'pending-supply-alert', duration: 20000,
      description: `${data} en attente de validation au total.`,
      action: { label: 'Voir', onClick: () => navigate('/supplies') },
    });
  }, [data, enabled]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
};

export const PendingSuppliesBadge = ({ enabled, dot = false, testId = 'pending-supplies-badge' }) => {
  const { data } = usePendingSupplies(enabled);
  if (!enabled || !data) return null;
  if (dot) return <span data-testid={testId} className="absolute top-1.5 right-1.5 w-2.5 h-2.5 rounded-full bg-amber-500 ring-2 ring-white" />;
  return (
    <span data-testid={testId} title={`${data} approvisionnement(s) en attente de validation`}
      className="ml-auto min-w-5 h-5 px-1.5 inline-flex items-center justify-center rounded-full bg-amber-500 text-white text-xs font-semibold">
      {data > 99 ? '99+' : data}
    </span>
  );
};
