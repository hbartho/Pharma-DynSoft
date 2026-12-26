import api from './api';
import * as db from './indexedDB';
import { buildPayload, canSend, flushOfflineQueue, isServerUnreachable, nextStep } from './offlineQueue';

jest.mock('./api', () => ({ __esModule: true, default: { post: jest.fn(), put: jest.fn(), delete: jest.fn() } }));
jest.mock('./indexedDB', () => {
  const store = { changes: [], user: null };
  return {
    store,
    getUserData: async () => (store.user ? { user: store.user, token: 't' } : null),
    getLocalChanges: async () => store.changes.map((c) => ({ ...c })),
    getLocalChange: async (id) => store.changes.find((c) => c.id === id),
    updateChangeStatus: async (id, status, error = null) => {
      Object.assign(store.changes.find((c) => c.id === id), { status, lastError: error, lastAttempt: new Date().toISOString() });
    },
    clearSyncedChanges: async () => { store.changes = store.changes.filter((c) => c.status !== 'synced'); },
    replaceIdInChanges: async (from, to) => {
      store.changes.forEach((c) => { if (c.payload.customer_id === from) c.payload.customer_id = to; });
    },
    deleteItem: async () => {},
    addItem: async () => {},
  };
});

const awa = { id: 'u1', tenant_id: 'demo' };
const binta = { id: 'u2', tenant_id: 'demo' };
const sale = (id, over = {}) => ({ id, type: 'sales', action: 'create', status: 'pending', owner: awa, payload: { client_id: `c${id}` }, ...over });
const networkError = Object.assign(new Error('Network Error'), { isAxiosError: true, code: 'ERR_NETWORK' });
const refused = (status, detail) => Object.assign(new Error('x'), { isAxiosError: true, response: { status, data: { detail } } });

beforeEach(() => {
  jest.resetAllMocks();
  db.store.user = awa;
  db.store.changes = [];
});

test('une coupure laisse la vente en attente, puis elle part avec le même identifiant', async () => {
  db.store.changes = [sale(1), sale(2)];
  api.post.mockRejectedValueOnce(networkError);
  expect(await flushOfflineQueue()).toMatchObject({ pushed: 0, interrupted: true });
  expect(db.store.changes.map((c) => c.status)).toEqual(['pending', 'pending']);
  expect(api.post).toHaveBeenCalledTimes(1);

  api.post.mockResolvedValue({ data: { id: 's' } });
  expect(await flushOfflineQueue()).toMatchObject({ pushed: 2 });
  expect(api.post.mock.calls.map((c) => c[1].client_id)).toEqual(['c1', 'c1', 'c2']);
  expect(db.store.changes).toEqual([]);
});

test('une vente refusée est conservée et retentée à la synchronisation suivante', async () => {
  db.store.changes = [sale(1)];
  api.post.mockRejectedValueOnce(refused(409, 'Stock insuffisant'));
  await flushOfflineQueue();
  expect(db.store.changes[0]).toMatchObject({ status: 'error', lastError: 'Stock insuffisant' });

  api.post.mockResolvedValue({ data: { id: 's' } });
  expect(await flushOfflineQueue()).toMatchObject({ pushed: 0, failed: 1 });
  expect(await flushOfflineQueue({ retryErrors: true })).toMatchObject({ pushed: 1 });
});

test("la vente d'un autre caissier attend son auteur", async () => {
  db.store.user = binta;
  db.store.changes = [sale(1)];
  expect(await flushOfflineQueue({ retryErrors: true })).toMatchObject({ pushed: 0, waiting: 1 });
  expect(api.post).not.toHaveBeenCalled();
  expect(canSend(sale(1), { ...awa, tenant_id: 'autre' })).toBe(false);
  expect(canSend({ ...sale(1), owner: undefined }, binta)).toBe(true);
});

test("un envoi interrompu par la fermeture de l'onglet reprend, sauf une création que le serveur ne reconnaît pas", () => {
  const old = { status: 'syncing', lastAttempt: '2020-01-01T00:00:00Z' };
  expect(nextStep(sale(1, old))).toBe('send');
  expect(nextStep(sale(1, { ...old, lastAttempt: new Date().toISOString() }))).toBe('wait');
  expect(nextStep({ ...sale(1, old), type: 'customers' })).toBe('check');
});

test('une vente faite à un client créé hors ligne reçoit le vrai identifiant du client', async () => {
  db.store.changes = [
    { id: 1, type: 'customers', action: 'create', status: 'pending', owner: awa, payload: { name: 'X', _offlineId: 'offline-customers-1' } },
    sale(2, { payload: { client_id: 'c2', customer_id: 'offline-customers-1' } }),
  ];
  api.post.mockResolvedValueOnce({ data: { id: 'vrai' } }).mockResolvedValueOnce({ data: { id: 's' } });
  await flushOfflineQueue();
  expect(api.post.mock.calls[1][1].customer_id).toBe('vrai');
});

test('les ventes déjà en file avant la mise à jour reçoivent un identifiant stable', () => {
  const uuid = '3f2a9c1e-5b7d-4e8a-9c21-7d4e5f6a8b90';
  expect(buildPayload(sale(1, { payload: { total: 5, _offlineId: `offline-sale-${uuid}` } }))).toEqual({ total: 5, client_id: uuid });
});

test('serveur injoignable ou refus', () => {
  expect(isServerUnreachable(networkError)).toBe(true);
  expect(isServerUnreachable(refused(502))).toBe(true);
  expect(isServerUnreachable(refused(400))).toBe(false);
  expect(isServerUnreachable({ relayPending: true, response: { status: 202 } })).toBe(false);
});
