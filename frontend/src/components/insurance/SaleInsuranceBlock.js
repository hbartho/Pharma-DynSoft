import React, { useEffect, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ShieldCheck, AlertTriangle } from 'lucide-react';
import api from '../../services/api';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { RELATIONSHIPS } from './common';

// Aperçu de la prise en charge (le backend recalcule et fait foi)
export const previewCoverage = (member, rate, cart, products, total) => {
  let gross = 0;
  let eligible = 0;
  for (const it of cart) {
    const line = it.price * it.quantity - (it.discount_amount || 0);
    gross += line;
    const p = products.find((x) => x.id === it.product_id);
    if (!p?.non_refundable) eligible += line;
  }
  const ratio = gross > 0 ? total / gross : 0;
  const base = Math.min(Math.round(eligible * ratio), total);
  let covered = Math.round((base * (parseFloat(rate) || 0)) / 100);
  let ceilingApplied = false;
  if (member?.remaining_ceiling !== null && member?.remaining_ceiling !== undefined && covered > member.remaining_ceiling) {
    covered = Math.round(member.remaining_ceiling);
    ceilingApplied = true;
  }
  return { base, covered, patient: Math.max(0, total - covered), ceilingApplied, nonRefundable: Math.round(gross - eligible) };
};

export const SaleInsuranceBlock = ({ customerId, cart, products, total, value, onChange, formatAmount, disabled }) => {
  const { data: member, isLoading } = useQuery({
    queryKey: ['insurance', 'member-by-customer', customerId],
    queryFn: async () => {
      try { return (await api.get(`/insurance/members/by-customer/${customerId}`)).data; } catch (e) { if (e.response?.status === 404) return null; throw e; }
    },
    enabled: !!customerId && customerId !== 'none',
  });

  useEffect(() => {
    if (member && value.member?.id !== member.id) {
      onChange({ enabled: member.is_valid, dependent_id: '', rate: String(member.coverage_rate), member });
    } else if (!member && value.member) {
      onChange({ enabled: false, dependent_id: '', rate: '', member: null });
    }
  }, [member]); // eslint-disable-line react-hooks/exhaustive-deps

  const preview = useMemo(() => (member && value.enabled ? previewCoverage(member, value.rate, cart, products, total) : null), [member, value.enabled, value.rate, cart, products, total]);

  if (!customerId || customerId === 'none' || isLoading || !member) return null;

  return (
    <div className="rounded-lg border border-teal-200 bg-teal-50/60 p-3 space-y-3" data-testid="sale-insurance-block">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 text-teal-900">
          <ShieldCheck className="w-4 h-4" />
          <div className="text-sm">
            <span className="font-semibold">Client assuré</span> · {member.insurer_name} · carte <span className="font-mono">{member.card_number}</span>
            {member.employer_name && <span className="text-teal-700"> · {member.employer_name}</span>}
          </div>
        </div>
        <label className="inline-flex items-center gap-2 text-sm cursor-pointer select-none whitespace-nowrap">
          <input type="checkbox" className="h-4 w-4 accent-teal-700" checked={!!value.enabled} disabled={disabled || !member.is_valid}
            onChange={(e) => onChange({ ...value, enabled: e.target.checked, member })} data-testid="sale-insurance-toggle" />
          <span className={`font-semibold ${value.enabled ? 'text-teal-800' : 'text-slate-500'}`} data-testid="sale-insurance-toggle-label">{value.enabled ? 'Active' : 'Inactive'}</span>
        </label>
      </div>
      {!member.is_valid && <p className="text-xs text-red-600 inline-flex items-center gap-1"><AlertTriangle className="w-3.5 h-3.5" /> Carte inactive ou expirée : vente sans prise en charge.</p>}
      {(() => {
        if (member.ceiling_amount == null || !(member.ceiling_amount > 0)) return null;
        const used = Number(member.used_in_period || 0);
        const projected = used + (value.enabled && preview ? Number(preview.covered || 0) : 0);
        const pct = Math.round((used / member.ceiling_amount) * 100);
        const projectedPct = Math.round((projected / member.ceiling_amount) * 100);
        if (projectedPct < 80) return null;
        const exhausted = projected >= member.ceiling_amount;
        const periodLabel = member.ceiling_period === 'month' ? 'du mois' : member.ceiling_period === 'year' ? 'de l’année' : '';
        return (
          <div className={`rounded-md border px-3 py-2 text-xs flex items-start gap-2 ${exhausted ? 'bg-red-50 border-red-200 text-red-800' : 'bg-amber-50 border-amber-200 text-amber-800'}`} data-testid="sale-insurance-ceiling-alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">{exhausted ? `Plafond ${periodLabel} atteint` : `Plafond ${periodLabel} bientôt atteint`} : {pct}% consommé ({formatAmount(used)} / {formatAmount(member.ceiling_amount)})</p>
              <p>{value.enabled && preview ? <>Après cette vente : <b>{projectedPct}%</b>{exhausted ? ' — la part assurance est limitée au reste disponible, le client paie le surplus.' : '.'}</> : <>Reste disponible : <b>{formatAmount(member.remaining_ceiling)}</b>.</>}</p>
            </div>
          </div>
        );
      })()}
      {value.enabled && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <Label className="text-xs">Bénéficiaire</Label>
              <Select value={value.dependent_id || 'self'} onValueChange={(v) => onChange({ ...value, dependent_id: v === 'self' ? '' : v, member })}>
                <SelectTrigger className="bg-white" data-testid="sale-insurance-beneficiary" tabIndex={-1}><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="self">{member.customer_name} (assuré)</SelectItem>
                  {member.dependents.map((d) => <SelectItem key={d.id} value={d.id}>{d.name} · {RELATIONSHIPS.find((r) => r.value === d.relationship_type)?.label || d.relationship_type}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label className="text-xs">Taux (%)</Label>
              <Input type="number" className="bg-slate-100 text-slate-700 font-semibold cursor-not-allowed" value={member.coverage_rate} readOnly disabled tabIndex={-1}
                title="Taux fixé sur la carte de l'assuré" data-testid="sale-insurance-rate" />
            </div>
          </div>
          {preview && (
            <div className="text-sm space-y-1 rounded-md bg-white/80 p-2.5" data-testid="sale-insurance-preview">
              {preview.nonRefundable > 0 && <div className="flex justify-between text-slate-500"><span>Produits non remboursables</span><span>{formatAmount(preview.nonRefundable)}</span></div>}
              <div className="flex justify-between text-slate-700"><span>Base remboursable</span><span>{formatAmount(preview.base)}</span></div>
              <div className="flex justify-between font-semibold text-teal-800"><span>Part assurance ({value.rate || 0}%)</span><span data-testid="sale-insurance-covered">{formatAmount(preview.covered)}</span></div>
              <div className="flex justify-between font-bold text-slate-900 border-t pt-1"><span>Reste à payer par le client</span><span data-testid="sale-insurance-patient">{formatAmount(preview.patient)}</span></div>
              {member.ceiling_amount != null && (
                <p className={`text-xs ${preview.ceilingApplied ? 'text-amber-700 font-medium' : 'text-slate-500'}`}>
                  Plafond {member.ceiling_period === 'month' ? 'mensuel' : member.ceiling_period === 'year' ? 'annuel' : ''} restant : {formatAmount(member.remaining_ceiling)}{preview.ceilingApplied ? ' — plafond atteint, part assurance limitée' : ''}
                </p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
};
