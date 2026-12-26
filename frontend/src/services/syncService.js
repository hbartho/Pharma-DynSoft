import api from './api';
import { flushOfflineQueue, ENDPOINTS as API_ENDPOINTS } from './offlineQueue';
import {
  getPendingChanges,
  addItem,
  bulkAddItems,
  clearStore,
  getAllItemsRaw,
  getUnsyncedItems,
  markItemAsSynced,
  setLastSyncTime,
  getLastSyncTime,
  getStoreCounts,
  getUserData,
  SYNC_STORES
} from './indexedDB';

// Sync configuration
const SYNC_INTERVAL = 15 * 60 * 1000; // 15 minutes
const QUEUE_INTERVAL = 60 * 1000; // file hors ligne : nouvel essai chaque minute, même si le navigateur se croit resté en ligne

let syncIntervalId = null;
let queueIntervalId = null;
let firstSyncTimeoutId = null;
let syncInProgress = false;
let syncListeners = [];

// ============================================
// Sync Event System
// ============================================

export const addSyncListener = (callback) => {
  syncListeners.push(callback);
  return () => {
    syncListeners = syncListeners.filter(cb => cb !== callback);
  };
};

const notifyListeners = (event) => {
  syncListeners.forEach(cb => cb(event));
};

// ============================================
// Pull Data from Server
// ============================================

const pullCollection = async (storeName, forceFullSync = false) => {
  const endpoint = API_ENDPOINTS[storeName];
  
  if (!endpoint) {
    console.warn(`No endpoint configured for: ${storeName}`);
    return { success: false, count: 0 };
  }
  
  try {
    const response = await api.get(endpoint);
    const serverData = response.data;
    
    if (Array.isArray(serverData)) {
      if (forceFullSync) {
        // Clear and replace all data
        await clearStore(storeName);
      }
      
      // Bulk add items
      await bulkAddItems(storeName, serverData);
      
      return { success: true, count: serverData.length };
    }
    
    return { success: true, count: 0 };
  } catch (error) {
    if (error.response?.status === 403 && String(error.response.data?.detail || '').startsWith('Accès refusé')) {
      // Page non accordée à ce compte : on retire aussi ce qu'un autre compte aurait laissé sur ce poste
      const unsynced = await getUnsyncedItems(storeName);
      if (!unsynced.length) await clearStore(storeName);
      return { success: true, count: 0, forbidden: true };
    }
    console.error(`Failed to pull ${storeName}:`, error.message);
    return { success: false, count: 0, error: error.message };
  }
};

const pullAllCollections = async (forceFullSync = false, onProgress = null) => {
  const results = {};
  let totalPulled = 0;
  
  for (let i = 0; i < SYNC_STORES.length; i++) {
    const storeName = SYNC_STORES[i];
    
    if (onProgress) {
      onProgress({ current: i + 1, total: SYNC_STORES.length, store: storeName });
    }
    
    try {
      const result = await pullCollection(storeName, forceFullSync);
      results[storeName] = result;
      if (result.success) {
        totalPulled += result.count;
        await setLastSyncTime(storeName);
      }
    } catch (error) {
      results[storeName] = { success: false, error: error.message };
    }
  }
  
  return { results, totalPulled };
};

// ============================================
// Main Sync Function
// ============================================

export const syncData = async (options = {}) => {
  const {
    forceFullSync = false,
    onProgress = null,
    silent = false
  } = options;
  
  // Prevent concurrent syncs
  if (syncInProgress) {
    return { success: false, message: 'Sync already in progress' };
  }
  
  // Check if online
  if (!navigator.onLine) {
    return { success: false, message: 'Offline - sync skipped' };
  }
  
  // Personne de connecté, ou compte plateforme : ces données ne lui sont pas accessibles
  const session = await getUserData();
  if (!session?.token || session.user?.role === 'super_admin') {
    return { success: false, message: 'Not signed in - sync skipped' };
  }

  syncInProgress = true;
  const startTime = Date.now();
  
  notifyListeners({ type: 'sync_start' });
  
  try {
    // Phase 1: Push local changes to server
    if (!silent) {
      notifyListeners({ type: 'push_start' });
    }
    
    const pushResults = await flushOfflineQueue({
      retryErrors: true,
      onProgress: (progress) => {
        notifyListeners({ type: 'push_progress', ...progress });
        if (onProgress) onProgress({ phase: 'push', ...progress });
      },
    });
    
    if (!silent) {
      notifyListeners({ type: 'push_complete', results: pushResults });
    }
    
    // Phase 2: Pull latest data from server
    if (!silent) {
      notifyListeners({ type: 'pull_start' });
    }
    
    const pullResults = await pullAllCollections(forceFullSync, (progress) => {
      notifyListeners({ type: 'pull_progress', ...progress });
      if (onProgress) onProgress({ phase: 'pull', ...progress });
    });
    
    if (!silent) {
      notifyListeners({ type: 'pull_complete', results: pullResults });
    }
    
    // Update global sync time
    await setLastSyncTime('global');
    
    const duration = Date.now() - startTime;
    
    const result = {
      success: true,
      message: 'Sync completed',
      duration,
      pushed: pushResults.pushed,
      pushFailed: pushResults.failed,
      pushWaiting: pushResults.waiting,
      pulled: pullResults.totalPulled,
      timestamp: new Date().toISOString()
    };
    
    notifyListeners({ type: 'sync_complete', ...result });
    
    return result;
    
  } catch (error) {
    console.error('Sync error:', error);
    
    const result = {
      success: false,
      message: error.message,
      timestamp: new Date().toISOString()
    };
    
    notifyListeners({ type: 'sync_error', error: error.message });
    
    return result;
    
  } finally {
    syncInProgress = false;
  }
};

// ============================================
// Auto Sync (every 15 minutes)
// ============================================

const sendQueueIfNeeded = async () => {
  if (!navigator.onLine || syncInProgress || (await getPendingChanges()).length === 0) return;
  const { pushed } = await flushOfflineQueue();
  if (pushed > 0) notifyListeners({ type: 'queue_sent', pushed });
};

export const startAutoSync = () => {
  if (syncIntervalId) {
    console.log('Auto sync already running');
    return;
  }
  
  console.log(`Starting auto sync every ${SYNC_INTERVAL / 60000} minutes`);
  
  // Initial sync after 30 seconds
  firstSyncTimeoutId = setTimeout(async () => {
    if (navigator.onLine) {
      await syncData({ silent: true });
    }
  }, 30000);
  
  // Regular sync every 15 minutes
  syncIntervalId = setInterval(async () => {
    if (navigator.onLine && !syncInProgress) {
      console.log('Auto sync triggered');
      await syncData({ silent: true });
    }
  }, SYNC_INTERVAL);

  queueIntervalId = setInterval(sendQueueIfNeeded, QUEUE_INTERVAL);
  
  return syncIntervalId;
};

export const stopAutoSync = () => {
  if (syncIntervalId) {
    clearInterval(syncIntervalId);
    clearInterval(queueIntervalId);
    clearTimeout(firstSyncTimeoutId);
    syncIntervalId = null;
    queueIntervalId = null;
    firstSyncTimeoutId = null;
    console.log('Auto sync stopped');
  }
};

export const isAutoSyncRunning = () => {
  return syncIntervalId !== null;
};

// ============================================
// Sync Status & Statistics
// ============================================

export const getSyncStatus = async () => {
  const counts = await getStoreCounts();
  const pendingChanges = await getPendingChanges();
  const lastSyncTime = await getLastSyncTime('global');
  
  let totalUnsynced = 0;
  for (const store of Object.values(counts)) {
    totalUnsynced += store.unsynced;
  }
  
  return {
    isOnline: navigator.onLine,
    isSyncing: syncInProgress,
    lastSyncTime,
    pendingChanges: pendingChanges.length,
    unsyncedItems: totalUnsynced,
    storeCounts: counts,
    autoSyncRunning: isAutoSyncRunning()
  };
};

// ============================================
// Force Full Sync
// ============================================

export const forceFullSync = async () => {
  return await syncData({ forceFullSync: true });
};

// ============================================
// Sync Single Collection
// ============================================

export const syncCollection = async (storeName) => {
  if (!navigator.onLine) {
    return { success: false, message: 'Offline' };
  }
  
  try {
    const result = await pullCollection(storeName, true);
    if (result.success) {
      await setLastSyncTime(storeName);
    }
    return result;
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// ============================================
// Export for backward compatibility
// ============================================

export const autoSync = startAutoSync;
