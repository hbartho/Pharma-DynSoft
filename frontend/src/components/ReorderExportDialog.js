import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from './ui/dialog';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Checkbox } from './ui/checkbox';
import { Search, Trash2, Download, AlertTriangle, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import api from '../services/api';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const toLine = (p, qty) => ({ id: p.id, name: p.name, barcode: p.barcode || '', stock: p.stock || 0, min_stock: p.min_stock || 0, qty });

const ReorderLine = React.memo(({ line, selected, onQty, onRemove, inputRef }) => (
  <tr className={`border-t border-slate-100 ${selected ? 'bg-teal-50' : ''}`} data-testid={`reorder-line-${line.id}`}>
    <td className="px-3 py-2 text-slate-800">{line.name}</td>
    <td className="px-3 py-2 font-mono text-xs">
      {line.barcode || <span className="text-red-600 flex items-center gap-1"><AlertTriangle className="w-3 h-3" /> sans CIP</span>}
    </td>
    <td className="px-3 py-2 text-right text-slate-600">{line.stock} <span className="text-xs text-slate-400">/ {line.min_stock}</span></td>
    <td className="px-3 py-2 text-right">
      <Input
        ref={inputRef}
        type="number"
        min="0"
        value={line.qty}
        onChange={(e) => onQty(line.id, e.target.value)}
        onFocus={(e) => e.target.select()}
        className="h-8 text-right"
        data-testid={`reorder-qty-${line.id}`}
      />
    </td>
    <td className="px-2 py-2">
      <Button type="button" variant="ghost" size="sm" onClick={() => onRemove(line.id)} className="text-red-600 h-8 w-8 p-0" data-testid={`reorder-remove-${line.id}`}>
        <Trash2 className="w-4 h-4" />
      </Button>
    </td>
  </tr>
));

const ReorderLines = React.memo(({ lines, selectedId, onQty, onRemove, qtyRefs }) => (
  <ResponsiveTable className="w-full text-sm">
    <thead className="bg-slate-50 sticky top-0">
      <tr className="text-left text-xs text-slate-500 uppercase">
        <th className="px-3 py-2">Produit</th>
        <th className="px-3 py-2">CIP</th>
        <th className="px-3 py-2 text-right">Stock</th>
        <th className="px-3 py-2 text-right w-28">Quantité</th>
        <th className="px-2 py-2 w-10"></th>
      </tr>
    </thead>
    <tbody>
      {lines.map(l => (
        <ReorderLine
          key={l.id}
          line={l}
          selected={l.id === selectedId}
          onQty={onQty}
          onRemove={onRemove}
          inputRef={(el) => { if (el) qtyRefs.current[l.id] = el; else delete qtyRefs.current[l.id]; }}
        />
      ))}
    </tbody>
  </ResponsiveTable>
));

export const ReorderExportDialog = ({ open, onOpenChange }) => {
  const [search, setSearch] = useState('');
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [lines, setLines] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [onlyFilled, setOnlyFilled] = useState(false);
  const qtyRefs = useRef({});
  const linesRef = useRef(lines);
  linesRef.current = lines;

  useEffect(() => {
    if (!open) { setSearch(''); setResults([]); setLines([]); setSelectedId(null); setOnlyFilled(false); }
  }, [open]);

  useEffect(() => {
    if (!open || search.trim().length < 2) { setResults([]); return; }
    const t = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await api.get(`/products/paginated?page=1&limit=15&status=active&search=${encodeURIComponent(search.trim())}`);
        setResults(res.data?.items || []);
      } catch { setResults([]); }
      finally { setSearching(false); }
    }, 300);
    return () => clearTimeout(t);
  }, [search, open]);

  useEffect(() => {
    if (!selectedId) return;
    const el = qtyRefs.current[selectedId];
    if (el) { el.scrollIntoView({ block: 'center' }); el.focus(); el.select(); }
  }, [selectedId, lines.length]);

  const pickProduct = (p) => {
    const exists = linesRef.current.some(l => l.id === p.id);
    if (!exists) {
      if (!p.barcode) toast.warning(`${p.name} n'a pas de code CIP`);
      setLines(prev => [...prev, toLine(p, Math.max((p.min_stock || 0) - (p.stock || 0), 1))]);
    }
    setSelectedId(null);
    setTimeout(() => setSelectedId(p.id), 0);
    setSearch(''); setResults([]);
  };

  const addLowStock = async () => {
    try {
      const res = await api.get('/products/alerts');
      const prods = res.data?.low_stock?.products || [];
      const newOnes = prods.filter(p => !linesRef.current.some(l => l.id === p.id));
      if (newOnes.length === 0) { toast.info('Aucun nouveau produit sous le seuil'); return; }
      setLines(prev => [...prev, ...newOnes.map(p => toLine(p, 0))]);
      toast.success(`${newOnes.length} produit(s) sous le seuil ajouté(s) — saisissez les quantités`);
    } catch { toast.error('Impossible de charger les produits sous le seuil'); }
  };

  const setQty = useCallback((id, qty) => setLines(prev => prev.map(l => l.id === id ? { ...l, qty } : l)), []);
  const removeLine = useCallback((id) => setLines(prev => prev.filter(l => l.id !== id)), []);

  const exportCsv = () => {
    const valid = lines.filter(l => l.barcode && Number(l.qty) > 0);
    if (valid.length === 0) { toast.error('Aucune ligne valide (CIP et quantité > 0 requis)'); return; }
    const csv = ['CIP,Quantite', ...valid.map(l => `${l.barcode},${Math.round(Number(l.qty))}`)].join('\r\n');
    const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `commande_${new Date().toISOString().slice(0, 10)}.csv`; a.click();
    URL.revokeObjectURL(url);
    toast.success(`Fichier généré : ${valid.length} ligne(s)`);
    if (valid.length < lines.length) toast.warning(`${lines.length - valid.length} ligne(s) ignorée(s) sans CIP ou quantité`);
  };

  const validCount = lines.filter(l => l.barcode && Number(l.qty) > 0).length;
  const visibleLines = onlyFilled ? lines.filter(l => Number(l.qty) > 0 || l.id === selectedId) : lines;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[90vh] flex flex-col" data-testid="reorder-export-dialog">
        <DialogHeader>
          <DialogTitle>Réappro CSV — commande fournisseur</DialogTitle>
          <DialogDescription>Recherchez un produit : il est ajouté à la liste, ou sélectionné s'il y figure déjà, pour saisir sa quantité. Puis générez le CSV (CIP, Quantité).</DialogDescription>
        </DialogHeader>

        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && results.length > 0) { e.preventDefault(); pickProduct(results[0]); } }}
            placeholder="Rechercher un produit (nom, CIP, référence)…"
            className="pl-9"
            autoFocus
            data-testid="reorder-search-input"
          />
          {searching && <Loader2 className="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 animate-spin text-slate-400" />}
          {results.length > 0 && (
            <div className="absolute z-20 mt-1 w-full bg-white border border-slate-200 rounded-lg shadow-lg max-h-64 overflow-auto" data-testid="reorder-search-results">
              {results.map(p => {
                const inList = lines.some(l => l.id === p.id);
                return (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => pickProduct(p)}
                    className="w-full flex items-center justify-between px-3 py-2 text-left hover:bg-teal-50 text-sm"
                    data-testid={`reorder-result-${p.id}`}
                  >
                    <span>
                      <span className="font-medium text-slate-800">{p.name}</span>
                      <span className="ml-2 text-xs text-slate-500">CIP: {p.barcode || '—'}</span>
                      {inList && <span className="ml-2 text-xs text-teal-700 font-medium">déjà dans la liste</span>}
                    </span>
                    <span className="text-xs text-slate-500 whitespace-nowrap">Stock {p.stock ?? 0} / min {p.min_stock ?? 0}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="flex flex-wrap justify-between items-center gap-3 text-sm">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <span className="text-slate-600">{lines.length} produit(s) • {validCount} ligne(s) exportable(s)</span>
            <label className="flex items-center gap-2 text-slate-700 cursor-pointer select-none">
              <Checkbox checked={onlyFilled} onCheckedChange={(v) => setOnlyFilled(!!v)} data-testid="reorder-only-filled" />
              Quantité &gt; 0 seulement
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            {lines.length > 0 && (
              <Button type="button" variant="ghost" size="sm" className="rounded-full text-slate-600" onClick={() => setLines([])} data-testid="reorder-clear">
                Vider
              </Button>
            )}
            <Button type="button" variant="outline" size="sm" className="rounded-full" onClick={addLowStock} data-testid="reorder-add-low-stock">
              <AlertTriangle className="w-4 h-4 mr-2 text-amber-600" strokeWidth={1.5} />
              Ajouter les produits sous le seuil
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-auto border border-slate-200 rounded-lg min-h-[160px]">
          {lines.length === 0 ? (
            <div className="h-full flex items-center justify-center text-sm text-slate-400 py-10">Aucun produit sélectionné</div>
          ) : (
            <ReorderLines lines={visibleLines} selectedId={selectedId} onQty={setQty} onRemove={removeLine} qtyRefs={qtyRefs} />
          )}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Fermer</Button>
          <Button type="button" className="bg-teal-700 hover:bg-teal-800" onClick={exportCsv} disabled={validCount === 0} data-testid="reorder-export-button">
            <Download className="w-4 h-4 mr-2" strokeWidth={1.5} />
            Exporter CSV ({validCount})
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
