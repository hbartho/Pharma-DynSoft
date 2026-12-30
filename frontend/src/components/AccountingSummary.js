import React, { useState, useEffect, useCallback } from 'react';
import api from '../services/api';
import { Button } from './ui/button';
import { toast } from 'sonner';
import { Calculator, Loader2, RefreshCw, FileDown, FileSpreadsheet } from 'lucide-react';

const Row = ({ label, value, bold, negative, indent, badge }) => (
  <div className={`flex items-center justify-between py-2 ${indent ? 'pl-6' : ''} ${bold ? 'border-t border-slate-200 mt-1 pt-3' : ''}`}>
    <span className={`text-sm ${bold ? 'font-semibold text-slate-900' : 'text-slate-600'}`}>
      {label} {badge && <span className="ml-2 text-xs text-slate-400">({badge})</span>}
    </span>
    <span className={`text-sm font-mono ${bold ? 'font-bold text-slate-900 text-base' : negative ? 'text-red-600' : 'text-slate-800'}`}>
      {negative && value !== '0 GNF' ? '− ' : ''}{value}
    </span>
  </div>
);

const PAYMENT_LABELS = {
  cash: 'Espèces', card: 'Carte', orange_money: 'Orange Money', mtn_money: 'MTN Money',
  mobile_money: 'Mobile Money', check: 'Chèque', transfer: 'Virement',
};

const SOURCE_LABELS = {
  manual: 'Rabais manuels',
  promo_code: 'Codes promo',
  automatic: 'Rabais automatiques',
  product: 'Rabais par produit',
};

export const AccountingSummary = ({ formatAmount, range }) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(null);

  const handleExport = async (format) => {
    setExporting(format);
    try {
      const res = await api.get('/reports/accounting-summary/export', {
        params: { format, start_date: range.start, end_date: range.end },
        responseType: 'blob',
      });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.download = `resume_comptable_${range.start}_${range.end}.${format === 'excel' ? 'xlsx' : 'pdf'}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      toast.success(format === 'excel' ? 'Export Excel téléchargé' : 'Export PDF téléchargé');
    } catch (e) {
      toast.error("Erreur lors de l'export");
    } finally {
      setExporting(null);
    }
  };

  const load = useCallback(async (start, end) => {
    setLoading(true);
    try {
      const res = await api.get('/reports/accounting-summary', { params: { start_date: start, end_date: end } });
      setData(res.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Erreur de chargement du résumé comptable');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(range.start, range.end); }, [load, range.start, range.end]);

  return (
    <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm" data-testid="accounting-summary">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-teal-50 rounded-lg">
            <Calculator className="w-5 h-5 text-teal-600" strokeWidth={1.5} />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
              Résumé comptable
            </h2>
            <p className="text-xs text-slate-500">Rabais, retours et casses justifiés — rien n'apparaît comme perte inexpliquée</p>
          </div>
        </div>
        <div className="flex items-end gap-2">
          <Button size="sm" className="bg-teal-600 hover:bg-teal-700 h-9" onClick={() => load(range.start, range.end)} disabled={loading} data-testid="accounting-refresh">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
          </Button>
          <Button size="sm" variant="outline" className="h-9" onClick={() => handleExport('pdf')} disabled={!!exporting} data-testid="accounting-export-pdf">
            {exporting === 'pdf' ? <Loader2 className="w-4 h-4 animate-spin mr-1" /> : <FileDown className="w-4 h-4 mr-1" strokeWidth={1.5} />}
            PDF
          </Button>
          <Button size="sm" variant="outline" className="h-9" onClick={() => handleExport('excel')} disabled={!!exporting} data-testid="accounting-export-excel">
            {exporting === 'excel' ? <Loader2 className="w-4 h-4 animate-spin mr-1" /> : <FileSpreadsheet className="w-4 h-4 mr-1" strokeWidth={1.5} />}
            Excel
          </Button>
        </div>
      </div>

      {!data ? (
        <div className="py-8 text-center text-slate-400"><Loader2 className="w-6 h-6 animate-spin mx-auto" /></div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-4">
          {/* Colonne 1 : exercice ventes */}
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Exercice ventes ({data.sales.count} vente{data.sales.count > 1 ? 's' : ''})</p>
            <Row label="Chiffre d'affaires brut" value={formatAmount(data.sales.gross_revenue)} />
            <Row label="Rabais accordés" value={formatAmount(data.sales.total_discounts)} negative badge={Object.values(data.discounts_by_source).reduce((s, v) => s + v.count, 0) + ' rabais'} />
            {Object.entries(data.discounts_by_source).map(([src, v]) => (
              <Row key={src} indent label={SOURCE_LABELS[src] || src} value={formatAmount(v.amount)} negative badge={`${v.count}`} />
            ))}
            <Row label="Retours clients" value={formatAmount(data.returns.total_refunded)} negative badge={`${data.returns.count}`} />
            <Row label="CA net encaissé" value={formatAmount(data.net_collected)} bold />
            <Row label="Créances clients abandonnées" value={formatAmount(data.write_offs?.total)} negative badge={`${data.write_offs?.count ?? 0}`} />
            <Row label="Dépenses courantes" value={formatAmount(data.expenses?.total)} negative badge={`${data.expenses?.count ?? 0}`} />
            {(data.expenses?.by_category || []).map((c) => (
              <Row key={c.category} indent label={c.label} value={formatAmount(c.amount)} negative badge={`${c.count}`} />
            ))}
            <Row label="Résultat net (après créances abandonnées et dépenses)" value={formatAmount(data.net_result)} bold />
            {data.expenses?.items?.length > 0 && (
              <details className="mt-2" data-testid="expenses-details">
                <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-700">Détail des dépenses ({data.expenses.count})</summary>
                <ul className="mt-1 space-y-1">
                  {data.expenses.items.map((e) => (
                    <li key={e.id} className="flex justify-between gap-2 text-xs text-slate-600">
                      <span className="truncate">{e.date.split('-').reverse().join('/')} · {[e.label, e.description, e.beneficiary].filter(Boolean).join(' · ')}</span>
                      <span className="text-red-600 whitespace-nowrap">- {formatAmount(e.amount)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {data.write_offs?.items?.length > 0 && (
              <details className="mt-2" data-testid="write-offs-details">
                <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-700">Détail des créances abandonnées ({data.write_offs.count})</summary>
                <ul className="mt-1 space-y-1">
                  {data.write_offs.items.map((w) => (
                    <li key={w.debt_id + w.date} className="flex justify-between gap-2 text-xs text-slate-600">
                      <span className="truncate">{new Date(w.date).toLocaleDateString('fr-FR')} · {w.customer_name}{w.reason ? ` — ${w.reason}` : ''} <span className="text-slate-400">({w.created_by})</span></span>
                      <span className="text-red-600 whitespace-nowrap">- {formatAmount(w.amount)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>

          {/* Colonne 2 : justificatifs */}
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Justificatifs & engagements</p>
            <Row label="Casses/pertes validées (coût d'achat)" value={formatAmount(data.losses.validated_value)} badge={`${data.losses.validated_quantity} unité(s)`} />
            {data.losses.pending_count > 0 && (
              <Row indent label="⚠ Pertes en attente de validation" value={`${data.losses.pending_count}`} />
            )}
            <Row label="Dettes fournisseurs en cours" value={formatAmount(data.suppliers.outstanding_debts)} bold />
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1 mt-4">Trésorerie encaissée</p>
            <Row label="CA net encaissé" value={formatAmount(data.net_collected)} />
            <Row label="Ventes à crédit (non encaissées)" value={formatAmount(data.credit_sales)} negative />
            <Row label="Remboursements de dettes clients" value={formatAmount(data.debt_payments?.total)} badge={`${data.debt_payments?.count ?? 0}`} />
            {Object.entries(data.debt_payments?.by_method || {}).map(([m, v]) => (
              <Row key={m} indent label={PAYMENT_LABELS[m] || m} value={formatAmount(v)} />
            ))}
            <Row label="Part assurance des ventes (créances assureurs, non encaissée)" value={formatAmount(data.insurance_sales)} negative badge={`${data.insurance?.sales_count ?? 0}`} />
            {data.insurance?.returns_insurer_part > 0 && <Row label="Part assurance des retours (déduite des créances, non sortie de caisse)" value={formatAmount(data.insurance.returns_insurer_part)} />}
            <Row label="Règlements assureurs encaissés" value={formatAmount(data.insurance?.payments_period)} badge={`${data.insurance?.payments_count ?? 0}`} />
            {Object.entries(data.insurance?.payments_by_method || {}).map(([m, v]) => (
              <Row key={`ins-${m}`} indent label={PAYMENT_LABELS[m] || m} value={formatAmount(v)} />
            ))}
            <Row label="Total réellement encaissé" value={formatAmount(data.cash_collected)} bold />
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1 mt-4">Assurances — suivi des créances</p>
            <Row label="Ventes avec prise en charge" value={formatAmount(data.insurance_sales)} badge={`${data.insurance?.sales_count ?? 0}`} />
            <Row label="Bordereaux émis sur la période" value={`${data.insurance?.statements_created ?? 0}`} />
            <Row label="Rejets assureurs (reportés en dettes clients)" value={formatAmount(data.insurance?.rejected_period)} negative badge={`${data.insurance?.rejected_count ?? 0}`} />
            {data.insurance?.returns_insurer_part > 0 && <Row label="Retours sur ventes assurées — part assureur" value={formatAmount(data.insurance.returns_insurer_part)} negative />}
            {data.insurance?.credits_period > 0 && <Row label="Avoirs dus aux assureurs créés" value={formatAmount(data.insurance.credits_period)} badge={`${data.insurance.credits_count ?? 0}`} />}
            {data.insurance?.credits_pending > 0 && <Row label="Avoirs à déduire des prochains bordereaux" value={formatAmount(data.insurance.credits_pending)} />}
            {data.insurance?.credit_refunds_period > 0 && <Row label="Avoirs remboursés aux assureurs (décaissés)" value={formatAmount(data.insurance.credit_refunds_period)} negative badge={`${data.insurance.credit_refunds_count ?? 0}`} />}
            <Row label="Solde net dû par les assureurs (avoirs déduits)" value={formatAmount(data.insurance?.outstanding)} bold />
            {(data.insurance?.payments_items?.length || 0) > 0 && (
              <details className="mt-1" data-testid="insurance-payments-details">
                <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-700">Détail des règlements assureurs</summary>
                <ul className="mt-1 space-y-1">
                  {data.insurance.payments_items.map((w, i) => (
                    <li key={w.statement_number + i} className="flex justify-between gap-2 text-xs text-slate-600">
                      <span className="truncate">{new Date(w.date).toLocaleDateString('fr-FR')} · {w.insurer_name} · {w.statement_number}{w.reference ? ` · ${w.reference}` : ''} <span className="text-slate-400">({PAYMENT_LABELS[w.method] || w.method})</span></span>
                      <span className="text-emerald-700 whitespace-nowrap">{formatAmount(w.amount)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1 mt-4">Fournisseurs — mouvements de la période</p>
            <Row label="Paiements fournisseurs décaissés" value={formatAmount(data.suppliers.payments_period)} negative badge={`${data.suppliers.payments_count ?? 0}`} />
            {Object.entries(data.suppliers.payments_by_method || {}).map(([m, v]) => (
              <Row key={m} indent label={PAYMENT_LABELS[m] || m} value={formatAmount(v)} negative />
            ))}
            <Row label="Avoirs fournisseurs obtenus" value={formatAmount(data.suppliers.credits_period)} badge={`${data.suppliers.credits_count}`} />
            <Row label="Dettes abandonnées par les fournisseurs" value={formatAmount(data.suppliers.write_offs_period)} badge={`${data.suppliers.write_offs_count ?? 0}`} />
            {((data.suppliers.credits_items?.length || 0) + (data.suppliers.write_offs_items?.length || 0)) > 0 && (
              <details className="mt-1" data-testid="supplier-moves-details">
                <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-700">Détail avoirs / abandons fournisseurs</summary>
                <ul className="mt-1 space-y-1">
                  {[...(data.suppliers.credits_items || []).map((w) => ({ ...w, kind: 'Avoir' })), ...(data.suppliers.write_offs_items || []).map((w) => ({ ...w, kind: 'Abandon' }))].map((w, i) => (
                    <li key={w.debt_id + i} className="flex justify-between gap-2 text-xs text-slate-600">
                      <span className="truncate">{new Date(w.date).toLocaleDateString('fr-FR')} · {w.kind} · {w.supplier_name}{w.reason ? ` — ${w.reason}` : ''} <span className="text-slate-400">({w.recorded_by})</span></span>
                      <span className="text-emerald-700 whitespace-nowrap">{formatAmount(w.amount)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1 mt-4">Dépenses décaissées</p>
            <Row label="Dépenses courantes payées" value={formatAmount(data.expenses?.total)} negative badge={`${data.expenses?.count ?? 0}`} />
            {Object.entries(data.expenses?.by_method || {}).map(([m, v]) => (
              <Row key={`exp-${m}`} indent label={PAYMENT_LABELS[m] || m} value={formatAmount(v)} negative />
            ))}
            <Row label="Flux net de trésorerie" value={formatAmount(data.net_cash_flow)} bold />
            <p className="text-[11px] text-slate-400 mt-3">
              Période : {data.start_date} → {data.end_date} · Chaque rabais, retour, casse et abandon de créance est tracé individuellement (historique des rabais, retours, mouvements de stock, historique des dettes).
            </p>
          </div>
        </div>
      )}
    </div>
  );
};
