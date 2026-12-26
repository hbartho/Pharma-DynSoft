import React, { useState } from 'react';
import { ShieldCheck, Building2, CreditCard } from 'lucide-react';
import Layout from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { PartyTab } from '../components/insurance/PartyTab';
import { MembersTab } from '../components/insurance/MembersTab';

const TABS = [
  { key: 'members', label: 'Assurés & ayants droit', icon: CreditCard },
  { key: 'employers', label: 'Entreprises', icon: Building2 },
  { key: 'insurers', label: 'Assureurs', icon: ShieldCheck },
];

export default function Insurance() {
  const { user } = useAuth();
  const [tab, setTab] = useState('members');
  const canEdit = ['admin', 'pharmacien'].includes(user?.role);
  const canDelete = user?.role === 'admin';

  return (
    <Layout>
      <div className="sm:p-6 space-y-6" data-testid="insurance-page">
        <div>
          <h1 className="text-2xl font-bold text-slate-800" style={{ fontFamily: 'Manrope, sans-serif' }}>Clients assurés</h1>
          <p className="text-slate-500 text-sm mt-1">Cartes d’assuré, ayants droit, entreprises et sociétés d’assurance</p>
        </div>
        <div className="flex gap-2 border-b overflow-x-auto">
          {TABS.map((t) => (
            <button key={t.key} type="button" onClick={() => setTab(t.key)} data-testid={`insurance-tab-${t.key}`}
              className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors ${tab === t.key ? 'border-teal-700 text-teal-800' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>
              <t.icon className="w-4 h-4" /> {t.label}
            </button>
          ))}
        </div>
        {tab === 'members' && <MembersTab canEdit={canEdit} canDelete={canDelete} />}
        {tab === 'employers' && <PartyTab kind="employers" canEdit={canEdit} canDelete={canDelete} />}
        {tab === 'insurers' && <PartyTab kind="insurers" canEdit={canEdit} canDelete={canDelete} />}
      </div>
    </Layout>
  );
}
