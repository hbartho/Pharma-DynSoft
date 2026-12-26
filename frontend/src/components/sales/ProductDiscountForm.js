import React, { useState } from 'react';
import { Input } from '../ui/input';
import { Button } from '../ui/button';

// Composant pour le formulaire de rabais par produit
export const ProductDiscountForm = ({ item, onApply, onCancel }) => {
  const [type, setType] = useState('percent');
  const [value, setValue] = useState(item.discount_value?.toString() || '');
  const [reason, setReason] = useState(item.discount_reason || '');

  const subtotal = item.price * item.quantity;
  const previewAmount = type === 'percent' 
    ? Math.round(subtotal * (parseFloat(value) || 0) / 100)
    : Math.min(parseFloat(value) || 0, subtotal);

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <div className="flex gap-1 bg-green-100 rounded-lg p-0.5">
          <button
            type="button"
            onClick={() => setType('percent')}
            className={`px-2 py-1 text-xs rounded-md transition-colors ${
              type === 'percent' ? 'bg-white text-green-800 shadow-sm' : 'text-green-600'
            }`}
          >
            %
          </button>
          <button
            type="button"
            onClick={() => setType('amount')}
            className={`px-2 py-1 text-xs rounded-md transition-colors ${
              type === 'amount' ? 'bg-white text-green-800 shadow-sm' : 'text-green-600'
            }`}
          >
            GNF
          </button>
        </div>
        <Input
          type="number"
          min="0"
          max={type === 'percent' ? 100 : subtotal}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Valeur"
          className="w-24 bg-white"
        />
        <Input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="Motif (optionnel)"
          className="flex-1 bg-white text-sm"
        />
      </div>
      <div className="flex items-center justify-between">
        <span className="text-sm text-green-600">
          Aperçu: -{type === 'percent' ? `${value || 0}%` : `${value || 0} GNF`} = -{previewAmount.toLocaleString()} GNF
        </span>
        <div className="flex gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
            Annuler
          </Button>
          <Button 
            type="button" 
            size="sm" 
            onClick={() => onApply(type, value, reason)}
            disabled={!value || parseFloat(value) <= 0}
            className="bg-green-600 hover:bg-green-700"
          >
            Appliquer
          </Button>
        </div>
      </div>
    </div>
  );
};
