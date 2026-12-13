import { useSettings } from '../contexts/SettingsContext';
import React, { useEffect, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Server, Save, Loader2, ShieldCheck, ShieldAlert, DatabaseBackup, HardDrive, AlertTriangle, Store } from 'lucide-react';
import { useConfirm } from './ConfirmDialog';
import { toast } from 'sonner';
import api from '../services/api';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Label } from './ui/label';
import { Switch } from './ui/switch';

const fmtSize = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} Mo` : `${Math.max(1, Math.round(b / 1024))} Ko`);
const fmtDateTime = (v) => (v ? new Date(v).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—');

const BackupSection = () => {
  const qc = useQueryClient();
  const { data: st } = useQuery({ queryKey: ['setup', 'backup-status'], queryFn: async () => (await api.get('/setup/backup/status')).data, refetchInterval: 30000, retry: 0 });
  const run = useMutation({
    mutationFn: async () => (await api.post('/setup/backup/run')).data,
    onSuccess: (r) => { toast.success(`Sauvegarde créée : ${r.file} (${fmtSize(r.size)})`); qc.invalidateQueries({ queryKey: ['setup', 'backup-status'] }); },
    onError: (e) => toast.error(e?.response?.data?.detail || 'Sauvegarde impossible'),
  });
  if (!st?.enabled) return null;
  return (
    <div className="mt-5 pt-4 border-t border-slate-100" data-testid="local-backup-section">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h4 className="text-sm font-semibold text-slate-800 flex items-center gap-2"><DatabaseBackup className="w-4 h-4 text-slate-700" /> Sauvegarde nocturne de la base</h4>
          <p className="text-xs text-slate-500 mt-0.5">Chaque jour à {st.hour}h dans <span className="font-mono">deploy/local/backups</span> · conservation {st.retention_days} jours · {st.count} fichier(s), {fmtSize(st.total_size)}</p>
          <p className="text-xs mt-1" data-testid="local-backup-last">
            Dernière sauvegarde : <b>{fmtDateTime(st.last_success_at)}</b>{st.last_file && <span className="text-slate-500"> ({st.last_file}, {fmtSize(st.last_size)})</span>} · prochaine : {fmtDateTime(st.next_run_at)}
          </p>
          {st.last_error && <p className="text-xs text-red-600 mt-1 flex items-center gap-1" data-testid="local-backup-error"><AlertTriangle className="w-3.5 h-3.5" /> {st.last_error}</p>}
          {!st.pg_dump_available && <p className="text-xs text-amber-700 mt-1">pg_dump absent : reconstruisez l'image backend (install.bat / ./install.sh).</p>}
        </div>
        <Button variant="outline" onClick={() => run.mutate()} disabled={run.isPending || st.running} data-testid="local-backup-run">
          {run.isPending || st.running ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <HardDrive className="w-4 h-4 mr-2" />} Sauvegarder maintenant
        </Button>
      </div>
    </div>
  );
};

const CommerceSection = ({ data, biz }) => {
  const qc = useQueryClient();
  const confirm = useConfirm();
  const [form, setForm] = useState({ tenant_schema: data.tenant_schema || '', slug: data.slug || '', cloud_url: data.cloud_url || '', token: '' });
  const save = useMutation({
    mutationFn: async (body) => (await api.put('/setup/local-commerce', body)).data,
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['setup', 'local-config'] });
      setForm((f) => ({ ...f, token: '' }));
      toast.success(`Commerce « ${res.verified_name} » confirmé par le cloud et enregistré — appliqué au prochain redémarrage du serveur${res.commerce_changed ? ' (ses données seront importées du cloud)' : ''}`);
    },
    onError: (e) => toast.error(e?.response?.data?.detail || 'Enregistrement impossible'),
  });
  const changed = form.slug.trim().toLowerCase() !== (data.slug || '') || form.tenant_schema.trim().toLowerCase() !== (data.tenant_schema || '');
  const submit = async () => {
    if (changed) {
      const ok = await confirm({
        title: 'Changer de commerce ?',
        description: `Au prochain redémarrage, les données de « ${form.slug} » seront importées du cloud et celles de « ${data.slug || '—'} » seront supprimées de ce serveur. Lancez d'abord une synchronisation pour ne perdre aucune vente.`,
        confirmLabel: 'Changer de commerce',
        destructive: true,
      });
      if (!ok) return;
    }
    save.mutate(form);
  };
  return (
    <div className="mt-5 pt-4 border-t border-slate-100" data-testid="local-commerce-section">
      <h4 className="text-sm font-semibold text-slate-800 flex items-center gap-2"><Store className="w-4 h-4 text-slate-700" /> Commerce relié et jeton cloud</h4>
      <p className="text-xs text-slate-500 mt-0.5 mb-3">La {biz} et son jeton sont vérifiés sur le cloud avant d'être enregistrés. Jeton refusé ou cloud injoignable : rien n'est modifié.</p>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <Field id="lc-schema" label="Base du commerce (TENANT_SCHEMA)">
          <Input id="lc-schema" value={form.tenant_schema} onChange={(e) => setForm({ ...form, tenant_schema: e.target.value })} placeholder="t_test" className="font-mono" data-testid="local-commerce-schema" />
        </Field>
        <Field id="lc-slug" label="Identifiant du commerce (CLOUD_SYNC_SLUG)">
          <Input id="lc-slug" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value })} placeholder="test" className="font-mono" data-testid="local-commerce-slug" />
        </Field>
        <Field id="lc-url" label="Adresse du cloud (CLOUD_SYNC_URL)">
          <Input id="lc-url" value={form.cloud_url} onChange={(e) => setForm({ ...form, cloud_url: e.target.value })} placeholder="https://dynpharmagn.com" data-testid="local-commerce-url" />
        </Field>
        <Field id="lc-token" label="Jeton de synchronisation (CLOUD_SYNC_TOKEN)" hint={data.has_token ? 'Déjà enregistré (laisser vide pour conserver)' : 'Non renseigné'}>
          <Input id="lc-token" type="password" value={form.token} onChange={(e) => setForm({ ...form, token: e.target.value })} placeholder={data.has_token ? '••••••••' : ''} autoComplete="new-password" data-testid="local-commerce-token" />
        </Field>
        <div className="flex items-end">
          <Button onClick={submit} disabled={save.isPending} variant="outline" className="w-full" data-testid="local-commerce-save">
            {save.isPending ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <ShieldCheck className="w-4 h-4 mr-2" />} Vérifier et enregistrer
          </Button>
        </div>
      </div>
    </div>
  );
};

const Field = ({ id, label, hint, children }) => (
  <div className="space-y-1">
    <Label htmlFor={id} className="text-xs text-slate-600">{label}</Label>
    {children}
    {hint && <p className="text-[11px] text-slate-400">{hint}</p>}
  </div>
);

export const LocalServerCard = () => {
  const { isShop } = useSettings();
  const biz = isShop ? 'boutique' : 'pharmacie';
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ['setup', 'local-config'], queryFn: async () => (await api.get('/setup/local-config')).data, retry: 0 });
  const [form, setForm] = useState(null);
  useEffect(() => {
    if (data?.local_server && !form) {
      setForm({ uvicorn_workers: data.uvicorn_workers, cloud_sync_hour: data.cloud_sync_hour, cloud_sync_num: data.cloud_sync_num, backup_hour: data.backup_hour, two_factor_enabled: data.two_factor_enabled,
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
          <p className="text-xs text-slate-500 mt-0.5">{isShop ? 'Boutique' : 'Pharmacie'} <span className="font-mono">{data.slug || '—'}</span> ({data.tenant_schema}) · cloud {data.cloud_url || '—'}{data.installed_at ? ` · installé le ${new Date(data.installed_at).toLocaleDateString('fr-FR')}` : ''}</p>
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
        <Field id="ls-hour" label="Heure de la 1re remontée cloud (0-23)">
          <Input id="ls-hour" type="number" min={0} max={23} value={form.cloud_sync_hour} onChange={(e) => setForm({ ...form, cloud_sync_hour: Number(e.target.value) })} data-testid="local-server-sync-hour" />
        </Field>
        <Field id="ls-num" label="Remontées cloud par jour (1-24)" hint="La première à l'heure indiquée, les suivantes réparties sur 24 h">
          <Input id="ls-num" type="number" min={1} max={24} value={form.cloud_sync_num} onChange={(e) => setForm({ ...form, cloud_sync_num: Number(e.target.value) })} data-testid="local-server-sync-num" />
        </Field>
        <Field id="ls-backup-hour" label="Heure de la sauvegarde (0-23)" hint="Appliquée immédiatement">
          <Input id="ls-backup-hour" type="number" min={0} max={23} value={form.backup_hour} onChange={(e) => setForm({ ...form, backup_hour: Number(e.target.value) })} data-testid="local-server-backup-hour" />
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
      <CommerceSection data={data} biz={biz} />
      <BackupSection />
    </div>
  );
};
