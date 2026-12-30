import JsBarcode from 'jsbarcode';

export const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export const PAYMENT_LABELS = {
  cash: 'Espèces', card: 'Carte', orange_money: 'Orange Money', mtn_money: 'MTN Money',
  mobile_money: 'Mobile Money', check: 'Chèque', debt: 'Crédit', credit: 'Crédit', transfer: 'Virement',
};

const RECEIPT_CSS = `
  @page { size: 80mm auto; margin: 3mm; }
  * { box-sizing: border-box; }
  body { width: 72mm; margin: 0 auto; font-family: "Courier New", monospace; font-size: 11px; color: #000; }
  .c { text-align: center; } .r { text-align: right; } .b { font-weight: 700; }
  h1 { font-size: 15px; margin: 0 0 2px; }
  .muted { font-size: 10px; }
  hr { border: 0; border-top: 1px dashed #000; margin: 5px 0; }
  table { width: 100%; border-collapse: collapse; }
  td { padding: 1px 0; vertical-align: top; }
  td.n { font-weight: 600; } td.q { padding-left: 6px; font-size: 10px; }
  .tot td { font-size: 13px; font-weight: 700; padding-top: 3px; }
  .bc { margin: 6px 0 2px; } .bc svg { width: 100%; height: 38px; }
  .foot { margin-top: 6px; font-size: 10px; }
  .pw { margin-top: 8px; font-size: 9px; color: #444; }
  .hd { display: flex; align-items: center; gap: 6px; }
  .hd img { width: 16mm; height: 16mm; object-fit: contain; flex: 0 0 auto; }
  .hd .ht { flex: 1; text-align: center; }
`;

const defaultLogo = (settings = {}) => `${window.location.origin}/images/${settings?.business_type === 'shop' ? 'receipt-logo-shop.svg' : 'receipt-logo.png'}`;
export const brandOf = (settings = {}) => (settings?.business_type === 'shop'
  ? { name: 'DynShop', color: '#0284c7' }
  : { name: 'DynPharma', color: '#0d9488' });

export const receiptLogoSrc = (settings = {}) => settings.receipt_logo || defaultLogo(settings);

const headerHtml = (settings) => `<div class="hd">
  <img src="${esc(settings.receipt_logo || defaultLogo(settings))}" alt="" />
  <div class="ht">
    <h1>${esc(settings.pharmacy_name || brandOf(settings).name)}</h1>
    ${settings.pharmacy_address ? `<div class="muted">${esc(settings.pharmacy_address)}</div>` : ''}
    ${settings.pharmacy_phone ? `<div class="muted">Tél : ${esc(settings.pharmacy_phone)}</div>` : ''}
  </div>
</div>`;

const barcodeSvg = (text) => {
  try {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    JsBarcode(svg, text, { format: 'CODE128', width: 1.4, height: 38, displayValue: false, margin: 0 });
    return svg.outerHTML;
  } catch { return ''; }
};

/** Lignes de référence d'un paiement (Mobile Money : n° et réf. marchand ; chèque ; carte). */
const detailRows = (details) => {
  if (!details || typeof details !== 'object') return '';
  const labels = {
    sender_number: 'N° Mobile Money', ticket_ref: 'Réf. marchand', check_number: 'N° chèque',
    bank: 'Banque', last_digits: 'Carte ****', holder_name: 'Titulaire',
  };
  return Object.entries(details)
    .filter(([k, v]) => labels[k] && v)
    .map(([k, v]) => `<tr><td class="muted">${labels[k]}</td><td></td><td class="r muted">${esc(v)}</td></tr>`)
    .join('');
};

/** Construit le HTML d'un ticket 80 mm pour une vente. */
export const buildReceiptHtml = ({ sale, settings = {}, agentCode, customerName, formatAmount, duplicate = false }) => {
  const fmt = formatAmount || ((n) => `${Math.round(n || 0).toLocaleString('fr-FR')} GNF`);
  const saleNumber = sale.sale_number || sale.id?.substring(0, 8).toUpperCase() || '';
  const date = new Date(sale.created_at || Date.now()).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
  const subtotal = (sale.items || []).reduce((s, i) => s + (i.unit_price || i.price || 0) * (i.quantity || 0), 0);
  const discount = sale.discount_amount || sale.discount || 0;
  const total = sale.total ?? sale.total_amount ?? subtotal - discount;
  const paid = sale.amount_paid ?? (sale.has_debt ? total - (sale.debt_amount || 0) : total);
  const received = sale.cash_received ?? sale.amount_received;
  const change = received != null ? Math.max(0, received - paid) : null;

  let payment;
  let paymentRefs = '';
  if (sale.is_split_payment && sale.split_payments?.length) {
    payment = sale.split_payments.map((p) => `${esc(PAYMENT_LABELS[p.method] || p.method)} ${fmt(p.amount)}`).join('<br/>');
    paymentRefs = sale.split_payments.map((p) => detailRows(p.details)).join('');
  } else {
    payment = esc(PAYMENT_LABELS[sale.payment_method] || sale.payment_method || '');
    paymentRefs = detailRows(sale.payment_details);
  }

  const rows = (sale.items || []).map((i) => {
    const name = i.product_name || i.name || 'Article';
    const price = i.unit_price || i.price || 0;
    return `<tr><td class="n" colspan="3">${esc(name)}</td></tr>
      <tr><td class="q">${i.quantity} x ${fmt(price)}</td><td></td><td class="r">${fmt(price * i.quantity)}</td></tr>`;
  }).join('');

  return `<!doctype html><html><head><meta charset="utf-8"><title>Reçu ${esc(saleNumber)}</title>
<style>${RECEIPT_CSS}</style></head><body>
${headerHtml(settings)}
<hr/>
${duplicate ? '<div class="c b">*** DUPLICATA ***</div><hr/>' : ''}
<table>
  <tr><td>N° vente</td><td class="r b" colspan="2">${esc(saleNumber)}</td></tr>
  <tr><td>Date</td><td class="r" colspan="2">${esc(date)}</td></tr>
  <tr><td>Agent</td><td class="r" colspan="2">${esc(sale.employee_code || agentCode || '')}</td></tr>
  ${customerName ? `<tr><td>Client</td><td class="r" colspan="2">${esc(customerName)}</td></tr>` : ''}
</table>
<hr/>
<table>${rows}</table>
<hr/>
<table>
  ${discount > 0 ? `<tr><td>Sous-total</td><td></td><td class="r">${fmt(subtotal)}</td></tr>
  <tr><td>Rabais${sale.promo_code ? ` (${esc(sale.promo_code)})` : ''}</td><td></td><td class="r">-${fmt(discount)}</td></tr>` : ''}
  <tr class="tot"><td>TOTAL</td><td></td><td class="r">${fmt(total)}</td></tr>
  ${sale.insurance?.covered_amount > 0 ? `<tr><td>Assurance ${esc(sale.insurance.insurer_name || '')} (${sale.insurance.coverage_rate}%)</td><td></td><td class="r">-${fmt(sale.insurance.covered_amount)}</td></tr>
  <tr><td class="muted">Carte ${esc(sale.insurance.card_number || '')} · ${esc(sale.insurance.beneficiary_name || '')}</td><td></td><td></td></tr>
  <tr class="tot"><td>PART CLIENT</td><td></td><td class="r">${fmt(sale.insurance.patient_amount)}</td></tr>` : ''}
  <tr><td>Paiement</td><td></td><td class="r">${payment}</td></tr>
  ${paymentRefs}
  ${sale.has_debt && sale.debt_amount > 0 ? `<tr><td>Payé</td><td></td><td class="r">${fmt(paid)}</td></tr>
  <tr><td class="b">Reste à payer (crédit)</td><td></td><td class="r b">${fmt(sale.debt_amount)}</td></tr>` : ''}
  ${received != null ? `<tr><td>Reçu</td><td></td><td class="r">${fmt(received)}</td></tr>
  <tr><td class="b">Monnaie rendue</td><td></td><td class="r b">${fmt(change)}</td></tr>` : ''}
</table>
<div class="c bc">${barcodeSvg(saleNumber)}<div class="muted">${esc(saleNumber)}</div></div>
<hr/>
<div class="c foot">${esc(settings.receipt_footer || 'Merci de votre visite')}</div>
<div class="c pw">Produit par ${brandOf(settings).name}</div>
<script>window.onload=function(){window.focus();window.print();setTimeout(function(){window.close()},800);};</script>
</body></html>`;
};

/** Ouvre le ticket dans une fenêtre d'impression (imprimante par défaut / kiosk-printing = sans dialogue). */
const openPrintWindow = (html) => {
  const win = window.open('', '_blank', 'width=420,height=640');
  if (!win) return false;
  win.document.open();
  win.document.write(html);
  win.document.close();
  return true;
};

export const printReceipt = (args) => openPrintWindow(buildReceiptHtml(args));

/** Ticket de remboursement de dette : payment = réponse de POST /debts/payment/bulk */
export const buildDebtPaymentReceiptHtml = ({ payment, settings = {}, agentCode, formatAmount, duplicate = false }) => {
  const fmt = formatAmount || ((n) => `${Math.round(n || 0).toLocaleString('fr-FR')} GNF`);
  const number = payment.receipt_number || '';
  const date = new Date(payment.created_at || Date.now()).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
  const before = (payment.customer_remaining_debt || 0) + (payment.total_applied || 0);
  const rows = (payment.debts_updated || []).map((d) => `<tr><td class="q">Dette ${esc(String(d.debt_id || '').substring(0, 8).toUpperCase())}</td><td></td><td class="r">${fmt(d.amount_applied)}</td></tr>`).join('');
  return `<!doctype html><html><head><meta charset="utf-8"><title>Reçu ${esc(number)}</title>
<style>${RECEIPT_CSS}</style></head><body>
${headerHtml(settings)}
<hr/>
<div class="c b">REÇU DE REMBOURSEMENT</div>
${duplicate ? '<div class="c b">*** DUPLICATA ***</div>' : ''}
<hr/>
<table>
  <tr><td>N° reçu</td><td class="r b" colspan="2">${esc(number)}</td></tr>
  <tr><td>Date</td><td class="r" colspan="2">${esc(date)}</td></tr>
  <tr><td>Agent</td><td class="r" colspan="2">${esc(payment.created_by || agentCode || '')}</td></tr>
  <tr><td>Client</td><td class="r b" colspan="2">${esc(payment.customer_name || '')}</td></tr>
  ${payment.customer_phone ? `<tr><td>Téléphone</td><td class="r" colspan="2">${esc(payment.customer_phone)}</td></tr>` : ''}
</table>
<hr/>
<table>
  <tr><td>Dette avant paiement</td><td></td><td class="r">${fmt(before)}</td></tr>
  ${rows}
  <tr class="tot"><td>MONTANT PAYÉ</td><td></td><td class="r">${fmt(payment.total_applied)}</td></tr>
  <tr><td>Mode</td><td></td><td class="r">${esc(PAYMENT_LABELS[payment.payment_method] || payment.payment_method || '')}</td></tr>
  ${detailRows(payment.payment_details)}
  <tr class="tot"><td>${esc(payment.balance_label || 'SOLDE RESTANT')}</td><td></td><td class="r">${fmt(payment.customer_remaining_debt)}</td></tr>
</table>
<div class="c bc">${barcodeSvg(number)}<div class="muted">${esc(number)}</div></div>
<hr/>
<div class="c foot">${esc(settings.receipt_footer || 'Merci de votre visite')}</div>
<div class="c pw">Produit par ${brandOf(settings).name}</div>
<script>window.onload=function(){window.focus();window.print();setTimeout(function(){window.close()},800);};</script>
</body></html>`;
};

export const printDebtPaymentReceipt = (args) => openPrintWindow(buildDebtPaymentReceiptHtml(args));

/** Ticket de clôture de caisse : shift = réponse de POST /shifts/close ou GET /shifts/details/:id */
export const buildShiftReceiptHtml = ({ shift, settings = {}, formatAmount, paymentLabel, duplicate = false, hideExpected = false }) => {
  const fmt = formatAmount || ((n) => `${Math.round(n || 0).toLocaleString('fr-FR')} GNF`);
  const label = (m) => (paymentLabel && paymentLabel(m)) || PAYMENT_LABELS[m] || m || '';
  const dt = (v) => (v ? new Date(v).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '-');
  const opened = shift.opened_at || shift.started_at;
  const closed = shift.closed_at || shift.ended_at;
  const expected = shift.expected_closing_amount ?? shift.expected_amount ?? 0;
  const counted = shift.actual_closing_amount ?? shift.closing_amount ?? 0;
  const diff = shift.difference ?? (counted - expected);
  const rows = (list) => (list || []).map((e) => `<tr><td class="q">${esc(label(e.method))}</td><td></td><td class="r">${fmt(e.amount)}</td></tr>`).join('');
  // Absent sur les clôtures plus anciennes : leur attendu mélangeait tous les moyens de paiement
  const byMethod = shift.expected_by_method;
  const others = (byMethod || []).filter((e) => e.method !== 'cash' && (!hideExpected || e.counted != null));
  const othersHtml = others.length ? `<tr class="tot"><td>AUTRES PAIEMENTS</td><td></td><td></td></tr>${others.map((e) => `<tr><td class="q">${esc(label(e.method))}</td><td></td><td class="r">${
    [hideExpected ? '' : `attendu ${fmt(e.expected)}`, e.counted != null ? `relevé ${fmt(e.counted)}` : ''].filter(Boolean).join('<br/>')}</td></tr>`).join('')}` : '';
  const ref = String(shift.id || '').substring(0, 8).toUpperCase();
  return `<!doctype html><html><head><meta charset="utf-8"><title>Clôture ${esc(ref)}</title>
<style>${RECEIPT_CSS}</style></head><body>
${headerHtml(settings)}
<hr/>
<div class="c b">CLÔTURE DE CAISSE</div>
${duplicate ? '<div class="c b">*** DUPLICATA ***</div>' : ''}
<hr/>
<table>
  <tr><td>Shift</td><td class="r b" colspan="2">${esc(ref)}</td></tr>
  <tr><td>Caissier</td><td class="r" colspan="2">${esc(shift.employee_code || '')}</td></tr>
  <tr><td>Ouverture</td><td class="r" colspan="2">${esc(dt(opened))}</td></tr>
  <tr><td>Clôture</td><td class="r" colspan="2">${esc(dt(closed))}</td></tr>
</table>
<hr/>
<table>
  <tr><td>Fond de caisse</td><td></td><td class="r">${fmt(shift.opening_amount)}</td></tr>
  <tr class="tot"><td>ENCAISSEMENTS VENTES (${shift.total_sales_count ?? 0})</td><td></td><td class="r">${fmt(shift.total_cash_sales)}</td></tr>
  ${rows(shift.sales_by_method)}
  ${shift.total_credit_sales > 0 ? `<tr><td class="q muted">Vendu à crédit (non encaissé)</td><td></td><td class="r muted">${fmt(shift.total_credit_sales)}</td></tr>` : ''}
  ${shift.debt_payments_amount > 0 ? `<tr class="tot"><td>REMBOURSEMENTS DETTES (${shift.debt_payments_count ?? 0})</td><td></td><td class="r">${fmt(shift.debt_payments_amount)}</td></tr>${rows(shift.debt_payments_by_method)}` : ''}
  ${shift.returns_refunds_amount > 0 ? `<tr class="tot"><td>RETOURS REMBOURSÉS (${shift.returns_count ?? 0})</td><td></td><td class="r">-${fmt(shift.returns_refunds_amount)}</td></tr>` : ''}
  ${shift.expenses_amount > 0 ? `<tr class="tot"><td>DÉPENSES PAYÉES (${shift.expenses_count ?? 0})</td><td></td><td class="r">-${fmt(shift.expenses_amount)}</td></tr>` : ''}
</table>
<hr/>
<table>
  ${hideExpected ? '' : `<tr class="tot"><td>${byMethod ? 'ESPÈCES ATTENDUES' : 'ATTENDU EN CAISSE'}</td><td></td><td class="r">${fmt(expected)}</td></tr>`}
  <tr class="tot"><td>${byMethod ? 'ESPÈCES COMPTÉES' : 'COMPTÉ'}</td><td></td><td class="r">${fmt(counted)}</td></tr>
  ${hideExpected ? (diff < -0.01 ? '<tr class="tot"><td>MANQUE DE CAISSE</td><td></td><td class="r">signalé</td></tr>' : '') : `<tr class="tot"><td>ÉCART</td><td></td><td class="r">${diff > 0 ? '+' : ''}${fmt(diff)}</td></tr>`}
  ${othersHtml}
</table>
${shift.closing_notes ? `<div class="muted">Note : ${esc(shift.closing_notes)}</div>` : ''}
<hr/>
<div class="c muted">Signature caissier : ________________</div>
<div class="c foot">${esc(settings.receipt_footer || 'Merci de votre visite')}</div>
<div class="c pw">Produit par ${brandOf(settings).name}</div>
<script>window.onload=function(){window.focus();window.print();setTimeout(function(){window.close()},800);};</script>
</body></html>`;
};

export const printShiftReceipt = (args) => openPrintWindow(buildShiftReceiptHtml(args));
