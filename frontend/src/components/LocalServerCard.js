import React, { useEffect, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Server, Save, Loader2, ShieldCheck, ShieldAlert } from 'lucide-react';
import { toast } from 'sonner';
import api from '../services/api';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Label } from './ui/label';
import { Switch } from './ui/switch';

const Field = ({ id, label, hint, children }) => (
  <div className="space-y-1">
    <Label htmlFor={id} className="text-xs text-slate-600">{label}</Label>
    {children}
    {hint && <p className="text-[11px] text-slate-400">{hint}</p>}
  </div>
);

export const LocalServerCard = () => {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ['setup', 'local-config'], queryFn: async () => (await api.get('/setup/local-config')).data, retry: 0 });
  const [form, setForm] = useState(null);
  useEffect(() => {
    if (data?.local_server && !form) {
      setForm({ uvicorn_workers: data.uvicorn_workers, cloud_sync_hour: data.cloud_sync_hour, two_factor_enabled: data.two_factor_enabled,
        orange_sms_sender: data.orange_sms_sender || '', super_admin_phone: data.super_admin_phone || '', orange_sms_client_id: '', orange_sms_client_secret: '' });
    }
  }, [data, form]);
  const save = useMutation({
    mutationFn: async (body) => (await api.put('/setup/local-config', body)).data,
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['setup', 'local-config'] });
      setForm((f) => ({ ...f, orange_sms_client_id: '', orange_sms_client_secret: '' }));
      toast.success(res.restart_required ? 'Réglages enregistrés — appliqués au prochain redémarrage du serveur (demarrer.bat / docker compose restart backend)' : 'Réglages enregistrés');
    },
    onError: (e) => toast.error(e?.response?.data?.detail || 'Enregistrement impossible'),
  });
  if (!data?.local_server || !form) return null;

  return (
    <div className="p-6 rounded-xl bg-white border border-slate-200" data-testid="local-server-card">
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <h3 className="font-semibold text-slate-900 flex items-center gap-2"><Server className="w-4 h-4 text-slate-700" /> Serveur local</h3>
          <p className="text-xs text-slate-500 mt-0.5">Pharmacie <span className="font-mono">{data.slug || '—'}</span> ({data.tenant_schema}) · cloud {data.cloud_url || '—'}{data.installed_at ? ` · installé le ${new Date(data.installed_at).toLocaleDateString('fr-FR')}` : ''}</p>
        </div>
        <span className={`inline-flex items-center gap-1 text-[11px] px-2 py-1 rounded-full ${data.encryption && data.env_file_free ? 'bg-teal-50 text-teal-700 border border-teal-200' : 'bg-amber-50 text-amber-700 border border-amber-200'}`} data-testid="local-server-security">
          {data.encryption && data.env_file_free ? <ShieldCheck className="w-3.5 h-3.5" /> : <ShieldAlert className="w-3.5 h-3.5" />}
          {data.encryption ? (data.env_file_free ? 'Paramètres chiffrés, aucun secret en fichier' : 'Secrets encore en variables d’environnement') : 'Chiffrement inactif'}
        </span>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <Field id="ls-workers" label="Processus backend (workers)" hint="2 à 4 selon le PC">
          <Input id="ls-workers" type="number" min={1} max={8} value={form.uvicorn_workers} onChange={(e) => setForm({ ...form, uvicorn_workers: Number(e.target.value) })} data-testid="local-server-workers" />
        </Field>
        <Field id="ls-hour" label="Heure de la remontée cloud (0-23)">
          <Input id="ls-hour" type="number" min={0} max={23} value={form.cloud_sync_hour} onChange={(e) => setForm({ ...form, cloud_sync_hour: Number(e.target.value) })} data-testid="local-server-sync-hour" />
        </Field>
        <Field id="ls-2fa" label="Double authentification SMS">
          <div className="flex items-center gap-2 h-10"><Switch id="ls-2fa" checked={form.two_factor_enabled} onCheckedChange={(v) => setForm({ ...form, two_factor_enabled: v })} data-testid="local-server-2fa" /><span className="text-sm">{form.two_factor_enabled ? 'Activée' : 'Désactivée'}</span></div>
        </Field>
        <Field id="ls-phone" label="Téléphone super-admin (2FA)">
          <Input id="ls-phone" value={form.super_admin_phone} onChange={(e) => setForm({ ...form, super_admin_phone: e.target.value })} placeholder="+224..." data-testid="local-server-admin-phone" />
        </Field>
        <Field id="ls-sender" label="Expéditeur SMS Orange">
          <Input id="ls-sender" value={form.orange_sms_sender} onChange={(e) => setForm({ ...form, orange_sms_sender: e.target.value })} placeholder="tel:+224..." data-testid="local-server-sms-sender" />
        </Field>
        <Field id="ls-cid" label="Orange SMS — Client ID" hint={data.has_orange_credentials ? 'Déjà enregistré (laisser vide pour conserver)' : 'Non renseigné'}>
          <Input id="ls-cid" value={form.orange_sms_client_id} onChange={(e) => setForm({ ...form, orange_sms_client_id: e.target.value })} placeholder={data.has_orange_credentials ? '••••••••' : ''} autoComplete="off" data-testid="local-server-sms-client-id" />
        </Field>
        <Field id="ls-csecret" label="Orange SMS — Client secret" hint="Chiffré en base, jamais réaffiché">
          <Input id="ls-csecret" type="password" value={form.orange_sms_client_secret} onChange={(e) => setForm({ ...form, orange_sms_client_secret: e.target.value })} placeholder={data.has_orange_credentials ? '••••••••' : ''} autoComplete="new-password" data-testid="local-server-sms-client-secret" />
        </Field>
        <div className="flex items-end">
          <Button onClick={() => save.mutate(form)} disabled={save.isPending} className="w-full bg-slate-900 hover:bg-slate-800" data-testid="local-server-save">
            {save.isPending ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Save className="w-4 h-4 mr-2" />} Enregistrer
          </Button>
        </div>
      </div>
    </div>
  );
};
