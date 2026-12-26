import React from 'react';
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { QuantityInput } from '../QuantityInput';
import { Label } from '../ui/label';
import { Input } from '../ui/input';
import { Button } from '../ui/button';
import { RotateCcw } from 'lucide-react';

/** Retour d'articles : quantités, motif et répartition calculée par le serveur. */
export const ReturnDialog = ({
  open, onOpenChange, selectedSale, returnItems, formatAmount,
  updateReturnQuantity, returnReason, setReturnReason, returnSplit, calculateRefundTotal,
  handleReturnSubmit, createReturn,
}) => {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>
            Retour d&apos;articles
            {selectedSale && (
              <span className="ml-2 font-mono text-sm font-normal text-teal-600 bg-teal-50 px-2 py-1 rounded">
                {selectedSale.sale_number || `VNT-${selectedSale.id?.substring(0, 8).toUpperCase()}`}
              </span>
            )}
          </DialogTitle>
        </DialogHeader>
        {selectedSale && (
          <div className="space-y-4">
            <div className="text-sm text-slate-500 bg-amber-50 p-3 rounded-lg border border-amber-200">
              <p className="font-medium text-amber-800">⚠️ Note importante</p>
              <p className="text-amber-700 mt-1">
                Le retour créera une nouvelle entrée dans l&apos;historique des opérations. 
                La vente originale ne sera pas modifiée.
              </p>
            </div>
            
            <div>
              <p className="text-sm font-medium text-slate-700 mb-2">Sélectionnez les articles à retourner :</p>
              <div className="space-y-2 max-h-60 overflow-y-auto">
                {returnItems.map((item) => {
                  const maxReturn = Math.round((item.sold_quantity - item.returned_quantity) * 1000) / 1000;
                  const isFullyReturned = maxReturn <= 0;
                  return (
                    <div 
                      key={item.product_id} 
                      className={`flex items-center justify-between p-3 rounded-lg ${
                        isFullyReturned ? 'bg-slate-100 opacity-60' : 'bg-slate-50'
                      }`}
                    >
                      <div className="flex-1">
                        <p className="font-medium text-slate-900">{item.name}</p>
                        <p className="text-sm text-slate-500">
                          {formatAmount(item.price)} × {item.sold_quantity} vendu(s)
                          {item.returned_quantity > 0 && (
                            <span className="text-amber-600 ml-2">
                              ({item.returned_quantity} déjà retourné)
                            </span>
                          )}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {isFullyReturned ? (
                          <span className="text-xs text-slate-500 bg-slate-200 px-2 py-1 rounded">
                            Tout retourné
                          </span>
                        ) : (
                          <>
                            <QuantityInput
                              decimal={item.decimal}
                              allowZero
                              max={maxReturn}
                              value={item.return_quantity}
                              onCommit={(qty) => updateReturnQuantity(item.product_id, qty)}
                              className="w-20 text-center"
                              data-testid={`return-qty-${item.product_id}`}
                            />
                            <span className="text-xs text-slate-400">/ {maxReturn}</span>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div>
              <Label htmlFor="return-reason">
                Motif du retour <span className="text-red-500">*</span>
              </Label>
              <Input
                id="return-reason"
                placeholder="Ex: Produit endommagé, erreur de commande..."
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                className={`mt-1 ${!returnReason.trim() && 'border-red-300 focus:border-red-500'}`}
                required
              />
              {!returnReason.trim() && (
                <p className="text-xs text-red-500 mt-1">Ce champ est obligatoire</p>
              )}
            </div>

            <div className="p-4 bg-amber-50 rounded-lg border border-amber-200 space-y-2" data-testid="return-refund-box">
              <div className="flex justify-between items-center">
                <span className="text-lg font-semibold text-slate-900">{returnSplit ? 'À rendre au client :' : 'Remboursement (estimation) :'}</span>
                <span className="text-2xl font-bold text-amber-700" data-testid="return-client-refund">
                  {formatAmount(returnSplit ? returnSplit.client_refund : calculateRefundTotal())}
                </span>
              </div>
              {returnSplit && returnSplit.debt_refund > 0 && (
                <div className="flex justify-between items-start text-sm border-t border-amber-200 pt-2" data-testid="return-debt-part">
                  <span className="text-slate-700">
                    Déduit de la dette
                    <span className="block text-xs text-slate-500">Cette partie n'avait pas encore été payée par le client</span>
                  </span>
                  <span className="font-semibold text-slate-900 whitespace-nowrap">{formatAmount(returnSplit.debt_refund)}</span>
                </div>
              )}
              {returnSplit && returnSplit.insurer_refund > 0 && (
                <div className="flex justify-between items-start text-sm border-t border-amber-200 pt-2" data-testid="return-insurer-part">
                  <span className="text-slate-700">
                    Part assureur{returnSplit.insurer_name ? ` (${returnSplit.insurer_name})` : ''}
                    <span className="block text-xs text-slate-500">
                      {returnSplit.insurer_mode === 'credit'
                        ? 'Vente déjà réglée par l\'assureur : un avoir sera déduit du prochain bordereau'
                        : 'Déduite de la créance assureur (non remboursée en caisse)'}
                    </span>
                  </span>
                  <span className="font-semibold text-teal-800 whitespace-nowrap">{formatAmount(returnSplit.insurer_refund)}</span>
                </div>
              )}
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => onOpenChange(false)}>
                Annuler
              </Button>
              <Button 
                onClick={handleReturnSubmit}
                className="bg-amber-600 hover:bg-amber-700"
                disabled={!returnItems.some(i => i.return_quantity > 0) || !returnReason.trim() || createReturn.isPending}
              >
                <RotateCcw className="w-4 h-4 mr-2" />
                Confirmer le retour
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
