/**
 * Service de gestion des opérations hors-ligne
 * Permet de créer des ventes et autres opérations même sans connexion
 */

import { v4 as uuidv4 } from 'uuid';
import { 
  addLocalChange, 
  addItemLocal,
  getItem,
  updateItem,
  getAllItems
} from './indexedDB';
import { flushOfflineQueue } from './offlineQueue';

/**
 * Créer une vente hors-ligne
 * La vente est sauvegardée localement et sera synchronisée au retour en ligne
 */
export const createOfflineSale = async (saleData, products) => {
  const clientId = saleData.client_id || uuidv4();
  const saleId = `offline-sale-${clientId}`;
  const saleNumber = `VNT-OFF-${Date.now().toString(36).toUpperCase()}`;
  
  // Enrichir les items avec les infos produits
  const enrichedItems = saleData.items.map(item => {
    const product = products.find(p => p.id === item.product_id);
    return {
      ...item,
      product_name: product?.name || 'Produit inconnu',
      unit_price: item.unit_price || product?.price || 0,
      subtotal: item.quantity * (item.unit_price || product?.price || 0)
    };
  });

  const offlineSale = {
    id: saleId,
    sale_number: saleNumber,
    items: enrichedItems,
    total: saleData.total,
    payment_method: saleData.payment_method,
    customer_id: saleData.customer_id || null,
    prescription_id: saleData.prescription_id || null,
    notes: saleData.notes || null,
    created_at: new Date().toISOString(),
    _offline: true,
    _synced: false,
    _pendingSync: true
  };

  // La file d'envoi d'abord : une vente affichée est forcément une vente qui partira
  await addLocalChange('sales', 'create', {
    ...saleData,
    client_id: clientId,
    items: enrichedItems,
    _offlineId: saleId
  });
  await addItemLocal('sales', offlineSale);

  // Mettre à jour le stock local
  for (const item of saleData.items) {
    const product = await getItem('products', item.product_id);
    if (product) {
      const newStock = Math.max(0, (product.stock || 0) - item.quantity);
      await updateItem('products', { ...product, stock: newStock });
    }
  }

  return offlineSale;
};

/**
 * Créer un retour hors-ligne
 */
export const createOfflineReturn = async (returnData, sale) => {
  const returnId = `offline-return-${uuidv4()}`;
  const returnNumber = `RET-OFF-${Date.now().toString(36).toUpperCase()}`;

  const offlineReturn = {
    id: returnId,
    return_number: returnNumber,
    sale_id: returnData.sale_id,
    sale_number: sale?.sale_number,
    items: returnData.items,
    reason: returnData.reason,
    total_refund: returnData.items.reduce((sum, item) => sum + (item.price * item.quantity), 0),
    created_at: new Date().toISOString(),
    _offline: true,
    _synced: false,
    _pendingSync: true
  };

  await addItemLocal('returns', offlineReturn);

  await addLocalChange('returns', 'create', {
    ...returnData,
    _offlineId: returnId
  });

  // Restaurer le stock local
  for (const item of returnData.items) {
    const product = await getItem('products', item.product_id);
    if (product) {
      const newStock = (product.stock || 0) + item.quantity;
      await updateItem('products', { ...product, stock: newStock });
    }
  }

  return offlineReturn;
};

/**
 * Créer un produit hors-ligne
 */
export const createOfflineProduct = async (productData) => {
  const productId = `offline-product-${uuidv4()}`;
  const internalRef = `PRD-OFF-${Date.now().toString(36).toUpperCase()}`;

  const offlineProduct = {
    ...productData,
    id: productId,
    internal_reference: productData.internal_reference || internalRef,
    stock: 0, // Les nouveaux produits commencent avec stock 0
    is_active: true,
    created_at: new Date().toISOString(),
    _offline: true,
    _synced: false,
    _pendingSync: true
  };

  await addItemLocal('products', offlineProduct);
  await addLocalChange('products', 'create', {
    ...productData,
    _offlineId: productId
  });

  return offlineProduct;
};

/**
 * Créer un client hors-ligne
 */
export const createOfflineCustomer = async (customerData) => {
  const customerId = `offline-customer-${uuidv4()}`;

  const offlineCustomer = {
    ...customerData,
    id: customerId,
    created_at: new Date().toISOString(),
    _offline: true,
    _synced: false,
    _pendingSync: true
  };

  await addItemLocal('customers', offlineCustomer);
  await addLocalChange('customers', 'create', {
    ...customerData,
    _offlineId: customerId
  });

  return offlineCustomer;
};

/**
 * Créer un fournisseur hors-ligne
 */
export const createOfflineSupplier = async (supplierData) => {
  const supplierId = `offline-supplier-${uuidv4()}`;

  const offlineSupplier = {
    ...supplierData,
    id: supplierId,
    is_active: true,
    created_at: new Date().toISOString(),
    _offline: true,
    _synced: false,
    _pendingSync: true
  };

  await addItemLocal('suppliers', offlineSupplier);
  await addLocalChange('suppliers', 'create', {
    ...supplierData,
    _offlineId: supplierId
  });

  return offlineSupplier;
};

/**
 * Mettre à jour un élément hors-ligne
 */
export const updateOfflineItem = async (storeName, itemData) => {
  const existingItem = await getItem(storeName, itemData.id);
  
  if (!existingItem) {
    throw new Error(`Item not found in ${storeName}: ${itemData.id}`);
  }

  const updatedItem = {
    ...existingItem,
    ...itemData,
    updated_at: new Date().toISOString(),
    _offline: true,
    _synced: false,
    _pendingSync: true
  };

  await updateItem(storeName, updatedItem);
  await addLocalChange(storeName, 'update', itemData);

  return updatedItem;
};

/**
 * Supprimer un élément hors-ligne (soft delete)
 */
export const deleteOfflineItem = async (storeName, itemId) => {
  const existingItem = await getItem(storeName, itemId);
  
  if (!existingItem) {
    console.warn(`Item not found in ${storeName}: ${itemId}`);
    return null;
  }

  const deletedItem = {
    ...existingItem,
    _deleted: true,
    _offline: true,
    _synced: false,
    _pendingSync: true,
    deleted_at: new Date().toISOString()
  };

  await updateItem(storeName, deletedItem);
  await addLocalChange(storeName, 'delete', { id: itemId });

  return deletedItem;
};

/**
 * Vérifier si on est en mode hors-ligne
 */
export const isOffline = () => !navigator.onLine;

/**
 * Synchroniser toutes les opérations en attente
 */
export const syncAllPendingOperations = async (onProgress) => {
  const { pushed, failed, errors } = await flushOfflineQueue({ retryErrors: true, onProgress });
  return { synced: pushed, failed, errors };
};

/**
 * Demander une synchronisation en arrière-plan
 */
export const requestBackgroundSync = async () => {
  if ('serviceWorker' in navigator && 'sync' in ServiceWorkerRegistration.prototype) {
    try {
      const registration = await navigator.serviceWorker.ready;
      await registration.sync.register('sync-pending-changes');
      return true;
    } catch (error) {
      console.error('Background sync registration failed:', error);
      return false;
    }
  }
  return false;
};

export default {
  createOfflineSale,
  createOfflineReturn,
  createOfflineProduct,
  createOfflineCustomer,
  createOfflineSupplier,
  updateOfflineItem,
  deleteOfflineItem,
  isOffline,
  syncAllPendingOperations,
  requestBackgroundSync
};
