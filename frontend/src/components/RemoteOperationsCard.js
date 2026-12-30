import React, { useEffect, useState, useCallback } from 'react';
import { CloudCog, Loader2, CheckCircle, AlertTriangle, Clock, X } from 'lucide-react';
import { Button } from './ui/button';
import api from '../services/api';
import { toast } from 'sonner';

const fmt = (iso) => (iso ? new Date(iso).toLocaleString('fr-FR') : '—');

const LABELS = [
  [/^POST \/api\/supplies\/[^/]+\/validate/, "Validation d'un approvisionnement"],
  [/^PUT \/api\/supplies\/[^/]+\/correct/, "Correction d'un approvisionnement"],
  [/^POST \/api\/supplies/, "Création d'un approvisionnement"],
  [/^PUT \/api\/supplies/, "Modification d'un approvisionnement"],
  [/^DELETE \/api\/supplies/, "Suppression d'un approvisionnement"],
  [/^POST \/api\/shifts\/open/, "Ouverture d'un shift"],
  [/^POST \/api\/shifts\/close/, "Clôture d'un shift"],
  [/extend/, "Prolongation d'un shift"],
  [/^DELETE \/api\/shifts/, "Suppression d'un shift"],
  [/^PATCH \/api\/shifts/, "Alerte de shift"],
  [/^POST \/api\/shift-schedules/, "Création d'horaires"],
  [/^PUT \/api\/shift-schedules/, "Modification d'un horaire"],
  [/^DELETE \/api\/shift-schedules/, "Suppression d'horaires"],
  [/stock-lots|prices/, 'Modification de prix'],
];
const labelOf = (c) => (LABELS.find(([re]) => re.test(`${c.method} ${c.path}`)) || [null, `${c.method} ${c.path}`])[1];

const STATUS = {
  pending: { text: 'En attente', cls: 'bg-amber-50 text-amber-700', Icon: Clock },
  running: { text: 'En cours', cls: 'bg-sky-50 text-sky-700', Icon: Loader2 },
  done: { text: 'Appliquée', cls: 'bg-emerald-50 text-emerald-700', Icon: CheckCircle },
  failed: { text: 'Refusée', cls: 'bg-red-50 text-red-700', Icon: AlertTriangle },
};

export const RemoteOperationsCard = () => {
  const [data, setData] = useState(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get('/cloud-sync/remote/commands');
      setData(res.data);
    } catch {
      setData(null);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const cancel = async (id) => {
    try {
      await api.post(`/cloud-sync/remote/commands/${id}/cancel`);
      toast.success('Opération annulée');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Annulation impossible');
    }
    load();
  };

  if (!data?.mirror) return null;

  return (
    <div className="p-6 rounded-xl bg-white border border-sky-100 mb-6" data-testid="remote-operations-card">
      <div className="flex items-start gap-3">
        <div className="p-2 bg-sky-50 rounded-lg"><CloudCog className="w-5 h-5 text-sky-600" strokeWidth={1.5} /></div>
        <div className="flex-1">
          <h2 className="text-lg font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>Opérations envoyées au serveur local</h2>
          <p className="text-sm text-slate-600">
            Depuis le cloud, l'administrateur peut créer et valider les approvisionnements, gérer les shifts, les horaires et les prix.
            Ces opérations sont appliquées sur le serveur local du commerce ; le reste est en consultation seule.
            Les opérations appliquées ou refusées sont effacées de cette liste après 24 h.
          </p>
          <p className="mt-2 text-sm flex items-center gap-2" data-testid="remote-operations-local-status">
            <span className={`inline-block w-2.5 h-2.5 rounded-full ${data.local_online ? 'bg-emerald-500' : 'bg-amber-500'}`} />
            {data.local_online
              ? 'Serveur local connecté : les opérations sont appliquées tout de suite.'
              : data.never_connected
                ? 'Le serveur local ne s\'est encore jamais connecté pour recevoir les opérations : vérifiez qu\'il est allumé, relié à Internet et mis à jour. Les opérations restent en attente.'
                : 'Serveur local injoignable : les opérations restent en attente jusqu\'à son retour.'}
          </p>
        </div>
      </div>
      {data.commands.length > 0 && (
        <ul className="mt-4 divide-y divide-slate-100" data-testid="remote-operations-list">
          {data.commands.map((c) => {
            const s = STATUS[c.status] || STATUS.pending;
            return (
              <li key={c.id} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm" data-testid={`remote-operation-${c.id}`}>
                <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${s.cls}`} data-testid={`remote-operation-status-${c.id}`}>
                  <s.Icon className={`w-3.5 h-3.5 ${c.status === 'running' ? 'animate-spin' : ''}`} />{s.text}
                </span>
                <span className="text-slate-900">{labelOf(c)}</span>
                <span className="text-slate-500">{fmt(c.created_at)}{c.user_code ? ` · ${c.user_code}` : ''}</span>
                {c.error && <span className="text-red-600 basis-full">{c.error}</span>}
                {c.status === 'pending' && (
                  <Button variant="ghost" size="sm" className="ml-auto text-slate-600" onClick={() => cancel(c.id)} data-testid={`remote-operation-cancel-${c.id}`}>
                    <X className="w-4 h-4 mr-1" />Annuler
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};
