import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Ban, FileText, Eye, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { apiError, formatGNF, CLAIM_STATUS, StatusBadge } from './common';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString('fr-FR') : '—');

export const InsurerFilter = ({ value, onChange, insurers }) => (
  <Select value={value || 'all'} onValueChange={(v) => onChange(v === 'all' ? '' : v)}>
    <SelectTrigger className="w-56" data-testid="insurer-filter"><SelectValue placeholder="Tous les assureurs" /></SelectTrigger>
    <SelectContent><SelectItem value="all">Tous les assureurs</SelectItem>{insurers.map((i) => <SelectItem key={i.id} value={i.id}>{i.name}</SelectItem>)}</SelectContent>
  </Select>
);

// Dialogue de rejet d'une créance
const RejectDialog = ({ claim, onClose }) => {
  const qc = useQueryClient();
  const [amount, setAmount] = useState('');
  const [reason, setReason] = useState('');
  const [createDebt, setCreateDebt] = useState(true);
  const reject = useMutation({
    mutationFn: () => api.post(`/insurance/claims/${claim.id}/reject`, { amount: amount === '' ? null : parseFloat(amount), reason, create_customer_debt: createDebt }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['insurance'] }); toast.success('Rejet enregistré'); onClose(); },
    onError: (e) => toast.error(apiError(e, 'Erreur')),
  });
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-md">
        <DialogHeader><DialogTitle>Rejet par l’assureur — {claim.sale_number}</DialogTitle></DialogHeader>
        <div className="space-y-3" data-testid="reject-dialog">
          <p className="text-sm text-slate-600">Montant couvert restant : <span className="font-semibold">{formatGNF(claim.net_amount)}</span></p>
          <div><Label>Montant rejeté (vide = totalité)</Label><Input type="number" min="0" max={claim.net_amount} value={amount} onChange={(e) => setAmount(e.target.value)} data-testid="reject-amount-input" /></div>
          <div><Label>Motif *</Label><Textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} data-testid="reject-reason-input" /></div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={createDebt} onChange={(e) => setCreateDebt(e.target.checked)} data-testid="reject-create-debt" /> Le montant rejeté devient une dette du client</label>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>Annuler</Button>
            <Button className="bg-red-600 hover:bg-red-700" disabled={!reason.trim() || reject.isPending} onClick={() => reject.mutate()} data-testid="reject-submit-button">Confirmer le rejet</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export const ClaimsTab = ({ insurers }) => {
  const [insurerId, setInsurerId] = useState('');
  const [status, setStatus] = useState('all');
  const [page, setPage] = useState(1);
  const [rejecting, setRejecting] = useState(null);
  const { data, isLoading } = useQuery({ queryKey: ['insurance', 'claims', insurerId, status, page], queryFn: async () => (await api.get(`/insurance/claims?page=${page}&limit=20&status=${status}${insurerId ? `&insurer_id=${insurerId}` : ''}`)).data });
  const items = data?.items || [];
  return (
    <div className="space-y-4" data-testid="claims-tab">
      <div className="flex flex-wrap gap-3">
        <InsurerFilter value={insurerId} onChange={(v) => { setInsurerId(v); setPage(1); }} insurers={insurers} />
        <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1); }}>
          <SelectTrigger className="w-48" data-testid="claim-status-filter"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Tous les statuts</SelectItem>{Object.entries(CLAIM_STATUS).map(([k, v]) => <SelectItem key={k} value={k}>{v.label}</SelectItem>)}</SelectContent>
        </Select>
      </div>
      <div className="bg-white rounded-xl border shadow-sm overflow-x-auto">
        <ResponsiveTable className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="text-left px-4 py-3 font-medium">Date</th>
              <th className="text-left px-4 py-3 font-medium">Vente</th>
              <th className="text-left px-4 py-3 font-medium">Bénéficiaire</th>
              <th className="text-left px-4 py-3 font-medium hidden md:table-cell">Assureur</th>
              <th className="text-right px-4 py-3 font-medium">Taux</th>
              <th className="text-right px-4 py-3 font-medium">Part assurance</th>
              <th className="text-right px-4 py-3 font-medium hidden md:table-cell">Rejeté</th>
              <th className="text-left px-4 py-3 font-medium">Statut</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y">
            {isLoading ? <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-500">Chargement…</td></tr>
              : items.length === 0 ? <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-500">Aucune créance</td></tr>
              : items.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50" data-testid={`claim-row-${c.id}`}>
                  <td className="px-4 py-3 text-slate-600">{fmtDate(c.sale_date)}</td>
                  <td className="px-4 py-3 font-mono text-xs">{c.sale_number}</td>
                  <td className="px-4 py-3"><p className="font-medium text-slate-900">{c.beneficiary_name}</p>{c.beneficiary_name !== c.customer_name && <p className="text-xs text-slate-500">Assuré : {c.customer_name}</p>}<p className="text-xs text-slate-500">{c.card_number}</p></td>
                  <td className="px-4 py-3 hidden md:table-cell text-slate-600">{c.insurer_name}</td>
                  <td className="px-4 py-3 text-right">{c.coverage_rate}%</td>
                  <td className="px-4 py-3 text-right font-semibold text-teal-700">{formatGNF(c.net_amount)}</td>
                  <td className="px-4 py-3 text-right hidden md:table-cell text-red-600">{c.rejected_amount > 0 ? formatGNF(c.rejected_amount) : '—'}</td>
                  <td className="px-4 py-3"><StatusBadge map={CLAIM_STATUS} status={c.status} /></td>
                  <td className="px-4 py-3 text-right">
                    {!['paid', 'rejected', 'cancelled'].includes(c.status) && (
                      <Button variant="ghost" size="sm" className="text-red-600" title="Rejet assureur" onClick={() => setRejecting(c)} data-testid={`reject-claim-${c.id}`}><Ban className="w-4 h-4" /></Button>
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </ResponsiveTable>
      </div>
      {data?.pages > 1 && (
        <div className="flex justify-end items-center gap-2 text-sm">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Précédent</Button>
          <span className="text-slate-600">Page {data.page} / {data.pages}</span>
          <Button variant="outline" size="sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Suivant</Button>
        </div>
      )}
      {rejecting && <RejectDialog claim={rejecting} onClose={() => setRejecting(null)} />}
    </div>
  );
};

export { FileText, Eye, Trash2 };
