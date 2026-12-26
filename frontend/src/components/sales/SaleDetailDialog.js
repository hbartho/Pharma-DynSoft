import React from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { FileText, Percent, Printer, ShieldCheck, Wallet } from 'lucide-react';
import { Button } from '../ui/button';

/** Détail d'une vente, avec réimpression du reçu et PDF. */
export const SaleDetailDialog = ({
  open, onOpenChange, selectedSale, getCustomerName, getPaymentIcon,
  getPaymentLabel, formatAmount, handlePrintReceipt, generateSalePDF,
}) => {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>Détails de la vente</DialogTitle>
        </DialogHeader>
        {selectedSale && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <p className="text-slate-500">Date</p>
                <p className="font-medium">{new Date(selectedSale.created_at).toLocaleString('fr-FR')}</p>
              </div>
              <div>
                <p className="text-slate-500">Client</p>
                <p className="font-medium">{getCustomerName(selectedSale.customer_id)}</p>
              </div>
              <div>
                <p className="text-slate-500">Paiement</p>
                {selectedSale.is_split_payment && selectedSale.split_payments ? (
                  <div className="space-y-1 mt-1">
                    {selectedSale.split_payments.map((sp, idx) => (
                      <div key={idx} className="flex items-center gap-2 text-sm">
                        {getPaymentIcon(sp.method)}
                        <span className="font-medium">{getPaymentLabel(sp.method)}</span>
                        <span className="text-teal-600">{formatAmount(sp.amount)}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="font-medium flex items-center gap-2">
                    {getPaymentIcon(selectedSale.payment_method)}
                    {getPaymentLabel(selectedSale.payment_method)}
                  </p>
                )}
                {selectedSale.payment_details?.ticket_ref && (
                  <p className="text-xs text-slate-500 mt-1" data-testid="sale-detail-payment-ref">
                    {selectedSale.payment_details.sender_number} · Réf. {selectedSale.payment_details.ticket_ref}
                  </p>
                )}
              </div>
              <div>
                <p className="text-slate-500">Total</p>
                <p className="font-medium text-teal-700">{formatAmount(selectedSale.total || 0)}</p>
              </div>
            </div>
            
            {selectedSale.insurance?.covered_amount > 0 && (
              <div className="p-3 bg-teal-50 rounded-lg border border-teal-200" data-testid="sale-detail-insurance">
                <div className="flex items-center gap-2 text-teal-800 mb-2">
                  <ShieldCheck className="w-4 h-4" />
                  <span className="font-medium text-sm">Prise en charge assurance — {selectedSale.insurance.insurer_name}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div><p className="text-teal-700">Bénéficiaire</p><p className="font-medium text-teal-900">{selectedSale.insurance.beneficiary_name} · {selectedSale.insurance.card_number}</p></div>
                  <div><p className="text-teal-700">Taux</p><p className="font-medium text-teal-900">{selectedSale.insurance.coverage_rate}%</p></div>
                  <div><p className="text-teal-700">Part assurance</p><p className="font-medium text-teal-900">{formatAmount(selectedSale.insurance.covered_amount)}</p></div>
                  <div><p className="text-teal-700">Part client</p><p className="font-medium text-teal-900">{formatAmount(selectedSale.insurance.patient_amount)}</p></div>
                </div>
              </div>
            )}

            {/* Afficher les détails de dette si présente */}
            {selectedSale.has_debt && selectedSale.debt_amount > 0 && (
              <div className="p-3 bg-amber-50 rounded-lg border border-amber-200">
                <div className="flex items-center gap-2 text-amber-800 mb-2">
                  <Wallet className="w-4 h-4" />
                  <span className="font-medium text-sm">Informations de dette</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <p className="text-amber-700">Payé</p>
                    <p className="font-medium text-amber-900">{formatAmount(selectedSale.amount_paid || 0)}</p>
                  </div>
                  <div>
                    <p className="text-amber-700">Restant dû</p>
                    <p className="font-medium text-amber-900">{formatAmount(selectedSale.debt_amount)}</p>
                  </div>
                </div>
              </div>
            )}
            
            <div>
              <p className="text-sm text-slate-500 mb-2">Articles</p>
              <div className="space-y-2">
                {selectedSale.items?.map((item, index) => {
                  // Adapter les noms de champs: unit_price -> price, product_name -> name
                  const itemName = item.product_name || item.name || 'Article inconnu';
                  const itemPrice = item.unit_price || item.price || 0;
                  return (
                    <div key={index} className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
                      <div>
                        <p className="font-medium">{itemName}</p>
                        <p className="text-sm text-slate-500">{formatAmount(itemPrice)} × {item.quantity}</p>
                      </div>
                      <p className="font-medium">{formatAmount(itemPrice * item.quantity)}</p>
                    </div>
                  );
                })}
              </div>
            </div>
            
            {/* Afficher le résumé avec rabais si présent */}
            {(selectedSale.discount > 0 || selectedSale.discount_amount > 0) && (
              <div className="border-t pt-3 space-y-2">
                <div className="flex justify-between text-sm">
                  <span className="text-slate-500">Sous-total</span>
                  <span className="font-medium">{formatAmount(selectedSale.subtotal || 0)}</span>
                </div>
                <div className="flex justify-between text-sm text-amber-700">
                  <span className="flex items-center gap-1">
                    <Percent className="w-3 h-3" />
                    Rabais {selectedSale.discount_type === 'percent' && selectedSale.discount_value ? `(${selectedSale.discount_value}%)` : ''}
                  </span>
                  <span className="font-medium">- {formatAmount(selectedSale.discount || selectedSale.discount_amount || 0)}</span>
                </div>
                <div className="flex justify-between text-base font-bold border-t pt-2">
                  <span className="text-slate-700">Total</span>
                  <span className="text-teal-700">{formatAmount(selectedSale.total || 0)}</span>
                </div>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2 border-t">
              <Button variant="outline" onClick={() => handlePrintReceipt(selectedSale, undefined, { duplicate: true })} data-testid="detail-print-receipt">
                <Printer className="w-4 h-4 mr-2" strokeWidth={1.5} /> Réimprimer le reçu
              </Button>
              <Button variant="outline" onClick={() => generateSalePDF(selectedSale)} data-testid="detail-download-pdf">
                <FileText className="w-4 h-4 mr-2" strokeWidth={1.5} /> PDF
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
