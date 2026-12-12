import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { DatabaseBackup } from 'lucide-react';
import api from '../services/api';

const fmt = (d) => (d ? new Date(d).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : null);

// Bandeau (admins, serveur local) : aucune sauvegarde réussie depuis plus de 2 jours
export const BackupBanner = ({ role }) => {
  const isAdmin = role === 'admin' || role === 'super_admin';
  const { data } = useQuery({
    queryKey: ['setup', 'backup-status'],
    queryFn: async () => (await api.get('/setup/backup/status')).data,
    enabled: isAdmin, staleTime: 10 * 60 * 1000, retry: false,
  });
  if (!isAdmin || !data?.enabled || !data.stale) return null;
  const last = fmt(data.last_success_at);
  return (
    <div className="mx-8 mt-4 flex items-start gap-3 rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900" data-testid="backup-banner">
      <DatabaseBackup className="w-5 h-5 shrink-0 mt-0.5" />
      <p>
        <b>{last ? `Aucune sauvegarde de la base depuis le ${last}` : 'Aucune sauvegarde de la base n’a encore réussi'}</b>
        {data.last_error ? <> — dernière erreur : {data.last_error}</> : null}. En cas de panne du PC, les données récentes seraient perdues.{' '}
        <Link to="/settings" className="underline font-medium" data-testid="backup-banner-link">Lancer une sauvegarde maintenant</Link>
      </p>
    </div>
  );
};
