/**
 * Import CSV pour Boutiques
 * Modèle simplifié sans champs pharmaceutiques (CIP, non_remboursable, péremption)
 */
import React, { useState, useRef } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from './ui/dialog';
import { Button } from './ui/button';
import { Label } from './ui/label';
import { Input } from './ui/input';
import { Progress } from './ui/progress';
import { FileSpreadsheet, Download, Upload, AlertTriangle, CheckCircle, XCircle, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import api from '../services/api';
import { ResponsiveTable } from '@/components/ui/responsive-table';

// Colonnes du modèle CSV boutique
const CSV_COLUMNS = [
  { key: 'name', label: 'Nom *', required: true, example: 'Pommes Golden' },
  { key: 'purchase_price', label: 'Prix achat', required: false, example: '2500' },
  { key: 'selling_price', label: 'Prix vente *', required: true, example: '3500' },
  { key: 'category', label: 'Catégorie', required: false, example: 'Fruits' },
  { key: 'unit', label: 'Unité', required: false, example: 'kg' },
  { key: 'barcode', label: 'Code-barres', required: false, example: '3760001234567' },
  { key: 'stock', label: 'Stock initial', required: false, example: '50' },
  { key: 'sold_by_weight', label: 'Vente au poids', required: false, example: 'oui' },
  { key: 'department', label: 'Rayon', required: false, example: 'Alimentaire' },
];

// Générer le modèle CSV
const generateTemplate = () => {
  const header = CSV_COLUMNS.map(c => c.label.replace(' *', '')).join(';');
  const example = CSV_COLUMNS.map(c => c.example).join(';');
  return `${header}\n${example}\n`;
};

// Parser une ligne CSV
const parseCSVLine = (line) => {
  // Support des virgules et points-virgules comme séparateurs
  const separator = line.includes(';') ? ';' : ',';
  const values = [];
  let current = '';
  let inQuotes = false;
  
  for (let i = 0; i < line.length; i++) {
    const char = line[i];
    if (char === '"') {
      inQuotes = !inQuotes;
    } else if (char === separator && !inQuotes) {
      values.push(current.trim());
      current = '';
    } else {
      current += char;
    }
  }
  values.push(current.trim());
  return values;
};

// Composant principal
export const ShopImportCSVDialog = ({ open, onOpenChange, categories, units, onImportComplete }) => {
  const fileInputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [importing, setImporting] = useState(false);
  const [progress, setProgress] = useState(0);
  const [results, setResults] = useState(null);

  // Télécharger le modèle
  const downloadTemplate = () => {
    const template = generateTemplate();
    const blob = new Blob(['\uFEFF' + template], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'modele_import_boutique.csv';
    link.click();
    URL.revokeObjectURL(url);
    toast.success('Modèle téléchargé');
  };

  // Gérer la sélection de fichier
  const handleFileSelect = (e) => {
    const selectedFile = e.target.files?.[0];
    if (!selectedFile) return;
    
    if (!selectedFile.name.endsWith('.csv')) {
      toast.error('Veuillez sélectionner un fichier CSV');
      return;
    }
    
    if (selectedFile.size > 2 * 1024 * 1024) {
      toast.error('Fichier trop volumineux (2 Mo max)');
      return;
    }
    
    setFile(selectedFile);
    setResults(null);
    
    // Prévisualiser les premières lignes
    const reader = new FileReader();
    reader.onload = (event) => {
      const content = event.target.result;
      const lines = content.split(/\r?\n/).filter(l => l.trim());
      
      if (lines.length < 2) {
        toast.error('Le fichier doit contenir au moins une ligne de données');
        setFile(null);
        return;
      }
      
      const header = parseCSVLine(lines[0]);
      const previewRows = lines.slice(1, 6).map(line => parseCSVLine(line));
      
      setPreview({
        header,
        rows: previewRows,
        totalRows: lines.length - 1,
      });
    };
    reader.readAsText(selectedFile, 'UTF-8');
  };

  // Importer les données
  const handleImport = async () => {
    if (!file || !preview) return;
    
    setImporting(true);
    setProgress(0);
    
    const reader = new FileReader();
    reader.onload = async (event) => {
      const content = event.target.result;
      const lines = content.split(/\r?\n/).filter(l => l.trim());
      const header = parseCSVLine(lines[0]);
      
      // Mapper les colonnes
      const columnMap = {};
      CSV_COLUMNS.forEach(col => {
        const idx = header.findIndex(h => 
          h.toLowerCase().includes(col.key) || 
          h.toLowerCase().includes(col.label.toLowerCase().replace(' *', ''))
        );
        if (idx !== -1) columnMap[col.key] = idx;
      });
      
      const successes = [];
      const errors = [];
      
      for (let i = 1; i < lines.length; i++) {
        const line = lines[i];
        if (!line.trim()) continue;
        
        const values = parseCSVLine(line);
        const row = i;
        
        try {
          // Extraire les valeurs
          const name = columnMap.name !== undefined ? values[columnMap.name]?.trim() : '';
          const purchasePrice = columnMap.purchase_price !== undefined ? parseFloat(values[columnMap.purchase_price]) || 0 : 0;
          const sellingPrice = columnMap.selling_price !== undefined ? parseFloat(values[columnMap.selling_price]) || 0 : 0;
          const categoryName = columnMap.category !== undefined ? values[columnMap.category]?.trim() : '';
          const unitName = columnMap.unit !== undefined ? values[columnMap.unit]?.trim() : '';
          const barcode = columnMap.barcode !== undefined ? values[columnMap.barcode]?.trim() : '';
          const stock = columnMap.stock !== undefined ? parseFloat(values[columnMap.stock]) || 0 : 0;
          const soldByWeight = columnMap.sold_by_weight !== undefined ? 
            ['oui', 'yes', 'true', '1', 'o'].includes((values[columnMap.sold_by_weight] || '').toLowerCase()) : false;
          const department = columnMap.department !== undefined ? values[columnMap.department]?.trim() : '';
          
          if (!name) {
            errors.push({ row, error: 'Nom manquant' });
            continue;
          }
          if (!sellingPrice || sellingPrice <= 0) {
            errors.push({ row, error: `Prix de vente invalide pour "${name}"` });
            continue;
          }
          
          // Trouver ou créer la catégorie
          let categoryId = null;
          if (categoryName) {
            const existingCat = categories.find(c => 
              c.name.toLowerCase() === categoryName.toLowerCase()
            );
            if (existingCat) {
              categoryId = existingCat.id;
            } else {
              // Créer la catégorie
              try {
                const catResponse = await api.post('/categories', { 
                  name: categoryName,
                  department: department || null
                });
                categoryId = catResponse.data.id;
              } catch (e) {
                console.warn(`Catégorie "${categoryName}" non créée:`, e);
              }
            }
          }
          
          // Trouver l'unité
          let unitId = null;
          if (unitName) {
            const existingUnit = units.find(u => 
              u.name.toLowerCase() === unitName.toLowerCase() ||
              u.abbreviation?.toLowerCase() === unitName.toLowerCase()
            );
            if (existingUnit) {
              unitId = existingUnit.id;
            }
          }
          
          // Créer le produit
          const productData = {
            name,
            purchase_price: purchasePrice,
            price: sellingPrice,
            category_id: categoryId,
            unit_id: unitId,
            barcode: barcode || null,
            stock: stock,
            sold_by_weight: soldByWeight,
          };
          
          await api.post('/products', productData);
          successes.push({ row, name });
          
        } catch (err) {
          errors.push({ row, error: err.response?.data?.detail || err.message });
        }
        
        setProgress(Math.round((i / (lines.length - 1)) * 100));
      }
      
      setResults({ successes, errors });
      setImporting(false);
      
      if (successes.length > 0) {
        toast.success(`${successes.length} produit(s) importé(s)`);
        onImportComplete?.();
      }
      if (errors.length > 0) {
        toast.error(`${errors.length} erreur(s) lors de l'import`);
      }
    };
    
    reader.readAsText(file, 'UTF-8');
  };

  // Réinitialiser
  const reset = () => {
    setFile(null);
    setPreview(null);
    setResults(null);
    setProgress(0);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) reset(); onOpenChange(o); }}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileSpreadsheet className="w-5 h-5 text-sky-600" />
            Import CSV Boutique
          </DialogTitle>
          <DialogDescription>
            Importez vos articles depuis un fichier CSV. Format simplifié sans champs pharmaceutiques.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-4">
          {/* Télécharger le modèle */}
          <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg">
            <div>
              <p className="font-medium text-slate-900">Modèle CSV</p>
              <p className="text-sm text-slate-500">Téléchargez le modèle avec les colonnes attendues</p>
            </div>
            <Button variant="outline" onClick={downloadTemplate} data-testid="download-template">
              <Download className="w-4 h-4 mr-2" />
              Télécharger
            </Button>
          </div>

          {/* Sélection de fichier */}
          <div>
            <Label>Fichier CSV à importer</Label>
            <div className="mt-1 flex gap-2">
              <Input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                onChange={handleFileSelect}
                disabled={importing}
                data-testid="csv-file-input"
              />
            </div>
          </div>

          {/* Aperçu */}
          {preview && !results && (
            <div className="border rounded-lg overflow-hidden">
              <div className="p-2 bg-slate-100 text-sm font-medium text-slate-700">
                Aperçu ({preview.totalRows} ligne{preview.totalRows > 1 ? 's' : ''})
              </div>
              <div className="overflow-x-auto">
                <ResponsiveTable className="w-full text-sm">
                  <thead>
                    <tr className="bg-slate-50">
                      {preview.header.slice(0, 6).map((h, i) => (
                        <th key={i} className="px-2 py-1 text-left font-medium text-slate-600">{h}</th>
                      ))}
                      {preview.header.length > 6 && <th className="px-2 py-1">...</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((row, i) => (
                      <tr key={i} className="border-t">
                        {row.slice(0, 6).map((cell, j) => (
                          <td key={j} className="px-2 py-1 text-slate-700">{cell || '-'}</td>
                        ))}
                        {row.length > 6 && <td className="px-2 py-1">...</td>}
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              </div>
            </div>
          )}

          {/* Progression */}
          {importing && (
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-sky-600" />
                <span className="text-sm text-slate-600">Import en cours...</span>
              </div>
              <Progress value={progress} className="h-2" />
            </div>
          )}

          {/* Résultats */}
          {results && (
            <div className="space-y-3">
              {results.successes.length > 0 && (
                <div className="p-3 bg-emerald-50 rounded-lg flex items-start gap-2">
                  <CheckCircle className="w-5 h-5 text-emerald-600 flex-shrink-0 mt-0.5" />
                  <div>
                    <p className="font-medium text-emerald-800">
                      {results.successes.length} produit(s) importé(s) avec succès
                    </p>
                  </div>
                </div>
              )}
              {results.errors.length > 0 && (
                <div className="p-3 bg-red-50 rounded-lg">
                  <div className="flex items-start gap-2 mb-2">
                    <XCircle className="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" />
                    <p className="font-medium text-red-800">
                      {results.errors.length} erreur(s)
                    </p>
                  </div>
                  <ul className="text-sm text-red-700 ml-7 space-y-1 max-h-32 overflow-y-auto">
                    {results.errors.slice(0, 10).map((err, i) => (
                      <li key={i}>Ligne {err.row}: {err.error}</li>
                    ))}
                    {results.errors.length > 10 && (
                      <li>... et {results.errors.length - 10} autre(s) erreur(s)</li>
                    )}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {results ? 'Fermer' : 'Annuler'}
          </Button>
          {!results && (
            <Button
              onClick={handleImport}
              disabled={!preview || importing}
              className="bg-sky-600 hover:bg-sky-700"
              data-testid="import-csv-btn"
            >
              {importing ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Import...
                </>
              ) : (
                <>
                  <Upload className="w-4 h-4 mr-2" />
                  Importer {preview?.totalRows || 0} ligne(s)
                </>
              )}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default ShopImportCSVDialog;
