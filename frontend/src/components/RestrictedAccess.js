import React from 'react';
import { Timer } from 'lucide-react';
import { Button } from './ui/button';

// Bandeau affiché à la place d'une page quand le pharmacien ou le caissier n'a pas de caisse ouverte
export const RestrictedAccess = ({ eligibility, onOpenShift }) => (
  <div className="p-6 bg-amber-50 rounded-xl border border-amber-200" data-testid="restricted-access">
    <div className="flex items-start gap-4">
      <div className="p-2 bg-amber-100 rounded-lg">
        <Timer className="w-6 h-6 text-amber-600" />
      </div>
      <div>
        <h3 className="font-semibold text-amber-800">Accès restreint - {eligibility && !eligibility.is_eligible ? 'Hors horaires de travail' : 'Aucun shift ouvert'}</h3>
        <p className="text-sm text-amber-700 mt-1">
          {eligibility?.reason || 'Ouvrez votre caisse pour accéder à cette page.'}
        </p>
        {eligibility?.schedule && (
          <p className="text-sm text-amber-600 mt-2">
            <strong>Horaires prévus :</strong> {eligibility.schedule.start_time} - {eligibility.schedule.end_time}
          </p>
        )}
        {eligibility?.current_time && (
          <p className="text-xs text-amber-500 mt-1">Heure actuelle : {eligibility.current_time}</p>
        )}
        {eligibility?.is_eligible && (
          <Button onClick={onOpenShift} className="mt-3 bg-teal-700 hover:bg-teal-800" data-testid="restricted-open-shift">Ouvrir ma caisse</Button>
        )}
      </div>
    </div>
  </div>
);
