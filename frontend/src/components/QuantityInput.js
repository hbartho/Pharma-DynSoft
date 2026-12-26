import React, { useState } from 'react';
import { Input } from './ui/input';

/**
 * Saisie d'une quantité : entière, ou décimale (3 chiffres) pour un produit vendu au poids.
 * Le texte tapé reste affiché pendant la saisie (« 0. » avant « 0.25 ») ; à la sortie du champ, la quantité retenue s'affiche.
 */
export const QuantityInput = ({ value, onCommit, decimal = false, allowZero = false, ...props }) => {
  const [text, setText] = useState(null);

  const handleChange = (e) => {
    setText(e.target.value);
    const quantity = decimal ? Math.round(parseFloat(e.target.value) * 1000) / 1000 : parseInt(e.target.value, 10);
    if (quantity > 0) onCommit(quantity);
    else if (allowZero) onCommit(0);
  };

  return (
    <Input
      type="number"
      min={allowZero ? '0' : decimal ? '0.001' : '1'}
      step={decimal ? 'any' : '1'}
      value={text ?? value}
      onChange={handleChange}
      onBlur={() => setText(null)}
      {...props}
    />
  );
};
