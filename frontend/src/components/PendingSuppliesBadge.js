import React from 'react';
import { useQuery } from '@tanstack/react-query';
import api from '../services/api';

// Pastille : nombre d'approvisionnements en attente de validation (administrateur)
export const PendingSuppliesBadge = ({ enabled, dot = false, testId = 'pending-supplies-badge' }) => {
  const { data } = useQuery({
    queryKey: ['supplies', 'pending-count'],
    queryFn: async () => (await api.get('/supplies/pending-count')).data.count,
    enabled, refetchInterval: 60000, staleTime: 30000, retry: 0,
  });
  if (!enabled || !data) return null;
  if (dot) return <span data-testid={testId} className="absolute top-1.5 right-1.5 w-2.5 h-2.5 rounded-full bg-amber-500 ring-2 ring-white" />;
  return (
    <span data-testid={testId} title={`${data} approvisionnement(s) en attente de validation`}
      className="ml-auto min-w-5 h-5 px-1.5 inline-flex items-center justify-center rounded-full bg-amber-500 text-white text-xs font-semibold">
      {data > 99 ? '99+' : data}
    </span>
  );
};
