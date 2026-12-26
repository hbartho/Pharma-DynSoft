import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Pencil, Trash2, Search, CreditCard, UserPlus, X, History } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { apiError, formatGNF, RELATIONSHIPS } from './common';
import { MemberHistoryDialog } from './MemberHistoryDialog';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const EMPTY = { customer_id: '', insurer_id: '', employer_id: '', card_number: '', coverage_rate: '80', ceiling_amount: '', ceiling_period: 'none', valid_from: '', valid_until: '', notes: '' };
const EMPTY_DEP = { name: '', relationship_type: 'enfant', birth_date: '' };

// Sélecteur de client (recherche par nom / téléphone)
const CustomerPicker = ({ value, onChange }) => {
  const [search, setSearch] = useState('');
  const { data } = useQuery({ queryKey: ['customers', 'picker', search], queryFn: async () => (await api.get(`/customers/paginated?limit=8&search=${encodeURIComponent(search)}`)).data, enabled: search.length >= 2 });
  if (value) {
    return (
      <div className="flex items-center justify-between rounded-lg border border-teal-200 bg-teal-50 px-3 py-2" data-testid="member-customer-selected">
        <span className="text-sm font-medium text-teal-900">{value.name} {value.phone && <span className="text-teal-700 font-normal">· {value.phone}</span>}</span>
        <button type="button" onClick={() => onChange(null)} className="text-teal-700 hover:text-teal-900"><X className="w-4 h-4" /></button>
      </div>
    );
  }
  return (
    <div className="relative">
      <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
      <Input className="pl-9" placeholder="Rechercher un client (nom, téléphone)…" value={search} onChange={(e) => setSearch(e.target.value)} data-testid="member-customer-search" />
      {search.length >= 2 && data?.items?.length > 0 && (
        <div className="absolute z-50 mt-1 w-full max-h-48 overflow-y-auto rounded-lg border bg-white shadow-lg">
          {data.items.map((c) => (
            <button key={c.id} type="button" onClick={() => { onChange(c); setSearch(''); }} className="w-full text-left px-3 py-2 hover:bg-slate-50 text-sm" data-testid={`member-customer-option-${c.id}`}>
              <span className="font-medium">{c.name}</span> {c.phone && <span className="text-slate-500">· {c.phone}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

// Liste des ayants droit dans le formulaire (création : en mémoire ; édition : appels API)
const DependentsEditor = ({ dependents, onAdd, onRemove }) => {
  const [dep, setDep] = useState(EMPTY_DEP);
  const add = () => {
    if (!dep.name.trim()) return toast.error('Nom de l’ayant droit obligatoire');
    onAdd({ name: dep.name.trim(), relationship_type: dep.relationship_type, birth_date: dep.birth_date || null });
    setDep(EMPTY_DEP);
  };
  return (
    <div className="rounded-lg border p-3 space-y-2 bg-slate-50" data-testid="dependents-editor">
      <p className="text-sm font-semibold text-slate-800">Ayants droit ({dependents.length})</p>
      {dependents.map((d, i) => (
        <div key={d.id || i} className="flex items-center justify-between text-sm bg-white rounded px-2 py-1.5 border" data-testid={`dependent-row-${d.id || i}`}>
          <span>{d.name} <span className="text-slate-500">· {RELATIONSHIPS.find((r) => r.value === d.relationship_type)?.label || d.relationship_type}{d.birth_date ? ` · né(e) le ${d.birth_date}` : ''}</span></span>
          <button type="button" onClick={() => onRemove(d, i)} className="text-red-600 hover:text-red-800"><Trash2 className="w-4 h-4" /></button>
        </div>
      ))}
      <div className="grid grid-cols-1 sm:grid-cols-[1fr_140px_150px_auto] gap-2 items-end">
        <div><Label className="text-xs">Nom</Label><Input value={dep.name} onChange={(e) => setDep({ ...dep, name: e.target.value })} data-testid="dependent-name-input" /></div>
        <div>
          <Label className="text-xs">Lien</Label>
          <Select value={dep.relationship_type} onValueChange={(v) => setDep({ ...dep, relationship_type: v })}>
            <SelectTrigger data-testid="dependent-relationship-select"><SelectValue /></SelectTrigger>
            <SelectContent>{RELATIONSHIPS.map((r) => <SelectItem key={r.value} value={r.value}>{r.label}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div><Label className="text-xs">Naissance</Label><Input type="date" value={dep.birth_date} onChange={(e) => setDep({ ...dep, birth_date: e.target.value })} /></div>
        <Button type="button" variant="outline" onClick={add} data-testid="add-dependent-button"><UserPlus className="w-4 h-4" /></Button>
      </div>
    </div>
  );
};

export const MembersTab = ({ canEdit, canDelete }) => {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [historyMember, setHistoryMember] = useState(null);
  const [customer, setCustomer] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [newDeps, setNewDeps] = useState([]);

  const { data: members = [], isLoading } = useQuery({ queryKey: ['insurance', 'members', search], queryFn: async () => (await api.get(`/insurance/members?include_inactive=true&search=${encodeURIComponent(search)}`)).data });
  const { data: insurers = [] } = useQuery({ queryKey: ['insurance', 'insurers'], queryFn: async () => (await api.get('/insurance/insurers')).data });
  const { data: employers = [] } = useQuery({ queryKey: ['insurance', 'employers'], queryFn: async () => (await api.get('/insurance/employers')).data });
  const invalidate = () => qc.invalidateQueries({ queryKey: ['insurance'] });

  const save = useMutation({
    mutationFn: (payload) => (editing ? api.put(`/insurance/members/${editing.id}`, payload) : api.post('/insurance/members', payload)),
    onSuccess: () => { invalidate(); setOpen(false); toast.success(editing ? 'Carte mise à jour' : 'Carte d’assuré créée'); },
    onError: (e) => toast.error(apiError(e, 'Erreur lors de l’enregistrement')),
  });
  const remove = useMutation({
    mutationFn: (id) => api.delete(`/insurance/members/${id}`),
    onSuccess: (r) => { invalidate(); toast.success(r.data?.message || 'Supprimé'); },
    onError: (e) => toast.error(apiError(e, 'Suppression impossible')),
  });
  const addDep = useMutation({
    mutationFn: (d) => api.post(`/insurance/members/${editing.id}/dependents`, d),
    onSuccess: (r) => { invalidate(); setEditing((m) => ({ ...m, dependents: [...m.dependents, r.data] })); toast.success('Ayant droit ajouté'); },
    onError: (e) => toast.error(apiError(e, 'Erreur')),
  });
  const delDep = useMutation({
    mutationFn: (id) => api.delete(`/insurance/dependents/${id}`),
    onSuccess: (_r, id) => { invalidate(); setEditing((m) => ({ ...m, dependents: m.dependents.filter((d) => d.id !== id) })); },
    onError: (e) => toast.error(apiError(e, 'Erreur')),
  });

  const openNew = () => { setEditing(null); setCustomer(null); setForm(EMPTY); setNewDeps([]); setOpen(true); };
  const openEdit = (m) => {
    setEditing(m); setCustomer({ id: m.customer_id, name: m.customer_name, phone: m.customer_phone });
    setForm({ ...EMPTY, insurer_id: m.insurer_id, employer_id: m.employer_id || '', card_number: m.card_number, coverage_rate: String(m.coverage_rate), ceiling_amount: m.ceiling_amount ?? '', ceiling_period: m.ceiling_period || 'none', valid_from: m.valid_from || '', valid_until: m.valid_until || '', notes: m.notes || '' });
    setOpen(true);
  };
  const onEmployerChange = (v) => {
    const emp = employers.find((e) => e.id === v);
    setForm({ ...form, employer_id: v === 'none' ? '' : v, insurer_id: form.insurer_id || emp?.insurer_id || '' });
  };
  const submit = (e) => {
    e.preventDefault();
    if (!editing && !customer) return toast.error('Sélectionnez le client assuré');
    if (!form.insurer_id) return toast.error('Sélectionnez l’assureur');
    if (!form.card_number.trim()) return toast.error('Le numéro de carte est obligatoire');
    const rate = parseFloat(form.coverage_rate);
    if (Number.isNaN(rate) || rate < 0 || rate > 100) return toast.error('Taux de prise en charge entre 0 et 100');
    const payload = {
      insurer_id: form.insurer_id, employer_id: form.employer_id || null, card_number: form.card_number.trim(), coverage_rate: rate,
      ceiling_amount: form.ceiling_amount === '' ? null : parseFloat(form.ceiling_amount), ceiling_period: form.ceiling_period === 'none' ? null : form.ceiling_period,
      valid_from: form.valid_from || null, valid_until: form.valid_until || null, notes: form.notes || null,
    };
    if (!editing) { payload.customer_id = customer.id; payload.dependents = newDeps; }
    save.mutate(payload);
  };
  const deps = editing ? editing.dependents : newDeps;

  return (
    <div className="space-y-4" data-testid="members-tab">
      <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <Input className="pl-9" placeholder="Rechercher un assuré (nom, téléphone, n° carte)…" value={search} onChange={(e) => setSearch(e.target.value)} data-testid="members-search-input" />
        </div>
        {canEdit && <Button onClick={openNew} className="bg-teal-700 hover:bg-teal-800" data-testid="add-member-button"><Plus className="w-4 h-4 mr-2" /> Nouvelle carte d’assuré</Button>}
      </div>
      <div className="bg-white rounded-xl border shadow-sm overflow-x-auto">
        <ResponsiveTable className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="text-left px-4 py-3 font-medium">Assuré</th>
              <th className="text-left px-4 py-3 font-medium">Carte</th>
              <th className="text-left px-4 py-3 font-medium hidden md:table-cell">Assureur / Entreprise</th>
              <th className="text-right px-4 py-3 font-medium">Taux</th>
              <th className="text-right px-4 py-3 font-medium hidden lg:table-cell">Plafond restant</th>
              <th className="text-right px-4 py-3 font-medium">Ayants droit</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y">
            {isLoading ? <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">Chargement…</td></tr>
              : members.length === 0 ? <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">Aucun assuré</td></tr>
              : members.map((m) => (
                <tr key={m.id} className={`hover:bg-slate-50 ${m.is_active ? '' : 'opacity-50'}`} data-testid={`member-row-${m.id}`}>
                  <td className="px-4 py-3"><p className="font-medium text-slate-900">{m.customer_name}</p>{m.customer_phone && <p className="text-xs text-slate-500">{m.customer_phone}</p>}</td>
                  <td className="px-4 py-3"><span className="inline-flex items-center gap-1 font-mono text-xs bg-slate-100 px-2 py-0.5 rounded"><CreditCard className="w-3 h-3" />{m.card_number}</span>{!m.is_valid && <p className="text-xs text-red-600 mt-0.5">Carte inactive / expirée</p>}</td>
                  <td className="px-4 py-3 hidden md:table-cell text-slate-600"><p>{m.insurer_name}</p>{m.employer_name && <p className="text-xs text-slate-500">{m.employer_name}</p>}</td>
                  <td className="px-4 py-3 text-right font-semibold text-teal-700">{m.coverage_rate}%</td>
                  <td className="px-4 py-3 text-right hidden lg:table-cell text-slate-700">{m.ceiling_amount ? `${formatGNF(m.remaining_ceiling)} / ${m.ceiling_period === 'month' ? 'mois' : 'an'}` : '—'}</td>
                  <td className="px-4 py-3 text-right">{m.dependents.length}</td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <Button variant="ghost" size="sm" onClick={() => setHistoryMember(m)} title="Historique de la carte" data-testid={`history-member-${m.id}`}><History className="w-4 h-4" /></Button>
                    {canEdit && <Button variant="ghost" size="sm" onClick={() => openEdit(m)} data-testid={`edit-member-${m.id}`}><Pencil className="w-4 h-4" /></Button>}
                    {canDelete && <Button variant="ghost" size="sm" className="text-red-600" onClick={() => window.confirm(`Supprimer la carte de ${m.customer_name} ?`) && remove.mutate(m.id)} data-testid={`delete-member-${m.id}`}><Trash2 className="w-4 h-4" /></Button>}
                  </td>
                </tr>
              ))}
          </tbody>
        </ResponsiveTable>
      </div>

      <MemberHistoryDialog member={historyMember} onClose={() => setHistoryMember(null)} />
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>{editing ? 'Modifier la carte d’assuré' : 'Nouvelle carte d’assuré'}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-4" data-testid="member-form">
            <div><Label>Client assuré *</Label><CustomerPicker value={customer} onChange={editing ? () => {} : setCustomer} /></div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <Label>Entreprise</Label>
                <Select value={form.employer_id || 'none'} onValueChange={onEmployerChange}>
                  <SelectTrigger data-testid="member-employer-select"><SelectValue placeholder="Aucune" /></SelectTrigger>
                  <SelectContent><SelectItem value="none">Aucune / particulier</SelectItem>{employers.map((e) => <SelectItem key={e.id} value={e.id}>{e.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div>
                <Label>Assureur *</Label>
                <Select value={form.insurer_id || ''} onValueChange={(v) => setForm({ ...form, insurer_id: v })}>
                  <SelectTrigger data-testid="member-insurer-select"><SelectValue placeholder="Sélectionner" /></SelectTrigger>
                  <SelectContent>{insurers.map((i) => <SelectItem key={i.id} value={i.id}>{i.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>N° de carte *</Label><Input value={form.card_number} onChange={(e) => setForm({ ...form, card_number: e.target.value })} data-testid="member-card-input" /></div>
              <div><Label>Taux sur la carte (%) *</Label><Input type="number" min="0" max="100" value={form.coverage_rate} onChange={(e) => setForm({ ...form, coverage_rate: e.target.value })} data-testid="member-rate-input" /></div>
              <div><Label>Plafond (GNF)</Label><Input type="number" min="0" placeholder="Aucun" value={form.ceiling_amount} onChange={(e) => setForm({ ...form, ceiling_amount: e.target.value })} data-testid="member-ceiling-input" /></div>
              <div>
                <Label>Période du plafond</Label>
                <Select value={form.ceiling_period} onValueChange={(v) => setForm({ ...form, ceiling_period: v })}>
                  <SelectTrigger data-testid="member-period-select"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="none">Sans période</SelectItem><SelectItem value="month">Par mois</SelectItem><SelectItem value="year">Par an</SelectItem></SelectContent>
                </Select>
              </div>
              <div><Label>Valide du</Label><Input type="date" value={form.valid_from} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} /></div>
              <div><Label>Valide jusqu’au</Label><Input type="date" value={form.valid_until} onChange={(e) => setForm({ ...form, valid_until: e.target.value })} /></div>
              <div className="sm:col-span-2"><Label>Notes</Label><Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            </div>
            <DependentsEditor
              dependents={deps}
              onAdd={(d) => (editing ? addDep.mutate(d) : setNewDeps([...newDeps, d]))}
              onRemove={(d, i) => (editing ? delDep.mutate(d.id) : setNewDeps(newDeps.filter((_, j) => j !== i)))}
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Fermer</Button>
              <Button type="submit" className="bg-teal-700 hover:bg-teal-800" disabled={save.isPending} data-testid="member-submit-button">Enregistrer</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};
