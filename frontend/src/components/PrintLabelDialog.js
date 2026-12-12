/**
 * Composant d'impression d'étiquettes produits
 * - Génère des étiquettes avec nom, prix, code-barres et rayon
 * - Options : taille (petit/moyen/grand), quantité
 */
import React, { useRef, useEffect, useState } from 'react';
import { useReactToPrint } from 'react-to-print';
import JsBarcode from 'jsbarcode';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from './ui/dialog';
import { Button } from './ui/button';
import { Label } from './ui/label';
import { Input } from './ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';
import { Printer, Tag, Minus, Plus } from 'lucide-react';
import { useSettings } from '../contexts/SettingsContext';

// Tailles d'étiquettes en mm (converties en pixels à 96 DPI)
const LABEL_SIZES = {
  small: { width: 40, height: 25, name: 'Petit (40×25mm)', fontSize: 8, barcodeHeight: 20 },
  medium: { width: 60, height: 40, name: 'Moyen (60×40mm)', fontSize: 10, barcodeHeight: 30 },
  large: { width: 80, height: 50, name: 'Grand (80×50mm)', fontSize: 12, barcodeHeight: 40 },
};

// Conversion mm vers pixels (96 DPI)
const mmToPx = (mm) => Math.round(mm * 3.78);

// Composant d'une seule étiquette
const LabelItem = ({ product, category, size, formatAmount }) => {
  const barcodeRef = useRef(null);
  const sizeConfig = LABEL_SIZES[size];
  
  useEffect(() => {
    if (barcodeRef.current && product.barcode) {
      try {
        JsBarcode(barcodeRef.current, product.barcode, {
          format: 'CODE128',
          width: 1.5,
          height: sizeConfig.barcodeHeight,
          displayValue: true,
          fontSize: sizeConfig.fontSize - 2,
          margin: 2,
          textMargin: 1,
        });
      } catch (e) {
        console.warn('Barcode generation failed:', e);
      }
    }
  }, [product.barcode, sizeConfig]);

  return (
    <div
      className="label-item border border-dashed border-slate-300 bg-white flex flex-col justify-between overflow-hidden"
      style={{
        width: `${mmToPx(sizeConfig.width)}px`,
        height: `${mmToPx(sizeConfig.height)}px`,
        padding: `${mmToPx(2)}px`,
        pageBreakInside: 'avoid',
        boxSizing: 'border-box',
      }}
    >
      {/* Rayon (department) */}
      {category?.department && (
        <div
          className="text-center font-medium text-slate-500 uppercase tracking-wide truncate"
          style={{ fontSize: `${sizeConfig.fontSize - 2}px`, lineHeight: 1.2 }}
        >
          {category.department}
        </div>
      )}
      
      {/* Nom du produit */}
      <div
        className="text-center font-bold text-slate-900 leading-tight"
        style={{
          fontSize: `${sizeConfig.fontSize}px`,
          lineHeight: 1.2,
          display: '-webkit-box',
          WebkitLineClamp: 2,
          WebkitBoxOrient: 'vertical',
          overflow: 'hidden',
        }}
      >
        {product.name}
      </div>
      
      {/* Prix */}
      <div
        className="text-center font-bold text-slate-900"
        style={{ fontSize: `${sizeConfig.fontSize + 2}px` }}
      >
        {formatAmount(product.price)}
      </div>
      
      {/* Code-barres */}
      {product.barcode ? (
        <div className="flex justify-center">
          <svg ref={barcodeRef} className="barcode" />
        </div>
      ) : (
        <div
          className="text-center text-slate-400 italic"
          style={{ fontSize: `${sizeConfig.fontSize - 2}px` }}
        >
          {product.internal_reference || 'Sans code'}
        </div>
      )}
    </div>
  );
};

// Zone d'impression (cachée, utilisée par react-to-print)
const PrintableLabels = React.forwardRef(({ product, category, size, quantity, formatAmount }, ref) => {
  const labels = Array.from({ length: quantity }, (_, i) => i);
  const sizeConfig = LABEL_SIZES[size];
  
  return (
    <div ref={ref} className="print-area p-4">
      <style>
        {`
          @media print {
            @page {
              size: auto;
              margin: 5mm;
            }
            .print-area {
              padding: 0 !important;
            }
            .label-item {
              border: 1px solid #e2e8f0 !important;
              margin: 2mm;
              page-break-inside: avoid;
            }
          }
        `}
      </style>
      <div
        className="flex flex-wrap gap-2 justify-start"
        style={{ maxWidth: '210mm' }}
      >
        {labels.map((_, idx) => (
          <LabelItem
            key={idx}
            product={product}
            category={category}
            size={size}
            formatAmount={formatAmount}
          />
        ))}
      </div>
    </div>
  );
});

PrintableLabels.displayName = 'PrintableLabels';

// Dialog principal d'impression d'étiquettes
export const PrintLabelDialog = ({ product, category, open, onOpenChange }) => {
  const { formatAmount } = useSettings();
  const printRef = useRef(null);
  const [size, setSize] = useState('medium');
  const [quantity, setQuantity] = useState(1);

  const handlePrint = useReactToPrint({
    contentRef: printRef,
    documentTitle: `Etiquette_${product?.name?.replace(/\s+/g, '_') || 'produit'}`,
  });

  const incrementQuantity = () => setQuantity(q => Math.min(q + 1, 100));
  const decrementQuantity = () => setQuantity(q => Math.max(q - 1, 1));

  if (!product) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Tag className="w-5 h-5 text-teal-600" />
            Imprimer des étiquettes
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-4">
          {/* Produit sélectionné */}
          <div className="p-3 bg-slate-50 rounded-lg">
            <p className="font-medium text-slate-900">{product.name}</p>
            <p className="text-sm text-slate-500">
              Prix : {formatAmount(product.price)}
              {product.barcode && ` • Code : ${product.barcode}`}
            </p>
            {category?.department && (
              <p className="text-xs text-teal-600 mt-1">Rayon : {category.department}</p>
            )}
          </div>

          {/* Options */}
          <div className="grid grid-cols-2 gap-4">
            {/* Taille */}
            <div>
              <Label>Taille de l'étiquette</Label>
              <Select value={size} onValueChange={setSize}>
                <SelectTrigger className="mt-1" data-testid="label-size-select">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(LABEL_SIZES).map(([key, config]) => (
                    <SelectItem key={key} value={key}>
                      {config.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* Quantité */}
            <div>
              <Label>Quantité à imprimer</Label>
              <div className="flex items-center gap-2 mt-1">
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={decrementQuantity}
                  disabled={quantity <= 1}
                  data-testid="label-qty-minus"
                >
                  <Minus className="w-4 h-4" />
                </Button>
                <Input
                  type="number"
                  min={1}
                  max={100}
                  value={quantity}
                  onChange={(e) => setQuantity(Math.max(1, Math.min(100, parseInt(e.target.value) || 1)))}
                  className="w-16 text-center"
                  data-testid="label-qty-input"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={incrementQuantity}
                  disabled={quantity >= 100}
                  data-testid="label-qty-plus"
                >
                  <Plus className="w-4 h-4" />
                </Button>
              </div>
            </div>
          </div>

          {/* Aperçu */}
          <div>
            <Label className="mb-2 block">Aperçu</Label>
            <div className="border rounded-lg p-4 bg-white overflow-auto max-h-48">
              <LabelItem
                product={product}
                category={category}
                size={size}
                formatAmount={formatAmount}
              />
            </div>
          </div>
        </div>

        {/* Zone d'impression cachée */}
        <div className="hidden">
          <PrintableLabels
            ref={printRef}
            product={product}
            category={category}
            size={size}
            quantity={quantity}
            formatAmount={formatAmount}
          />
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Annuler
          </Button>
          <Button
            onClick={handlePrint}
            className="bg-teal-600 hover:bg-teal-700"
            data-testid="print-labels-btn"
          >
            <Printer className="w-4 h-4 mr-2" />
            Imprimer {quantity} étiquette{quantity > 1 ? 's' : ''}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default PrintLabelDialog;
