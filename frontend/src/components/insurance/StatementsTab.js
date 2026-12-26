import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Eye, Trash2, Banknote, FileDown, AlertTriangle } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { apiError, formatGNF, STATEMENT_STATUS, CLAIM_STATUS, StatusBadge } from './common';
import { InsurerFilter } from './ClaimsTab';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString('fr-FR') : '—');
const METHODS = [['transfer', 'Virement'], ['check', 'Chèque'], ['cash', 'Espèces'], ['orange_money', 'Orange Money'], ['mtn_money', 'MTN Money']];
const firstOfMonth = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`; };
const today = () => new Date().toISOString().slice(0, 10);

const CreateStatementDialog = ({ insurers, onClose }) => {
  const qc = useQueryClient();
  const [form, setForm] = useState({ insurer_id: '', period_start: firstOfMonth(), period_end: today(), notes: '' });
  const create = useMutation({
    mutationFn: () => api.post('/insurance/statements', { ...form, notes: form.notes || null }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ['insurance'] }); toast.success(`Bordereau ${r.data.statement_number} créé (${r.data.claims_count} créance(s))`); onClose(); },
    onError: (e) => toast.error(apiError(e, 'Erreur')),
  });
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-md">
        <DialogHeader><DialogTitle>Nouveau bordereau</DialogTitle></DialogHeader>
        <div className="space-y-3" data-testid="statement-form">
          <p className="text-sm text-slate-600">Regroupe toutes les créances « en attente » de l’assureur sur la période.</p>
          <div>
            <Label>Assureur *</Label>
            <Select value={form.insurer_id} onValueChange={(v) => setForm({ ...form, insurer_id: v })}>
              <SelectTrigger data-testid="statement-insurer-select"><SelectValue placeholder="Sélectionner" /></SelectTrigger>
              <SelectContent>{insurers.map((i) => <SelectItem key={i.id} value={i.id}>{i.name} {i.pending_amount > 0 ? `— ${formatGNF(i.pending_amount)} en attente` : ''}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label>Du</Label><Input type="date" value={form.period_start} onChange={(e) => setForm({ ...form, period_start: e.target.value })} data-testid="statement-start-input" /></div>
            <div><Label>Au</Label><Input type="date" value={form.period_end} onChange={(e) => setForm({ ...form, period_end: e.target.value })} data-testid="statement-end-input" /></div>
          </div>
          <div><Label>Notes</Label><Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>Annuler</Button>
            <Button className="bg-teal-700 hover:bg-teal-800" disabled={!form.insurer_id || create.isPending} onClick={() => create.mutate()} data-testid="statement-submit-button">Générer</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const downloadStatementPdf = async (s) => {
  try {
    const res = await api.get(`/insurance/statements/${s.id}/pdf`, { responseType: 'blob' });
    const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
    const link = document.createElement('a');
    link.href = url; link.download = `bordereau_${s.statement_number}.pdf`;
    document.body.appendChild(link); link.click(); link.remove();
    window.URL.revokeObjectURL(url);
    toast.success('Bordereau PDF téléchargé');
  } catch { toast.error('Impossible de générer le PDF du bordereau'); }
};

const StatementDetail = ({ id, onClose }) => {
  const qc = useQueryClient();
  const [pay, setPay] = useState({ amount: '', method: 'transfer', reference: '', date: today() });
  const { data: s } = useQuery({ queryKey: ['insurance', 'statement', id], queryFn: async () => (await api.get(`/insurance/statements/${id}`)).data });
  const addPayment = useMutation({
    mutationFn: () => api.post(`/insurance/statements/${id}/payments`, { ...pay, amount: parseFloat(pay.amount), reference: pay.reference || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['insurance'] }); toast.success('Règlement enregistré'); setPay({ ...pay, amount: '', reference: '' }); },
    onError: (e) => toast.error(apiError(e, 'Erreur')),
  });
  if (!s) return null;
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-3 pr-8">{s.statement_number} <StatusBadge map={STATEMENT_STATUS} status={s.status} />
            {s.overdue && <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-700 bg-red-100 px-2 py-0.5 rounded-full"><AlertTriangle className="w-3 h-3" /> À relancer · {s.days_outstanding} j</span>}
            <Button size="sm" variant="outline" className="ml-auto rounded-full" onClick={() => downloadStatementPdf(s)} data-testid="statement-pdf-button"><FileDown className="w-4 h-4 mr-2" /> PDF à envoyer à l'assureur</Button>
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4" data-testid="statement-detail">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
            <div className="rounded-lg bg-slate-50 p-3"><p className="text-slate-500">Assureur</p><p className="font-semibold">{s.insurer_name}</p></div>
            <div className="rounded-lg bg-slate-50 p-3"><p className="text-slate-500">Période</p><p className="font-semibold">{fmtDate(s.period_start)} → {fmtDate(s.period_end)}</p></div>
            <div className="rounded-lg bg-teal-50 p-3"><p className="text-teal-700">Total</p><p className="font-bold text-teal-900">{formatGNF(s.total_amount)}</p></div>
            <div className="rounded-lg bg-amber-50 p-3"><p className="text-amber-700">Reste dû</p><p className="font-bold text-amber-900" data-testid="statement-remaining">{formatGNF(s.remaining_amount)}</p></div>
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-800 mb-2">Créances ({s.claims.length})</p>
            <div className="border rounded-lg overflow-x-auto">
              <ResponsiveTable className="w-full text-sm">
                <thead className="bg-slate-50 text-slate-600"><tr><th className="text-left px-3 py-2">Date</th><th className="text-left px-3 py-2">Vente</th><th className="text-left px-3 py-2">Bénéficiaire</th><th className="text-right px-3 py-2">Part assurance</th><th className="text-left px-3 py-2">Statut</th></tr></thead>
                <tbody className="divide-y">{s.claims.map((c) => (
                  <tr key={c.id}><td className="px-3 py-2">{fmtDate(c.sale_date)}</td><td className="px-3 py-2 font-mono text-xs">{c.sale_number}</td><td className="px-3 py-2">{c.beneficiary_name}</td><td className="px-3 py-2 text-right font-medium">{formatGNF(c.net_amount)}</td><td className="px-3 py-2"><StatusBadge map={CLAIM_STATUS} status={c.status} /></td></tr>
                ))}</tbody>
              </ResponsiveTable>
            </div>
          </div>
          {s.credits?.length > 0 && (
            <div data-testid="statement-credits">
              <p className="text-sm font-semibold text-slate-800 mb-2">Avoirs déduits — retours après règlement ({s.credits.length})</p>
              <ul className="text-sm divide-y border rounded-lg border-amber-200">{s.credits.map((c) => (
                <li key={c.id} className="flex justify-between px-3 py-2"><span>{fmtDate(c.created_at)} · {c.return_number} sur {c.sale_number}{c.beneficiary_name ? ` · ${c.beneficiary_name}` : ''}</span><span className="font-semibold text-amber-700">- {formatGNF(c.amount)}</span></li>
              ))}</ul>
            </div>
          )}
          <div>
            <p className="text-sm font-semibold text-slate-800 mb-2">Règlements reçus ({s.payments.length})</p>
            {s.payments.length === 0 ? <p className="text-sm text-slate-500">Aucun règlement</p> : (
              <ul className="text-sm divide-y border rounded-lg">{s.payments.map((p) => (
                <li key={p.id} className="flex justify-between px-3 py-2"><span>{fmtDate(p.date)} · {METHODS.find((m) => m[0] === p.method)?.[1] || p.method}{p.reference ? ` · ${p.reference}` : ''}</span><span className="font-semibold text-emerald-700">{formatGNF(p.amount)}</span></li>
              ))}</ul>
            )}
          </div>
          {s.status !== 'paid' && (
            <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-3 space-y-2" data-testid="statement-payment-form">
              <p className="text-sm font-semibold text-teal-900 inline-flex items-center gap-2"><Banknote className="w-4 h-4" /> Enregistrer un règlement</p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div><Label className="text-xs">Montant *</Label><Input type="number" min="0" max={s.remaining_amount} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} data-testid="payment-amount-input" /></div>
                <div>
                  <Label className="text-xs">Mode</Label>
                  <Select value={pay.method} onValueChange={(v) => setPay({ ...pay, method: v })}><SelectTrigger data-testid="payment-method-select"><SelectValue /></SelectTrigger><SelectContent>{METHODS.map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}</SelectContent></Select>
                </div>
                <div><Label className="text-xs">Référence</Label><Input value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} data-testid="payment-reference-input" /></div>
                <div><Label className="text-xs">Date</Label><Input type="date" value={pay.date} onChange={(e) => setPay({ ...pay, date: e.target.value })} /></div>
              </div>
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="outline" onClick={() => setPay({ ...pay, amount: String(s.remaining_amount) })}>Solder ({formatGNF(s.remaining_amount)})</Button>
                <Button size="sm" className="bg-teal-700 hover:bg-teal-800" disabled={!pay.amount || addPayment.isPending} onClick={() => addPayment.mutate()} data-testid="payment-submit-button">Enregistrer</Button>
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
};

export const StatementsTab = ({ insurers }) => {
  const qc = useQueryClient();
  const [insurerId, setInsurerId] = useState('');
  const [creating, setCreating] = useState(false);
  const [viewing, setViewing] = useState(null);
  const { data: rows = [], isLoading } = useQuery({ queryKey: ['insurance', 'statements', insurerId], queryFn: async () => (await api.get(`/insurance/statements${insurerId ? `?insurer_id=${insurerId}` : ''}`)).data });
  const remove = useMutation({
    mutationFn: (id) => api.delete(`/insurance/statements/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['insurance'] }); toast.success('Bordereau annulé, créances remises en attente'); },
    onError: (e) => toast.error(apiError(e, 'Erreur')),
  });
  return (
    <div className="space-y-4" data-testid="statements-tab">
      <div className="flex flex-wrap justify-between gap-3">
        <InsurerFilter value={insurerId} onChange={setInsurerId} insurers={insurers} />
        <Button onClick={() => setCreating(true)} className="bg-teal-700 hover:bg-teal-800" data-testid="create-statement-button"><Plus className="w-4 h-4 mr-2" /> Nouveau bordereau</Button>
      </div>
      <div className="bg-white rounded-xl border shadow-sm overflow-x-auto">
        <ResponsiveTable className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr><th className="text-left px-4 py-3 font-medium">N°</th><th className="text-left px-4 py-3 font-medium">Assureur</th><th className="text-left px-4 py-3 font-medium hidden md:table-cell">Période</th><th className="text-right px-4 py-3 font-medium">Créances</th><th className="text-right px-4 py-3 font-medium">Total</th><th className="text-right px-4 py-3 font-medium">Réglé</th><th className="text-right px-4 py-3 font-medium">Reste</th><th className="text-left px-4 py-3 font-medium">Statut</th><th className="px-4 py-3" /></tr>
          </thead>
          <tbody className="divide-y">
            {isLoading ? <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-500">Chargement…</td></tr>
              : rows.length === 0 ? <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-500">Aucun bordereau</td></tr>
              : rows.map((s) => (
                <tr key={s.id} className={`hover:bg-slate-50 ${s.overdue ? 'bg-red-50/60 border-l-4 border-l-red-500' : ''}`} data-testid={`statement-row-${s.id}`}>
                  <td className="px-4 py-3 font-mono text-xs">
                    {s.statement_number}
                    {s.overdue && <span className="block mt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-red-700" data-testid={`statement-overdue-${s.id}`}><AlertTriangle className="w-3 h-3" /> En retard · {s.days_outstanding} j sans règlement</span>}
                  </td>
                  <td className="px-4 py-3">{s.insurer_name}</td>
                  <td className="px-4 py-3 hidden md:table-cell text-slate-600">{fmtDate(s.period_start)} → {fmtDate(s.period_end)}</td>
                  <td className="px-4 py-3 text-right">{s.claims_count}</td>
                  <td className="px-4 py-3 text-right font-semibold">{formatGNF(s.total_amount)}</td>
                  <td className="px-4 py-3 text-right text-emerald-700">{formatGNF(s.paid_amount)}</td>
                  <td className="px-4 py-3 text-right text-amber-700 font-semibold">{formatGNF(s.remaining_amount)}</td>
                  <td className="px-4 py-3"><StatusBadge map={STATEMENT_STATUS} status={s.status} /></td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <Button variant="ghost" size="sm" onClick={() => downloadStatementPdf(s)} title="Télécharger le bordereau PDF" data-testid={`pdf-statement-${s.id}`}><FileDown className="w-4 h-4" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => setViewing(s.id)} data-testid={`view-statement-${s.id}`}><Eye className="w-4 h-4" /></Button>
                    {s.paid_amount === 0 && <Button variant="ghost" size="sm" className="text-red-600" onClick={() => window.confirm('Annuler ce bordereau ?') && remove.mutate(s.id)} data-testid={`delete-statement-${s.id}`}><Trash2 className="w-4 h-4" /></Button>}
                  </td>
                </tr>
              ))}
          </tbody>
        </ResponsiveTable>
      </div>
      {creating && <CreateStatementDialog insurers={insurers} onClose={() => setCreating(false)} />}
      {viewing && <StatementDetail id={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
};
