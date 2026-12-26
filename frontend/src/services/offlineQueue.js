/**
 * File d'envoi des opérations faites hors ligne : un seul moteur pour toute l'application.
 * - une coupure pendant l'envoi laisse l'opération en attente, elle repart toute seule ;
 * - une vente refusée par le serveur est conservée et retentée à chaque synchronisation ;
 * - une vente part toujours sous le nom du caissier qui l'a faite, et une seule fois (client_id).
 */

import api from './api';
import {
  getLocalChanges,
  getLocalChange,
  updateChangeStatus,
  clearSyncedChanges,
  replaceIdInChanges,
  deleteItem,
  addItem,
  getUserData,
} from './indexedDB';

export const ENDPOINTS = {
  products: '/products',
  categories: '/categories',
  customers: '/customers',
  suppliers: '/suppliers',
  prescriptions: '/prescriptions',
  sales: '/sales',
  supplies: '/supplies',
  returns: '/returns',
  units: '/units',
  settings: '/settings',
};

const OFFLINE_FIELDS = ['_offlineId', '_offline', '_synced', '_pendingSync'];
const STALE_SYNCING_MS = 2 * 60 * 1000; // « en cours » depuis plus longtemps : l'onglet a été fermé pendant l'envoi
const SEND_TIMEOUT_MS = 30 * 1000;

/** Le serveur n'a pas répondu : on ne sait pas si l'opération est passée. */
export const isServerUnreachable = (error) => {
  if (!error || error.relayPending) return false;
  if (!error.response) return Boolean(error.isAxiosError || error.request || error.code);
  return [502, 503, 504].includes(error.response.status);
};

/** Une vente ou un retour appartient à son caissier ; le reste, au commerce. */
export const canSend = (change, user) => {
  const owner = change.owner;
  if (!owner) return true; // opérations enregistrées par une ancienne version
  if (!user) return false;
  if (owner.tenant_id !== user.tenant_id) return false;
  return ['sales', 'returns'].includes(change.type) ? owner.id === user.id : true;
};

const isSaleCreate = (change) => change.type === 'sales' && change.action === 'create';

/** Que faire de cette opération maintenant : 'send', 'wait' ou 'check' (envoi interrompu, à vérifier par l'utilisateur). */
export const nextStep = (change, { retryErrors = false, now = Date.now() } = {}) => {
  switch (change.status) {
    case 'pending':
      return 'send';
    case 'syncing': {
      if (now - new Date(change.lastAttempt || 0).getTime() < STALE_SYNCING_MS) return 'wait';
      // Seules les ventes sont reconnues par le serveur au second envoi : pas de renvoi automatique d'une autre création
      return change.action === 'create' && !isSaleCreate(change) ? 'check' : 'send';
    }
    case 'error':
      return retryErrors && isSaleCreate(change) ? 'send' : 'wait';
    default:
      return 'wait';
  }
};

export const buildPayload = (change) => {
  const payload = { ...change.payload };
  if (isSaleCreate(change) && !payload.client_id) {
    // Vente enregistrée par une ancienne version : son identifiant local contient déjà un UUID
    const match = /([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i.exec(payload._offlineId || '');
    if (match) payload.client_id = match[1];
  }
  OFFLINE_FIELDS.forEach((f) => delete payload[f]);
  return payload;
};

const send = (change) => {
  const endpoint = ENDPOINTS[change.type];
  if (!endpoint) throw new Error(`Type d'opération non supporté : ${change.type}`);
  const payload = buildPayload(change);
  const options = { timeout: SEND_TIMEOUT_MS };
  switch (change.action) {
    case 'create': return api.post(endpoint, payload, options);
    case 'update': return api.put(`${endpoint}/${change.payload.id}`, payload, options);
    case 'delete': return api.delete(`${endpoint}/${change.payload.id}`, options);
    default: throw new Error(`Action non supportée : ${change.action}`);
  }
};

const afterCreate = async (change, created) => {
  const offlineId = change.payload._offlineId;
  if (!offlineId || !created?.id) return;
  await replaceIdInChanges(offlineId, created.id); // ex. vente faite à un client créé hors ligne
  await deleteItem(change.type, offlineId);
  await addItem(change.type, created);
};

const processQueue = async ({ retryErrors, onProgress }) => {
  const user = (await getUserData())?.user;
  const result = { pushed: 0, failed: 0, waiting: 0, interrupted: false, errors: [] };
  if (!user) return { ...result, interrupted: true };
  const queue = (await getLocalChanges()).filter((c) => c.status !== 'synced').sort((a, b) => a.id - b.id);

  for (let i = 0; i < queue.length; i++) {
    const change = await getLocalChange(queue[i].id); // relue : un identifiant a pu être remplacé
    if (!change) continue;
    if (!canSend(change, user)) {
      result.waiting++;
      continue;
    }
    const step = nextStep(change, { retryErrors });
    if (step === 'check') {
      await updateChangeStatus(change.id, 'error', "Envoi interrompu : vérifiez si l'élément existe déjà avant de réessayer");
      result.failed++;
      continue;
    }
    if (step === 'wait') {
      if (change.status === 'error') result.failed++;
      continue;
    }

    if (onProgress) onProgress({ current: i + 1, total: queue.length, change, type: change.type, action: change.action });
    await updateChangeStatus(change.id, 'syncing');
    try {
      const response = await send(change);
      await updateChangeStatus(change.id, 'synced');
      result.pushed++;
      if (change.action === 'create') await afterCreate(change, response.data);
    } catch (error) {
      if (isServerUnreachable(error) || error.response?.status === 401) {
        // Serveur injoignable ou session fermée : rien n'est perdu, la suite attend aussi
        await updateChangeStatus(change.id, 'pending');
        result.interrupted = true;
        break;
      }
      const message = error.response?.data?.detail || error.message;
      await updateChangeStatus(change.id, 'error', typeof message === 'string' ? message : JSON.stringify(message));
      result.failed++;
      result.errors.push({ change, error: message });
    }
  }

  await clearSyncedChanges();
  return result;
};

let running = null;

/**
 * Envoie la file. Un seul envoi à la fois, dans cet onglet et entre les onglets (quand le navigateur le permet).
 * @param {boolean} retryErrors - retente aussi les ventes refusées (stock, prix, shift fermé…)
 */
export const flushOfflineQueue = ({ retryErrors = false, onProgress = null } = {}) => {
  if (running) return running;
  const work = () => processQueue({ retryErrors, onProgress });
  const busy = { pushed: 0, failed: 0, waiting: 0, interrupted: true, errors: [] };
  running = (navigator.locks
    ? navigator.locks.request('dynpharma-offline-queue', { ifAvailable: true }, (lock) => (lock ? work() : busy))
    : work()
  ).finally(() => { running = null; });
  return running;
};
