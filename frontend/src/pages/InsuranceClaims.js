import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Clock, FileText, CheckCircle2, Ban, Receipt, AlertTriangle } from 'lucide-react';
import Layout from '../components/Layout';
import api from '../services/api';
import { ClaimsTab } from '../components/insurance/ClaimsTab';
import { StatementsTab } from '../components/insurance/StatementsTab';
import { formatGNF } from '../components/insurance/common';
import { CreditsPanel } from '../components/insurance/CreditsPanel';

const Stat = ({ icon: Icon, label, value, tone, testId }) => (
  <div className="bg-white rounded-xl p-4 border shadow-sm">
    <div className="flex items-center gap-3">
      <div className={`p-2 rounded-lg ${tone.bg}`}><Icon className={`w-5 h-5 ${tone.fg}`} /></div>
      <div><p className="text-sm text-slate-500">{label}</p><p className="text-xl font-bold text-slate-800" data-testid={testId}>{value}</p></div>
    </div>
  </div>
);

export default function InsuranceClaims() {
  const [tab, setTab] = useState('claims');
  const { data: summary } = useQuery({ queryKey: ['insurance', 'summary'], queryFn: async () => (await api.get('/insurance/summary')).data });
  const { data: insurers = [] } = useQuery({ queryKey: ['insurance', 'insurers'], queryFn: async () => (await api.get('/insurance/insurers')).data });

  return (
    <Layout>
      <div className="sm:p-6 space-y-6" data-testid="insurance-claims-page">
        <div>
          <h1 className="text-2xl font-bold text-slate-800" style={{ fontFamily: 'Manrope, sans-serif' }}>Soldes assureurs</h1>
          <p className="text-slate-500 text-sm mt-1">Créances sur les ventes aux assurés, bordereaux et règlements des sociétés d’assurance</p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
          <Stat icon={Clock} label="En attente de bordereau" value={formatGNF(summary?.pending)} tone={{ bg: 'bg-amber-100', fg: 'text-amber-600' }} testId="summary-pending" />
          <Stat icon={FileText} label="Facturé, non réglé" value={formatGNF(summary?.submitted)} tone={{ bg: 'bg-blue-100', fg: 'text-blue-600' }} testId="summary-submitted" />
          <Stat icon={CheckCircle2} label="Réglé par les assureurs" value={formatGNF(summary?.paid)} tone={{ bg: 'bg-emerald-100', fg: 'text-emerald-600' }} testId="summary-paid" />
          <Stat icon={Ban} label="Rejeté" value={formatGNF(summary?.rejected)} tone={{ bg: 'bg-red-100', fg: 'text-red-600' }} testId="summary-rejected" />
        </div>
        {summary?.overdue_count > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 bg-red-50 border border-red-200 rounded-lg px-4 py-3" data-testid="insurance-overdue-alert">
            <p className="text-sm text-red-800 flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 shrink-0" />
              <span><b>{summary.overdue_count} bordereau{summary.overdue_count > 1 ? 'x' : ''}</b> envoyé{summary.overdue_count > 1 ? 's' : ''} sans règlement depuis plus de {summary.overdue_days} jours — reste dû <b>{formatGNF(summary.overdue_amount)}</b>. Pensez à relancer {summary.overdue_count > 1 ? 'les assureurs' : "l'assureur"}.</span>
            </p>
            <button type="button" onClick={() => setTab('statements')} className="text-sm font-semibold text-red-800 underline underline-offset-2" data-testid="insurance-overdue-link">Voir les bordereaux</button>
          </div>
        )}
        {summary?.credits_pending > 0 && (
          <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-4 py-2" data-testid="summary-credits-pending">
            Avoirs dus aux assureurs (retours sur ventes déjà réglées) : <b>{formatGNF(summary.credits_pending)}</b> — déduits automatiquement du prochain bordereau, ou remboursables directement ci-dessous.
          </p>
        )}
        <CreditsPanel insurers={insurers} />
        {insurers.some((i) => i.outstanding_amount > 0) && (
          <div className="bg-white rounded-xl border shadow-sm p-4" data-testid="insurer-balances">
            <p className="text-sm font-semibold text-slate-800 mb-2">Solde dû par assureur</p>
            <div className="flex flex-wrap gap-2">
              {insurers.filter((i) => i.outstanding_amount > 0).map((i) => (
                <span key={i.id} className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm"><span className="font-medium">{i.name}</span><span className="text-amber-700 font-semibold">{formatGNF(i.outstanding_amount)}</span></span>
              ))}
            </div>
          </div>
        )}
        <div className="flex gap-2 border-b overflow-x-auto">
          {[['claims', 'Créances', Receipt], ['statements', 'Bordereaux & règlements', FileText]].map(([k, l, Icon]) => (
            <button key={k} type="button" onClick={() => setTab(k)} data-testid={`claims-tab-${k}`}
              className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors ${tab === k ? 'border-teal-700 text-teal-800' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>
              <Icon className="w-4 h-4" /> {l}
            </button>
          ))}
        </div>
        {tab === 'claims' ? <ClaimsTab insurers={insurers} /> : <StatementsTab insurers={insurers} />}
      </div>
    </Layout>
  );
}
