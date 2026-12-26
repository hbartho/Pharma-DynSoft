import React, { useRef, useState } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from './ui/dialog';
import { Button } from './ui/button';
import { FileSpreadsheet, Download, Upload, CheckCircle2, AlertCircle, Copy, Loader2, ArrowLeft, Info, FolderPlus } from 'lucide-react';
import { toast } from 'sonner';
import api from '../services/api';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const MAX_IMPORT_BYTES = 2 * 1024 * 1024;

const downloadTemplate = async () => {
  try {
    const res = await api.get('/products/import/template', { responseType: 'blob' });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement('a');
    a.href = url; a.download = 'modele_import_produits.xlsx'; a.click();
    URL.revokeObjectURL(url);
  } catch { toast.error('Téléchargement du modèle impossible'); }
};

const STATUS = {
  ok: { label: 'À créer', cls: 'text-emerald-700', row: 'border-t', Icon: CheckCircle2 },
  duplicate: { label: 'Ignoré', cls: 'text-amber-700', row: 'border-t bg-amber-50/60', Icon: Copy },
  error: { label: 'Erreur', cls: 'text-red-700', row: 'border-t bg-red-50/60', Icon: AlertCircle },
};

export const ProductImportDialog = ({ open, onOpenChange, onImportComplete }) => {
  const fileRef = useRef(null);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [committing, setCommitting] = useState(false);

  const pick = (f) => {
    if (f && f.size > MAX_IMPORT_BYTES) { toast.error('Fichier trop volumineux (2 Mo max)'); return; }
    setFile(f || null);
  };
  const reset = () => { setFile(null); setPreview(null); setResult(null); if (fileRef.current) fileRef.current.value = ''; };
  const close = (o) => { if (!o) reset(); onOpenChange(o); };

  const send = async (path) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.post(path, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
  };

  const analyze = async () => {
    if (!file) return;
    setLoading(true);
    try {
      const res = await send('/products/import/preview');
      setPreview(res.data);
      if (res.data.summary.ok === 0) toast.warning('Aucun nouveau produit à créer dans ce fichier');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Fichier illisible');
    } finally { setLoading(false); }
  };

  const commit = async () => {
    setCommitting(true);
    try {
      const res = await send('/products/import/commit');
      setResult(res.data);
      toast.success(`${res.data.summary.created} produit(s) créé(s)`);
      onImportComplete?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Erreur lors de l'import");
    } finally { setCommitting(false); }
  };

  const ok = preview?.summary?.ok || 0;

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="max-w-5xl max-h-[90vh] overflow-y-auto" data-testid="product-import-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2" style={{ fontFamily: 'Manrope, sans-serif' }}>
            <FileSpreadsheet className="w-5 h-5 text-teal-700" strokeWidth={1.5} /> Importer de nouveaux produits (Excel / CSV)
          </DialogTitle>
          <DialogDescription>
            Colonnes : CIP, Description (nom du produit, obligatoire), DCI, Catégorie. Seules les fiches produits sont créées :
            le stock et les prix s’ajoutent ensuite via « Approvisionnements ». Un produit dont le CIP ou le nom existe déjà est ignoré.
          </DialogDescription>
        </DialogHeader>

        {result ? (
          <div className="space-y-4" data-testid="product-import-result">
            <div className="p-4 bg-emerald-50 rounded-lg flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-emerald-600 mt-0.5" />
              <div className="text-sm text-emerald-900">
                <p className="font-semibold" data-testid="product-import-created">{result.summary.created} produit(s) créé(s)</p>
                {result.created_categories.length > 0 && (
                  <p className="mt-1">Catégorie(s) créée(s) : {result.created_categories.join(', ')}</p>
                )}
              </div>
            </div>
            {result.skipped.length > 0 && (
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-sm" data-testid="product-import-skipped">
                <p className="font-semibold text-amber-800">{result.skipped.length} ligne(s) non importée(s) :</p>
                <ul className="mt-1 space-y-0.5 text-amber-800 max-h-48 overflow-y-auto">
                  {result.skipped.map((r) => (
                    <li key={r.line}>Ligne {r.line}{r.name ? ` — ${r.name}` : ''} : {r.reason}</li>
                  ))}
                </ul>
              </div>
            )}
            <DialogFooter className="gap-2">
              <Button variant="outline" onClick={reset} data-testid="product-import-another">Importer un autre fichier</Button>
              <Button onClick={() => close(false)} className="bg-teal-700 hover:bg-teal-800" data-testid="product-import-close">Fermer</Button>
            </DialogFooter>
          </div>
        ) : !preview ? (
          <div className="space-y-5">
            <Button variant="outline" size="sm" onClick={downloadTemplate} data-testid="product-import-template">
              <Download className="w-4 h-4 mr-2" strokeWidth={1.5} />Modèle Excel
            </Button>
            <div
              className="border-2 border-dashed border-teal-200 rounded-xl p-8 text-center bg-teal-50/40 cursor-pointer hover:bg-teal-50"
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files?.[0]; if (f) pick(f); }}
              data-testid="product-import-dropzone"
            >
              <Upload className="w-8 h-8 mx-auto text-teal-600 mb-2" strokeWidth={1.5} />
              <p className="text-sm text-slate-700">{file ? <strong>{file.name}</strong> : 'Cliquez ou glissez votre fichier ici'}</p>
              <p className="text-xs text-slate-400 mt-1">.xlsx ou .csv — 2 Mo max</p>
              <input ref={fileRef} type="file" accept=".csv,.xlsx,.xlsm,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" className="hidden" onChange={(e) => pick(e.target.files?.[0])} data-testid="product-import-file-input" />
            </div>
            <DialogFooter>
              <Button onClick={analyze} disabled={!file || loading} className="bg-teal-700 hover:bg-teal-800" data-testid="product-import-analyze">
                {loading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <FileSpreadsheet className="w-4 h-4 mr-2" strokeWidth={1.5} />}
                Analyser le fichier
              </Button>
            </DialogFooter>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-3 text-sm" data-testid="product-import-summary">
              <span className="px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 flex items-center gap-1"><CheckCircle2 className="w-4 h-4" /> {ok} produit(s) à créer</span>
              {preview.summary.duplicates > 0 && <span className="px-3 py-1 rounded-full bg-amber-50 text-amber-700 flex items-center gap-1"><Copy className="w-4 h-4" /> {preview.summary.duplicates} ignoré(s) (déjà existant ou en double)</span>}
              {preview.summary.errors > 0 && <span className="px-3 py-1 rounded-full bg-red-50 text-red-700 flex items-center gap-1"><AlertCircle className="w-4 h-4" /> {preview.summary.errors} en erreur</span>}
            </div>
            {preview.new_categories.length > 0 && (
              <div className="p-3 bg-sky-50 border border-sky-200 rounded-lg text-sm text-sky-800 flex items-start gap-2" data-testid="product-import-new-categories">
                <FolderPlus className="w-4 h-4 mt-0.5 flex-shrink-0" />
                <span>Nouvelle(s) catégorie(s) créée(s) automatiquement : <strong>{preview.new_categories.join(', ')}</strong></span>
              </div>
            )}
            {preview.ignored_columns.length > 0 && (
              <div className="p-3 bg-slate-50 border rounded-lg text-sm text-slate-600 flex items-start gap-2" data-testid="product-import-ignored-columns">
                <Info className="w-4 h-4 mt-0.5 flex-shrink-0" />
                <span>Colonnes ignorées : {preview.ignored_columns.join(', ')}. Le stock et les prix s’ajoutent via « Approvisionnements ».</span>
              </div>
            )}

            <div className="border rounded-lg overflow-auto max-h-[45vh]">
              <ResponsiveTable className="w-full text-xs">
                <thead className="bg-slate-50 sticky top-0">
                  <tr className="text-left text-slate-500">
                    <th className="px-2 py-2">Ligne</th><th className="px-2 py-2">CIP</th><th className="px-2 py-2">Produit</th>
                    <th className="px-2 py-2">DCI</th><th className="px-2 py-2">Catégorie</th><th className="px-2 py-2">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.rows.map((r) => {
                    const s = STATUS[r.status];
                    return (
                      <tr key={r.line} className={s.row} data-testid={`product-import-row-${r.line}`}>
                        <td className="px-2 py-1.5 text-slate-400">{r.line}</td>
                        <td className="px-2 py-1.5 font-mono">{r.barcode || '—'}</td>
                        <td className="px-2 py-1.5 font-medium text-slate-800">{r.name || '—'}</td>
                        <td className="px-2 py-1.5 text-slate-600">{r.dci || '—'}</td>
                        <td className="px-2 py-1.5">
                          {r.category || '—'}
                          {r.category && r.new_category && <span className="ml-1 text-[10px] text-sky-600">(nouvelle)</span>}
                        </td>
                        <td className="px-2 py-1.5">
                          <span className={`${s.cls} flex items-center gap-1`}><s.Icon className="w-3.5 h-3.5 flex-shrink-0" /> {r.reason || s.label}</span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </ResponsiveTable>
            </div>

            <DialogFooter className="gap-2">
              <Button variant="outline" onClick={() => setPreview(null)} data-testid="product-import-back"><ArrowLeft className="w-4 h-4 mr-2" />Autre fichier</Button>
              <Button onClick={commit} disabled={ok === 0 || committing} className="bg-teal-700 hover:bg-teal-800" data-testid="product-import-submit">
                {committing ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Upload className="w-4 h-4 mr-2" strokeWidth={1.5} />}
                Créer {ok} produit{ok > 1 ? 's' : ''}
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default ProductImportDialog;
