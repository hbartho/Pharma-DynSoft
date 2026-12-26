import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ChevronDown, ChevronRight, CreditCard, Loader2, FileDown } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '../ui/button';
import api from '../../services/api';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { formatGNF, CLAIM_STATUS, StatusBadge } from './common';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const fmtDate = (v) => (v ? new Date(v).toLocaleDateString('fr-FR') : '—');

const TONES = {
  slate: 'bg-slate-50 border-slate-200 text-slate-700 [&>p:last-child]:text-slate-900',
  teal: 'bg-teal-50 border-teal-200 text-teal-700 [&>p:last-child]:text-teal-900',
  amber: 'bg-amber-50 border-amber-200 text-amber-700 [&>p:last-child]:text-amber-900',
};

const Stat = ({ label, value, tone = 'slate', testId }) => (
  <div className={`rounded-lg border px-3 py-2 ${TONES[tone]}`} data-testid={testId}>
    <p className="text-[11px] uppercase tracking-wide">{label}</p>
    <p className="text-sm font-semibold">{value}</p>
  </div>
);

const CeilingBar = ({ totals, period }) => {
  if (totals.ceiling_amount === null || totals.ceiling_amount === undefined) {
    return <p className="text-xs text-slate-500" data-testid="member-history-no-ceiling">Aucun plafond sur cette carte.</p>;
  }
  const pct = totals.ceiling_amount > 0 ? Math.min(100, Math.round((totals.ceiling_used / totals.ceiling_amount) * 100)) : 0;
  const label = period.ceiling_period === 'month' ? 'ce mois' : period.ceiling_period === 'year' ? 'cette année' : 'au total';
  return (
    <div className="rounded-lg border border-teal-200 bg-teal-50 p-3" data-testid="member-history-ceiling">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium text-teal-900">Plafond consommé {label}</span>
        <span className="font-semibold text-teal-900">{formatGNF(totals.ceiling_used)} / {formatGNF(totals.ceiling_amount)}</span>
      </div>
      <div className="mt-2 h-2 rounded-full bg-white overflow-hidden"><div className={`h-full ${pct >= 90 ? 'bg-red-500' : pct >= 70 ? 'bg-amber-500' : 'bg-teal-600'}`} style={{ width: `${pct}%` }} /></div>
      <p className="mt-1 text-xs text-teal-800">Reste disponible : <b>{formatGNF(totals.ceiling_remaining)}</b> ({pct}% utilisé{period.ceiling_period_start ? ` depuis le ${fmtDate(period.ceiling_period_start)}` : ''})</p>
    </div>
  );
};

const SaleRow = ({ s }) => {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr className="hover:bg-slate-50 cursor-pointer" onClick={() => setOpen(!open)} data-testid={`history-sale-${s.id}`}>
        <td className="px-3 py-2 text-slate-500">{open ? <ChevronDown className="w-4 h-4 inline" /> : <ChevronRight className="w-4 h-4 inline" />} {fmtDate(s.sale_date)}</td>
        <td className="px-3 py-2 font-mono text-xs">{s.sale_number}</td>
        <td className="px-3 py-2">{s.beneficiary_name || '—'}</td>
        <td className="px-3 py-2 text-right">{formatGNF(s.sale_total)}</td>
        <td className="px-3 py-2 text-right font-medium text-teal-700">{formatGNF(s.covered_amount)}</td>
        <td className="px-3 py-2 text-right text-slate-600">{formatGNF(s.patient_amount)}</td>
        <td className="px-3 py-2"><StatusBadge map={CLAIM_STATUS} status={s.status} />{s.statement_number && <p className="text-[11px] text-slate-500 mt-0.5">{s.statement_number}</p>}</td>
      </tr>
      {open && (
        <tr className="bg-slate-50/70" data-testid={`history-sale-items-${s.id}`}>
          <td colSpan={7} className="px-6 py-2">
            <ResponsiveTable className="w-full text-xs">
              <tbody>
                {s.items.map((it, i) => (
                  <tr key={i}>
                    <td className="py-1 text-slate-700">• {it.product_name}</td>
                    <td className="py-1 text-slate-500">{it.quantity} × {formatGNF(it.unit_price)}</td>
                    <td className="py-1 text-right text-slate-700">{formatGNF(it.amount)}</td>
                    <td className={`py-1 text-right w-36 font-medium ${it.refundable ? 'text-teal-700' : 'text-red-600'}`}>{it.refundable ? 'Remboursable' : 'Non remboursable'}</td>
                  </tr>
                ))}
                {s.rejected_amount > 0 && <tr><td colSpan={4} className="py-1 text-red-700">Rejeté par l'assureur : {formatGNF(s.rejected_amount)}{s.rejection_reason ? ` — ${s.rejection_reason}` : ''}</td></tr>}
              </tbody>
            </ResponsiveTable>
          </td>
        </tr>
      )}
    </>
  );
};

const ReturnRow = ({ r }) => (
  <tr className="align-top" data-testid={`history-return-${r.id}`}>
    <td className="px-3 py-2 text-slate-600">{fmtDate(r.date)}</td>
    <td className="px-3 py-2 font-mono text-xs">{r.return_number}<p className="text-[11px] text-slate-500 font-sans">vente {r.sale_number || '—'}</p></td>
    <td className="px-3 py-2">
      {r.items.map((it, i) => <p key={i} className="text-xs text-slate-700">• {it.product_name} <span className="text-slate-500">× {it.quantity}</span> — client {formatGNF(it.client_refund)}{it.insurer_refund > 0 && <span className="text-amber-700"> · assureur {formatGNF(it.insurer_refund)}</span>}</p>)}
      {r.reason && <p className="text-[11px] text-slate-500 mt-1">{r.reason}</p>}
    </td>
    <td className="px-3 py-2 text-right">{formatGNF(r.client_refund)}</td>
    <td className="px-3 py-2 text-right font-medium text-amber-700">{formatGNF(r.insurer_refund)}</td>
  </tr>
);

export const MemberHistoryDialog = ({ member, onClose }) => {
  const [range, setRange] = useState({ start: '', end: '' });
  const params = new URLSearchParams();
  if (range.start) params.set('start', range.start);
  if (range.end) params.set('end', range.end);
  const { data, isLoading, error } = useQuery({
    queryKey: ['insurance', 'member-history', member?.id, range],
    queryFn: async () => (await api.get(`/insurance/members/${member.id}/history?${params.toString()}`)).data,
    enabled: !!member,
    placeholderData: (prev) => prev,
  });
  const t = data?.totals;
  const [downloading, setDownloading] = useState(false);
  const downloadPdf = async () => {
    setDownloading(true);
    try {
      const res = await api.get(`/insurance/members/${member.id}/history/pdf?${params.toString()}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const link = document.createElement('a');
      link.href = url; link.download = `releve_assure_${member.card_number}.pdf`;
      document.body.appendChild(link); link.click(); link.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) { toast.error('Impossible de générer le PDF'); }
    finally { setDownloading(false); }
  };
  return (
    <Dialog open={!!member} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-5xl max-h-[92vh] overflow-y-auto" data-testid="member-history-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <CreditCard className="w-5 h-5 text-teal-700" /> Historique — {member?.customer_name}
            <span className="font-mono text-xs bg-slate-100 px-2 py-0.5 rounded font-normal">{member?.card_number}</span>
          </DialogTitle>
        </DialogHeader>
        <div className="flex flex-wrap items-end gap-3">
          <div><Label className="text-xs">Du</Label><Input type="date" value={range.start} onChange={(e) => setRange({ ...range, start: e.target.value })} data-testid="member-history-start" /></div>
          <div><Label className="text-xs">Au</Label><Input type="date" value={range.end} onChange={(e) => setRange({ ...range, end: e.target.value })} data-testid="member-history-end" /></div>
          {data && <p className="text-xs text-slate-500 pb-2">Période affichée : {fmtDate(data.period.start)} → {fmtDate(data.period.end)}{!range.start && !range.end ? ' (période du plafond par défaut)' : ''}</p>}
          <Button type="button" variant="outline" className="ml-auto rounded-full" onClick={downloadPdf} disabled={!data || downloading} data-testid="member-history-pdf-button">
            {downloading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <FileDown className="w-4 h-4 mr-2" />} Relevé PDF
          </Button>
        </div>
        {isLoading && !data && <div className="py-10 text-center text-slate-500"><Loader2 className="w-5 h-5 animate-spin inline mr-2" />Chargement…</div>}
        {error && <p className="text-sm text-red-600" data-testid="member-history-error">{error?.response?.data?.detail || 'Erreur de chargement'}</p>}
        {data && (
          <div className="space-y-4">
            <CeilingBar totals={t} period={data.period} />
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              <Stat label={`Ventes (${t.sales_count})`} value={formatGNF(t.sales_total)} testId="member-history-sales-total" />
              <Stat label="Part assurance" value={formatGNF(t.covered)} tone="teal" testId="member-history-covered" />
              <Stat label="Part client" value={formatGNF(t.patient)} testId="member-history-patient" />
              <Stat label={`Retours (${t.returns_count})`} value={`${formatGNF(t.returns_client)} client · ${formatGNF(t.returns_insurer)} assureur`} tone="amber" testId="member-history-returns" />
            </div>
            <p className="text-xs text-slate-600">Net dû par l'assureur sur la période : <b data-testid="member-history-net">{formatGNF(t.net_insurer)}</b>{t.rejected > 0 && <> · rejets {formatGNF(t.rejected)}</>}{t.credits > 0 && <> · avoirs {formatGNF(t.credits)}</>}</p>

            <div>
              <h4 className="text-sm font-semibold text-slate-800 mb-1">Ventes assurées</h4>
              <div className="rounded-lg border overflow-x-auto">
                <ResponsiveTable className="w-full text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500 uppercase"><tr>
                    <th className="text-left px-3 py-2">Date</th><th className="text-left px-3 py-2">N° vente</th><th className="text-left px-3 py-2">Bénéficiaire</th>
                    <th className="text-right px-3 py-2">Montant</th><th className="text-right px-3 py-2">Assurance</th><th className="text-right px-3 py-2">Client</th><th className="text-left px-3 py-2">Statut</th>
                  </tr></thead>
                  <tbody className="divide-y">
                    {data.sales.length === 0 ? <tr><td colSpan={7} className="px-3 py-6 text-center text-slate-500">Aucune vente sur la période</td></tr> : data.sales.map((s) => <SaleRow key={s.id} s={s} />)}
                  </tbody>
                </ResponsiveTable>
              </div>
            </div>

            <div>
              <h4 className="text-sm font-semibold text-slate-800 mb-1">Retours</h4>
              <div className="rounded-lg border overflow-x-auto">
                <ResponsiveTable className="w-full text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500 uppercase"><tr>
                    <th className="text-left px-3 py-2">Date</th><th className="text-left px-3 py-2">Retour</th><th className="text-left px-3 py-2">Produits</th>
                    <th className="text-right px-3 py-2">Remb. client</th><th className="text-right px-3 py-2">Part assureur</th>
                  </tr></thead>
                  <tbody className="divide-y">
                    {data.returns.length === 0 ? <tr><td colSpan={5} className="px-3 py-6 text-center text-slate-500">Aucun retour sur la période</td></tr> : data.returns.map((r) => <ReturnRow key={r.id} r={r} />)}
                  </tbody>
                </ResponsiveTable>
              </div>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
