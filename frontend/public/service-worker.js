/**
 * Service Worker amélioré pour DynPharma PWA
 * Supporte : cache des ressources statiques et des lectures (API GET).
 * Les écritures (POST/PUT/DELETE) ne sont pas interceptées : une coupure doit être vue par l'application,
 * qui garde elle-même les ventes dans sa file (src/services/offlineQueue.js).
 */

const CACHE_VERSION = 4;
const CACHE_NAME = `dynsoft-pharma-v${CACHE_VERSION}`;
const API_CACHE_NAME = `dynsoft-pharma-api-v${CACHE_VERSION}`;

// Ressources à mettre en cache immédiatement (App Shell)
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/manifest.json',
  '/favicon.ico',
  '/icon-192x192.png',
  '/icon-512x512.png',
];

// Patterns d'URL API à mettre en cache (GET)
const CACHEABLE_API_PATTERNS = [
  '/api/products',
  '/api/categories',
  '/api/customers',
  '/api/suppliers',
  '/api/settings',
  '/api/units',
  '/api/sales',
  '/api/supplies',
  '/api/returns',
  '/api/prescriptions',
];

// Installation du service worker
self.addEventListener('install', (event) => {
  console.log('[SW] Installation v' + CACHE_VERSION);
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => {
        console.log('[SW] Mise en cache des ressources statiques');
        return cache.addAll(STATIC_ASSETS);
      })
      .then(() => self.skipWaiting())
  );
});

// Activation du service worker
self.addEventListener('activate', (event) => {
  console.log('[SW] Activation v' + CACHE_VERSION);
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames
          .filter((name) => {
            return name.startsWith('dynsoft-pharma') && 
                   name !== CACHE_NAME && 
                   name !== API_CACHE_NAME;
          })
          .map((name) => {
            console.log('[SW] Suppression du cache obsolète:', name);
            return caches.delete(name);
          })
      );
    }).then(() => self.clients.claim())
  );
});

// Interception des requêtes
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Requêtes API
  if (url.pathname.startsWith('/api/')) {
    if (request.method === 'GET') {
      // GET: Network first avec cache fallback
      event.respondWith(networkFirstWithCache(request));
    }
    return;
  }

  // Page de l'application : réseau d'abord (une nouvelle version s'affiche tout de suite), cache seulement hors ligne
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).then((response) => {
        if (response.ok) caches.open(CACHE_NAME).then((cache) => cache.put('/index.html', response.clone()));
        return response.clone();
      }).catch(() => caches.match('/index.html').then((r) => r || new Response('Hors ligne', { status: 503 })))
    );
    return;
  }

  // Ressources statiques: Cache first
  if (request.method === 'GET') {
    event.respondWith(cacheFirstWithNetwork(request));
  }
});

/**
 * Stratégie Cache First avec fallback réseau
 */
async function cacheFirstWithNetwork(request) {
  const cache = await caches.open(CACHE_NAME);
  const cachedResponse = await cache.match(request);
  
  if (cachedResponse) {
    updateCacheInBackground(request, cache);
    return cachedResponse;
  }

  try {
    const networkResponse = await fetch(request);
    if (networkResponse.ok) {
      cache.put(request, networkResponse.clone());
    }
    return networkResponse;
  } catch (error) {
    return new Response('Hors ligne', { status: 503 });
  }
}

/**
 * Stratégie Network First avec fallback cache pour GET API
 */
async function networkFirstWithCache(request) {
  const cache = await caches.open(API_CACHE_NAME);

  try {
    const networkResponse = await fetch(request);
    if (networkResponse.ok) {
      cache.put(request, networkResponse.clone());
    }
    return networkResponse;
  } catch (error) {
    const cachedResponse = await cache.match(request);
    if (cachedResponse) {
      console.log('[SW] Réponse depuis le cache:', request.url);
      // Ajouter un header pour indiquer que c'est du cache
      const headers = new Headers(cachedResponse.headers);
      headers.set('X-From-Cache', 'true');
      return new Response(cachedResponse.body, {
        status: cachedResponse.status,
        statusText: cachedResponse.statusText,
        headers
      });
    }
    return new Response(
      JSON.stringify({ 
        error: 'Offline', 
        message: 'Données non disponibles hors ligne',
        offline: true 
      }),
      { status: 503, headers: { 'Content-Type': 'application/json' } }
    );
  }
}

/**
 * Mise à jour du cache en arrière-plan
 */
async function updateCacheInBackground(request, cache) {
  try {
    const networkResponse = await fetch(request);
    if (networkResponse.ok) {
      cache.put(request, networkResponse.clone());
    }
  } catch (error) {
    // Ignorer les erreurs
  }
}

// Gestion des messages depuis l'application
self.addEventListener('message', async (event) => {
  const { type, data } = event.data || {};

  switch (type) {
    case 'SKIP_WAITING':
      self.skipWaiting();
      break;

    case 'CLEAR_CACHE':
      const cacheNames = await caches.keys();
      await Promise.all(cacheNames.map(name => caches.delete(name)));
      event.ports[0]?.postMessage({ success: true });
      break;

    case 'GET_CACHE_STATUS':
      const status = await getCacheStatus();
      event.ports[0]?.postMessage(status);
      break;

  }
});

// Background Sync (pour les navigateurs supportés)
self.addEventListener('sync', (event) => {
  if (event.tag === 'sync-pending-changes') {
    console.log('[SW] Background sync triggered');
    event.waitUntil(notifyAppToSync());
  }
});

async function notifyAppToSync() {
  const clients = await self.clients.matchAll();
  clients.forEach(client => {
    client.postMessage({ type: 'BACKGROUND_SYNC_TRIGGERED' });
  });
}

async function getCacheStatus() {
  const apiCache = await caches.open(API_CACHE_NAME);
  const staticCache = await caches.open(CACHE_NAME);
  
  const apiKeys = await apiCache.keys();
  const staticKeys = await staticCache.keys();

  return {
    version: CACHE_VERSION,
    apiCacheSize: apiKeys.length,
    staticCacheSize: staticKeys.length,
    timestamp: new Date().toISOString()
  };
}

console.log('[SW] Service Worker v' + CACHE_VERSION + ' chargé - DynPharma PWA');
