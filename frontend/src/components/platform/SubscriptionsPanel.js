import React, { useCallback, useEffect, useState } from 'react';
import { Wallet, AlertTriangle, Settings2, Plus, History, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';

const fmtGNF = (v) => new Intl.NumberFormat('fr-GN', { maximumFractionDigits: 0 }).format(v || 0) + ' GNF';
const MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
const fmtMonth = (p) => (p ? `${MONTHS[parseInt(p.slice(5, 7), 10) - 1]} ${p.slice(0, 4)}` : '—');
const thisMonth = () => new Date().toISOString().slice(0, 7);
const METHODS = [['cash', 'Espèces'], ['orange_money', 'Orange Money'], ['mtn_money', 'MTN Money'], ['transfer', 'Virement'], ['check', 'Chèque']];
const STATUS = {
  overdue: { label: 'En retard', cls: 'bg-red-100 text-red-800 border-red-200' },
  due: { label: 'Mois en cours à payer', cls: 'bg-amber-100 text-amber-800 border-amber-200' },
  ok: { label: 'À jour', cls: 'bg-emerald-100 text-emerald-800 border-emerald-200' },
  unconfigured: { label: 'Non paramétré', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
};
const apiError = (e, f) => { const d = e?.response?.data?.detail; return typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join(' ; ') : f; };

const ConfigDialog = ({ item, onClose, onSaved }) => {
  const [fee, setFee] = useState(item.monthly_fee ? String(item.monthly_fee) : '');
  const [start, setStart] = useState(item.start_month || thisMonth());
  const save = async () => {
    try {
      await api.put(`/platform/subscriptions/${item.slug}`, { monthly_fee: parseFloat(fee), start_month: start });
      toast.success('Abonnement paramétré'); onSaved(); onClose();
    } catch (e) { toast.error(apiError(e, 'Erreur')); }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-sm">
        <DialogHeader><DialogTitle>Abonnement — {item.name}</DialogTitle></DialogHeader>
        <div className="space-y-3" data-testid="subscription-config-dialog">
          <div><Label>Mensualité (GNF)</Label><Input type="number" min="0" value={fee} onChange={(e) => setFee(e.target.value)} data-testid="subscription-fee-input" /></div>
          <div><Label>Premier mois dû</Label><Input type="month" value={start} onChange={(e) => setStart(e.target.value)} data-testid="subscription-start-input" /></div>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Annuler</Button><Button className="bg-teal-700 hover:bg-teal-800" disabled={!fee || !start} onClick={save} data-testid="subscription-config-submit">Enregistrer</Button></div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const PaymentDialog = ({ item, onClose, onSaved }) => {
  const [form, setForm] = useState({ period: item.unpaid_months[0] || thisMonth(), amount: String(item.monthly_fee || ''), method: 'cash', reference: '', paid_at: new Date().toISOString().slice(0, 10) });
  const [history, setHistory] = useState([]);
  const load = useCallback(() => api.get(`/platform/subscriptions/${item.slug}/payments`).then((r) => setHistory(r.data)).catch(() => {}), [item.slug]);
  useEffect(() => { load(); }, [load]);
  const save = async () => {
    try {
      await api.post(`/platform/subscriptions/${item.slug}/payments`, { ...form, amount: parseFloat(form.amount), reference: form.reference || null });
      toast.success(`Mensualité ${fmtMonth(form.period)} enregistrée`); onSaved(); load();
    } catch (e) { toast.error(apiError(e, 'Erreur')); }
  };
  const remove = async (id) => {
    if (!window.confirm('Supprimer ce paiement ?')) return;
    try { await api.delete(`/platform/subscriptions/${item.slug}/payments/${id}`); toast.success('Paiement supprimé'); onSaved(); load(); } catch (e) { toast.error(apiError(e, 'Erreur')); }
  };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Mensualités — {item.name}</DialogTitle></DialogHeader>
        <div className="space-y-4" data-testid="subscription-payment-dialog">
          <div className="grid grid-cols-2 gap-3">
            <div><Label>Mois</Label><Input type="month" value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })} data-testid="payment-period-input" /></div>
            <div><Label>Montant (GNF)</Label><Input type="number" min="0" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} data-testid="payment-amount-input" /></div>
            <div><Label>Mode</Label>
              <Select value={form.method} onValueChange={(v) => setForm({ ...form, method: v })}><SelectTrigger data-testid="payment-method-select"><SelectValue /></SelectTrigger><SelectContent>{METHODS.map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent></Select>
            </div>
            <div><Label>Date de paiement</Label><Input type="date" value={form.paid_at} onChange={(e) => setForm({ ...form, paid_at: e.target.value })} /></div>
            <div className="col-span-2"><Label>Référence</Label><Input value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} placeholder="N° transaction, chèque…" data-testid="payment-reference-input" /></div>
          </div>
          {item.unpaid_months.length > 0 && (
            <p className="text-xs text-slate-600">Mois impayés : {item.unpaid_months.map((m) => <span key={m} className={`inline-block mr-1 px-1.5 py-0.5 rounded ${item.overdue_months.includes(m) ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'}`}>{fmtMonth(m)}</span>)}</p>
          )}
          <div className="flex justify-end"><Button className="bg-teal-700 hover:bg-teal-800" disabled={!form.period || !form.amount} onClick={save} data-testid="payment-submit-button"><Plus className="w-4 h-4 mr-1" /> Enregistrer le paiement</Button></div>
          <div>
            <p className="text-sm font-semibold text-slate-800 flex items-center gap-2 mb-2"><History className="w-4 h-4" /> Historique ({history.length})</p>
            {history.length === 0 ? <p className="text-sm text-slate-500">Aucun paiement</p> : (
              <ul className="divide-y border rounded-lg text-sm">{history.map((p) => (
                <li key={p.id} className="flex items-center justify-between px-3 py-2" data-testid={`subscription-payment-${p.id}`}>
                  <span><span className="font-medium">{fmtMonth(p.period)}</span> <span className="text-slate-500">· payé le {new Date(p.paid_at).toLocaleDateString('fr-FR')} · {METHODS.find((m) => m[0] === p.method)?.[1] || p.method}{p.reference ? ` · ${p.reference}` : ''}</span></span>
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
  const load = useCallback(() => api.get('/platform/subscriptions').then((r) => setData(r.data)).catch((e) => toast.error(apiError(e, 'Chargement des mensualités impossible'))), []);
  useEffect(() => { load(); }, [load]);
  const refreshTarget = async () => { const r = await api.get('/platform/subscriptions'); setData(r.data); if (paying) setPaying(r.data.items.find((i) => i.slug === paying.slug) || null); };
  if (!data) return null;
  return (
    <section className="bg-white rounded-xl rounded-tl-none border border-slate-200" data-testid="subscriptions-panel">
      <div className="px-5 py-4 border-b flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-amber-100 rounded-lg"><Wallet className="w-5 h-5 text-amber-700" strokeWidth={1.5} /></div>
          <div><h2 className="font-semibold text-slate-900">Mensualités des pharmacies</h2><p className="text-xs text-slate-500">Abonnement DynSoft · retards en rouge</p></div>
        </div>
        <div className="flex gap-4 text-sm">
          <div className="text-right"><p className="text-xs text-slate-500">Encaissé ce mois</p><p className="font-bold text-emerald-700" data-testid="subscriptions-paid-month">{fmtGNF(data.paid_this_month)}</p></div>
          <div className="text-right"><p className="text-xs text-slate-500">Retards</p><p className={`font-bold ${data.overdue_count ? 'text-red-600' : 'text-slate-700'}`} data-testid="subscriptions-overdue">{data.overdue_count} · {fmtGNF(data.overdue_amount)}</p></div>
        </div>
      </div>
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-slate-600"><tr><th className="text-left px-5 py-2.5 font-medium">Pharmacie</th><th className="text-right px-4 py-2.5 font-medium">Mensualité</th><th className="text-left px-4 py-2.5 font-medium">Statut</th><th className="text-left px-4 py-2.5 font-medium hidden md:table-cell">Mois en retard</th><th className="text-left px-4 py-2.5 font-medium hidden lg:table-cell">Dernier paiement</th><th className="px-4 py-2.5" /></tr></thead>
        <tbody className="divide-y">{data.items.map((i) => {
          const st = STATUS[i.status];
          return (
            <tr key={i.slug} className={i.status === 'overdue' ? 'bg-red-50/60' : ''} data-testid={`subscription-row-${i.slug}`}>
              <td className="px-5 py-3"><p className={`font-medium ${i.status === 'overdue' ? 'text-red-800' : 'text-slate-900'}`}>{i.name}</p>{!i.is_active && <p className="text-xs text-slate-500">désactivée</p>}</td>
              <td className="px-4 py-3 text-right text-slate-700">{i.configured ? fmtGNF(i.monthly_fee) : '—'}</td>
              <td className="px-4 py-3"><span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${st.cls}`} data-testid={`subscription-status-${i.slug}`}>{i.status === 'overdue' && <AlertTriangle className="w-3 h-3" />}{st.label}</span></td>
              <td className="px-4 py-3 hidden md:table-cell">{i.overdue_months.length ? <span className="text-red-700 font-semibold" data-testid={`subscription-overdue-${i.slug}`}>{i.overdue_months.map(fmtMonth).join(', ')} · {fmtGNF(i.overdue_amount)}</span> : <span className="text-slate-400">—</span>}</td>
              <td className="px-4 py-3 hidden lg:table-cell text-slate-600">{i.last_payment ? `${fmtMonth(i.last_payment.period)} · ${new Date(i.last_payment.paid_at).toLocaleDateString('fr-FR')}` : '—'}</td>
              <td className="px-4 py-3 text-right whitespace-nowrap">
                <Button variant="ghost" size="sm" onClick={() => setConfig(i)} title="Paramétrer" data-testid={`subscription-config-${i.slug}`}><Settings2 className="w-4 h-4" /></Button>
                <Button size="sm" className="bg-teal-700 hover:bg-teal-800" disabled={!i.configured} onClick={() => setPaying(i)} data-testid={`subscription-pay-${i.slug}`}><Plus className="w-4 h-4 mr-1" /> Paiement</Button>
              </td>
            </tr>
          );
        })}</tbody>
      </table>
      {config && <ConfigDialog item={config} onClose={() => setConfig(null)} onSaved={load} />}
      {paying && <PaymentDialog item={paying} onClose={() => setPaying(null)} onSaved={refreshTarget} />}
    </section>
  );
};
