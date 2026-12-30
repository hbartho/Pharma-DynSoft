import React, { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ArrowLeft, Ban, CheckCircle2, ChevronRight, Download, FileSpreadsheet, HandCoins, Loader2, Pencil, Percent, Plus, RotateCcw, Trash2, Wallet } from 'lucide-react';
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

const EVERYONE = 'all';
const OUTSIDE = 'outside'; // espèces qui ne viennent pas d'une caisse ouverte
const NOT_A_PAYMENT = ['credit', 'debt', 'mixed', 'insurance'];
const CARD = 'bg-white rounded-xl p-4 sm:p-5 border border-slate-200';
const TEAL = 'bg-teal-700 hover:bg-teal-800';
const day = (iso) => iso.split('-').reverse().join('/');
const hours = (m) => `${m < 0 ? '-' : ''}${Math.floor(Math.abs(m) / 60)} h ${String(Math.abs(m) % 60).padStart(2, '0')}`;
const BASES = { gross: 'Salaire brut', salary: 'Salaire de base (sans primes)', after: 'Brut moins les lignes au-dessus' };
const FAMILY = ['Célibataire', 'Marié(e)', 'Divorcé(e)', 'Veuf(ve)'];
const percent = (n) => `${String(n).replace('.', ',')} %`;
const errorText = (e, fallback) => (typeof e.response?.data?.detail === 'string' ? e.response.data.detail : fallback);
const failed = (fallback) => (e) => { if (!e.relayPending) toast.error(errorText(e, fallback)); };

const Title = ({ children }) => <h2 className="font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>{children}</h2>;
const Notice = ({ children, ...props }) => (
  <p className="flex gap-2 p-3 text-sm text-amber-900 bg-amber-50 border border-amber-200 rounded-lg" {...props}>
    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" /><span>{children}</span>
  </p>
);
const Row = ({ label, value, strong, sign }) => (
  <div className={`flex justify-between gap-3 text-sm ${strong ? 'font-semibold text-slate-900' : 'text-slate-600'}`}>
    <span className="min-w-0 break-words">{label}</span><span className={`whitespace-nowrap ${sign === '-' ? 'text-red-600' : ''}`}>{sign && `${sign} `}{value}</span>
  </div>
);

const saveFile = (data, type, name) => {
  const url = window.URL.createObjectURL(new Blob([data], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
};

const useContributions = () => useQuery({
  queryKey: ['payroll-contributions'],
  queryFn: async () => (await api.get('/payroll/contributions')).data.items,
  staleTime: 0,
});

const usePayMethods = () => {
  const { data = [] } = usePaymentMethods(false);
  const known = data.filter((m) => !NOT_A_PAYMENT.includes(m.code));
  const all = [
    ...(known.some((m) => m.code === 'cash') ? [] : [{ code: 'cash', name: 'Espèces' }]),
    ...known,
    ...(known.some((m) => m.code === 'transfer') ? [] : [{ code: 'transfer', name: 'Virement bancaire' }]),
  ];
  return { choices: all.filter((m) => m.is_active !== false || m.code === 'cash'), nameOf: (code) => all.find((m) => m.code === code)?.name || code };
};

/** Versement à l'employé : avance (montant à saisir) ou net de la paie (montant fixé). */
const PaymentDialog = ({ title, description, amount: fixed, minDate, today, confirmLabel, note: withNote, pending, onSubmit, onClose }) => {
  const { formatAmount } = useSettings();
  const { choices } = usePayMethods();
  const [form, setForm] = useState({ amount: '', date: today, method: 'cash', register: null, reference: '', note: '' });
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));
  const nothingToPay = fixed === 0;

  const { data: registers, isError } = useQuery({
    queryKey: ['expense-registers'],
    queryFn: async () => (await api.get('/expenses/registers')).data,
    staleTime: 0,
  });
  const suggested = registers?.find((r) => r.is_mine) || (registers?.length === 1 ? registers[0] : null);
  const isCash = form.method === 'cash' && !nothingToPay;
  const mustChoose = form.register === null && registers?.length > 1 && !suggested;
  const register = form.register ?? (registers && !mustChoose ? suggested?.shift_id || OUTSIDE : '');

  const submit = (e) => {
    e.preventDefault();
    const amount = fixed ?? parseFloat(form.amount);
    if (fixed === undefined && !(amount > 0)) return toast.error('Entrez un montant supérieur à 0');
    if (isCash && !register) return toast.error("Indiquez d'où viennent les espèces");
    return onSubmit({
      amount, payment_date: form.date, payment_method: form.method, reference: form.reference, note: form.note,
      shift_id: isCash && register !== OUTSIDE ? register : null,
    });
  };

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto" data-testid="payment-dialog">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="pay-amount">Montant *</Label>
              {fixed === undefined
                ? <Input id="pay-amount" type="number" inputMode="decimal" min="0" step="any" className="mt-1" placeholder="0" value={form.amount} onChange={(e) => set('amount')(e.target.value)} data-testid="pay-amount" />
                : <p id="pay-amount" className="mt-2 font-bold text-slate-900">{formatAmount(fixed)}</p>}
            </div>
            <div>
              <Label htmlFor="pay-date">Date *</Label>
              <Input id="pay-date" type="date" required min={minDate} max={today} className="mt-1" value={form.date} onChange={(e) => set('date')(e.target.value)} data-testid="pay-date" />
            </div>
          </div>
          {!nothingToPay && (
            <div>
              <Label htmlFor="pay-method">Payé avec *</Label>
              <Select value={form.method} onValueChange={set('method')}>
                <SelectTrigger id="pay-method" className="mt-1" data-testid="pay-method"><SelectValue /></SelectTrigger>
                <SelectContent>{choices.map((m) => <SelectItem key={m.code} value={m.code}>{m.name}</SelectItem>)}</SelectContent>
              </Select>
            </div>
          )}
          {isCash && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg">
              <Label htmlFor="pay-register">D'où viennent les espèces ? *</Label>
              {isError ? (
                <p className="text-sm text-red-700 mt-1">Les caisses ouvertes n'ont pas pu être chargées. Fermez cette fenêtre et réessayez.</p>
              ) : !registers ? (
                <p className="text-sm text-slate-500 mt-1">Chargement des caisses ouvertes…</p>
              ) : (
                <Select value={register} onValueChange={(v) => { if (v) set('register')(v); }}>
                  <SelectTrigger id="pay-register" className="mt-1 bg-white" data-testid="pay-register"><SelectValue placeholder="Choisir" /></SelectTrigger>
                  <SelectContent>
                    {registers.map((r) => <SelectItem key={r.shift_id} value={r.shift_id}>{r.is_mine ? 'Ma caisse' : `Caisse de ${r.name}`} ({formatAmount(r.available)})</SelectItem>)}
                    <SelectItem value={OUTSIDE}>Hors caisse (coffre, argent personnel…)</SelectItem>
                  </SelectContent>
                </Select>
              )}
              {register && (
                <p className="text-xs text-amber-800 mt-2">
                  {register !== OUTSIDE ? 'Ce montant sera retiré des espèces attendues à la clôture de cette caisse.' : 'Hors caisse : les espèces attendues à la clôture ne changent pas.'}
                </p>
              )}
            </div>
          )}
          {!nothingToPay && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <Label htmlFor="pay-reference">N° de reçu ou de transaction</Label>
                <Input id="pay-reference" maxLength={100} className="mt-1" value={form.reference} onChange={(e) => set('reference')(e.target.value)} />
              </div>
              {withNote && (
                <div>
                  <Label htmlFor="pay-note">Motif</Label>
                  <Input id="pay-note" maxLength={200} className="mt-1" placeholder="Facultatif" value={form.note} onChange={(e) => set('note')(e.target.value)} data-testid="pay-note" />
                </div>
              )}
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onClose}>Fermer</Button>
            <Button type="submit" className={TEAL} disabled={pending} data-testid="pay-confirm">{pending && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}{confirmLabel}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};

const ProfileDialog = ({ pay, onClose, onSaved }) => {
  const { currencySymbol } = useSettings();
  const { employee } = pay;
  const { data: rules, isError } = useContributions();
  const [form, setForm] = useState({
    rate: pay.hourly_rate ? String(pay.hourly_rate) : '', job: employee.job_title || '', hired: employee.hired_on || '',
    number: employee.registration_number || '', cnss: employee.cnss_number || '', pension: employee.pension_number || '',
    birth: employee.birth_date || '', family: employee.family_status || '', dependents: employee.dependents ?? '', exempt: employee.exempt,
  });
  const toggle = (id) => setForm((f) => ({ ...f, exempt: f.exempt.includes(id) ? f.exempt.filter((x) => x !== id) : [...f.exempt, id] }));
  const field = (key, label, props) => (
    <div>
      <Label htmlFor={`profile-${key}`}>{label}</Label>
      <Input id={`profile-${key}`} maxLength={50} className="mt-1" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} data-testid={`profile-${key}`} {...props} />
    </div>
  );
  const save = useMutation({
    mutationFn: (body) => api.put(`/payroll/${pay.employee.id}/profile`, body),
    onSuccess: () => { toast.success('Employé mis à jour'); onSaved(); },
    onError: failed("Les informations de l'employé n'ont pas été enregistrées"),
  });
  const submit = (e) => {
    e.preventDefault();
    const rate = parseFloat(form.rate);
    if (!(rate > 0)) return toast.error('Entrez un taux horaire supérieur à 0');
    return save.mutate({ hourly_rate: rate, job_title: form.job, hired_on: form.hired || null,
      registration_number: form.number, cnss_number: form.cnss, pension_number: form.pension, birth_date: form.birth || null,
      family_status: form.family, dependents: form.dependents === '' ? null : parseInt(form.dependents, 10), exempt: form.exempt });
  };
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto" data-testid="profile-dialog">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>{pay.employee.name}</DialogTitle>
          <DialogDescription>Le nouveau taux sert aux paies à venir. Les paies déjà validées ne changent pas.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <div>
            <Label htmlFor="profile-rate">Taux horaire ({currencySymbol} par heure) *</Label>
            <Input id="profile-rate" type="number" inputMode="decimal" min="0" step="any" className="mt-1" value={form.rate} onChange={(e) => setForm({ ...form, rate: e.target.value })} data-testid="profile-rate" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {field('job', 'Fonction sur le bulletin', { maxLength: 100, placeholder: 'Ex : vendeuse en pharmacie' })}
            {field('hired', "Date d'embauche", { type: 'date' })}
            {field('number', 'Matricule', { placeholder: employee.employee_code })}
            {field('cnss', 'N° CNSS')}
            {field('pension', 'N° de retraite')}
            {field('birth', 'Date de naissance', { type: 'date' })}
            {field('family', 'Situation de famille', { maxLength: 30, list: 'family-status' })}
            {field('dependents', 'Personnes à charge', { type: 'number', min: 0, max: 50, step: 1 })}
            <datalist id="family-status">{FAMILY.map((f) => <option key={f} value={f} />)}</datalist>
          </div>
          {isError && <p className="text-sm text-red-700">Les cotisations n'ont pas pu être chargées.</p>}
          {rules?.length > 0 && (
            <fieldset>
              <legend className="text-sm font-medium">Cotisations de cet employé</legend>
              <div className="mt-2 space-y-2">
                {rules.map((r) => (
                  <label key={r.id} className="flex items-center gap-2 text-sm text-slate-700">
                    <input type="checkbox" className="w-4 h-4 accent-teal-700" checked={!form.exempt.includes(r.id)} onChange={() => toggle(r.id)} data-testid={`applies-${r.label}`} />{r.label}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onClose}>Fermer</Button>
            <Button type="submit" className={TEAL} disabled={save.isPending} data-testid="profile-save">{save.isPending && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Enregistrer</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};

const toRule = (r) => ({ ...r, progressive: r.brackets.length > 0, floor: r.floor ?? '', ceiling: r.ceiling ?? '', brackets: r.brackets.map((b) => ({ up_to: b.up_to ?? '', rate: b.rate })) });
const NEW_RULE = { id: null, label: '', base: 'gross', employee_rate: '', employer_rate: '', floor: '', ceiling: '', progressive: false, brackets: [] };

/** Cotisations et impôts retenus sur toutes les paies. Aucun taux n'est proposé : ils dépendent du pays et changent. */
const ContributionsDialog = ({ initial, onClose, onSaved }) => {
  const { currencySymbol } = useSettings();
  const [rules, setRules] = useState(() => initial.map(toRule));
  const update = (i, changes) => setRules((list) => list.map((r, j) => (j === i ? { ...r, ...changes } : r)));
  const save = useMutation({
    mutationFn: (items) => api.put('/payroll/contributions', { items }),
    onSuccess: () => { toast.success('Cotisations enregistrées'); onSaved(); },
    onError: failed("Les cotisations n'ont pas été enregistrées : vérifiez les taux, le plancher et le plafond"),
  });
  const number = (v) => parseFloat(v) || 0;
  const submit = (e) => {
    e.preventDefault();
    for (const r of rules) {
      if (!r.label.trim()) return toast.error('Donnez un nom à chaque cotisation');
      if (number(r.floor) && number(r.ceiling) && number(r.floor) > number(r.ceiling)) return toast.error(`${r.label} : le plancher dépasse le plafond`);
      if (r.progressive) {
        const limits = r.brackets.map((b) => (b.up_to === '' ? Infinity : number(b.up_to)));
        if (!limits.length || limits.some((l, i) => l <= (i ? limits[i - 1] : 0))) return toast.error(`${r.label} : les tranches doivent aller de la plus petite à la plus grande`);
      } else if (!number(r.employee_rate) && !number(r.employer_rate)) return toast.error(`${r.label} : indiquez un taux`);
    }
    return save.mutate(rules.map((r) => ({
      id: r.id, label: r.label, base: r.base, employee_rate: r.progressive ? 0 : number(r.employee_rate), employer_rate: number(r.employer_rate),
      floor: number(r.floor) || null, ceiling: number(r.ceiling) || null,
      brackets: r.progressive ? r.brackets.map((b) => ({ up_to: b.up_to === '' ? null : number(b.up_to), rate: number(b.rate) })) : [],
    })));
  };
  const field = (i, key, label, props) => (
    <div>
      <Label htmlFor={`rule-${i}-${key}`} className="text-xs">{label}</Label>
      <Input id={`rule-${i}-${key}`} type="number" inputMode="decimal" min="0" step="any" className="mt-1" value={rules[i][key]} onChange={(e) => update(i, { [key]: e.target.value })} data-testid={`rule-${i}-${key}`} {...props} />
    </div>
  );
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="contributions-dialog">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>Cotisations et impôts</DialogTitle>
          <DialogDescription>Calculés sur chaque paie pas encore validée, dans cet ordre. Demandez les taux en vigueur à la CNSS, aux impôts ou à votre comptable.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          {rules.length === 0 && <p className="text-sm text-slate-500">Aucune cotisation : le salaire brut est versé en entier, moins les retenues et les avances.</p>}
          {rules.map((r, i) => (
            <div key={r.id || `new-${i}`} className="p-3 border border-slate-200 rounded-lg space-y-3">
              <div className="flex items-end gap-2">
                <div className="flex-1 min-w-0">{field(i, 'label', 'Nom', { type: 'text', inputMode: 'text', maxLength: 60, placeholder: 'Ex : CNSS' })}</div>
                <Button type="button" variant="ghost" size="sm" className="text-red-600 px-2" title="Retirer" aria-label="Retirer" onClick={() => setRules(rules.filter((_, j) => j !== i))}><Trash2 className="w-4 h-4" /></Button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <Label htmlFor={`rule-${i}-base`} className="text-xs">Calculée sur</Label>
                  <Select value={r.base} onValueChange={(v) => { if (v) update(i, { base: v }); }}>
                    <SelectTrigger id={`rule-${i}-base`} className="mt-1"><SelectValue /></SelectTrigger>
                    <SelectContent>{Object.entries(BASES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
                  </Select>
                </div>
                <div>
                  <Label htmlFor={`rule-${i}-kind`} className="text-xs">Taux de l'employé</Label>
                  <Select value={r.progressive ? 'brackets' : 'rate'} onValueChange={(v) => { if (v) update(i, { progressive: v === 'brackets', brackets: r.brackets.length ? r.brackets : [{ up_to: '', rate: '' }] }); }}>
                    <SelectTrigger id={`rule-${i}-kind`} className="mt-1" data-testid={`rule-${i}-kind`}><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem value="rate">Un seul taux</SelectItem><SelectItem value="brackets">Par tranches (impôt progressif)</SelectItem></SelectContent>
                  </Select>
                </div>
              </div>
              {r.progressive && (
                <div className="space-y-2">
                  {r.brackets.map((b, k) => {
                    const change = (key) => (e) => update(i, { brackets: r.brackets.map((x, n) => (n === k ? { ...x, [key]: e.target.value } : x)) });
                    return (
                      <div key={k} className="flex items-center gap-2">
                        <Input type="number" min="0" step="any" aria-label={`Tranche ${k + 1} : jusqu'à`} placeholder="Jusqu'à (vide : sans limite)" className="flex-1 min-w-0" value={b.up_to} onChange={change('up_to')} data-testid={`rule-${i}-up-${k}`} />
                        <Input type="number" min="0" max="100" step="any" aria-label={`Tranche ${k + 1} : taux`} placeholder="Taux %" className="w-24" value={b.rate} onChange={change('rate')} data-testid={`rule-${i}-rate-${k}`} />
                        <Button type="button" variant="ghost" size="sm" className="text-red-600 px-2" title="Retirer la tranche" aria-label="Retirer la tranche" onClick={() => update(i, { brackets: r.brackets.filter((_, n) => n !== k) })}><Trash2 className="w-4 h-4" /></Button>
                      </div>
                    );
                  })}
                  <Button type="button" variant="outline" size="sm" disabled={r.brackets.length >= 15} onClick={() => update(i, { brackets: [...r.brackets, { up_to: '', rate: '' }] })} data-testid={`rule-${i}-add-bracket`}><Plus className="w-4 h-4 mr-1" />Ajouter une tranche</Button>
                </div>
              )}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 items-end">
                {!r.progressive && field(i, 'employee_rate', 'Part employé (%)', { max: 100 })}
                {field(i, 'employer_rate', 'Part employeur (%)', { max: 100 })}
                {field(i, 'floor', `Plancher (${currencySymbol})`, { placeholder: 'Aucun' })}
                {field(i, 'ceiling', `Plafond (${currencySymbol})`, { placeholder: 'Aucun' })}
              </div>
            </div>
          ))}
          <Button type="button" variant="outline" size="sm" disabled={rules.length >= 20} onClick={() => setRules([...rules, NEW_RULE])} data-testid="add-rule"><Plus className="w-4 h-4 mr-1" />Ajouter une cotisation</Button>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onClose}>Fermer</Button>
            <Button type="submit" className={TEAL} disabled={save.isPending} data-testid="save-rules">{save.isPending && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Enregistrer</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};

/** Ce que le commerce doit déclarer et verser pour le mois, d'après les paies validées. */
const Declaration = ({ data, month }) => {
  const { formatAmount } = useSettings();
  const { data: rules, isError, isFetching } = useContributions();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const waiting = data.items.filter((p) => !p.validated && p.contributions_total > 0).length;
  const exportFile = async () => {
    setExporting(true);
    try {
      const res = await api.get('/payroll/declaration', { params: { month }, responseType: 'blob' });
      saveFile(res.data, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', `cotisations_${month}.xlsx`);
    } catch (e) {
      toast.error("L'état des cotisations n'a pas pu être téléchargé");
    } finally { setExporting(false); }
  };
  const cell = 'py-2 px-4 sm:px-2 xl:px-4 text-sm';
  return (
    <div className={CARD} data-testid="declaration">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Title>Cotisations à déclarer</Title>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" disabled={!rules || isFetching} onClick={() => setEditing(true)} data-testid="edit-rules"><Percent className="w-4 h-4 mr-1" />Régler les cotisations</Button>
          {data.declaration.length > 0 && <Button variant="outline" size="sm" onClick={exportFile} disabled={exporting} data-testid="export-declaration">{exporting ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <FileSpreadsheet className="w-4 h-4 mr-1" />}État du mois (Excel)</Button>}
        </div>
      </div>
      {isError && <p className="text-sm text-red-700 mt-2">Les cotisations n'ont pas pu être chargées.</p>}
      {data.declaration.length === 0 ? (
        <p className="text-sm text-slate-500 mt-2">{rules?.length ? 'Les montants apparaissent ici dès qu\'une paie du mois est validée.' : 'Aucune cotisation réglée : rien n\'est retenu sur les salaires.'}</p>
      ) : (
        <>
          <div className="overflow-x-auto mt-3">
            <ResponsiveTable className="w-full">
              <thead className="border-b border-slate-200"><tr>{['Cotisation', 'Employés', 'Part employé', 'Part employeur', 'Total'].map((h, i) => <th key={h} className={`${i ? 'text-right' : 'text-left'} ${cell} text-xs font-medium text-slate-500 uppercase`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-200">
                {data.declaration.map((d) => (
                  <tr key={d.id} className="text-slate-700">
                    <td className={`${cell} font-medium`}>{d.label}</td>
                    <td className={`${cell} text-right`}>{d.employees}</td>
                    <td className={`${cell} text-right whitespace-nowrap`}>{formatAmount(d.employee)}</td>
                    <td className={`${cell} text-right whitespace-nowrap`}>{formatAmount(d.employer)}</td>
                    <td className={`${cell} text-right whitespace-nowrap font-semibold text-slate-900`}>{formatAmount(d.employee + d.employer)}</td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>
          </div>
          <p className="text-xs text-slate-500 mt-3">Quand vous versez ces montants à l'organisme, enregistrez-les dans Dépenses (Impôts et taxes) : ils n'y sont pas encore.</p>
        </>
      )}
      {waiting > 0 && <p className="text-xs text-amber-800 mt-2">{waiting} paie(s) avec cotisations ne sont pas encore validées et ne sont pas comptées ici.</p>}
      {editing && <ContributionsDialog initial={rules} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); ['payroll', 'payroll-contributions'].forEach((key) => queryClient.invalidateQueries({ queryKey: [key] })); }} />}
    </div>
  );
};

const Lines = ({ title, hint, addLabel, lines, onChange, locked, testId }) => {
  const { formatAmount } = useSettings();
  const update = (i, key, value) => onChange(lines.map((l, j) => (j === i ? { ...l, [key]: value } : l)));
  return (
    <div className={CARD} data-testid={testId}>
      <Title>{title}</Title>
      {locked ? (
        <div className="mt-3 space-y-1">
          {lines.length === 0 && <p className="text-sm text-slate-400">Aucune</p>}
          {lines.map((l, i) => <Row key={i} label={l.label} value={formatAmount(l.amount)} />)}
        </div>
      ) : (
        <>
          <p className="text-xs text-slate-500 mt-1">{hint}</p>
          <div className="mt-3 space-y-2">
            {lines.map((l, i) => (
              <div key={i} className="flex gap-2">
                <Input aria-label="Libellé" maxLength={100} placeholder="Libellé" className="min-w-0 flex-1" value={l.label} onChange={(e) => update(i, 'label', e.target.value)} data-testid={`${testId}-label-${i}`} />
                <Input aria-label="Montant" type="number" inputMode="decimal" min="0" step="any" placeholder="Montant" className="w-28 sm:w-32" value={l.amount} onChange={(e) => update(i, 'amount', e.target.value)} data-testid={`${testId}-amount-${i}`} />
                <Button type="button" variant="ghost" size="sm" className="text-red-600 px-2" title="Retirer" aria-label="Retirer" onClick={() => onChange(lines.filter((_, j) => j !== i))}><Trash2 className="w-4 h-4" /></Button>
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" disabled={lines.length >= 20} onClick={() => onChange([...lines, { label: '', amount: '' }])} data-testid={`${testId}-add`}><Plus className="w-4 h-4 mr-1" />{addLabel}</Button>
          </div>
        </>
      )}
    </div>
  );
};

const toForm = (pay) => ({
  adjust: pay.adjust_minutes ? String(Math.round((pay.adjust_minutes / 60) * 100) / 100) : '',
  adjustNote: pay.adjust_note || '', notes: pay.notes || '', bonuses: pay.bonuses, deductions: pay.deductions,
});

const PayrollDetail = ({ pay, month, today, dirtyRef, onUpdated }) => {
  const { formatAmount, getRoleLabel } = useSettings();
  const { nameOf } = usePayMethods();
  const confirm = useConfirm();
  const [form, setForm] = useState(() => toForm(pay));
  const [dialog, setDialog] = useState(null); // 'profile' | 'advance' | 'validate'
  const [downloading, setDownloading] = useState(false);
  const locked = pay.validated;
  const dirty = !locked && JSON.stringify(form) !== JSON.stringify(toForm(pay));
  dirtyRef.current = dirty;
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));
  const { employee } = pay;
  const params = { params: { month } };
  const adjustMinutes = Math.round((parseFloat(form.adjust) || 0) * 60);

  // La paie recalculée par le serveur remplace celle affichée ; la saisie en cours est gardée si elle n'est pas concernée
  const done = (message, keepForm) => (res) => {
    if (message) toast.success(message);
    if (!keepForm) setForm(toForm(res.data));
    setDialog(null);
    onUpdated(res.data);
  };
  const save = useMutation({
    mutationFn: (body) => api.put(`/payroll/${employee.id}`, body, params),
    onError: failed("La paie n'a pas été enregistrée"),
  });
  const advance = useMutation({
    mutationFn: (body) => api.post(`/payroll/${employee.id}/advances`, body, params),
    onSuccess: done('Avance enregistrée dans les dépenses', true), onError: failed("L'avance n'a pas été enregistrée"),
  });
  const cancelAdvance = useMutation({
    mutationFn: (id) => api.post(`/payroll/advances/${id}/cancel`),
    onSuccess: () => { toast.success('Avance annulée'); onUpdated(null); }, onError: failed("L'avance n'a pas été annulée"),
  });
  const validate = useMutation({
    mutationFn: (body) => api.post(`/payroll/${employee.id}/validate`, body, params),
    onSuccess: done('Paie validée et enregistrée dans les dépenses'),
    onError: (e) => { failed("La paie n'a pas été validée")(e); if (e.response?.status === 409) { setDialog(null); onUpdated(null); } },
  });
  const reopen = useMutation({
    mutationFn: () => api.post(`/payroll/${employee.id}/reopen`, null, params),
    onSuccess: done('Paie rouverte'), onError: failed("La paie n'a pas été rouverte"),
  });

  const saveForm = (after) => {
    const lines = [...form.bonuses, ...form.deductions];
    if (lines.some((l) => !l.label.trim() || !(parseFloat(l.amount) > 0))) {
      toast.error('Chaque prime ou retenue doit avoir un libellé et un montant supérieur à 0');
      return;
    }
    const clean = (list) => list.map((l) => ({ label: l.label, amount: parseFloat(l.amount) }));
    save.mutate({
      adjust_minutes: adjustMinutes, adjust_note: form.adjustNote, notes: form.notes, bonuses: clean(form.bonuses), deductions: clean(form.deductions),
    }, { onSuccess: (res) => { done(after ? null : 'Paie recalculée')(res); after?.(res.data); } });
  };

  const askValidate = () => {
    const open = (fresh) => { if (fresh.problem) toast.error(fresh.problem); else setDialog('validate'); };
    if (dirty) saveForm(open); else open(pay);
  };

  const askCancelAdvance = async (a) => {
    const ok = await confirm({
      title: 'Annuler cette avance ?',
      description: `${formatAmount(a.amount)} du ${day(a.date)}. Elle ne sera plus déduite de la paie et sa dépense sera annulée. L'employé doit rendre l'argent${a.in_register ? ' : remettez les espèces dans la caisse si elle est encore ouverte' : ''}.`,
      confirmLabel: "Annuler l'avance", cancelLabel: 'Garder', destructive: true,
    });
    if (ok) cancelAdvance.mutate(a.id);
  };

  const askReopen = async () => {
    const ok = await confirm({
      title: 'Rouvrir cette paie ?',
      description: `La dépense de ${formatAmount(pay.net)} sera annulée et la paie redeviendra modifiable. Les avances déjà versées restent dans les dépenses.${pay.payment?.in_register ? ' Une caisse déjà clôturée ne sera pas recalculée ; si elle est ouverte, remettez-y les espèces.' : ''}`,
      confirmLabel: 'Rouvrir', cancelLabel: 'Garder', destructive: true,
    });
    if (ok) reopen.mutate();
  };

  const download = async () => {
    setDownloading(true);
    try {
      const res = await api.get(`/payroll/${employee.id}/pdf`, { ...params, responseType: 'blob' });
      saveFile(res.data, 'application/pdf', `bulletin_${month}_${employee.employee_code}.pdf`);
    } catch (e) {
      toast.error("Le bulletin n'a pas pu être téléchargé");
    } finally { setDownloading(false); }
  };

  const longShifts = pay.shifts.filter((s) => s.long).length;
  const lateShifts = pay.shifts.filter((s) => s.late).length;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start" data-testid="payroll-detail">
      <div className="xl:col-span-2 space-y-4 min-w-0">
        <div className={`${CARD} flex flex-wrap items-start justify-between gap-3`}>
          <div className="min-w-0">
            <Title>{employee.name}</Title>
            <p className="text-sm text-slate-500">{employee.job_title || getRoleLabel(employee.role)} · {employee.employee_code}</p>
            <p className="text-sm mt-1 text-slate-700">Taux horaire : <span className="font-semibold" data-testid="hourly-rate">{pay.hourly_rate ? formatAmount(pay.hourly_rate) : 'à renseigner'}</span></p>
          </div>
          {!locked && <Button variant="outline" size="sm" onClick={() => setDialog('profile')} data-testid="edit-profile"><Pencil className="w-4 h-4 mr-1" />Informations de paie</Button>}
        </div>

        <div className={CARD} data-testid="hours-card">
          <Title>Heures travaillées</Title>
          <div className="mt-3 space-y-3">
            <Row label={`Shifts de caisse clôturés (${pay.shifts.length})`} value={hours(pay.shift_minutes)} />
            {pay.open_shift && <Notice>Un shift est encore ouvert : ses heures compteront une fois la caisse clôturée.</Notice>}
            {longShifts > 0 && !locked && <Notice data-testid="long-shifts">{longShifts} shift(s) de plus de 12 heures : la clôture a peut-être été oubliée. Retirez les heures en trop ci-dessous.</Notice>}
            {lateShifts > 0 && !locked && <Notice>{lateShifts} shift(s) des mois précédents, terminés après la validation de leur paie, sont comptés ici.</Notice>}
            {pay.shifts.length > 0 && (
              <details>
                <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-700">Voir le détail des shifts</summary>
                <ul className="mt-2 space-y-1 text-xs text-slate-600">
                  {pay.shifts.map((s) => <li key={s.id} className={`flex justify-between gap-2 ${s.long ? 'text-amber-800 font-medium' : ''}`}><span>{day(s.date)} · {s.start} à {s.end}</span><span>{hours(s.minutes)}</span></li>)}
                </ul>
              </details>
            )}
            {locked ? (
              pay.adjust_minutes !== 0 && <Row label={`${pay.adjust_minutes > 0 ? 'Heures ajoutées' : 'Heures retirées'}${pay.adjust_note ? ` (${pay.adjust_note})` : ''}`} value={hours(pay.adjust_minutes)} />
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <Label htmlFor="adjust">Heures à ajouter ou à retirer</Label>
                  <Input id="adjust" type="number" step="any" className="mt-1" placeholder="0" value={form.adjust} onChange={(e) => set('adjust')(e.target.value)} data-testid="adjust-hours" />
                  <p className="text-xs text-slate-500 mt-1">{adjustMinutes ? `${adjustMinutes > 0 ? '+ ' : ''}${hours(adjustMinutes)}` : 'Ex : 7,5 pour 7 h 30, ou -2 pour retirer 2 heures'}</p>
                </div>
                <div>
                  <Label htmlFor="adjust-note">Motif</Label>
                  <Input id="adjust-note" maxLength={255} className="mt-1" placeholder="Ex : travail hors caisse" value={form.adjustNote} onChange={(e) => set('adjustNote')(e.target.value)} data-testid="adjust-note" />
                </div>
              </div>
            )}
            <Row label="Total payé à l'heure" value={hours(pay.total_minutes)} strong />
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <Lines title="Primes" hint="Transport, rendement, heures supplémentaires…" addLabel="Ajouter une prime" lines={form.bonuses} onChange={set('bonuses')} locked={locked} testId="bonuses" />
          <Lines title="Retenues" hint="Absence, prêt, casse… Les cotisations se règlent dans la liste des employés." addLabel="Ajouter une retenue" lines={form.deductions} onChange={set('deductions')} locked={locked} testId="deductions" />
        </div>

        <div className={CARD} data-testid="advances-card">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Title>Avances sur salaire</Title>
            {!locked && <Button variant="outline" size="sm" onClick={() => setDialog('advance')} data-testid="new-advance"><HandCoins className="w-4 h-4 mr-1" />Verser une avance</Button>}
          </div>
          <div className="mt-3 space-y-2">
            {pay.advances.length + pay.cancelled_advances.length === 0 && <p className="text-sm text-slate-400">Aucune avance à déduire</p>}
            {[...pay.advances, ...pay.cancelled_advances].map((a) => (
              <div key={a.id} className={`flex items-center justify-between gap-2 text-sm ${a.cancelled ? 'text-slate-400' : 'text-slate-700'}`}>
                <span className="min-w-0 break-words">{day(a.date)} · {nameOf(a.payment_method)}{a.note && ` · ${a.note}`}{a.cancelled && <span className="text-red-600"> · annulée</span>}</span>
                <span className="flex items-center gap-1 whitespace-nowrap">
                  <span className={a.cancelled ? 'line-through' : 'font-medium'}>{formatAmount(a.amount)}</span>
                  {!locked && !a.cancelled && <Button variant="ghost" size="sm" className="text-red-600 px-2" title="Annuler l'avance" aria-label="Annuler l'avance" disabled={cancelAdvance.isPending} onClick={() => askCancelAdvance(a)} data-testid={`cancel-advance-${a.id}`}><Ban className="w-4 h-4" /></Button>}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className={CARD}>
          <Label htmlFor="pay-notes">Note sur le bulletin</Label>
          {locked ? <p className="text-sm text-slate-600 mt-1">{pay.notes || 'Aucune'}</p>
            : <Input id="pay-notes" maxLength={500} className="mt-1" placeholder="Facultatif, visible par l'employé" value={form.notes} onChange={(e) => set('notes')(e.target.value)} />}
        </div>
      </div>

      <div className={`${CARD} space-y-3 xl:sticky xl:top-4`} data-testid="payroll-summary">
        <Title>Paie de {pay.month_label}</Title>
        <div className={`space-y-2 ${dirty ? 'opacity-40' : ''}`}>
          <Row label={`Salaire de base (${hours(pay.total_minutes)})`} value={formatAmount(pay.base)} />
          {pay.bonuses_total > 0 && <Row label="Primes" value={formatAmount(pay.bonuses_total)} sign="+" />}
          <Row label="Salaire brut" value={formatAmount(pay.gross)} strong />
          {pay.contributions.map((c) => <Row key={c.id} label={`${c.label} (${c.rate === null ? 'par tranches' : percent(c.rate)})`} value={formatAmount(c.amount)} sign="-" />)}
          {pay.deductions_total > 0 && <Row label="Retenues" value={formatAmount(pay.deductions_total)} sign="-" />}
          {pay.advances_total > 0 && <Row label="Avances" value={formatAmount(pay.advances_total)} sign="-" />}
          {pay.carry_in > 0 && <Row label="Avances des mois précédents" value={formatAmount(pay.carry_in)} sign="-" />}
          {pay.carry_out > 0 && <Row label="Reporté sur la prochaine paie" value={formatAmount(pay.carry_out)} sign="+" />}
          <div className="p-3 rounded-lg bg-teal-50 border border-teal-200">
            <p className="text-sm text-teal-800">{locked ? 'Net payé' : 'Net à payer'}</p>
            <p className="text-2xl font-bold text-teal-900" data-testid="net-amount">{formatAmount(pay.net)}</p>
          </div>
        </div>
        {pay.employer_total > 0 && <p className={`text-xs text-slate-500 ${dirty ? 'opacity-40' : ''}`}>Part employeur à verser en plus : {formatAmount(pay.employer_total)}</p>}
        {dirty && <Button variant="outline" className="w-full" onClick={() => saveForm()} disabled={save.isPending} data-testid="save-payroll">{save.isPending && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Enregistrer et recalculer</Button>}
        {!dirty && pay.problem && <Notice data-testid="payroll-problem">{pay.problem}</Notice>}
        {locked ? (
          <>
            <p className="flex gap-2 text-sm text-emerald-700"><CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" /><span>Validée par {pay.validated_by} le {formatDateTimeTz(pay.validated_at)}{pay.payment?.method && `. Payée le ${day(pay.payment.date)} (${nameOf(pay.payment.method)})`}</span></p>
            <Button className={`w-full ${TEAL}`} onClick={download} disabled={downloading} data-testid="download-payslip">{downloading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Download className="w-4 h-4 mr-2" />}Bulletin de paie (PDF)</Button>
            <Button variant="ghost" className="w-full text-red-600" onClick={askReopen} disabled={reopen.isPending} data-testid="reopen-payroll"><RotateCcw className="w-4 h-4 mr-2" />Rouvrir la paie</Button>
          </>
        ) : (
          <>
            <Button className={`w-full ${TEAL}`} onClick={askValidate} disabled={save.isPending || (!dirty && !!pay.problem)} data-testid="validate-payroll"><Wallet className="w-4 h-4 mr-2" />Valider et payer</Button>
            <Button variant="ghost" className="w-full" onClick={download} disabled={downloading || dirty || !!pay.problem} data-testid="download-draft"><Download className="w-4 h-4 mr-2" />Aperçu du bulletin</Button>
          </>
        )}
      </div>

      {dialog === 'profile' && <ProfileDialog pay={pay} onClose={() => setDialog(null)} onSaved={() => { setDialog(null); onUpdated(null); }} />}
      {dialog === 'advance' && (
        <PaymentDialog title={`Avance pour ${employee.name}`} confirmLabel="Verser l'avance" note today={today} pending={advance.isPending}
          description={`Comptée tout de suite dans les dépenses, puis déduite de la paie de ${pay.month_label}.`}
          onClose={() => setDialog(null)} onSubmit={(p) => advance.mutate(p)} />
      )}
      {dialog === 'validate' && (
        <PaymentDialog title={`Valider la paie de ${employee.name}`} confirmLabel="Valider la paie" amount={pay.net} minDate={`${month}-01`} today={today} pending={validate.isPending}
          description={pay.net > 0 ? `Paie de ${pay.month_label}. Le net payé s'ajoute aux dépenses ; les avances y sont déjà.` : `Les avances couvrent toute la paie de ${pay.month_label} : il n'y a rien à verser.`}
          onClose={() => setDialog(null)} onSubmit={({ amount, note, ...p }) => validate.mutate({ ...p, expected_net: amount })} />
      )}
    </div>
  );
};

const Overview = ({ data, month, onSelect }) => {
  const { formatAmount } = useSettings();
  const cell = 'py-3 px-4 sm:px-2 xl:px-4 text-sm';
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {[['Reste à payer', data.to_pay, 'to-pay'], ['Net déjà payé', data.paid, 'paid'], ['Avances', data.advances, 'advances']].map(([label, value, id]) => (
          <div key={id} className={CARD}><p className="text-sm text-slate-500">{label}</p><p className="text-xl font-bold text-slate-900 mt-1" data-testid={`total-${id}`}>{formatAmount(value)}</p></div>
        ))}
      </div>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <ResponsiveTable className="w-full">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>{['Employé', 'Heures', 'Taux horaire', 'Brut', 'Avances', 'Net', 'État', 'Actions'].map((h, i) => (
                <th key={h} className={`${i === 0 || i === 6 ? 'text-left' : 'text-right'} py-3 px-4 sm:px-2 xl:px-4 text-xs font-medium text-slate-500 uppercase`}>{h}</th>
              ))}</tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {data.items.map((p) => (
                <tr key={p.employee.id} className="text-slate-700 hover:bg-slate-50 cursor-pointer" onClick={() => onSelect(p.employee.id)} data-testid={`payroll-${p.employee.id}`}>
                  <td className={cell}><p className="font-medium">{p.employee.name}</p><p className="text-xs text-slate-400">{p.employee.employee_code}{!p.employee.is_active && ' · désactivé'}</p></td>
                  <td className={`${cell} text-right whitespace-nowrap`}>{hours(p.total_minutes)}</td>
                  <td className={`${cell} text-right whitespace-nowrap`}>{p.hourly_rate ? formatAmount(p.hourly_rate) : <span className="text-amber-700">À renseigner</span>}</td>
                  <td className={`${cell} text-right whitespace-nowrap`}>{formatAmount(p.gross)}</td>
                  <td className={`${cell} text-right whitespace-nowrap`}>{formatAmount(p.advances_total)}</td>
                  <td className={`${cell} text-right whitespace-nowrap font-semibold text-slate-900`}>{formatAmount(p.net)}</td>
                  <td className={cell}>{p.validated
                    ? <span className="whitespace-nowrap text-xs font-medium text-emerald-700 bg-emerald-50 rounded-full px-2 py-1">Payée</span>
                    : <span className={`whitespace-nowrap text-xs font-medium rounded-full px-2 py-1 ${p.problem ? 'text-slate-500 bg-slate-100' : 'text-amber-800 bg-amber-50'}`}>{p.problem ? 'À compléter' : 'À payer'}</span>}</td>
                  <td className={`${cell} text-right`}><Button variant="ghost" size="sm" onClick={(e) => { e.stopPropagation(); onSelect(p.employee.id); }}>Ouvrir<ChevronRight className="w-4 h-4 ml-1" /></Button></td>
                </tr>
              ))}
            </tbody>
          </ResponsiveTable>
        </div>
      </div>
      <Declaration data={data} month={month} />
    </>
  );
};

export default function Payroll() {
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const today = todayInTz(getAppTimezone());
  const [month, setMonth] = useState(today.slice(0, 7));
  const [employeeId, setEmployeeId] = useState(EVERYONE);
  const dirtyRef = useRef(false);
  const single = employeeId !== EVERYONE;

  const list = useQuery({
    queryKey: ['payroll', month],
    queryFn: async () => (await api.get('/payroll', { params: { month } })).data,
    staleTime: 0,
  });
  const detail = useQuery({
    queryKey: ['payroll', month, employeeId],
    queryFn: async () => (await api.get(`/payroll/${employeeId}`, { params: { month } })).data,
    enabled: single,
    staleTime: 0,
  });
  const current = single ? detail : list;

  const leave = async (action) => {
    if (dirtyRef.current && !(await confirm({ title: 'Quitter sans enregistrer ?', description: 'Les modifications de cette paie seront perdues.', confirmLabel: 'Quitter', cancelLabel: 'Rester' }))) return;
    dirtyRef.current = false;
    action();
  };
  const onUpdated = (fresh) => {
    if (fresh) queryClient.setQueryData(['payroll', month, employeeId], fresh);
    ['payroll', 'expenses', 'expense-registers', 'accounting-summary'].forEach((key) => queryClient.invalidateQueries({ queryKey: [key] }));
  };

  return (
    <Layout>
      <div className="space-y-6" data-testid="payroll-page">
        <div>
          <h1 className="text-2xl sm:text-4xl font-bold text-slate-900 mb-2" style={{ fontFamily: 'Manrope, sans-serif' }}>Gestion de paie</h1>
          <p className="text-slate-600">Heures, avances, primes, cotisations et bulletins de paie des employés</p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-4 bg-white rounded-xl border border-slate-200">
          <div className="min-w-0">
            <Label htmlFor="payroll-month" className="text-xs">Mois</Label>
            <Input id="payroll-month" type="month" value={month} min="2020-01" max={today.slice(0, 7)} data-testid="payroll-month"
              onChange={(e) => { const value = e.target.value; if (/^20\d{2}-\d{2}$/.test(value) && value <= today.slice(0, 7)) leave(() => setMonth(value)); }} />
          </div>
          <div className="min-w-0">
            <Label htmlFor="payroll-employee" className="text-xs">Employé</Label>
            <Select value={employeeId} onValueChange={(v) => { if (v && v !== employeeId) leave(() => setEmployeeId(v)); }}>
              <SelectTrigger id="payroll-employee" data-testid="payroll-employee"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value={EVERYONE}>Tous les employés</SelectItem>
                {(list.data?.items || []).map((p) => <SelectItem key={p.employee.id} value={p.employee.id}>{p.employee.name}</SelectItem>)}
                {single && detail.data && !list.data?.items.some((p) => p.employee.id === employeeId) && <SelectItem value={employeeId}>{detail.data.employee.name}</SelectItem>}
              </SelectContent>
            </Select>
          </div>
        </div>

        {single && <Button variant="ghost" size="sm" onClick={() => leave(() => setEmployeeId(EVERYONE))} data-testid="payroll-back"><ArrowLeft className="w-4 h-4 mr-1" />Tous les employés</Button>}

        {current.error && !current.data ? (
          <div className="flex flex-wrap items-center gap-3 p-6 bg-white rounded-xl border border-slate-200 text-sm text-red-700" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorText(current.error, "La paie n'est pas chargée : le serveur ne répond pas.")}</span>
            <Button variant="outline" size="sm" onClick={() => current.refetch()}>Réessayer</Button>
          </div>
        ) : !current.data ? (
          <div className="flex justify-center py-12"><Loader2 className="w-8 h-8 animate-spin text-teal-600" /></div>
        ) : single ? (
          <PayrollDetail key={`${employeeId}-${month}`} pay={detail.data} month={month} today={today} dirtyRef={dirtyRef} onUpdated={onUpdated} />
        ) : (
          <Overview data={list.data} month={month} onSelect={setEmployeeId} />
        )}
      </div>
    </Layout>
  );
}
