import React, { useCallback, useEffect, useState } from 'react';
import { Wallet, AlertTriangle, Settings2, Plus, History, Trash2, CalendarClock, Ban } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const fmtGNF = (v) => new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 0 }).format(v || 0) + ' GNF';
const fmtDate = (d) => (d ? new Date(d).toLocaleDateString('fr-FR', { timeZone: 'UTC' }) : '—'); // dates sans heure : pas de décalage selon le fuseau du PC
const today = () => new Date().toISOString().slice(0, 10);
const METHODS = [['cash', 'Espèces'], ['orange_money', 'Orange Money'], ['mtn_money', 'MTN Money'], ['transfer', 'Virement'], ['check', 'Chèque']];
const STATUS = {
  ok: { label: 'À jour', cls: 'bg-emerald-100 text-emerald-800 border-emerald-200' },
  expiring: { label: 'Échéance proche', cls: 'bg-amber-100 text-amber-800 border-amber-200', icon: CalendarClock },
  expired: { label: 'Échu · délai de grâce', cls: 'bg-red-100 text-red-800 border-red-200', icon: AlertTriangle },
  suspended: { label: 'Désactivée (impayé)', cls: 'bg-red-600 text-white border-red-700', icon: Ban },
  unconfigured: { label: 'Non paramétré', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
};
const apiError = (e, f) => { const d = e?.response?.data?.detail; return typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join(' ; ') : f; };

const daysLabel = (i) => {
  if (i.days_left == null) return '—';
  if (i.days_left > 0) return `dans ${i.days_left} j`;
  if (i.days_left === 0) return "aujourd'hui";
  return `échu depuis ${-i.days_left} j`;
};

const ConfigDialog = ({ item, onClose, onSaved }) => {
  const [fee, setFee] = useState(item.annual_fee ? String(item.annual_fee) : '');
  const [start, setStart] = useState(item.start_date || today());
  const save = async () => {
    try {
      await api.put(`/platform/subscriptions/${item.slug}`, { annual_fee: parseFloat(fee), start_date: start });
      toast.success('Abonnement annuel paramétré'); onSaved(); onClose();
    } catch (e) { toast.error(apiError(e, 'Erreur')); }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-sm">
        <DialogHeader><DialogTitle>Abonnement annuel — {item.name}</DialogTitle></DialogHeader>
        <div className="space-y-3" data-testid="subscription-config-dialog">
          <div><Label>Montant annuel (GNF)</Label><Input type="number" min="0" value={fee} onChange={(e) => setFee(e.target.value)} data-testid="subscription-fee-input" /></div>
          <div><Label>Début de la première année</Label><Input type="date" value={start} onChange={(e) => setStart(e.target.value)} data-testid="subscription-start-input" /></div>
          <p className="text-xs text-slate-500">Avertissement {item.warning_days ?? 30} jours avant l'échéance ; désactivation automatique {item.grace_days ?? 30} jours après si l'année suivante n'est pas réglée.</p>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Annuler</Button><Button className="bg-teal-700 hover:bg-teal-800" disabled={!fee || !start} onClick={save} data-testid="subscription-config-submit">Enregistrer</Button></div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const PaymentDialog = ({ item, onClose, onSaved }) => {
  const [form, setForm] = useState({ period: item.next_period || String(new Date().getFullYear()), amount: String(item.annual_fee || ''), method: 'cash', reference: '', paid_at: today() });
  const [history, setHistory] = useState([]);
  const load = useCallback(() => api.get(`/platform/subscriptions/${item.slug}/payments`).then((r) => setHistory(r.data)).catch(() => {}), [item.slug]);
  useEffect(() => { load(); }, [load]);
  const save = async () => {
    try {
      const { data } = await api.post(`/platform/subscriptions/${item.slug}/payments`, { ...form, amount: parseFloat(form.amount), reference: form.reference || null });
      toast.success(`Année ${form.period} enregistrée — couverte jusqu'au ${fmtDate(data.summary?.paid_until)}`); onSaved(); load();
    } catch (e) { toast.error(apiError(e, 'Erreur')); }
  };
  const remove = async (id) => {
    if (!window.confirm('Supprimer ce paiement ?')) return;
    try { await api.delete(`/platform/subscriptions/${item.slug}/payments/${id}`); toast.success('Paiement supprimé'); onSaved(); load(); } catch (e) { toast.error(apiError(e, 'Erreur')); }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Abonnement annuel — {item.name}</DialogTitle></DialogHeader>
        <div className="space-y-4" data-testid="subscription-payment-dialog">
          <p className="text-sm text-slate-600">Couverture actuelle : <b>{item.paid_until ? `jusqu'au ${fmtDate(item.paid_until)}` : 'aucune'}</b> ({daysLabel(item)}) · {fmtGNF(item.annual_fee)} / an</p>
          <div className="grid grid-cols-2 gap-3">
            <div><Label>Année d'abonnement</Label><Input type="number" min="2020" max="2100" value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })} data-testid="payment-period-input" /></div>
            <div><Label>Montant (GNF)</Label><Input type="number" min="0" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} data-testid="payment-amount-input" /></div>
            <div><Label>Mode</Label>
              <Select value={form.method} onValueChange={(v) => setForm({ ...form, method: v })}><SelectTrigger data-testid="payment-method-select"><SelectValue /></SelectTrigger><SelectContent>{METHODS.map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent></Select>
            </div>
            <div><Label>Date de paiement</Label><Input type="date" value={form.paid_at} onChange={(e) => setForm({ ...form, paid_at: e.target.value })} /></div>
            <div className="col-span-2"><Label>Référence</Label><Input value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} placeholder="N° transaction, chèque…" data-testid="payment-reference-input" /></div>
          </div>
          <div className="flex justify-end"><Button className="bg-teal-700 hover:bg-teal-800" disabled={!/^\d{4}$/.test(form.period) || !form.amount} onClick={save} data-testid="payment-submit-button"><Plus className="w-4 h-4 mr-1" /> Enregistrer le paiement</Button></div>
          <div>
            <p className="text-sm font-semibold text-slate-800 flex items-center gap-2 mb-2"><History className="w-4 h-4" /> Historique ({history.length})</p>
            {history.length === 0 ? <p className="text-sm text-slate-500">Aucun paiement</p> : (
              <ul className="divide-y border rounded-lg text-sm">{history.map((p) => (
                <li key={p.id} className="flex items-center justify-between px-3 py-2" data-testid={`subscription-payment-${p.id}`}>
                  <span><span className="font-medium">Année {p.period}</span> <span className="text-slate-500">· payé le {fmtDate(p.paid_at)} · {METHODS.find((m) => m[0] === p.method)?.[1] || p.method}{p.reference ? ` · ${p.reference}` : ''}</span></span>
                  <span className="flex items-center gap-2"><span className="font-semibold text-emerald-700">{fmtGNF(p.amount)}</span><button type="button" onClick={() => remove(p.id)} className="text-red-500 hover:text-red-700" data-testid={`delete-subscription-payment-${p.id}`}><Trash2 className="w-4 h-4" /></button></span>
                </li>
              ))}</ul>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export const SubscriptionsPanel = () => {
  const [data, setData] = useState(null);
  const [config, setConfig] = useState(null);
  const [paying, setPaying] = useState(null);
  const [filter, setFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const load = useCallback(() => api.get('/platform/subscriptions').then((r) => setData(r.data)).catch((e) => toast.error(apiError(e, 'Chargement des abonnements impossible'))), []);
  useEffect(() => { load(); }, [load]);
  const refreshTarget = async () => { const r = await api.get('/platform/subscriptions'); setData(r.data); if (paying) setPaying(r.data.items.find((i) => i.slug === paying.slug) || null); };
  if (!data) return null;
  const items = filter === 'all' ? data.items : data.items.filter((i) => (i.business_type || 'pharmacy') === filter);
  // L'état filtre la liste ; les totaux de l'en-tête restent ceux du type de commerce choisi
  const visible = statusFilter === 'all' ? items : items.filter((i) => i.status === statusFilter);
  const paidYear = items.reduce((s, i) => s + (i.paid_this_year || 0), 0);
  const expiringCount = items.filter((i) => i.status === 'expiring').length;
  const expiredCount = items.filter((i) => i.status === 'expired' || i.status === 'suspended').length;
  return (
    <section className="bg-white rounded-xl rounded-tl-none border border-slate-200" data-testid="subscriptions-panel">
      <div className="px-5 py-4 border-b flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-amber-100 rounded-lg"><Wallet className="w-5 h-5 text-amber-700" strokeWidth={1.5} /></div>
          <div><h2 className="font-semibold text-slate-900">Abonnements annuels</h2><p className="text-xs text-slate-500">Avertissement {data.warning_days} j avant l'échéance · désactivation automatique {data.grace_days} j après</p></div>
        </div>
        <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50" data-testid="subscriptions-filter">
          {[['all', 'Tous'], ['pharmacy', 'Pharmacies'], ['shop', 'Boutiques']].map(([k, l]) => (
            <button key={k} type="button" onClick={() => setFilter(k)} data-testid={`subscriptions-filter-${k}`}
              className={`px-3 py-1.5 text-xs font-semibold rounded-md transition-colors ${filter === k ? (k === 'shop' ? 'bg-sky-600 text-white' : 'bg-teal-700 text-white') : 'text-slate-600 hover:bg-white'}`}>
              {l} ({k === 'all' ? data.items.length : data.items.filter((i) => (i.business_type || 'pharmacy') === k).length})
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <Label className="text-xs text-slate-500">État</Label>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="w-56 h-9" aria-label="État" data-testid="subscriptions-status-filter"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Tous les états ({items.length})</SelectItem>
              {Object.entries(STATUS).map(([k, s]) => <SelectItem key={k} value={k}>{s.label} ({items.filter((i) => i.status === k).length})</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="flex gap-4 text-sm">
          <div className="text-right"><p className="text-xs text-slate-500">Encaissé cette année</p><p className="font-bold text-emerald-700" data-testid="subscriptions-paid-year">{fmtGNF(paidYear)}</p></div>
          <div className="text-right"><p className="text-xs text-slate-500">Échéances proches</p><p className={`font-bold ${expiringCount ? 'text-amber-600' : 'text-slate-700'}`} data-testid="subscriptions-expiring">{expiringCount}</p></div>
          <div className="text-right"><p className="text-xs text-slate-500">Échues</p><p className={`font-bold ${expiredCount ? 'text-red-600' : 'text-slate-700'}`} data-testid="subscriptions-overdue">{expiredCount}</p></div>
        </div>
      </div>
      <ResponsiveTable className="w-full text-sm">
        <thead className="bg-slate-50 text-slate-600"><tr><th className="text-left px-5 py-2.5 font-medium">Commerce</th><th className="text-right px-4 py-2.5 font-medium">Montant annuel</th><th className="text-left px-4 py-2.5 font-medium">Statut</th><th className="text-left px-4 py-2.5 font-medium hidden md:table-cell">Couverte jusqu'au</th><th className="text-left px-4 py-2.5 font-medium hidden lg:table-cell">Dernier paiement</th><th className="px-4 py-2.5" /></tr></thead>
        <tbody className="divide-y">{visible.map((i) => {
          const st = STATUS[i.status] || STATUS.unconfigured; const Icon = st.icon;
          const danger = i.status === 'expired' || i.status === 'suspended';
          return (
            <tr key={i.slug} className={danger ? 'bg-red-50/60' : i.status === 'expiring' ? 'bg-amber-50/60' : ''} data-testid={`subscription-row-${i.slug}`}>
              <td className="px-5 py-3"><p className={`font-medium flex items-center gap-2 ${danger ? 'text-red-800' : 'text-slate-900'}`}>{i.name}<span className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${i.business_type === 'shop' ? 'bg-sky-100 text-sky-700' : 'bg-teal-100 text-teal-700'}`}>{i.business_type === 'shop' ? 'Boutique' : 'Pharmacie'}</span></p>{!i.is_active && <p className="text-xs text-slate-500">{i.auto_suspended ? 'désactivée automatiquement (abonnement impayé)' : 'désactivée'}</p>}</td>
              <td className="px-4 py-3 text-right text-slate-700">{i.configured ? fmtGNF(i.annual_fee) : '—'}</td>
              <td className="px-4 py-3"><span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${st.cls}`} data-testid={`subscription-status-${i.slug}`}>{Icon && <Icon className="w-3 h-3" />}{st.label}</span></td>
              <td className="px-4 py-3 hidden md:table-cell">{i.paid_until ? <span className={danger ? 'text-red-700 font-semibold' : i.status === 'expiring' ? 'text-amber-700 font-semibold' : 'text-slate-700'} data-testid={`subscription-until-${i.slug}`}>{fmtDate(i.paid_until)} · {daysLabel(i)}</span> : <span className="text-slate-400">—</span>}</td>
              <td className="px-4 py-3 hidden lg:table-cell text-slate-600">{i.last_payment ? `Année ${i.last_payment.period} · ${fmtDate(i.last_payment.paid_at)}` : '—'}</td>
              <td className="px-4 py-3 text-right whitespace-nowrap">
                <Button variant="ghost" size="sm" onClick={() => setConfig(i)} title="Paramétrer" data-testid={`subscription-config-${i.slug}`}><Settings2 className="w-4 h-4" /></Button>
                <Button size="sm" className="bg-teal-700 hover:bg-teal-800" disabled={!i.configured} onClick={() => setPaying(i)} data-testid={`subscription-pay-${i.slug}`}><Plus className="w-4 h-4 mr-1" /> Paiement</Button>
              </td>
            </tr>
          );
        })}</tbody>
      </ResponsiveTable>
      {visible.length === 0 && <p className="px-5 py-8 text-sm text-center text-slate-500" data-testid="subscriptions-empty">Aucun abonnement dans cet état</p>}
      {config && <ConfigDialog item={config} onClose={() => setConfig(null)} onSaved={load} />}
      {paying && <PaymentDialog item={paying} onClose={() => setPaying(null)} onSaved={refreshTarget} />}
    </section>
  );
};
