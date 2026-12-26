import React from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Clock, Loader2, Pause, Play, Trash2 } from 'lucide-react';
import { Button } from '../ui/button';

/** Ventes mises en attente : reprise ou annulation. */
export const PendingSalesDialog = ({
  open, onOpenChange, pendingSalesCount, pendingSalesLoading, pendingSales,
  formatTimeRemaining, formatAmount, handleCancelPendingSale, cancelPendingSale, handleResumePendingSale,
}) => {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[80vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>
            <div className="flex items-center gap-2">
              <Pause className="w-5 h-5 text-amber-500" />
              Ventes en attente
              {pendingSalesCount?.count > 0 && (
                <span className="bg-amber-500 text-white text-sm px-2 py-0.5 rounded-full">
                  {pendingSalesCount.count}
                </span>
              )}
            </div>
          </DialogTitle>
        </DialogHeader>
        
        <div className="space-y-4">
          {pendingSalesLoading ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="w-6 h-6 animate-spin text-slate-400" />
            </div>
          ) : pendingSales.length === 0 ? (
            <div className="text-center py-8 text-slate-500">
              <Pause className="w-12 h-12 mx-auto mb-3 text-slate-300" />
              <p>Aucune vente en attente</p>
            </div>
          ) : (
            <div className="space-y-3">
              {pendingSales.map((pending) => (
                <div 
                  key={pending.id}
                  className="border border-slate-200 rounded-xl p-4 hover:border-amber-300 hover:bg-amber-50/50 transition-colors"
                >
                  <div className="flex items-start justify-between">
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-2">
                        <span className="font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                          {pending.reference}
                        </span>
                        {pending.customer_name && (
                          <span className="text-sm text-slate-600">
                            • {pending.customer_name}
                          </span>
                        )}
                      </div>
                      
                      {/* Liste des produits */}
                      <div className="text-sm text-slate-600 mb-2">
                        {pending.items.slice(0, 3).map((item, idx) => (
                          <span key={idx}>
                            {item.product_name} x{item.quantity}
                            {idx < Math.min(pending.items.length, 3) - 1 && ', '}
                          </span>
                        ))}
                        {pending.items.length > 3 && (
                          <span className="text-slate-400"> +{pending.items.length - 3} autres</span>
                        )}
                      </div>
                      
                      {/* Info créateur et expiration */}
                      <div className="flex items-center gap-4 text-xs text-slate-500">
                        <span>
                          Par {pending.created_by_name}
                        </span>
                        <span className={`flex items-center gap-1 ${
                          pending.time_remaining_minutes < 60 ? 'text-red-500' : 
                          pending.time_remaining_minutes < 180 ? 'text-amber-500' : 'text-slate-500'
                        }`}>
                          <Clock className="w-3 h-3" />
                          {formatTimeRemaining(pending.time_remaining_minutes)}
                        </span>
                      </div>
                    </div>
                    
                    {/* Montant et actions */}
                    <div className="text-right ml-4">
                      <p className="font-bold text-lg text-slate-900 mb-2" style={{ fontFamily: 'Manrope, sans-serif' }}>
                        {formatAmount(pending.total)}
                      </p>
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleCancelPendingSale(pending)}
                          className="text-red-600 hover:text-red-700 hover:bg-red-50"
                          disabled={cancelPendingSale.isPending}
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                        <Button
                          size="sm"
                          onClick={() => handleResumePendingSale(pending)}
                          className="bg-amber-500 hover:bg-amber-600 text-white"
                          disabled={cancelPendingSale.isPending}
                        >
                          <Play className="w-4 h-4 mr-1" />
                          Reprendre
                        </Button>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
          
          <div className="text-xs text-slate-400 text-center pt-2 border-t">
            Les ventes en attente expirent automatiquement après 24 heures
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
