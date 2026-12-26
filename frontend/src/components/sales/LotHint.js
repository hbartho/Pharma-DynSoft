import React from 'react';

// Lot à sortir en premier (celui qui expire le plus tôt) et périmés à écarter
export const LotHint = ({ lot, prefix, testId }) => {
  if (!lot || (!lot.expiration_date && !lot.expired)) return null;
  return (
    <p className="text-xs text-slate-500" data-testid={testId}>
      {lot.expiration_date && `${prefix} : ${lot.lot_number || 'sans numéro'}, exp. ${new Date(`${lot.expiration_date}T00:00`).toLocaleDateString('fr-FR')}`}
      {lot.expired > 0 && <span className="text-red-600">{lot.expiration_date ? ' · ' : ''}{lot.expired} périmé{lot.expired > 1 ? 's' : ''} à écarter</span>}
    </p>
  );
};
