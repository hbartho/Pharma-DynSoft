import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Banknote, Undo2 } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { apiError, formatGNF } from './common';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const METHODS = [['transfer', 'Virement'], ['check', 'Chèque'], ['cash', 'Espèces'], ['orange_money', 'Orange Money'], ['mtn_money', 'MTN Money']];
const fmtDate = (d) => (d ? new Date(d).toLocaleDateString('fr-FR') : '—');
const STATUS = { pending: ['À déduire', 'bg-amber-100 text-amber-800'], applied: ['Déduit du bordereau', 'bg-blue-100 text-blue-800'], refunded: ['Remboursé', 'bg-emerald-100 text-emerald-800'] };

const RefundDialog = ({ credit, insurerName, onClose }) => {
  const qc = useQueryClient();
  const [form, setForm] = useState({ method: 'transfer', reference: '', notes: '', date: new Date().toISOString().slice(0, 10) });
  const refund = useMutation({
    mutationFn: async () => (await api.post(`/insurance/credits/${credit.id}/refund`, form)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['insurance'] });
      qc.invalidateQueries({ queryKey: ['accounting-summary'] });
      toast.success(`Avoir de ${formatGNF(credit.amount)} remboursé à ${insurerName || "l'assureur"}`);
      onClose();
    },
    onError: (e) => toast.error(apiError(e)),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="credit-refund-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><Undo2 className="w-5 h-5 text-teal-700" /> Rembourser l'avoir</DialogTitle>
          <DialogDescription>
            {credit.return_number} sur {credit.sale_number}{credit.beneficiary_name ? ` · ${credit.beneficiary_name}` : ''} — <b>{formatGNF(credit.amount)}</b> versés directement à {insurerName || "l'assureur"} au lieu d'une déduction sur le prochain bordereau.
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-2 gap-3">
          <div><Label className="text-xs">Date</Label><Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} data-testid="credit-refund-date" /></div>
          <div>
            <Label className="text-xs">Mode</Label>
            <Select value={form.method} onValueChange={(v) => setForm({ ...form, method: v })}>
              <SelectTrigger data-testid="credit-refund-method"><SelectValue /></SelectTrigger>
              <SelectContent>{METHODS.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="col-span-2"><Label className="text-xs">Référence (n° virement, chèque…)</Label><Input value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} data-testid="credit-refund-reference" /></div>
          <div className="col-span-2"><Label className="text-xs">Notes</Label><Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} data-testid="credit-refund-notes" /></div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Annuler</Button>
          <Button className="bg-teal-700 hover:bg-teal-800" onClick={() => refund.mutate()} disabled={refund.isPending} data-testid="credit-refund-submit">
            <Banknote className="w-4 h-4 mr-2" /> Confirmer le remboursement
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const CreditsPanel = ({ insurers = [] }) => {
  const [refunding, setRefunding] = useState(null);
  const { data: credits = [] } = useQuery({ queryKey: ['insurance', 'credits'], queryFn: async () => (await api.get('/insurance/credits')).data });
  if (credits.length === 0) return null;
  const nameOf = (id) => insurers.find((i) => i.id === id)?.name;
  const pending = credits.filter((c) => c.status === 'pending');
  return (
    <div className="bg-white rounded-xl border shadow-sm p-4 space-y-3" data-testid="insurance-credits-panel">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold text-slate-800">Avoirs dus aux assureurs — retours sur ventes déjà réglées</p>
        {pending.length > 0 && <span className="text-sm text-amber-800">{pending.length} à solder · <b>{formatGNF(pending.reduce((s, c) => s + c.amount, 0))}</b></span>}
      </div>
      <div className="overflow-x-auto">
        <ResponsiveTable className="w-full text-sm">
          <thead className="text-xs text-slate-500 uppercase text-left"><tr><th className="py-1 pr-3">Date</th><th className="pr-3">Assureur</th><th className="pr-3">Retour / Vente</th><th className="pr-3">Bénéficiaire</th><th className="pr-3 text-right">Montant</th><th className="pr-3">Statut</th><th></th></tr></thead>
          <tbody className="divide-y">
            {credits.map((c) => (
              <tr key={c.id} data-testid={`credit-row-${c.id}`}>
                <td className="py-2 pr-3">{fmtDate(c.created_at)}</td>
                <td className="pr-3 font-medium">{nameOf(c.insurer_id) || '—'}</td>
                <td className="pr-3 font-mono text-xs">{c.return_number} / {c.sale_number}</td>
                <td className="pr-3">{c.beneficiary_name || '—'}</td>
                <td className="pr-3 text-right font-semibold text-amber-700">{formatGNF(c.amount)}</td>
                <td className="pr-3">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS[c.status]?.[1] || ''}`}>{STATUS[c.status]?.[0] || c.status}</span>
                  {c.status === 'refunded' && c.refund && <span className="block text-xs text-slate-500">{fmtDate(c.refund.date)} · {METHODS.find((m) => m[0] === c.refund.method)?.[1] || c.refund.method}{c.refund.reference ? ` · ${c.refund.reference}` : ''}</span>}
                </td>
                <td className="text-right">
                  {c.status === 'pending' && (
                    <Button size="sm" variant="outline" className="rounded-full" onClick={() => setRefunding(c)} data-testid={`credit-refund-${c.id}`}>
                      <Banknote className="w-4 h-4 mr-1" /> Rembourser
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </ResponsiveTable>
      </div>
      {refunding && <RefundDialog credit={refunding} insurerName={nameOf(refunding.insurer_id)} onClose={() => setRefunding(null)} />}
    </div>
  );
};
