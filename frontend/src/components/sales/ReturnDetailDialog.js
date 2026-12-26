import React from 'react';
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';

/** Détail d'un retour déjà enregistré. */
export const ReturnDetailDialog = ({ open, onOpenChange, selectedReturnDetail, formatAmount }) => {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>
            Détails du retour
            {selectedReturnDetail && (
              <span className="ml-2 font-mono text-sm font-normal text-amber-600 bg-amber-50 px-2 py-1 rounded">
                {selectedReturnDetail.return_number || `RET-${selectedReturnDetail.id?.substring(0, 8).toUpperCase()}`}
              </span>
            )}
          </DialogTitle>
        </DialogHeader>
        {selectedReturnDetail && (
          <div className="space-y-4">
            {/* Infos du retour */}
            <div className="p-4 bg-slate-50 rounded-lg space-y-2">
              <div className="flex justify-between text-sm">
                <span className="text-slate-500">Vente associée:</span>
                <span className="font-mono font-semibold text-teal-700">
                  {selectedReturnDetail.sale_number || `VNT-${selectedReturnDetail.sale_id?.substring(0, 8).toUpperCase()}`}
                </span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-slate-500">Date du retour:</span>
                <span className="font-medium">
                  {new Date(selectedReturnDetail.created_at).toLocaleString('fr-FR')}
                </span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-slate-500">Agent:</span>
                <span className="font-mono font-medium">
                  {selectedReturnDetail.employee_code || 'N/A'}
                </span>
              </div>
              {selectedReturnDetail.reason && (
                <div className="pt-2 border-t border-slate-200">
                  <span className="text-sm text-slate-500 block">Motif:</span>
                  <p className="text-sm text-amber-700 font-medium mt-1">
                    {selectedReturnDetail.reason}
                  </p>
                </div>
              )}
            </div>

            {/* Articles retournés */}
            <div>
              <h4 className="font-semibold text-slate-900 mb-2">Articles retournés</h4>
              <div className="space-y-2">
                {selectedReturnDetail.items?.map((item, index) => {
                  const itemName = item.product_name || item.name || 'Article inconnu';
                  const itemPrice = item.unit_price || item.price || 0;
                  const itemQuantity = item.quantity || 1;
                  const itemRefund = item.refund_amount ?? item.refund ?? (itemQuantity * itemPrice);
                  
                  return (
                    <div key={index} className="flex justify-between items-center p-3 bg-amber-50 rounded-lg border border-amber-100">
                      <div>
                        <p className="font-medium text-slate-900">{itemName}</p>
                        <p className="text-sm text-slate-500">
                          {itemQuantity} × {formatAmount(itemPrice)}
                        </p>
                      </div>
                      <span className="font-semibold text-amber-700">
                        {formatAmount(itemRefund)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {selectedReturnDetail.debt_refund > 0 && (
              <div className="flex justify-between items-center px-4 text-sm text-slate-600">
                <span>Déduit de la dette du client</span>
                <span className="font-semibold">{formatAmount(selectedReturnDetail.debt_refund)}</span>
              </div>
            )}

            {/* Total remboursé */}
            <div className="flex justify-between items-center p-4 bg-amber-100 rounded-lg border border-amber-200">
              <span className="text-lg font-semibold text-slate-900">Total remboursé:</span>
              <span className="text-2xl font-bold text-amber-700">
                {formatAmount(selectedReturnDetail.total_refund)}
              </span>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => onOpenChange(false)}>
                Fermer
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
