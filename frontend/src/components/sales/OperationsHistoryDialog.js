import React from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Eye, Loader2, RotateCcw, ShoppingCart } from 'lucide-react';

/** Historique des opérations (ventes et retours), chargé au défilement. */
export const OperationsHistoryDialog = ({
  open, onOpenChange, totalOperations, historyFilter, setHistoryFilter,
  operationsHistory, historyScrollRef, historyHasNext, historyFetchingNext, fetchNextHistoryPage,
  historyLoading, getAgentBadgeStyles, formatAmount, setSelectedReturnDetail, setShowReturnDetailDialog,
}) => {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[80vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>
            Historique des opérations
            <span className="ml-2 text-sm font-normal text-slate-500">
              ({totalOperations} total)
            </span>
          </DialogTitle>
        </DialogHeader>
        
        {/* Filtres */}
        <div className="flex flex-wrap gap-2 mb-4">
          <Button 
            variant={historyFilter === 'all' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setHistoryFilter('all')}
            className={historyFilter === 'all' ? 'bg-slate-800' : ''}
          >
            Tout ({operationsHistory.length})
          </Button>
          <Button 
            variant={historyFilter === 'sales' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setHistoryFilter('sales')}
            className={historyFilter === 'sales' ? 'bg-teal-700' : ''}
          >
            <ShoppingCart className="w-4 h-4 mr-1" />
            Ventes ({operationsHistory.filter(o => o.type === 'sale').length})
          </Button>
          <Button 
            variant={historyFilter === 'returns' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setHistoryFilter('returns')}
            className={historyFilter === 'returns' ? 'bg-amber-600' : ''}
          >
            <RotateCcw className="w-4 h-4 mr-1" />
            Retours ({operationsHistory.filter(o => o.type === 'return').length})
          </Button>
        </div>
        
        <div 
          ref={historyScrollRef}
          className="overflow-y-auto flex-1 pr-2"
          onScroll={(e) => {
            const { scrollTop, scrollHeight, clientHeight } = e.target;
            // Charger plus quand on est à 100px du bas
            if (scrollHeight - scrollTop - clientHeight < 100 && historyHasNext && !historyFetchingNext) {
              fetchNextHistoryPage();
            }
          }}
        >
          <div className="space-y-3">
            {historyLoading && operationsHistory.length === 0 ? (
              <div className="text-center py-8">
                <Loader2 className="w-8 h-8 animate-spin text-teal-600 mx-auto mb-2" />
                <p className="text-slate-500">Chargement...</p>
              </div>
            ) : operationsHistory.filter(op => 
              historyFilter === 'all' || 
              (historyFilter === 'sales' && op.type === 'sale') ||
              (historyFilter === 'returns' && op.type === 'return')
            ).length === 0 ? (
              <p className="text-center text-slate-500 py-8">Aucune opération trouvée</p>
            ) : (
              <>
                {operationsHistory
                  .filter(op => 
                    historyFilter === 'all' || 
                    (historyFilter === 'sales' && op.type === 'sale') ||
                    (historyFilter === 'returns' && op.type === 'return')
                  )
                  .map((op) => (
                  <div 
                    key={op.id} 
                    className={`p-4 rounded-lg border ${
                      op.type === 'sale' 
                        ? 'bg-teal-50 border-teal-200' 
                        : 'bg-amber-50 border-amber-200'
                    }`}
                  >
                    <div className="flex items-start justify-between">
                      <div className="flex items-center gap-3">
                        <div className={`p-2 rounded-full ${
                          op.type === 'sale' ? 'bg-teal-100' : 'bg-amber-100'
                        }`}>
                          {op.type === 'sale' ? (
                            <ShoppingCart className="w-5 h-5 text-teal-700" />
                          ) : (
                            <RotateCcw className="w-5 h-5 text-amber-700" />
                          )}
                        </div>
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className={`font-mono text-sm font-bold px-2 py-0.5 rounded ${
                              op.type === 'sale' ? 'bg-teal-100 text-teal-800' : 'bg-amber-100 text-amber-800'
                            }`}>
                              {op.operation_number}
                            </span>
                            {op.type === 'return' && op.sale_number && (
                              <span className="text-xs text-slate-500">
                                → {op.sale_number}
                              </span>
                            )}
                            <span 
                              className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold ${getAgentBadgeStyles(op.user_role)}`}
                              title={op.user_name || 'Inconnu'}
                            >
                              {op.employee_code || 'N/A'}
                            </span>
                          </div>
                          <p className="text-sm text-slate-500 mt-1">
                            {op.date ? new Date(op.date).toLocaleString('fr-FR') : 'Date inconnue'}
                          </p>
                          {op.type === 'return' && op.reason && (
                            <p className="text-sm text-amber-700 mt-1">
                              Motif : {op.reason}
                            </p>
                          )}
                        </div>
                      </div>
                      <div className="text-right flex flex-col items-end gap-2">
                        <p className={`text-lg font-bold ${
                          op.type === 'sale' ? 'text-teal-700' : 'text-amber-700'
                        }`}>
                          {op.type === 'sale' ? '+' : '-'}{formatAmount(op.amount)}
                        </p>
                        <p className="text-sm text-slate-500">
                          {op.items_count} article{op.items_count > 1 ? 's' : ''}
                        </p>
                        {op.type === 'return' && op.details && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              setSelectedReturnDetail(op.details);
                              setShowReturnDetailDialog(true);
                            }}
                            className="text-amber-600 hover:text-amber-700 hover:bg-amber-50"
                          >
                            <Eye className="w-4 h-4 mr-1" />
                            Détails
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
                
                {/* Indicateur de chargement pour infinite scroll */}
                {historyFetchingNext && (
                  <div className="text-center py-4">
                    <Loader2 className="w-6 h-6 animate-spin text-teal-600 mx-auto" />
                  </div>
                )}
                
                {/* Message fin de liste */}
                {!historyHasNext && operationsHistory.length > 0 && (
                  <p className="text-center text-sm text-slate-400 py-4">
                    Fin de l&apos;historique
                  </p>
                )}
              </>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
