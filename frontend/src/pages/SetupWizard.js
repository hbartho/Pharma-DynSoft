import React, { useEffect, useRef, useState } from 'react';
import { ShieldCheck, Cloud, KeyRound, Building2, CheckCircle2, Loader2, AlertTriangle, RefreshCw } from 'lucide-react';
import api from '../services/api';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Switch } from '../components/ui/switch';

const Step = ({ n, label, state }) => (
  <div className="flex items-center gap-2" data-testid={`setup-step-${n}`}>
    <span className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold ${state === 'done' ? 'bg-teal-600 text-white' : state === 'active' ? 'bg-slate-900 text-white' : 'bg-slate-200 text-slate-500'}`}>
      {state === 'done' ? <CheckCircle2 className="w-4 h-4" /> : n}
    </span>
    <span className={`text-sm ${state === 'active' ? 'font-semibold text-white' : state === 'done' ? 'text-slate-300' : 'text-slate-500'}`}>{label}</span>
  </div>
);

export default function SetupWizard({ status, onInstalled }) {
  const pre = status?.prefill || {};
  const [form, setForm] = useState({
    cloud_url: pre.cloud_url || status?.default_cloud_url || '', slug: pre.slug || '', tenant_schema: pre.tenant_schema || '', token: '',
    sync_hour: pre.sync_hour ?? 4, import_on_start: !!pre.import_on_start, two_factor_sms: !!pre.two_factor_sms,
  });
  const [verified, setVerified] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [progress, setProgress] = useState(null);
  const [restarting, setRestarting] = useState(false);
  const timer = useRef(null);
  const phase = restarting ? 'restart' : progress?.phase === 'done' ? 'done' : progress ? 'import' : verified ? 'confirm' : 'form';

  useEffect(() => () => clearInterval(timer.current), []);

  const verify = async (e) => {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      const res = await api.post('/setup/verify', form);
      setVerified(res.data);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Vérification impossible');
    } finally { setBusy(false); }
  };

  const pollProgress = () => {
    timer.current = setInterval(async () => {
      try {
        const res = await api.get('/setup/progress');
        setProgress(res.data);
        if (res.data.phase === 'done') {
          clearInterval(timer.current);
          setTimeout(() => { setRestarting(true); waitRestart(); }, 2500);
        } else if (res.data.phase === 'failed') {
          clearInterval(timer.current);
        }
      } catch (err) {
        // backend en cours de redémarrage : on continue d'attendre
      }
    }, 1500);
  };

  const waitRestart = () => {
    timer.current = setInterval(async () => {
      try {
        const res = await api.get('/setup/status');
        if (res.data.installed && !res.data.needs_setup && res.data.phase !== 'done') {
          clearInterval(timer.current);
          onInstalled();
        }
      } catch (err) { /* pas encore redémarré */ }
    }, 2000);
  };

  const install = async () => {
    setBusy(true); setError('');
    try {
      await api.post('/setup/install', form);
      setProgress({ phase: 'importing', log: [], error: '' });
      pollProgress();
    } catch (err) {
      setError(err?.response?.data?.detail || "Lancement de l'installation impossible");
    } finally { setBusy(false); }
  };

  const retry = () => { clearInterval(timer.current); setProgress(null); setVerified(null); setError(''); };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4" data-testid="setup-wizard">
      <div className="w-full max-w-3xl grid md:grid-cols-[240px_1fr] rounded-2xl overflow-hidden border border-slate-800 shadow-2xl">
        <aside className="bg-slate-900 p-6 space-y-6">
          <div>
            <p className="text-xs uppercase tracking-[0.2em] text-teal-400">DynPharma</p>
            <h1 className="text-xl font-bold mt-1">Installation du serveur local</h1>
          </div>
          <div className="space-y-3">
            <Step n={1} label="Liaison au cloud" state={phase === 'form' ? 'active' : 'done'} />
            <Step n={2} label="Vérification" state={phase === 'confirm' ? 'active' : phase === 'form' ? 'todo' : 'done'} />
            <Step n={3} label="Import de la pharmacie" state={phase === 'import' ? 'active' : ['done', 'restart'].includes(phase) ? 'done' : 'todo'} />
            <Step n={4} label="Redémarrage" state={phase === 'restart' ? 'active' : phase === 'done' ? 'active' : 'todo'} />
          </div>
          <div className="rounded-lg bg-slate-800/70 p-3 text-xs text-slate-300 flex gap-2">
            <ShieldCheck className="w-4 h-4 text-teal-400 shrink-0 mt-0.5" />
            <span>Aucun fichier de configuration : le jeton est vérifié sur le cloud puis enregistré <b>chiffré</b> dans la base locale{status?.encryption ? '' : ' (clé de chiffrement absente !)'}.</span>
          </div>
        </aside>

        <main className="bg-white text-slate-900 p-8">
          {phase === 'form' && (
            <form onSubmit={verify} className="space-y-5" data-testid="setup-form">
              <div>
                <h2 className="text-lg font-semibold flex items-center gap-2"><Cloud className="w-5 h-5 text-teal-700" /> Relier ce serveur à la pharmacie</h2>
                <p className="text-sm text-slate-500 mt-1">L'identifiant et le jeton de synchronisation sont fournis par DynSoft (plateforme cloud → pharmacie → jeton).</p>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="setup-cloud-url">Adresse du cloud</Label>
                <Input id="setup-cloud-url" value={form.cloud_url} onChange={(e) => setForm({ ...form, cloud_url: e.target.value })} placeholder="https://..." required data-testid="setup-cloud-url" />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="setup-slug">Identifiant du commerce (CLOUD_SYNC_SLUG)</Label>
                <Input id="setup-slug" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value.toLowerCase() })} placeholder="ex. test" required autoFocus data-testid="setup-slug" />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="setup-schema">Nom de la base (TENANT_SCHEMA)</Label>
                <Input id="setup-schema" value={form.tenant_schema} onChange={(e) => setForm({ ...form, tenant_schema: e.target.value.toLowerCase().trim() })} placeholder="ex. t_test" required pattern="[a-z][a-z0-9_]{1,62}" title="Lettres minuscules, chiffres et _, commence par une lettre" data-testid="setup-schema" />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="setup-token">Jeton de synchronisation</Label>
                <Input id="setup-token" type="password" value={form.token} onChange={(e) => setForm({ ...form, token: e.target.value })} placeholder={pre.has_token ? "Déjà saisi dans l'installateur (laisser vide)" : 'Collez le jeton'} required={!pre.has_token} data-testid="setup-token" />
              </div>
              {error && <p className="text-sm text-red-600 flex items-start gap-2" data-testid="setup-error"><AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />{error}</p>}
              <Button type="submit" disabled={busy} className="w-full bg-slate-900 hover:bg-slate-800 rounded-full" data-testid="setup-verify-button">
                {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <KeyRound className="w-4 h-4 mr-2" />} Vérifier sur le cloud
              </Button>
            </form>
          )}

          {phase === 'confirm' && (
            <div className="space-y-5" data-testid="setup-confirm">
              <h2 className="text-lg font-semibold flex items-center gap-2"><Building2 className="w-5 h-5 text-teal-700" /> Pharmacie reconnue</h2>
              <div className="rounded-xl border border-teal-200 bg-teal-50 p-4">
                <p className="text-xl font-bold text-teal-900" data-testid="setup-pharmacy-name">{verified.name}</p>
                <p className="text-sm text-teal-800 mt-1">Identifiant <span className="font-mono">{verified.slug}</span> · base locale <span className="font-mono" data-testid="setup-schema-confirm">{verified.schema}</span></p>
                {verified.cloud_schema && verified.cloud_schema !== verified.schema && (
                  <p className="text-xs text-amber-700 mt-1" data-testid="setup-schema-warning">Sur le cloud, la base s'appelle « {verified.cloud_schema} ». Les données seront importées dans « {verified.schema} ».</p>
                )}
                {verified.subscription?.status && verified.subscription.status !== 'ok' && (
                  <p className="text-xs text-amber-700 mt-2">Abonnement : {verified.subscription.status === 'expiring' ? 'échéance proche' : verified.subscription.status === 'expired' ? 'échu (délai de grâce)' : verified.subscription.status}</p>
                )}
              </div>
              <div className="rounded-xl border border-slate-200 p-4 space-y-4" data-testid="setup-options">
                <p className="text-sm font-semibold text-slate-800">Paramètres du serveur</p>
                <div className="flex items-center justify-between gap-4">
                  <div>
                    <Label htmlFor="setup-sync-hour">Heure de remontée vers le cloud</Label>
                    <p className="text-xs text-slate-500">Envoi automatique des données chaque nuit (0 à 23 h)</p>
                  </div>
                  <Input id="setup-sync-hour" type="number" min={0} max={23} value={form.sync_hour} onChange={(e) => setForm({ ...form, sync_hour: Math.min(23, Math.max(0, parseInt(e.target.value || '0', 10))) })} className="w-20 text-center" data-testid="setup-sync-hour" />
                </div>
                <div className="flex items-center justify-between gap-4">
                  <div>
                    <Label htmlFor="setup-import-on-start">Import automatique au démarrage</Label>
                    <p className="text-xs text-slate-500">Recopie les données du cloud si la base locale est vide au démarrage</p>
                  </div>
                  <Switch id="setup-import-on-start" checked={form.import_on_start} onCheckedChange={(v) => setForm({ ...form, import_on_start: !!v })} data-testid="setup-import-on-start" />
                </div>
                <div className="flex items-center justify-between gap-4">
                  <div>
                    <Label htmlFor="setup-two-factor">Double authentification par SMS</Label>
                    <p className="text-xs text-slate-500">Code SMS (Orange) demandé à la connexion{verified.sms_available ? ' — identifiants Orange fournis par DynSoft' : ' — identifiants Orange non configurés sur le cloud'}</p>
                  </div>
                  <Switch id="setup-two-factor" checked={form.two_factor_sms} onCheckedChange={(v) => setForm({ ...form, two_factor_sms: !!v })} data-testid="setup-two-factor-sms" />
                </div>
              </div>
              <p className="text-sm text-slate-600">L'installation va copier sur ce PC les produits, stocks, ventes, clients et comptes de la pharmacie depuis le cloud, puis redémarrer le serveur. Les employés se connecteront ensuite avec leurs identifiants habituels.</p>
              {error && <p className="text-sm text-red-600" data-testid="setup-error">{error}</p>}
              <div className="flex gap-3">
                <Button variant="outline" onClick={() => setVerified(null)} className="rounded-full" data-testid="setup-back-button">Modifier</Button>
                <Button onClick={install} disabled={busy} className="flex-1 bg-teal-700 hover:bg-teal-800 rounded-full" data-testid="setup-install-button">
                  {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : null} Installer la pharmacie
                </Button>
              </div>
            </div>
          )}

          {(phase === 'import' || phase === 'done' || phase === 'restart') && (
            <div className="space-y-4" data-testid="setup-progress">
              <h2 className="text-lg font-semibold flex items-center gap-2">
                {progress?.phase === 'failed' ? <AlertTriangle className="w-5 h-5 text-red-600" /> : <Loader2 className="w-5 h-5 text-teal-700 animate-spin" />}
                {phase === 'restart' ? 'Redémarrage du serveur…' : progress?.phase === 'done' ? 'Import terminé' : progress?.phase === 'failed' ? "Échec de l'installation" : `Import de ${progress?.pharmacy_name || verified?.name || 'la pharmacie'}…`}
              </h2>
              {progress?.error && <p className="text-sm text-red-600" data-testid="setup-progress-error">{progress.error}</p>}
              <pre className="bg-slate-950 text-slate-200 text-xs rounded-lg p-3 h-56 overflow-auto font-mono whitespace-pre-wrap break-all" data-testid="setup-log">{(progress?.log || []).join('\n') || 'Connexion au cloud…'}</pre>
              {phase === 'restart' && <p className="text-sm text-slate-600">Le serveur recharge la pharmacie importée ; la page de connexion s'affichera automatiquement.</p>}
              {progress?.phase === 'failed' && (
                <Button variant="outline" onClick={retry} className="rounded-full" data-testid="setup-retry-button"><RefreshCw className="w-4 h-4 mr-2" /> Recommencer</Button>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
