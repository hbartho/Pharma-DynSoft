import { toast } from 'sonner';
import { brandOf, esc, receiptLogoSrc } from './receipt';

/** Facture A4 d'une vente, ouverte dans une fenêtre d'impression (enregistrable en PDF). */
export const openSaleInvoice = ({ sale, settings, agentCode, customerName, formatAmount, getPaymentLabel }) => {
  const saleDate = new Date(sale.created_at).toLocaleString('fr-FR');
  
  // Générer le label de paiement (simple ou multiple)
  let paymentLabel = '';
  if (sale.is_split_payment && sale.split_payments && sale.split_payments.length > 0) {
    // Paiement multiple - afficher tous les modes avec montants
    paymentLabel = sale.split_payments
      .map(sp => `${getPaymentLabel(sp.method)} (${formatAmount(sp.amount)})`)
      .join(' + ');
  } else {
    paymentLabel = getPaymentLabel(sale.payment_method);
  }
  
  // Section dette si applicable
  let debtSection = '';
  if (sale.has_debt && sale.debt_amount > 0) {
    debtSection = `
      <div class="debt-section">
        <h3>Informations de crédit</h3>
        <div class="debt-grid">
          <div>
            <label>Payé</label>
            <span>${formatAmount(sale.amount_paid || 0)}</span>
          </div>
          <div>
            <label>Restant dû</label>
            <span class="debt-amount">${formatAmount(sale.debt_amount)}</span>
          </div>
        </div>
      </div>
    `;
  }
  
  let insuranceSection = '';
  if (sale.insurance?.covered_amount > 0) {
    insuranceSection = `
      <div class="debt-section">
        <h3>Prise en charge assurance</h3>
        <div class="debt-grid">
          <div><label>Assureur</label><span>${esc(sale.insurance.insurer_name)} (${esc(sale.insurance.card_number)})</span></div>
          <div><label>Bénéficiaire</label><span>${esc(sale.insurance.beneficiary_name)}</span></div>
          <div><label>Part assurance (${sale.insurance.coverage_rate}%)</label><span>${formatAmount(sale.insurance.covered_amount)}</span></div>
          <div><label>Part client</label><span class="debt-amount">${formatAmount(sale.insurance.patient_amount)}</span></div>
        </div>
      </div>
    `;
  }
  debtSection = insuranceSection + debtSection;

  // Créer le contenu HTML pour le PDF
  const printContent = `
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="UTF-8">
      <title>Reçu de vente - ${saleDate}</title>
      <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
          font-family: 'Segoe UI', Arial, sans-serif; 
          padding: 40px; 
          max-width: 800px; 
          margin: 0 auto;
          color: #1e293b;
        }
        .header { 
          display: flex;
          align-items: center;
          gap: 20px;
          text-align: left; 
          margin-bottom: 30px; 
          padding-bottom: 20px; 
          border-bottom: 2px solid ${brandOf(settings).color};
        }
        .header img { width: 80px; height: 80px; object-fit: contain; flex: 0 0 auto; }
        .header .ht { flex: 1; }
        .header h1 { 
          color: ${brandOf(settings).color}; 
          font-size: 28px; 
          margin-bottom: 5px;
        }
        .header p { 
          color: #64748b; 
          font-size: 14px;
        }
        .header .sub { font-size: 13px; color: #64748b; }
        .header .doc { margin-left: auto; text-align: right; font-size: 18px; font-weight: 700; color: ${brandOf(settings).color}; text-transform: uppercase; letter-spacing: 1px; }
        .info-grid { 
          display: grid; 
          grid-template-columns: 1fr 1fr; 
          gap: 20px; 
          margin-bottom: 30px;
          padding: 20px;
          background: #f8fafc;
          border-radius: 8px;
        }
        .info-item label { 
          display: block; 
          font-size: 12px; 
          color: #64748b; 
          margin-bottom: 4px;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        .info-item span { 
          font-size: 16px; 
          font-weight: 600;
          color: #1e293b;
        }
        .info-item.full-width {
          grid-column: 1 / -1;
        }
        .debt-section {
          margin-bottom: 30px;
          padding: 15px 20px;
          background: #fffbeb;
          border: 1px solid #fcd34d;
          border-radius: 8px;
        }
        .debt-section h3 {
          font-size: 14px;
          color: #92400e;
          margin-bottom: 12px;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        .debt-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 15px;
        }
        .debt-grid label {
          display: block;
          font-size: 11px;
          color: #b45309;
          margin-bottom: 4px;
          text-transform: uppercase;
        }
        .debt-grid span {
          font-size: 16px;
          font-weight: 600;
          color: #92400e;
        }
        .debt-amount {
          color: #dc2626 !important;
        }
        .items-section { margin-bottom: 30px; }
        .items-section h3 { 
          font-size: 16px; 
          margin-bottom: 15px; 
          color: #475569;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        table { 
          width: 100%; 
          border-collapse: collapse;
        }
        th { 
          text-align: left; 
          padding: 12px; 
          background: #f1f5f9; 
          font-size: 12px;
          text-transform: uppercase;
          letter-spacing: 0.5px;
          color: #64748b;
          border-bottom: 2px solid #e2e8f0;
        }
        th:last-child { text-align: right; }
        td { 
          padding: 12px; 
          border-bottom: 1px solid #e2e8f0;
          font-size: 14px;
        }
        td:last-child { 
          text-align: right; 
          font-weight: 600;
        }
        .total-row { 
          background: ${brandOf(settings).color}; 
          color: white;
        }
        .total-row td { 
          padding: 16px 12px; 
          font-size: 18px; 
          font-weight: 700;
          border: none;
        }
        .footer { 
          text-align: center; 
          margin-top: 40px; 
          padding-top: 20px; 
          border-top: 1px solid #e2e8f0;
          color: #94a3b8;
          font-size: 12px;
        }
        .footer p.powered { margin-top: 10px; font-size: 11px; color: #64748b; font-weight: 600; letter-spacing: 0.5px; }
        @media print {
          body { padding: 20px; }
          .no-print { display: none; }
        }
      </style>
    </head>
    <body>
      <div class="header">
        <img src="${receiptLogoSrc(settings)}" alt="Logo" />
        <div class="ht">
          <h1>${esc(settings?.pharmacy_name || brandOf(settings).name)}</h1>
          ${settings?.pharmacy_address ? `<p class="sub">${esc(settings.pharmacy_address)}</p>` : ''}
          ${settings?.pharmacy_phone ? `<p class="sub">Tél : ${esc(settings.pharmacy_phone)}</p>` : ''}
        </div>
        <div class="doc">Reçu de vente</div>
      </div>
      
      <div class="info-grid">
        <div class="info-item">
          <label>Date et heure</label>
          <span>${saleDate}</span>
        </div>
        <div class="info-item">
          <label>Client</label>
          <span>${esc(customerName)}</span>
        </div>
        <div class="info-item ${sale.is_split_payment ? 'full-width' : ''}">
          <label>Mode de paiement</label>
          <span>${esc(paymentLabel)}</span>
        </div>
        <div class="info-item">
          <label>Référence</label>
          <span>${esc(sale.sale_number || sale.id?.substring(0, 8).toUpperCase() || 'N/A')}</span>
        </div>
        <div class="info-item">
          <label>Agent</label>
          <span>${esc(sale.employee_code || agentCode || '-')}</span>
        </div>
      </div>
      
      ${debtSection}
      
      <div class="items-section">
        <h3>Articles</h3>
        <table>
          <thead>
            <tr>
              <th>Produit</th>
              <th>Prix unitaire</th>
              <th>Quantité</th>
              <th>Sous-total</th>
            </tr>
          </thead>
          <tbody>
            ${sale.items?.map(item => {
              const itemName = item.product_name || item.name || 'Article';
              const itemPrice = item.unit_price || item.price || 0;
              return `
              <tr>
                <td>${esc(itemName)}</td>
                <td>${formatAmount(itemPrice)}</td>
                <td>${esc(item.quantity)}</td>
                <td>${formatAmount(itemPrice * item.quantity)}</td>
              </tr>
            `}).join('') || ''}
            ${sale.tva_total > 0 ? `
            <tr>
              <td colspan="3" style="text-align: right;">Total HT</td>
              <td>${formatAmount(sale.total_ht || sale.total)}</td>
            </tr>
            <tr>
              <td colspan="3" style="text-align: right;">TVA</td>
              <td>${formatAmount(sale.tva_total)}</td>
            </tr>
            ` : ''}
            <tr class="total-row">
              <td colspan="3">TOTAL TTC</td>
              <td>${formatAmount(sale.total || 0)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      
      <div class="footer">
        <p>${esc(settings?.receipt_footer || 'Merci de votre visite')}</p>
        <p style="margin-top: 5px;">Document généré le ${new Date().toLocaleString('fr-FR')}</p>
        <p class="powered">Produit par ${brandOf(settings).name}</p>
      </div>
      <script>window.onload=function(){window.focus();window.print();};</script>
    </body>
    </html>
  `;
  
  // Ouvrir une nouvelle fenêtre et imprimer/sauvegarder en PDF (impression lancée une fois le logo chargé)
  const printWindow = window.open('', '_blank');
  if (!printWindow) { toast.error('Fenêtre bloquée : autorisez les pop-ups pour ce site'); return; }
  printWindow.document.write(printContent);
  printWindow.document.close();
  
  toast.success('Document PDF généré');
};
