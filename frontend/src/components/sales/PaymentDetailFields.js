import React from 'react';
import { Info } from 'lucide-react';
import { Input } from '../ui/input';
import { Label } from '../ui/label';

const COLORS = {
  orange: { box: 'bg-orange-50 border-orange-200', text: 'text-orange-700', label: 'text-orange-800' },
  blue: { box: 'bg-blue-50 border-blue-200', text: 'text-blue-700', label: 'text-blue-800' },
  purple: { box: 'bg-purple-50 border-purple-200', text: 'text-purple-700', label: 'text-purple-800' },
  green: { box: 'bg-green-50 border-green-200', text: 'text-green-700', label: 'text-green-800' },
  yellow: { box: 'bg-yellow-50 border-yellow-200', text: 'text-yellow-700', label: 'text-yellow-800' },
  red: { box: 'bg-red-50 border-red-200', text: 'text-red-700', label: 'text-red-800' },
  default: { box: 'bg-slate-50 border-slate-200', text: 'text-slate-700', label: 'text-slate-800' },
};

/** Paiement par téléphone (Orange Money, MTN Money…) : aucun opérateur n'est relié, DynPharma note seulement la référence. */
export const isPhonePayment = (method) => !!method && (method.icon === 'smartphone' || /money|momo/i.test(method.code || ''));

/** Champs demandés par un moyen de paiement (n°, référence, banque…). Clés des valeurs : « code_champ ». */
export const PaymentDetailFields = ({ method, values, onChange, icon, testPrefix, compact = false }) => {
  const fields = method?.required_fields || [];
  const phone = isPhonePayment(method);
  if (!method || (!fields.length && !phone)) return null;
  const colors = COLORS[method.color] || COLORS.default;

  const update = (field, raw) => {
    // Longueur limitée = suite de chiffres (4 derniers chiffres de la carte)
    const value = field.maxLength && field.type !== 'tel' ? raw.replace(/\D/g, '').slice(0, field.maxLength) : raw;
    onChange((prev) => ({ ...prev, [`${method.code}_${field.name}`]: value }));
  };

  return (
    <div className={`${compact ? 'p-3 space-y-2' : 'p-4 space-y-3'} rounded-lg border ${colors.box}`}>
      <div className={`flex items-center gap-2 text-sm font-medium ${colors.text}`}>
        {icon}
        Détails {method.name}
      </div>
      {fields.length > 0 && (
        <div className={`grid ${compact || fields.length < 3 ? 'grid-cols-2 gap-2' : 'grid-cols-3 gap-3'}`}>
          {fields.map((field) => (
            <div key={field.name}>
              <Label className={`${compact ? 'text-xs' : 'text-sm'} ${colors.label}`}>
                {field.label} {field.required && <span className="text-red-500">*</span>}
              </Label>
              <Input
                type={field.type || 'text'}
                maxLength={field.type === 'tel' ? undefined : field.maxLength}
                value={values[`${method.code}_${field.name}`] || ''}
                onChange={(e) => update(field, e.target.value)}
                placeholder={field.placeholder || ''}
                className={`mt-1 bg-white ${compact ? 'h-9 text-sm' : ''}`}
                data-testid={`${testPrefix}${field.name}`}
              />
            </div>
          ))}
        </div>
      )}
      {phone && (
        <p className={`flex items-start gap-1.5 text-xs ${colors.label}`} data-testid={`${testPrefix}notice`}>
          <Info className="w-3.5 h-3.5 shrink-0 mt-px" />
          Paiement non vérifié par le logiciel : contrôlez la réception sur le téléphone du commerce avant de valider.
        </p>
      )}
    </div>
  );
};
