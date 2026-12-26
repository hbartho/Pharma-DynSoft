import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Pencil, Trash2, Phone, Users } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../services/api';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { apiError, formatGNF } from './common';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const EMPTY = { name: '', code: '', phone: '', email: '', address: '', contact_name: '', notes: '', insurer_id: '' };

// Onglet générique : Assureurs (kind=insurers) ou Entreprises (kind=employers)
export const PartyTab = ({ kind, canEdit, canDelete }) => {
  const qc = useQueryClient();
  const isInsurer = kind === 'insurers';
  const label = isInsurer ? 'assureur' : 'entreprise';
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);

  const { data: rows = [], isLoading } = useQuery({ queryKey: ['insurance', kind], queryFn: async () => (await api.get(`/insurance/${kind}?include_inactive=true`)).data });
  const { data: insurers = [] } = useQuery({ queryKey: ['insurance', 'insurers'], queryFn: async () => (await api.get('/insurance/insurers?include_inactive=true')).data, enabled: !isInsurer });

  const invalidate = () => qc.invalidateQueries({ queryKey: ['insurance'] });
  const save = useMutation({
    mutationFn: (payload) => (editing ? api.put(`/insurance/${kind}/${editing.id}`, payload) : api.post(`/insurance/${kind}`, payload)),
    onSuccess: () => { invalidate(); setOpen(false); toast.success(editing ? 'Modifications enregistrées' : `Nouvel ${label} ajouté`); },
    onError: (e) => toast.error(apiError(e, 'Erreur lors de l’enregistrement')),
  });
  const remove = useMutation({
    mutationFn: (id) => api.delete(`/insurance/${kind}/${id}`),
    onSuccess: (r) => { invalidate(); toast.success(r.data?.message || 'Supprimé'); },
    onError: (e) => toast.error(apiError(e, 'Suppression impossible')),
  });

  const openNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const openEdit = (r) => { setEditing(r); setForm({ ...EMPTY, ...r, insurer_id: r.insurer_id || '' }); setOpen(true); };
  const submit = (e) => {
    e.preventDefault();
    if (!form.name.trim()) return toast.error('Le nom est obligatoire');
    const payload = { name: form.name.trim(), phone: form.phone || null, email: form.email || null, address: form.address || null, contact_name: form.contact_name || null, notes: form.notes || null, is_active: editing ? editing.is_active : true };
    if (isInsurer) payload.code = form.code || null; else payload.insurer_id = form.insurer_id || null;
    save.mutate(payload);
  };

  return (
    <div className="space-y-4" data-testid={`${kind}-tab`}>
      <div className="flex justify-end">
        {canEdit && (
          <Button onClick={openNew} className="bg-teal-700 hover:bg-teal-800" data-testid={`add-${kind}-button`}>
            <Plus className="w-4 h-4 mr-2" /> {isInsurer ? 'Nouvel assureur' : 'Nouvelle entreprise'}
          </Button>
        )}
      </div>
      <div className="bg-white rounded-xl border shadow-sm overflow-x-auto">
        <ResponsiveTable className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="text-left px-4 py-3 font-medium">Nom</th>
              <th className="text-left px-4 py-3 font-medium hidden md:table-cell">{isInsurer ? 'Code' : 'Assureur'}</th>
              <th className="text-left px-4 py-3 font-medium hidden md:table-cell">Contact</th>
              <th className="text-right px-4 py-3 font-medium">Assurés</th>
              {isInsurer && <th className="text-right px-4 py-3 font-medium">Solde dû</th>}
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y">
            {isLoading ? (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Chargement…</td></tr>
            ) : rows.length === 0 ? (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Aucun {label} enregistré</td></tr>
            ) : rows.map((r) => (
              <tr key={r.id} className={`hover:bg-slate-50 ${r.is_active ? '' : 'opacity-50'}`} data-testid={`${kind}-row-${r.id}`}>
                <td className="px-4 py-3">
                  <p className="font-medium text-slate-900">{r.name} {!r.is_active && <span className="text-xs text-slate-500">(inactif)</span>}</p>
                  {r.address && <p className="text-xs text-slate-500">{r.address}</p>}
                </td>
                <td className="px-4 py-3 hidden md:table-cell text-slate-600">{isInsurer ? (r.code || '—') : (r.insurer_name || '—')}</td>
                <td className="px-4 py-3 hidden md:table-cell text-slate-600">
                  {r.contact_name && <p>{r.contact_name}</p>}
                  {r.phone && <p className="text-xs inline-flex items-center gap-1"><Phone className="w-3 h-3" />{r.phone}</p>}
                </td>
                <td className="px-4 py-3 text-right"><span className="inline-flex items-center gap-1 text-slate-700"><Users className="w-3.5 h-3.5" />{r.members_count}</span></td>
                {isInsurer && <td className={`px-4 py-3 text-right font-semibold ${r.outstanding_amount > 0 ? 'text-amber-700' : 'text-slate-500'}`}>{formatGNF(r.outstanding_amount)}</td>}
                <td className="px-4 py-3 text-right whitespace-nowrap">
                  {canEdit && <Button variant="ghost" size="sm" onClick={() => openEdit(r)} data-testid={`edit-${kind}-${r.id}`}><Pencil className="w-4 h-4" /></Button>}
                  {canDelete && <Button variant="ghost" size="sm" className="text-red-600" onClick={() => window.confirm(`Supprimer ${r.name} ?`) && remove.mutate(r.id)} data-testid={`delete-${kind}-${r.id}`}><Trash2 className="w-4 h-4" /></Button>}
                </td>
              </tr>
            ))}
          </tbody>
        </ResponsiveTable>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader><DialogTitle>{editing ? 'Modifier' : 'Ajouter'} {isInsurer ? 'un assureur' : 'une entreprise'}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-4" data-testid={`${kind}-form`}>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="sm:col-span-2">
                <Label>Nom *</Label>
                <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required data-testid={`${kind}-name-input`} />
              </div>
              {isInsurer ? (
                <div><Label>Code</Label><Input value={form.code || ''} onChange={(e) => setForm({ ...form, code: e.target.value })} placeholder="ex. NSIA" /></div>
              ) : (
                <div>
                  <Label>Assureur par défaut</Label>
                  <Select value={form.insurer_id || 'none'} onValueChange={(v) => setForm({ ...form, insurer_id: v === 'none' ? '' : v })}>
                    <SelectTrigger data-testid="employer-insurer-select"><SelectValue placeholder="Aucun" /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">Aucun</SelectItem>
                      {insurers.map((i) => <SelectItem key={i.id} value={i.id}>{i.name}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
              )}
              <div><Label>Personne de contact</Label><Input value={form.contact_name || ''} onChange={(e) => setForm({ ...form, contact_name: e.target.value })} /></div>
              <div><Label>Téléphone</Label><Input value={form.phone || ''} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
              <div><Label>Email</Label><Input type="email" value={form.email || ''} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
              <div className="sm:col-span-2"><Label>Adresse</Label><Input value={form.address || ''} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
              <div className="sm:col-span-2"><Label>Notes</Label><Textarea rows={2} value={form.notes || ''} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Annuler</Button>
              <Button type="submit" className="bg-teal-700 hover:bg-teal-800" disabled={save.isPending} data-testid={`${kind}-submit-button`}>Enregistrer</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};
