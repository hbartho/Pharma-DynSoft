import React, { useState } from 'react';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Ban, Loader2, Pencil, Plus, Receipt, Search } from 'lucide-react';
import { toast } from 'sonner';
import api from '../services/api';
import Layout from '../components/Layout';
import { useConfirm } from '../components/ConfirmDialog';
import { useSettings } from '../contexts/SettingsContext';
import { usePaymentMethods } from '../hooks/usePaymentMethods';
import { getAppTimezone, formatDateTimeTz } from '../services/dateService';
import { todayInTz } from '../utils/timezoneUtils';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const OUTSIDE = 'outside'; // espèces qui ne viennent pas d'une caisse ouverte
const NOT_A_PAYMENT = ['credit', 'debt', 'mixed', 'insurance'];
const day = (iso) => iso.split('-').reverse().join('/');
const errorText = (e, fallback) => (typeof e.response?.data?.detail === 'string' ? e.response.data.detail : fallback);

const ExpenseDialog = ({ expense, categories, methods, today, formatAmount, onClose, onSaved }) => {
  const locked = !!expense?.register_closed; // caisse clôturée : montant et paiement figés
  const [form, setForm] = useState({
    expense_date: expense?.expense_date || today,
    category: expense?.category || '',
    amount: expense ? String(expense.amount) : '',
    payment_method: expense?.payment_method || 'cash',
    register: expense ? expense.shift_id || OUTSIDE : null, // null : choix proposé une fois les caisses connues
    description: expense?.description || '',
    beneficiary: expense?.beneficiary || '',
    reference: expense?.reference || '',
  });
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));

  const { data: registers, isError: registersFailed } = useQuery({
    queryKey: ['expense-registers'],
    queryFn: async () => (await api.get('/expenses/registers')).data,
    staleTime: 0,
  });
  const suggested = registers?.find((r) => r.is_mine) || (registers?.length === 1 ? registers[0] : null);
  const isCash = form.payment_method === 'cash';
  const severalUnknown = form.register === null && registers?.length > 1 && !suggested;
  const register = form.register ?? (registers && !severalUnknown ? suggested?.shift_id || OUTSIDE : '');

  const save = useMutation({
    mutationFn: async (body) => (expense ? api.put(`/expenses/${expense.id}`, body) : api.post('/expenses', body)),
    onSuccess: () => {
      toast.success(expense ? 'Dépense modifiée' : 'Dépense enregistrée');
      onSaved();
    },
    onError: (e) => { if (!e.relayPending) toast.error(errorText(e, "La dépense n'a pas été enregistrée")); },
  });

  const submit = (e) => {
    e.preventDefault();
    const amount = parseFloat(form.amount);
    if (!form.category) return toast.error('Choisissez une catégorie');
    if (!(amount > 0)) return toast.error('Entrez un montant supérieur à 0');
    if (form.category === 'other' && !form.description.trim()) return toast.error("Précisez de quelle dépense il s'agit");
    if (isCash && !register) return toast.error("Indiquez d'où viennent les espèces");
    return save.mutate({
      expense_date: form.expense_date,
      category: form.category,
      amount,
      payment_method: form.payment_method,
      shift_id: isCash && register !== OUTSIDE ? register : null,
      description: form.description,
      beneficiary: form.beneficiary,
      reference: form.reference,
    });
  };

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto" data-testid="expense-dialog">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>{expense ? 'Modifier la dépense' : 'Nouvelle dépense'}</DialogTitle>
          <DialogDescription>
            {locked
              ? 'La caisse qui a payé cette dépense est clôturée : le montant et le paiement ne changent plus.'
              : "N'enregistrez pas ici les achats de marchandises : ils sont déjà comptés dans Solde Fournisseurs."}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <div>
            <Label htmlFor="expense-category">Catégorie *</Label>
            <Select value={form.category} onValueChange={set('category')}>
              <SelectTrigger id="expense-category" className="mt-1" data-testid="expense-category"><SelectValue placeholder="Électricité, loyer, internet…" /></SelectTrigger>
              <SelectContent>
                {expense?.category === 'salaries' && <SelectItem value="salaries">{expense.category_label}</SelectItem>}
                {categories.map((c) => <SelectItem key={c.code} value={c.code}>{c.label}</SelectItem>)}
              </SelectContent>
            </Select>
            <p className="text-xs text-slate-500 mt-1" data-testid="expense-payroll-hint">{"Salaires, primes et avances : à saisir dans « Gestion de paie », ils s'ajoutent ici tout seuls."}</p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="expense-amount">Montant *</Label>
              <Input id="expense-amount" type="number" inputMode="decimal" min="0" step="any" className="mt-1" placeholder="0" disabled={locked}
                value={form.amount} onChange={(e) => set('amount')(e.target.value)} data-testid="expense-amount" />
            </div>
            <div>
              <Label htmlFor="expense-date">Date *</Label>
              <Input id="expense-date" type="date" required max={today} className="mt-1"
                value={form.expense_date} onChange={(e) => set('expense_date')(e.target.value)} data-testid="expense-date" />
            </div>
          </div>
          <div>
            <Label htmlFor="expense-method">Payé avec *</Label>
            <Select value={form.payment_method} onValueChange={set('payment_method')} disabled={locked}>
              <SelectTrigger id="expense-method" className="mt-1" data-testid="expense-method"><SelectValue /></SelectTrigger>
              <SelectContent>
                {methods.map((m) => <SelectItem key={m.code} value={m.code}>{m.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          {isCash && !locked && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg">
              <Label htmlFor="expense-register">D'où viennent les espèces ? *</Label>
              {registersFailed ? (
                <p className="text-sm text-red-700 mt-1">Les caisses ouvertes n'ont pas pu être chargées. Fermez cette fenêtre et réessayez.</p>
              ) : !registers ? (
                <p className="text-sm text-slate-500 mt-1">Chargement des caisses ouvertes…</p>
              ) : (
                <Select value={register} onValueChange={(v) => { if (v) set('register')(v); }}>
                  <SelectTrigger id="expense-register" className="mt-1 bg-white" data-testid="expense-register"><SelectValue placeholder="Choisir" /></SelectTrigger>
                  <SelectContent>
                    {registers.map((r) => (
                      <SelectItem key={r.shift_id} value={r.shift_id}>{r.is_mine ? 'Ma caisse' : `Caisse de ${r.name}`} ({formatAmount(r.available)})</SelectItem>
                    ))}
                    <SelectItem value={OUTSIDE}>Hors caisse (coffre, argent personnel…)</SelectItem>
                  </SelectContent>
                </Select>
              )}
              {register && (
                <p className="text-xs text-amber-800 mt-2">
                  {register !== OUTSIDE
                    ? 'Ce montant sera retiré des espèces attendues à la clôture de cette caisse.'
                    : 'Hors caisse : les espèces attendues à la clôture ne changent pas.'}
                </p>
              )}
            </div>
          )}
          <div>
            <Label htmlFor="expense-description">Description {form.category === 'other' && '*'}</Label>
            <Input id="expense-description" maxLength={255} className="mt-1" placeholder="Ex : facture de décembre"
              value={form.description} onChange={(e) => set('description')(e.target.value)} data-testid="expense-description" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <Label htmlFor="expense-beneficiary">Payé à</Label>
              <Input id="expense-beneficiary" maxLength={255} className="mt-1" placeholder="Ex : EDG, propriétaire, employé"
                value={form.beneficiary} onChange={(e) => set('beneficiary')(e.target.value)} data-testid="expense-beneficiary" />
            </div>
            <div>
              <Label htmlFor="expense-reference">N° de facture ou de reçu</Label>
              <Input id="expense-reference" maxLength={100} className="mt-1"
                value={form.reference} onChange={(e) => set('reference')(e.target.value)} data-testid="expense-reference" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onClose}>Fermer</Button>
            <Button type="submit" className="bg-teal-700 hover:bg-teal-800" disabled={save.isPending} data-testid="expense-save">
              {save.isPending && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Enregistrer
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};

export default function Expenses() {
  const { formatAmount } = useSettings();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const today = todayInTz(getAppTimezone());
  const [range, setRange] = useState({ start: `${today.slice(0, 8)}01`, end: today });
  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState(null); // null : fermé, {} : nouvelle dépense

  const { data, error, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage, refetch } = useInfiniteQuery({
    queryKey: ['expenses', range, category, search],
    queryFn: async ({ pageParam }) => (await api.get('/expenses', {
      params: {
        page: pageParam, start_date: range.start || undefined, end_date: range.end || undefined,
        category: category === 'all' ? undefined : category, search: search || undefined,
      },
    })).data,
    initialPageParam: 1,
    getNextPageParam: (last) => (last.has_next ? last.page + 1 : undefined),
    placeholderData: (previous) => previous,
  });
  const { data: allMethods = [] } = usePaymentMethods(false);

  const first = data?.pages[0];
  const items = data?.pages.flatMap((p) => p.items) || [];
  const stats = first?.stats;
  const categories = first?.categories || [];

  const known = allMethods.filter((m) => !NOT_A_PAYMENT.includes(m.code));
  const withDefaults = [
    ...(known.some((m) => m.code === 'cash') ? [] : [{ code: 'cash', name: 'Espèces' }]),
    ...known,
    ...(known.some((m) => m.code === 'transfer') ? [] : [{ code: 'transfer', name: 'Virement bancaire' }]),
  ];
  const methodName = (code) => withDefaults.find((m) => m.code === code)?.name || code;
  const choices = withDefaults.filter((m) => m.is_active !== false || m.code === 'cash' || m.code === editing?.payment_method);

  const refresh = () => {
    ['expenses', 'expense-registers', 'accounting-summary'].forEach((key) => queryClient.invalidateQueries({ queryKey: [key] }));
  };

  const cancel = useMutation({
    mutationFn: (id) => api.post(`/expenses/${id}/cancel`),
    onSuccess: () => { toast.success('Dépense annulée'); refresh(); },
    onError: (e) => { if (!e.relayPending) toast.error(errorText(e, "La dépense n'a pas été annulée")); },
  });

  const askCancel = async (e) => {
    const effect = !e.shift_id ? ''
      : e.register_closed ? ' La caisse déjà clôturée ne sera pas recalculée.'
        : ' Remettez les espèces dans la caisse : elles y seront de nouveau attendues.';
    const ok = await confirm({
      title: 'Annuler cette dépense ?',
      description: `${e.category_label}, ${formatAmount(e.amount)} du ${day(e.expense_date)}. Elle restera visible mais ne comptera plus dans la comptabilité.${effect}`,
      confirmLabel: 'Annuler la dépense', cancelLabel: 'Garder', destructive: true,
    });
    if (ok) cancel.mutate(e.id);
  };

  return (
    <Layout>
      <div className="space-y-6" data-testid="expenses-page">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl sm:text-4xl font-bold text-slate-900 mb-2" style={{ fontFamily: 'Manrope, sans-serif' }}>Dépenses</h1>
            <p className="text-slate-600">Électricité, internet, loyer… hors achats de marchandises. Les salaires viennent de « Gestion de paie ».</p>
          </div>
          <Button onClick={() => setEditing({})} disabled={!first} className="bg-teal-700 hover:bg-teal-800 rounded-full w-full sm:w-auto" data-testid="new-expense-button">
            <Plus className="w-4 h-4 mr-2" />Nouvelle dépense
          </Button>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 p-4 bg-white rounded-xl border border-slate-200">
          <div className="min-w-0">
            <Label htmlFor="exp-start" className="text-xs">Du</Label>
            <Input id="exp-start" type="date" value={range.start} max={today} className="px-2 sm:px-3" onChange={(e) => setRange({ ...range, start: e.target.value })} data-testid="expenses-start" />
          </div>
          <div className="min-w-0">
            <Label htmlFor="exp-end" className="text-xs">Au</Label>
            <Input id="exp-end" type="date" value={range.end} max={today} className="px-2 sm:px-3" onChange={(e) => setRange({ ...range, end: e.target.value })} data-testid="expenses-end" />
          </div>
          <div className="col-span-2 lg:col-span-1 min-w-0">
            <Label htmlFor="exp-category" className="text-xs">Catégorie</Label>
            <Select value={category} onValueChange={setCategory}>
              <SelectTrigger id="exp-category" data-testid="expenses-category-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Toutes les catégories</SelectItem>
                {categories.map((c) => <SelectItem key={c.code} value={c.code}>{c.label}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div className="col-span-2 lg:col-span-1 min-w-0">
            <Label htmlFor="exp-search" className="text-xs">Rechercher</Label>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <Input id="exp-search" value={search} maxLength={100} className="pl-9" placeholder="Description, payé à, n°" onChange={(e) => setSearch(e.target.value)} data-testid="expenses-search" />
            </div>
          </div>
        </div>

        {error && !data ? (
          <div className="flex flex-wrap items-center gap-3 p-6 bg-white rounded-xl border text-sm text-red-700" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorText(error, 'Les dépenses ne sont pas chargées : le serveur ne répond pas.')}</span>
            <Button variant="outline" size="sm" onClick={() => refetch()}>Réessayer</Button>
          </div>
        ) : isLoading || !stats ? (
          <div className="flex justify-center py-12"><Loader2 className="w-8 h-8 animate-spin text-teal-600" /></div>
        ) : (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <div className="bg-white rounded-xl p-5 border border-slate-200">
                <p className="text-sm text-slate-500">Total de la période ({stats.count})</p>
                <p className="text-2xl font-bold text-slate-900 mt-1" data-testid="expenses-total">{formatAmount(stats.total)}</p>
                <p className="text-sm text-slate-500 mt-3">dont pris dans les caisses : <span className="font-medium text-slate-700">{formatAmount(stats.from_registers)}</span></p>
              </div>
              <div className="lg:col-span-2 bg-white rounded-xl p-5 border border-slate-200" data-testid="expenses-by-category">
                <p className="text-sm text-slate-500 mb-2">Par catégorie</p>
                {stats.by_category.length === 0 && <p className="text-sm text-slate-400">Aucune dépense sur cette période</p>}
                <div className="space-y-2">
                  {stats.by_category.map((c) => (
                    <div key={c.category}>
                      <div className="flex justify-between gap-3 text-sm">
                        <span className="text-slate-700">{c.label} <span className="text-slate-400">({c.count})</span></span>
                        <span className="font-medium text-slate-900 whitespace-nowrap">{formatAmount(c.amount)}</span>
                      </div>
                      <div className="h-1.5 bg-slate-100 rounded-full mt-1"><div className="h-full bg-teal-600 rounded-full" style={{ width: `${(c.amount / stats.total) * 100}%` }} /></div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
              {items.length === 0 ? (
                <div className="p-8 text-center text-slate-500"><Receipt className="w-12 h-12 mx-auto text-slate-300 mb-3" /><p>Aucune dépense à afficher</p></div>
              ) : (
                <div className="overflow-x-auto">
                  <ResponsiveTable className="w-full">
                    <thead className="bg-slate-50 border-b">
                      <tr>
                        {['Date', 'Dépense', 'Payé à', 'Paiement'].map((h) => <th key={h} className="text-left py-3 px-4 sm:px-2 xl:px-4 text-xs font-medium text-slate-500 uppercase">{h}</th>)}
                        <th className="text-right py-3 px-4 sm:px-2 xl:px-4 text-xs font-medium text-slate-500 uppercase">Montant</th>
                        <th className="text-right py-3 px-4 sm:px-2 xl:px-4 text-xs font-medium text-slate-500 uppercase">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {items.map((e) => (
                        <tr key={e.id} className={e.cancelled_at ? 'bg-slate-50 text-slate-400' : 'text-slate-700 hover:bg-slate-50'} data-testid={`expense-${e.id}`}>
                          <td className="py-3 px-4 sm:px-2 xl:px-4 text-sm whitespace-nowrap">{day(e.expense_date)}</td>
                          <td className="py-3 px-4 sm:px-2 xl:px-4 text-sm">
                            <p className="font-medium">{e.category_label}</p>
                            {e.description && <p className="text-xs">{e.description}</p>}
                            {e.cancelled_at
                              ? <p className="text-xs font-medium text-red-600">Annulée par {e.cancelled_by} le {formatDateTimeTz(e.cancelled_at)}</p>
                              : <p className="text-xs text-slate-400">Saisie par {e.created_by}</p>}
                          </td>
                          <td className="py-3 px-4 sm:px-2 xl:px-4 text-sm">{e.beneficiary || '-'}{e.reference && <p className="text-xs text-slate-400">N° {e.reference}</p>}</td>
                          <td className="py-3 px-4 sm:px-2 xl:px-4 text-sm">
                            {methodName(e.payment_method)}
                            {e.payment_method === 'cash' && <p className="text-xs text-slate-400">{e.shift_id ? `Caisse de ${e.register_name || 'inconnu'}${e.register_closed ? ' (clôturée)' : ''}` : 'Hors caisse'}</p>}
                          </td>
                          <td className={`py-3 px-4 sm:px-2 xl:px-4 text-right font-semibold whitespace-nowrap ${e.cancelled_at ? 'line-through' : 'text-slate-900'}`}>{formatAmount(e.amount)}</td>
                          <td className="py-3 px-4 sm:px-2 xl:px-4 text-right">
                            {!e.cancelled_at && e.from_payroll && <span className="text-xs text-slate-400">Voir Gestion de paie</span>}
                            {!e.cancelled_at && !e.from_payroll && (
                              <div className="flex justify-end gap-1">
                                <Button variant="ghost" size="sm" title="Modifier" onClick={() => setEditing(e)} data-testid={`edit-${e.id}`}><Pencil className="w-4 h-4 mr-1 sm:mr-0 xl:mr-1" /><span className="sm:sr-only xl:not-sr-only">Modifier</span></Button>
                                <Button variant="ghost" size="sm" className="text-red-600" disabled={cancel.isPending} title="Annuler" onClick={() => askCancel(e)} data-testid={`cancel-${e.id}`}><Ban className="w-4 h-4 mr-1 sm:mr-0 xl:mr-1" /><span className="sm:sr-only xl:not-sr-only">Annuler</span></Button>
                              </div>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </div>
              )}
              {hasNextPage && (
                <div className="p-3 text-center border-t">
                  <Button variant="outline" onClick={() => fetchNextPage()} disabled={isFetchingNextPage} data-testid="expenses-more">Afficher la suite</Button>
                </div>
              )}
            </div>
          </>
        )}
      </div>

      {editing && (
        <ExpenseDialog expense={editing.id ? editing : null} categories={categories} methods={choices} today={today}
          formatAmount={formatAmount} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); refresh(); }} />
      )}
    </Layout>
  );
}
