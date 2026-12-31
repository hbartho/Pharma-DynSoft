# DynSoft Pharma - Product Requirements Document

## Dernière mise à jour: 15 Février 2026

## Architecture
- **Frontend**: React PWA avec Tailwind CSS, Shadcn/UI
- **Backend**: FastAPI avec SQLAlchemy
- **Base de données**: PostgreSQL (Supabase)
- **Authentification**: JWT

## Fonctionnalités Implémentées

### ✅ Core Features (100% fonctionnel après corrections)
| Module | Status | Notes |
|--------|--------|-------|
| Authentification | ✅ | JWT, 3 rôles (admin, pharmacien, caissier) |
| Dashboard | ✅ | Stats ventes, stock, alertes |
| Produits | ✅ | CRUD + 36 produits avec stock |
| Clients | ✅ | CRUD + max_debt_limit ajouté |
| Fournisseurs | ✅ | CRUD complet |
| Ventes | ✅ | Création avec dette, paiements multiples, **rabais** |
| Approvisionnements | ✅ | Création, validation, mise à jour stock |
| Ordonnances | ✅ | CRUD + statut fulfillment |
| Gestion des Dettes Clients | ✅ | Dashboard, remboursements, historique |
| Gestion des Dettes Fournisseurs | ✅ | CRUD, paiements, statuts |
| Shifts | ✅ | Ouverture, fermeture, alertes |
| Stock | ✅ | Mouvements, pertes, alertes |
| Infinite Scroll | ✅ | Toutes les pages de listes |
| **Codes Promo** | ✅ | CRUD, validation, conditions d'utilisation |
| **Règles de Rabais Automatiques** | ✅ | Volume, Fidélité, Catégorie, Péremption |
| **Rabais par Produit** | ✅ | % ou montant, motif optionnel |
| **Rabais dans Dashboard** | ✅ | Affichage dans "Ventes par Mode de Paiement" |
| **Rabais dans Liste Ventes** | ✅ | Colonne Paiement avec montant rabais |

### Système de Rabais Complet (13 Février 2026) - ✅ IMPLÉMENTÉ
**Modèles backend créés:**
- `PromoCode`: Codes promotionnels avec conditions
- `DiscountRule`: Règles de rabais automatiques
- `DiscountHistory`: Historique des rabais accordés
- `PromoCodeUsage`: Suivi d'utilisation par client

**Règles de rabais actives:**
- **Volume**: 3% pour achats > 50,000 GNF
- **Fidélité Client**: 5% pour clients avec 20+ achats
- **Péremption Proche**: 10% pour produits expirant dans 30 jours

**Routes API créées:**
- `POST /api/discounts/promo-codes` - CRUD codes promo
- `POST /api/discounts/promo-codes/validate` - Validation en temps réel
- `POST /api/discounts/rules` - CRUD règles automatiques
- `POST /api/discounts/calculate` - Calcul des rabais applicables
- `GET /api/discounts/history` - Historique des rabais
- `GET /api/reports/today-sales-by-payment` - Retourne discount_info

**Pages Frontend créées:**
- `/promo-codes` - Gestion des codes promo (admin)
- `/discount-rules` - Gestion des règles automatiques (admin)
- `/discount-history` - Historique des rabais avec rapports (admin)

**Intégration dans le formulaire de vente:**
- ✅ Rabais manuel (%, montant)
- ✅ Code promo avec validation en temps réel
- ✅ **Rabais automatiques appliqués en temps réel** (useEffect avec debounce de 500ms)
- ✅ Rabais par produit individuel avec motif
- ✅ Affichage détaillé de tous les rabais dans le récapitulatif
- ✅ Section bleue "Rabais Automatiques" avec indicateur de chargement
- ✅ Toast notification quand des rabais sont appliqués

**Règles de rabais actives:**
- Volume: 3% de rabais pour les achats >= 50000 GNF
- Fidélité: 5% de rabais pour les clients avec >= 20 achats

### Corrections Paiements Mixtes (8 Février 2026)
1. **Bug Fix P0**: `is_split_payment` et `split_payments` sont maintenant correctement sauvegardés lors de la création des ventes
2. **Fichier corrigé**: `/app/backend/database/repositories_extended.py` - `SaleRepository.create()` ligne 468
3. **Tests créés**: `/app/backend/tests/test_split_payments_fix.py`
4. **Frontend**: L'affichage des ventes mixtes fonctionne (Espèces + Orange Money affiché correctement)

### Bug Fix TVA Approvisionnements (9 Février 2026) - ✅ CORRIGÉ
**Problème**: Quand on créait un approvisionnement sans TVA puis l'éditait pour ajouter une TVA, la valeur TVA revenait à 0 après réouverture.

**Cause racine**: Les conditions `!= 0` dans les fonctions `create_supply` et `update_supply` empêchaient de sauvegarder une TVA explicitement à 0.

**Fichier corrigé**: `/app/backend/routes/supplies.py`
- Lignes 199-206 (create_supply): Supprimé `!= 0` condition
- Lignes 415-420 (update_supply): Supprimé `!= 0` condition

**Tests créés**: `/app/backend/tests/test_tva_persistence.py` (7 tests passés)
- Test 1: Create TVA=0 → Update TVA=18 → Vérifier persistance ✅
- Test 2: Create TVA=18 → Update TVA=0 → Vérifier persistance ✅  
- Test 3: Create TVA=18 → Re-save sans changement → Vérifier persistance ✅
- Test 4: Vérifier lot_number, shelf_location, date_peremption persistent ✅

### Bug Fix Rabais considéré comme Dette (13 Février 2026) - ✅ CORRIGÉ (v2)
**Problème**: Quand on appliquait un rabais sur une vente (manuel, promo, automatique ou par produit), le montant du rabais était incorrectement enregistré comme une dette client.

**Cause racine (v2)**: La route `/api/sales` n'utilisait que `discount_amount` (rabais manuel) pour calculer le total final, ignorant les autres types de rabais (promo, automatique, par produit).

**Fichier corrigé**: `/app/backend/routes/sales.py` (lignes 245-267)
- Calcul du total de TOUS les rabais: `total_discount_amount = manual_discount + promo_discount + auto_discount + product_discounts`
- Total final correct: `final_total = calculated_subtotal - total_discount_amount`

**Tests créés**:
- `/app/backend/tests/test_discount_debt_bug.py` - Tests unitaires (3 tests)
- `/app/backend/tests/test_discount_debt_api.py` - Tests API (2 tests)
- `/app/backend/tests/test_discount_debt_bug_complete.py` - Tests complets (5 tests)

**Vérification base de données**: 10 ventes récentes avec rabais vérifiées - toutes ont `debt_amount=0` ✅

**Exemple de correction**:
```
Avant (bug): subtotal=11000, discount_calcul=0 (seulement manuel), total_stocké=11000, paid=8500 → dette=2500
Après: subtotal=11000, discount_total=2500, total_stocké=8500, paid=8500 → dette=0 ✅
```

### Affichage Prix Public Modifié dans la bande info (12 Février 2026) - ✅ CORRIGÉ
**Modification**: La bande d'information verte dans le formulaire de modification d'approvisionnement affiche maintenant le "Prix public modifié" au lieu du "Prix public (base)".

**Fichier modifié**: `/app/frontend/src/pages/Supplies.js` (lignes 1108-1117)
- Label changé de "P. Public (base)" à "P. Public Modifié"
- Affiche la valeur de `itemForm.prix_public_modifie` si elle existe
- Sinon, affiche le prix calculé (Prix Cession × Coefficient)

### Gestion des Dettes Fournisseurs (9 Février 2026) - ✅ IMPLÉMENTÉ
**Nouvelle fonctionnalité** permettant de gérer les créances envers les fournisseurs (admin uniquement).

**Fonctionnalités:**
1. **Création automatique**: Une dette est créée quand un approvisionnement est validé
2. **Paiement partiel ou total**: Modes de paiement (Espèces, Virement, Chèque)
3. **Identification des retards**: Dettes > 3 mois marquées "En retard"
4. **Abandon de dette**: Possibilité d'annuler une dette avec justification

**Fichiers créés:**
- `/app/backend/routes/supplier_debts.py` - API complète (GET, POST payment, POST write-off)
- `/app/backend/database/models_tenant.py` - Modèle `SupplierDebt`
- `/app/frontend/src/pages/SupplierDebts.js` - Interface utilisateur

**API Endpoints:**
- `GET /api/supplier-debts` - Liste avec stats et filtres
- `GET /api/supplier-debts/{id}` - Détails d'une dette
- `POST /api/supplier-debts/{id}/payment` - Enregistrer un paiement
- `POST /api/supplier-debts/{id}/write-off` - Abandonner une dette

### Corrections Migration PostgreSQL (2 Février 2026)
1. **max_debt_limit** ajouté au modèle Customer
2. **Routes Update** corrigées (CustomerUpdate, CategoryUpdate, UnitUpdate)
3. **flag_modified** ajouté pour persistance JSON des dettes
4. **Stock initialisé** via validation des 7 approvisionnements
5. **Approvisionnements** corrigés (purchase_price, suppression lot_number)
6. **_to_dict_customer** mis à jour avec max_debt_limit et updated_at

## Endpoints API Principaux
- `/api/auth/login` - Authentification
- `/api/products`, `/api/products/paginated` - Produits
- `/api/customers` - Clients (avec max_debt_limit)
- `/api/sales` - Ventes
- `/api/supplies`, `/api/supplies/{id}/validate` - Approvisionnements
- `/api/debts`, `/api/debts/payment/bulk` - Dettes
- `/api/shifts/current`, `/api/shifts/open`, `/api/shifts/close` - Shifts
- `/api/reports/dashboard` - Dashboard

## Tâches Futures
### P1 - Priorité haute
- Rapports avancés (TVA collectée vs déductible, marges)
- Guide déploiement production (base de données de production requise)

### P2 - Priorité moyenne
- Intégration réelle Mobile Money API (actuellement **MOCKED**)
- Export PDF/Excel
- Recherche publique : horaires d'ouverture + statut « de garde » renseignés par chaque pharmacie (Paramètres) et affichés dans les résultats
- Recherche publique : bouton « Itinéraire » ouvrant Google Maps sur l'adresse de chaque pharmacie trouvée
- Refactoring de `Sales.js` (extraction de hooks personnalisés pour améliorer la maintenabilité)
- Déploiement mobile avec Capacitor
- Rappels automatiques SMS/email pour dettes
- Création suite pytest backend pour prévenir régressions

## Credentials de Test
- **Admin**: admin@pharmaflow.com / admin123
- **Pharmacien**: pharmacien@pharmaflow.com / pharma123
- **Caissier**: caissier@pharmaflow.com / caisse123

## Dernière mise à jour : 2026-02-15

### 📊 RÉSUMÉ COMPTABLE (Oct 2026) - ✅ TERMINÉ & TESTÉ (UI + curl)
- Endpoint admin GET /api/reports/accounting-summary?start_date&end_date (fuseau pharmacie) : CA brut, rabais totaux + ventilation par source (manuel/promo/automatique/produit), retours remboursés, CA net encaissé, casses validées valorisées au coût d'achat (+ alerte pertes en attente), avoirs fournisseurs de la période, dettes fournisseurs en cours
- Composant frontend/src/components/AccountingSummary.js en tête de la page Rapports (admin uniquement) avec sélecteur de période
- ✔ Clôt la tâche en attente « Dettes/Avoirs fournisseurs dans les rapports »
- Vérifié : rabais/casses/codes promo sont tous tracés individuellement (DiscountHistory, mouvements LOSS avec motif+validation, retours liés aux ventes) — aucune perte injustifiée

#### Changement de mot de passe employés (Oct 2026) - ✅ TESTÉ
- Bouton « Changer mot de passe » dans la barre latérale (desktop réduit/étendu + mobile) pour TOUS les employés → dialogue (actuel + nouveau + confirmation) via PUT /auth/change-password (tenant-aware)
- Composant : frontend/src/components/ChangePasswordDialog.js
- Bloc « Comptes de démonstration » (mots de passe affichés !) et lien « Créer un compte » RETIRÉS de la page de connexion
### 🛡️ DURCISSEMENT SÉCURITÉ (Oct 2026) - ✅ TERMINÉ & TESTÉ (curl)
#### Credentials en BD (Oct 2026) - ✅
- Confirmé : TOUS les mots de passe (utilisateurs + super admin) sont en BD hachés bcrypt ($2b$12) — aucun credential utilisateur dans .env
- seed_super_admin.py : mot de passe par défaut codé en dur SUPPRIMÉ (argument obligatoire, min 8 car.)
- Nouveau : POST /api/platform/change-password + bouton « Mot de passe » sur /platform (le super admin change son mdp, testé OK)
- .env ne contient que les secrets d'infrastructure (POSTGRES_PASSWORD, JWT_SECRET_KEY) qui ne peuvent pas être en BD par nature
Audit des classes de vulnérabilités demandées par l'utilisateur :
- **Brute force login** : verrouillage 15 min après 5 échecs par IP(X-Forwarded-For)+email → 429 (auth.py: check_login_lockout/record_failed_login, en mémoire)
- **CORS restreint** : .env CORS_ORIGINS = domaines dynsoftgn/dynpharmagn + localhost ; regex *.emergentagent.com/*.emergent.host dans server.py (plus de wildcard *)
- **JWT_SECRET_KEY** : fail-fast si absent (plus de clé par défaut faible dans config.py)
- **En-têtes sécurité** : middleware X-Content-Type-Options, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy
- **Endpoints publics fermés** : /api/seed/status et /api/settings/agencies exigent désormais l'auth (appel agencies retiré de Login.js)
- **Non applicables / déjà sûrs** : SQLi (ORM + schémas assainis par regex), XSS (React, aucun dangerouslySetInnerHTML), LDAP/XML/OS command/file upload/RFI (inexistants), CSRF (JWT en header, pas de cookies), IDOR (isolation par schéma + rôles), open redirect (aucun)

### 🔐 ACCÈS GRANULAIRES PAR UTILISATEUR (Oct 2026) - ✅ TERMINÉ & TESTÉ (iteration_43.json 100%)
- Section « Configuration Accès » dans le dialog Nouvel utilisateur/Éditer (page /users) : 21 pages cochables groupées (Général, Opérations, Stocks, Finances, Rabais, Administration)
- Défauts pré-cochés selon le rôle (admin=21, pharmacien=9, caissier=5), modifiables à tout moment ; boutons « Défauts du rôle » / « Tout cocher »
- Menu latéral et routes filtrés selon les permissions (PermissionGate dans App.js) ; badge violet « X accès » sur les cartes utilisateurs personnalisés
- Backend : colonne `users.permissions` (JSON, null = défauts du rôle) ; migration `scripts/add_permissions_column.py` (exécutée) ; login//me renvoient permissions
- Fichiers : `frontend/src/config/pagesAccess.js`, `Users.js`, `Layout.js`, `App.js`, `backend/models/user.py`, `models_tenant.py`, `repositories.py`
- Note : les permissions sont rechargées à la connexion (un utilisateur modifié doit se reconnecter)

### 🙈 Ordonnances masquées (Oct 2026) - ✅
- Retirées du menu, du dashboard et des routes (backend intact) ; route inconnue → redirect /dashboard
- Note : la « Pharmacie Test Kaloum » a été supprimée via /platform (suppression en cascade validée en conditions réelles)

### 🏢 ARCHITECTURE MULTI-PHARMACIES (8 Oct 2026) - ✅ TERMINÉ & TESTÉ (iteration_42.json + pytest test_multi_tenant.py 15/15)
#### Option import catalogue (Oct 2026) - ✅ TESTÉ (curl + UI)
- Création de pharmacie : checkbox « Importer le catalogue produits » + choix de la pharmacie source — copie produits/catégories/unités avec prix, **stock à zéro** ; toutes les autres tables démarrent vides (config seedée par défaut)
- Backend : `_copy_catalog()` dans routes/platform.py ; champs `import_products`/`source_slug` de PharmacyCreate
Déploiement multi-pharmacies sur le même domaine, choix utilisateur : détection auto de la pharmacie à la connexion (email), un schéma PostgreSQL par pharmacie (même base Supabase), interface Super-Admin, chaque pharmacie démarre vide.
- **Backend** :
  - `database/tenant_context.py` : contextvar tenant courant ; pharmacie_centrale→schéma public (legacy), autres→t_<slug>
  - `database/config.py` : sessions tenant via schema_translate_map ; create_tenant_schema/drop_tenant_schema
  - `database/models_master.py` : public.tenants + public.user_directory (annuaire global email→pharmacie, comptes super admin)
  - `database/directory.py` : helpers annuaire ; `auth.py` : tenant positionné depuis le JWT, super_admin restreint à /api/platform
  - `routes/auth.py` : login multi-tenant via annuaire (emails normalisés lowercase), register admin-only + sync annuaire
  - `routes/platform.py` : CRUD pharmacies super admin (créer avec admin initial, activer/désactiver, supprimer avec confirmation slug, reset mot de passe)
  - Toutes les routes utilisent le tenant courant (plus aucun hardcode pharmacie_centrale)
  - Scripts : `scripts/seed_super_admin.py`, `scripts/backfill_directory.py` (exécutés — à relancer en production après déploiement !)
- **Frontend** : `pages/PlatformAdmin.js` (route /platform), redirections par rôle, bloc « Agence » supprimé du login
- **Comptes** : voir /app/memory/test_credentials.md (superadmin@dynsoftgn.com / DynSoft#2026)
- ⚠️ IMPORTANT PRODUCTION : après déploiement, exécuter `python scripts/seed_super_admin.py` et `python scripts/backfill_directory.py` sur l'environnement de prod (même base Supabase = déjà fait si même DB)

### 🌍 COHÉRENCE FUSEAU HORAIRE GLOBALE (26 Sept 2026) - ✅ TERMINÉ & TESTÉ (iteration_41.json 100%)
Toutes les dates du système se basent sur le fuseau de la pharmacie (settings.timezone, défaut Africa/Conakry), peu importe le fuseau du navigateur :
- **Backend** : `services/tz_service.py` (get_pharmacy_tz, local_day_bounds, to_local_day_str, parse_local_date). Endpoints réécrits : `/reports/dashboard`, `/reports/today-sales-by-payment` (accepte YYYY-MM-DD), `/reports/weekly`, `/reports/sales`, `/reports/sales-summary`, filtre date ventes paginées (`repositories_extended.py`), `/shifts/history`, `/shift-schedules/my-schedule`
- **Frontend** : `services/dateService.js` (setAppTimezone + patch global Date.prototype.toLocale*String appliqué dans index.js) ; SettingsContext propage le timezone ; Dashboard envoie la date en YYYY-MM-DD (jour pharmacie) ; calculs offline useDashboard.js en jour pharmacie ; date-fns remplacé par formatDateTz/formatDateTimeTz dans DiscountHistory, PromoCodes, SupplierDebts
- **Shifts** : saisie/affichage heure de fin en heure pharmacie (`utils/timezoneUtils.js`, ShiftModals, Layout)
- Bug d'origine résolu : vente affichée le 20 dans le graphe mais le 21 dans le widget paiements

### 🔧 UX Shifts & Approvisionnements (24-26 Sept 2026) - ✅ TERMINÉ
- BL et Bon de commande optionnels dans les approvisionnements
- Modale Ouverture de Caisse optionnelle pour l'admin (affichée à la connexion, ne réapparaît pas après fermeture — sessionStorage)
- Badge flottant « Aucun shift » + bouton « Ouvrir » visible aussi pour l'admin

### 📖 MANUEL D'UTILISATION PDF (10 Juin 2026) - ✅ TERMINÉ
- Manuel complet en français (22 chapitres, ~3 Mo) avec 17 captures d'écran réelles de l'application
- Générateur : `/app/scripts/generate_manual_pdf.py` (reportlab) + captures via `/app/scripts/capture_manual_screens.py` (playwright)
- PDF stocké : `/app/backend/static/manuel_utilisation_dynpharma.pdf`
- Endpoint : `GET /api/manual/download` (`/app/backend/routes/manual.py`)
- Bouton "Télécharger le manuel (PDF)" ajouté en haut de la page Paramètres (`Settings.js`, data-testid="download-manual-button")
- Pour régénérer le manuel après évolution de l'UI : relancer les 2 scripts ci-dessus

### 🎉 LAYOUT RESPONSIVE (2026-02-15) - ✅ TERMINÉ
**Application entièrement responsive** pour mobile, tablette et desktop.

**Modifications Layout.js:**
- Header mobile avec bouton hamburger (visible < 768px)
- Menu drawer glissant depuis la gauche sur mobile
- Sidebar desktop (visible >= 768px) 
- Indicateur de sync positionné en bas sur mobile, en haut sur desktop
- Indicateur de shift adaptatif selon la taille d'écran

**Breakpoints Tailwind CSS utilisés:**
- Mobile: < 768px (`md:hidden`)
- Tablette/Desktop: >= 768px (`md:flex`)

**Tests effectués:**
- ✅ Mobile (375px): Hamburger, drawer, cartes empilées
- ✅ Tablette (768px): Sidebar complète, grille 2 colonnes
- ✅ Desktop (1920px): Sidebar complète, grille 5 colonnes

### 🆕 SCROLL INFINI - IMPLÉMENTATION COMPLÈTE (2026-02-02) - ✅ TERMINÉ

**Backend - Tous les endpoints paginés créés :**
| Module | Endpoint | Total | Status |
|--------|----------|-------|--------|
| Produits | `/api/products/paginated` | 40 | ✅ |
| Clients | `/api/customers/paginated` | 10 | ✅ |
| Fournisseurs | `/api/suppliers/paginated` | 5 | ✅ |
| Approvisionnements | `/api/supplies/paginated` | 7 | ✅ |
| Ordonnances | `/api/prescriptions/paginated` | 15 | ✅ |
| Dettes | `/api/debts/paginated` | 10 | ✅ |
| Mouvements Stock | `/api/stock/movements/paginated` | 117 | ✅ |
| Pertes Stock | `/api/stock/losses/paginated` | 27 | ✅ |
| Historique Shifts | `/api/shifts/paginated` | 1 | ✅ |
| Historique Prix | `/api/prices/history/paginated` | N/A | ✅ |

**Frontend - Pages avec scroll infini intégré :**
| Page | Fichier | Scroll Infini | Status |
|------|---------|---------------|--------|
| Produits | `Products.js` | `useProductsInfinite` | ✅ |
| Clients | `Customers.js` | `useCustomersInfinite` | ✅ |
| Fournisseurs | `Suppliers.js` | `useSuppliersInfinite` | ✅ |
| Approvisionnements | `Supplies.js` | `useSuppliesInfinite` | ✅ |
| Ordonnances | `Prescriptions.js` | `usePrescriptionsInfinite` | ✅ |
| Gestion des Pertes | `StockLosses.js` | `useStockLossesInfinite` | ✅ |
| Mouvements Stock | `StockMovements.js` | `useStockMovementsInfinite` | ✅ |
| Historique Shifts | `ShiftsHistory.js` | `useShiftsInfinite` | ✅ |

**Hooks & Composants créés :**
- `/app/frontend/src/hooks/useInfiniteScroll.js` - Hook générique + 10 hooks spécifiques
- `/app/frontend/src/components/InfiniteScrollLoader.jsx` - Composant UI réutilisable
- Exports ajoutés dans `/app/frontend/src/hooks/index.js`

**Pattern d'utilisation :**
```javascript
import { useCustomersInfinite } from '../hooks/useInfiniteScroll';

const { data, fetchNextPage, hasNextPage, isFetchingNextPage } = useCustomersInfinite({
  limit: 20,
  search: debouncedSearch,
  status: filterStatus
});

const items = data?.pages?.flatMap(page => page.items) || [];
const total = data?.pages?.[0]?.total || 0;
```

### SCROLL INFINI PAGE PRODUITS (2026-02-02) - ✅ TERMINÉ
Implémentation du scroll infini sur la page Produits :

**Backend :**
- Nouvel endpoint `/api/products/paginated` avec pagination serveur
- Supporte recherche, filtres par catégorie et statut
- Retourne `{ items, total, page, pages, has_next, has_prev }`

**Frontend :**
- Hook `useProductsInfinite` avec `useInfiniteQuery` de React Query
- `IntersectionObserver` pour chargement automatique au scroll
- Bouton "Charger plus" en fallback
- Indicateur "40 sur 40 produits affichés"
- Message "✓ Tous les produits ont été chargés" en fin de liste

### Corrections récentes
- **Bug Dashboard** : Corrigé l'incohérence de nommage entre API et frontend (by_payment_method vs by_payment)
- **Bug Ouverture Shift** : Supprimé la référence à `data.notes` inexistante dans ShiftOpen
- **Bug Invalid Date** : Normalisé les champs `expires_at` → `expected_end_time` dans l'API shifts
- **Bug Agent N/A** : Régénéré les données de test avec les agents correctement assignés

### 🎉 SUPPRESSION COMPLÈTE MongoDB (2026-02-02) - ✅ TERMINÉE
L'application est maintenant **100% PostgreSQL**. Tout le code MongoDB a été supprimé :

**Fichiers nettoyés :**
- `config.py` - Supprimé `MONGO_URL`, `DB_NAME`
- `auth.py` - Supprimé bloc `else` MongoDB (lignes 111-182)
- `server.py` - Supprimé import/appel `db_connection`
- `services/stock_service.py` - Réécrit en PostgreSQL pur
- `routes/inventory.py` - Supprimé bloc `else` MongoDB

**Fichiers supprimés (obsolètes) :**
- `database/data_access.py` - Couche abstraction dual-DB plus nécessaire
- `database/migrate_data.py` - Script migration MongoDB→PG
- `database/migrate_to_supabase.py` - Script migration Supabase
- `diagnose_login.py` - Script diagnostic MongoDB
- `create_demo_user.py` - Création user MongoDB
- `create_correct_user.py` - Création données démo MongoDB
- `create_demo_data.py` - Script données MongoDB
- `create_today_sales.py` - Ventes test MongoDB

**Résultat final :**
- 0 références `mongodb`, `pymongo`, `MongoClient`, `MONGO_URL`, `db_connection`
- Backend 100% PostgreSQL (Supabase)
- 107 ventes, 40 produits, 10 clients - données complètes

### Migration PostgreSQL (2026-02-02) - ✅ COMPLÉTÉE
- **Migration complète** : Toutes les routes MongoDB migrées vers PostgreSQL
- Routes migrées : `payment_methods.py`, `returns.py`, `stock.py`, `prices.py`, `stock_lots.py`, `sync.py`
- Nouvelle table créée : `sale_returns` pour les retours de ventes
- 18 tables PostgreSQL au total dans Supabase
- Toutes les APIs testées : ✅ 200 OK

## Énoncé du problème
Application de gestion de pharmacie multi-tenant, offline-first avec PWA React et backend FastAPI.

## Architecture technique
- **Frontend**: React PWA avec Shadcn/UI, TailwindCSS, React Query
- **Backend**: FastAPI avec **Supabase PostgreSQL** (migré depuis MongoDB, MongoDB complètement supprimé)
- **Base de données**: Supabase PostgreSQL (cloud persistant) - MongoDB supprimé
- **Auth**: JWT avec rôles (Admin, Pharmacien, Caissier)

## Configuration Supabase (NOUVEAU - 1er Fév 2026)
- **Projet**: DynSoftPharma
- **Région**: US West 2
- **Connection pooler**: aws-0-us-west-2.pooler.supabase.com:6543
- **Tables créées**: 17 tables (users, products, sales, categories, etc.)
- **Données migrées**: 5 users, 40 produits, 158 ventes, 10 catégories, 10 clients

## Fonctionnalités Principales

### Gestion des Produits
- CRUD produits avec catégories et TVA
- Gestion des stocks avec mouvements
- Alertes stock bas
- Coefficients de marge par catégorie

### Gestion des Ventes
- Panier avec calcul automatique des prix
- Multiple modes de paiement (Espèces, Carte, Orange Money, MTN Money, Chèque)
- Ventes à crédit avec gestion des dettes
- Ventes mixtes (paiement partiel + crédit)
- **NOUVEAU** : Ventes en attente (mise en pause et reprise)

### Ventes en Attente (NOUVEAU - 31 Jan 2026)
- Mettre une vente en attente pour y revenir plus tard
- Le stock n'est PAS affecté (uniquement à la finalisation)
- Ventes partagées entre tous les utilisateurs
- Expiration automatique après 24 heures
- Bouton "Mettre en attente" dans le formulaire
- Modale dédiée pour gérer les ventes en attente
- Actions : Reprendre, Supprimer

### Gestion des Approvisionnements
- Enregistrement des achats fournisseurs
- Calcul automatique des prix de vente (coefficient)
- Gestion TVA déductible

### Gestion des Dettes
- Suivi des créances clients
- Encaissement des remboursements
- Abandon de dettes (write-off)

### Gestion des Shifts
- Ouverture/fermeture de caisse obligatoire
- Blocage UI pour shifts expirés (non-admin)
- Extension de shift par l'admin

### Planification des Shifts (NOUVEAU - 1er Fév 2026)
- Calendrier de planification accessible uniquement par l'admin
- **Vues disponibles** :
  - Vue mensuelle (style Google Calendar)
  - Vue semaine (par utilisateur)
- **Informations planifiées** :
  - Date + horaires (début/fin)
  - Durée maximale du shift
  - Notes optionnelles
- **Contrôles à la connexion** :
  - Admin exempt (peut toujours ouvrir un shift)
  - Caissier/Pharmacien : vérification de planification ET horaires
  - **Restriction horaire** : impossible d'ouvrir avant l'heure de début ou après l'heure de fin
  - Bouton "Ouvrir le shift" grisé si non planifié ou hors horaires
  - Messages explicatifs différenciés :
    - Rouge : "Non planifié aujourd'hui"
    - Orange : "Hors horaires de travail" (avec horaires prévus affichés)
- **Fonctionnalités** :
  - Création individuelle ou en masse (planification rapide)
  - Modification/suppression des planifications
  - Heure de fin pré-remplie depuis la planification
- **Restrictions d'accès hors horaires** (NOUVEAU) :
  - Caissiers: pages `/sales`, `/pending-sales`, `/sales-history`, `/supplies`, `/customers`, `/stock-losses` restreintes
  - Pharmaciens: pages `/products`, `/suppliers`, `/prescriptions` restreintes
  - Bannière "Accès restreint - Hors horaires de travail" affichée
  - Tableau de bord toujours accessible
  - Admin exempt de toutes restrictions

### Tableau de Bord
- Statistiques temps réel
- Ventes par mode de paiement (différenciation Orange/MTN)
- Ventes partielles affichées séparément
- Graphiques 7 jours
- Alertes et informations rapides

## Changelog

### 17 Juin 2026 - FIX « Method Not Allowed » modification planification shift (✅ CORRIGÉE, testée)
- Cause : le front appelait PUT /shift-schedules/{id} mais la route n'existait pas (seuls POST/DELETE). Ajout `update_shift_schedule` (horaires, durée max 1-24h, notes, date avec contrôle de doublon) dans routes/shift_schedules.py

### 17 Juin 2026 - Migrations de schéma Alembic multi-schémas (✅ COMPLÉTÉE, testée cycle complet)
- `backend/migrations/{master,tenant}/` (env.py + versions/0001_baseline.py vide) ; `scripts/migrate_db.py` : `migrate_all()` = create_all public → alembic master (public, table alembic_version_master) → alembic tenant sur public et sur CHAQUE t_<slug> (table alembic_version par schéma ; schéma sans version = create_all + stamp head ; sinon upgrade head). DDL tenant exécuté avec `SET LOCAL search_path TO "<schema>"` (schema_translate_map ne s'applique pas au DDL Alembic)
- Appelé : au startup FastAPI (AUTO_MIGRATE≠false, threadpool), par init_local_db (Docker), par create_tenant_schema (stamp head) ; `ensure_tenant_schema()` pour cloud sync
- Dev : `python scripts/make_migration.py tenant|master "msg" [--ref=t_slug]` (autogénération tables/colonnes ; index/contraintes/types ignorés — à écrire à la main). Référence tenant = 1er schéma t_* (public historique a du drift manuel : index idx_*, varchar vs enum discount_*, FKs)
- Test local : stamp baseline → colonne test_note autogénérée → appliquée à public + 2 schémas → idempotent → nouveau schéma créé déjà à head ; tout remis à zéro ensuite. Supabase : public + t_noormin stampés 0001_baseline
- ⚠️ Règle : ne jamais supprimer un fichier de version déjà appliqué (erreur « Can't locate revision »)

### 17 Juin 2026 - Import d'approvisionnement CSV/Excel (✅ COMPLÉTÉE, testée E2E preview)
- Choix utilisateur : produit reconnu par Référence → Code-barres → Nom (insensible casse/accents) ; produit inconnu = ligne signalée et ignorée
- ✅ `routes/supplies_import.py` : GET /supplies/import/template?format=xlsx|csv (modèle + feuille Aide), POST /supplies/import/preview (multipart ; CSV ; , tab | autodétecté, utf-8/cp1252 ; xlsx via openpyxl ; alias de colonnes FR/EN ; dates AAAA-MM-JJ, JJ/MM/AAAA… ; validations qté/prix/péremption) → lignes ok/error + résumé. Router inclus AVANT supplies_router (évite /supplies/{id})
- ✅ `components/SupplyImportDialog.js` + bouton « Importer CSV / Excel » (Supplies.js) : modèle, dépôt de fichier, aperçu tableau (statut, reconnu par…), fournisseur/BL/facture, création via POST /supplies existant (appro En attente, lots auto)
- Test : CSV 3 lignes → 2 OK (nom + code-barres) / 1 ignorée, appro créée 4 600 GNF puis supprimée

### 17 Juin 2026 - Numéro de lot optionnel à l'approvisionnement (✅ COMPLÉTÉE, testée API)
- Choix utilisateur : repère automatique si vide (`<N° appro>-<n° ligne>`, ex. APP-438D7758-1) ; date de péremption reste obligatoire
- ✅ supplies.py (création + modification) : `lot_number` vide/espaces → repère auto ; Supplies.js : champ « N° Lot (optionnel) », bouton Ajouter n'exige plus le lot. lot_number n'intervient dans aucun calcul (FEFO/alertes = date de péremption)

### 17 Juin 2026 - Audit « données non répercutées » + historique des prix persistant (✅ COMPLÉTÉE, testée preview)
- Audit : propagation prix OK désormais (lots → produit, appro → produit) ; stocks/dettes/retours cohérents ; mutations front invalident bien ['products'] ; corps non typés : seul /stock-lots/bulk-update (corrigé) ; pending-sales → vente réelle via /sales (OK)
- 🐛 Trouvé : `_price_history` en mémoire (prices.py) → graphique « Historique des prix » du tableau de bord vide après redémarrage, jamais alimenté par Gestion des prix ni par les appros
- ✅ Nouvelle table tenant `price_history` (models_tenant.PriceHistory) créée sur Supabase (public + t_noormin) ; `services/price_history.py` (`record_price_change` dans la transaction appelante, n'écrit que si un prix change) appelé par PUT /stock-lots/{id}, /bulk-update, validation d'appro et POST /prices/update ; endpoints /prices/history(/paginated, /{id}, summary) lisent la table
- ✅ init_local_db crée les tables manquantes dans tous les schémas de pharmacies existants (mises à jour futures)

### 17 Juin 2026 - FIX Gestion des prix → prix de vente non répercuté (✅ CORRIGÉE, testée preview)
- 🐛 Gestion des prix modifiait seulement le lot (supply_items.selling_price) ; Product.price (utilisé par le POS) restait inchangé. De plus bulk-update lisait `id` alors que le front envoie `lot_id` et ignorait les prix → « Enregistrer tout » ne sauvegardait rien
- ✅ stock_lots.py : `_apply_lot_prices_to_product` (prix lot → Product.price / purchase_price, verrou produit) sur PUT /stock-lots/{id} et /bulk-update (accepte id|lot_id, gère selling/purchase_price, renvoie updated_count) ; front : invalidation ['products'] après sauvegarde → POS rafraîchi
- ℹ️ Backlog : `_price_history` (prices.py) est en mémoire (perdu au redémarrage, non multi-tenant)

### 17 Juin 2026 - Synchronisation cloud local → DynSoft (schéma entier) (✅ COMPLÉTÉE, testée E2E)
- Choix utilisateur : local → cloud uniquement ; une fois par nuit (CLOUD_SYNC_HOUR, défaut 2h) dès qu'Internet revient (retry 15 min) ; incrémental (updated_at > cursor − 5 min, enfants sans timestamp via parent) + complète toutes les 7 jours ; copie cloud en consultation seule (423 MIRROR_READONLY sur POST/PUT/PATCH/DELETE hors /api/auth, toast frontend)
- Archi : `services/cloud_sync.py` (sérialisation JSON pur Python, pas de pg_dump ; complète = schéma staging `t_x__staging` puis DROP+RENAME atomique ; incrémentale = upsert ON CONFLICT id), `routes/cloud_sync.py` (cloud : GET state / POST begin,push,finish authentifiés par `X-Sync-Token` ; local : /cloud-sync/local/status, /run), table `public.sync_state` (créée sur Supabase), `Tenant.settings` {sync_mode:'mirror', sync_token_hash}, scheduler thread au startup si CLOUD_SYNC_URL/SLUG/TOKEN
- /platform : bouton nuage par pharmacie → génère/régénère/désactive le jeton (affiché une fois avec le bloc .env à coller), badge dernière réception ; Paramètres (admin, serveur local) : carte CloudSyncCard (statut + Synchroniser maintenant / Complète)
- Test E2E : local PG (slug sync_test) → preview/prod Supabase : complète 16 lignes OK, login cloud avec le mdp local, POST cloud 423, incrémentale OK ; tenant de test supprimé ensuite
- Guide §13 + compose/.env (CLOUD_SYNC_*). Public jamais synchronisé → les comptes de la pharmacie doivent exister dans l'annuaire cloud (créés par le super admin) pour se connecter au cloud

### 17 Juin 2026 - Mouvement de stock par vente (✅ COMPLÉTÉE, testée preview)
- ✅ Chaque vente crée, dans la même transaction, un StockMovement type OUT par produit (quantité négative, stock_after, reference_type="sale", reference_id=sale.id, reason "VNT-xxx - client", validation_status validated) → visible dans Stocks > Mouvements comme « Sortie / Vente: VNT-... »
- ℹ️ Les validations d'approvisionnement ne créent toujours pas de mouvement IN (backlog)

### 17 Juin 2026 - Accès concurrents multi-utilisateurs (transactions / verrous) (✅ COMPLÉTÉE, testée)
- ✅ 206 handlers `async def` → `def` (threadpool FastAPI) : les requêtes BD synchrones ne bloquent plus l'event loop (8 rapports lourds en parallèle : 1,2 s). Script `scripts/audit_async_handlers.py`. `get_current_user`/`require_open_shift` : DB via run_in_threadpool.
- ✅ POST /sales = UNE transaction : `SELECT FOR UPDATE` clients + produits (ordre stable anti-deadlock, quantités agrégées), stock insuffisant → 409, rollback total si erreur, création de la **dette client** (table debts — n'était jamais créée avant !), contrôle de crédit sur la somme réelle des dettes, incrément `promo_codes.current_uses`, historique rabais et `shift_id` dans la même transaction
- ✅ Appro validate : verrou + `stock = stock + q` SQL (double validation impossible) ; retours : verrou vente + cumul des retours précédents + verrou produit ; pertes (validate/reject) et inventaire : verrous + UPDATE atomiques ; pool 10+20 (DB_POOL_SIZE/DB_MAX_OVERFLOW)
- 🐛 Bugs annexes corrigés : `max_debt_limit` ignoré à la création client ; POST /stock/movement cassé (champs quantity/reason inexistants)
- ✅ Tests : `tests/concurrency_sales_test.py` sur PG local (20 ventes simultanées stock 10 → 10 OK/10×409, rollback, crédit, 5 validations appro, 2 retours) + testing agent iteration_45 : 34/34 backend + frontend OK (données TEST-REGRESSION créées dans Pharmacie Centrale)

### 17 Juin 2026 - TENANT_SCHEMA : serveur local dédié à une pharmacie (✅ COMPLÉTÉE, testée local)
- ✅ `.env` local `TENANT_SCHEMA=t_<slug>` (ou public) → `tenant_schema_name()` retourne toujours ce schéma ; création/suppression de pharmacies bloquées sur /platform ; schéma créé au démarrage si absent (init_local_db) ; vide = comportement cloud inchangé
- ✅ Guide §9 + compose + templates .env ; install.bat génère désormais le .env lui-même (le .env.example était ignoré par git) ; Dockerfile backend normalise les fins de ligne CRLF (bug Windows « no such file or directory »)

### 17 Juin 2026 - Pack d'installation locale / hors-ligne (Docker) (✅ COMPLÉTÉE)
- Contexte : connexion Internet instable en Guinée → l'app doit tourner sur un PC serveur dans la pharmacie (Wi-Fi local)
- ✅ `backend/database/config.py` : support `DATABASE_URL` (PostgreSQL local) = même mode "base unique + schéma t_<slug> par pharmacie" que Supabase (`USE_SUPABASE = bool(SUPABASE_URL or DATABASE_URL)`). Prod Supabase inchangée.
- ✅ `backend/scripts/init_local_db.py` : crée les tables public (master + tenant) et le super admin depuis `SUPERADMIN_EMAIL/PASSWORD` si aucun n'existe (idempotent) ; lancé par `backend/docker-entrypoint.sh` (construit DATABASE_URL avec quote_plus → mots de passe avec # @ ok)
- ✅ `backend/Dockerfile` (python 3.11-slim, uvicorn 8001), `frontend/Dockerfile` (build CRA avec REACT_APP_BACKEND_URL="" → API relative `/api`, servi par nginx + proxy `/api` → backend:8001, `frontend/nginx.conf`), `.dockerignore` (exclut .env)
- ✅ `deploy/local/` : docker-compose.yml (postgres:17 + backend + frontend port 80), .env.example, install/backup/restore/migrer-depuis-supabase (.sh + .bat), GUIDE_INSTALLATION_LOCALE.md + .pdf (build_guide_pdf.py), README
- ✅ Testé sur PostgreSQL 15 local (Docker indisponible dans le pod) : init idempotent, login super admin, création pharmacie → schéma t_test_locale, login admin local, catégorie créée isolée, dettes vides ; pg_dump `--schema=public --schema=t_*` + pg_restore `--clean --if-exists` : 0 erreur ; build frontend OK sans URL emergent
- 🔒 Sécurité : mot de passe Supabase codé en dur retiré de `scripts/reset_stock.py` et `scripts/update_category_coefficients.py` (→ env). ⚠️ Recommander la rotation du mot de passe BD Supabase (présent dans l'historique git)
- ⚠️ Non testé : `docker compose up` réel (à faire par l'utilisateur sur son PC) ; mode hybride local↔cloud non inclus (backlog)


### 16 Juin 2026 - FIX toggle promo agissant sur le mauvais code (✅ CORRIGÉE)
- 🐛 Cause : syntaxe React Query v4 `invalidateQueries(['key'])` inopérante en v5 → liste périmée après toggle, le 2e clic agissait sur un état faux
- ✅ Corrigé en `invalidateQueries({ queryKey: ['key'] })` — 17 occurrences dans PromoCodes.js, DiscountRules.js, Inventory.js, SupplierDebts.js (bug latent partout)
- ✅ Testé UI : 2 clics successifs sur PHARMA2026 → Inactif puis Actif, BIENVENUE10 jamais impacté

### 16 Juin 2026 - Toggle activer/désactiver codes promo (✅ COMPLÉTÉE)
- ✅ Bouton Power/PowerOff sur chaque carte code promo (PromoCodes.js), même pattern que les règles de rabais ; masqué pour les codes expirés
- ✅ Utilise PUT /discounts/promo-codes/{id} avec status active/inactive (endpoint existant)
- ✅ Testé visuellement : désactivation puis réactivation de PHARMA2026 avec toasts et badge mis à jour

### 15 Juin 2026 - FIX CRITIQUE : fuite inter-pharmacies sur Solde Fournisseurs (✅ CORRIGÉE)
- 🐛 routes/supplier_debts.py utilisait `get_tenant_session('default')` en dur (6 occurrences) → toutes les pharmacies voyaient (et pouvaient modifier) les dettes fournisseurs de pharmacie_centrale
- ✅ Remplacé par `get_tenant_session(get_current_tenant())` ; audit : aucune autre route avec tenant en dur
- ✅ Testé : pharmacie test → 0 dette ; centrale → 6 dettes / 13 082 605 GNF intactes
- ⚠️ NÉCESSITE UN REDÉPLOIEMENT pour corriger la prod (pharmacie noormin)

### 15 Juin 2026 - Import règles & promos à la création de pharmacie (✅ COMPLÉTÉE)
- ✅ _copy_catalog (routes/platform.py) copie désormais aussi les règles de rabais (is_active=False) et codes promo (status=inactive, current_uses=0) lors de la création d'une pharmacie avec import catalogue ; category_ids des conditions remappés vers les nouvelles catégories
- ✅ Message de création et description de la case « Importer le catalogue » mis à jour
- ✅ Testé en réel : pharmacie test créée (3351 produits, 50 catégories, 3 règles et 2 promos DÉSACTIVÉS vérifiés en BD), puis supprimée

### 15 Juin 2026 - Vérification globale pré-déploiement (✅ GO)
- ✅ Testing agent complet : 17/17 backend + 100% frontend (auth, platform stats, résumé comptable, exports PDF/Excel, période globale, formulaire 2 étapes, nom pharmacie) — verdict GO
- ✅ Build de production frontend validé (yarn build OK en 45s, zéro erreur)
- ✅ Durcissement : endpoint /api/seed/reset-and-seed verrouillé (ALLOW_SEED_RESET env + confirm=RESET-TOUT requis, 403 par défaut) ; import ESLint inutilisé retiré (eslint.config.js)
- ℹ️ Findings non-bloquants du scanner : Supabase externe = architecture voulue (déjà en prod) ; CORS prod couvert par allow_origin_regex (*.emergent.host + domaines dynsoftgn.com) ; section mongodb du supervisor = env de preview

### 15 Juin 2026 - Période globale unifiée page Rapports (✅ COMPLÉTÉE)
- ✅ Fix incohérence : les pastilles (Total ventes / Revenu / Moyenne) et graphiques étaient figés sur 30 jours pendant que le Résumé comptable avait sa propre période
- ✅ Sélecteur de période unique (Du/Au) en tête de page Rapports pilotant : résumé comptable, pastilles, graphiques CA et ventes quotidiennes — libellés affichent la période
- ✅ Backend : `GET /api/reports/sales` accepte `start_date`/`end_date` (fallback `days=30` conservé)
- ✅ Testé : curl (10 ventes / 1 310 798 GNF sur période étendue, 288 jours de daily_stats) + vérification visuelle (pastilles = résumé)

### 15 Juin 2026 - Formulaire utilisateur en 2 étapes (✅ COMPLÉTÉE)
- ✅ Dialogue Nouvel utilisateur / Modifier divisé en 2 pages : (1) Infos utilisateur, (2) Configuration accès
- ✅ Boutons Suivant (avec validation des champs requis avant de passer) / Précédent (données conservées), indicateur Étape 1/2
- ✅ Testé via screenshot_tool : validation champs vides bloque, navigation avant/arrière OK, données conservées

### 15 Juin 2026 - Nom de pharmacie affiché + Export comptable PDF/Excel (✅ COMPLÉTÉE)
- ✅ Nom de la pharmacie (settings `pharmacy_name`) affiché pour chaque utilisateur connecté : sidebar desktop, barre mobile et drawer mobile (Layout.js)
- ✅ Export du résumé comptable en **PDF** (reportlab) et **Excel** (openpyxl) : `GET /api/reports/accounting-summary/export?format=pdf|excel` — admin uniquement (403 sinon)
- ✅ Boutons PDF / Excel dans le composant AccountingSummary (page Rapports)
- ✅ Testé : curl (PDF 200 application/pdf, XLSX 200 valide, contenu vérifié, 403 sans token admin) + vérification visuelle

### 15 Juin 2026 - Statistiques CA par pharmacie (Super Admin) (✅ COMPLÉTÉE)
- ✅ Endpoint `GET /api/platform/pharmacies/stats` (super admin uniquement) : CA aujourd'hui / mois en cours / total + nombre de ventes par pharmacie, calculé dans le fuseau horaire de chaque pharmacie, ventes annulées exclues
- ✅ Page `/platform` : carte "CA du mois (toutes)" + ligne de stats sous chaque pharmacie (Aujourd'hui / Ce mois / Total)
- ✅ Testé : backend curl (1 310 798 GNF total, 10 ventes) + vérification visuelle /platform

### 14 Juin 2026 - Résumé comptable consolidé (✅ COMPLÉTÉE)
- ✅ Endpoint résumé comptable dans `backend/routes/reports.py` + composant `AccountingSummary.js` dans la page Rapports (admins)
- ✅ CA brut → rabais ventilés → retours → CA net ; casses/pertes validées, avoirs et dettes fournisseurs

### 4 Février 2026 - Correction Mobile Money (✅ COMPLÉTÉE)
- ✅ **Bug fix: Champs Mobile Money manquants**
  - Les champs "N° Destinataire" et "Réf. Paiement Marchand" apparaissent maintenant
  - Correction: Les données `required_fields` dans la table `payment_methods` étaient nulles
  - Orange Money et MTN Money fonctionnent correctement dans le formulaire de vente
  - Vérification OTP toujours fonctionnelle

### 1er Février 2026 - Migration Supabase PostgreSQL (✅ COMPLÉTÉE)
- ✅ **SUPABASE CLOUD CONFIGURÉ**
  - Projet: DynSoftPharma (US West 2)
  - 17 tables créées dans PostgreSQL cloud
  - Persistance garantie (données cloud)
  - Scripts: `init_supabase.py`, `migrate_to_supabase.py`

- ✅ **TOUTES LES ROUTES MIGRÉES (17/17)** :
  - Core: `auth.py`, `sales.py`, `products.py`, `shifts.py`, `settings.py`
  - CRUD: `categories.py`, `units.py`, `customers.py`, `suppliers.py`
  - Gestion: `users.py`, `prescriptions.py`, `debts.py`, `pending_sales.py`, `shift_schedules.py`
  - Opérations: `supplies.py`, `inventory.py`, `reports.py`

- **Données disponibles**: 5 users, 40 produits, 158 ventes, 9 clients, 10 catégories, 5 fournisseurs
  - Modèles SQLAlchemy complets (`/app/backend/database/models_tenant.py`)
  - Gestionnaire de connexions multi-tenant (`/app/backend/database/config.py`)
- ✅ **MIGRATION: Données MongoDB → PostgreSQL**
  - Script de migration exécuté (`/app/backend/database/migrate_data.py`)
  - Données migrées: 5 users, 10 catégories, 7 unités, 40 produits, 10 clients, 5 fournisseurs, 158 ventes, 7 approvisionnements, 11 ventes en attente
  - Conversion des ObjectID MongoDB en UUID PostgreSQL
  - Intégrité référentielle préservée (clés étrangères)
- ⏳ **EN COURS: Phase 2 - Adaptation du Backend**
  - Créer les repositories PostgreSQL
  - Adapter les routes API pour utiliser PostgreSQL
  - Tests de régression

### 1er Février 2026 - Migration PostgreSQL/Supabase (COMPLÉTÉE)
- ✅ **SUPABASE CONFIGURÉ ET FONCTIONNEL**
  - Projet Supabase créé: DynSoftPharma (US West 2)
  - 17 tables créées dans PostgreSQL cloud
  - Données migrées: 5 users, 40 produits, 158 ventes, 9 clients
  - Scripts créés: `init_supabase.py`, `migrate_to_supabase.py`
- ✅ **Routes critiques migrées (dual-database)** :
  - `auth.py` ✅ - Login, register, session
  - `sales.py` ✅ - Ventes (create, list, get)
  - `products.py` ✅ - Produits CRUD
  - `categories.py` ✅ - Catégories CRUD
  - `units.py` ✅ - Unités CRUD
  - `customers.py` ✅ - Clients CRUD
  - `suppliers.py` ✅ - Fournisseurs CRUD
  - `settings.py` ✅ - Paramètres
  - `shifts.py` ✅ - Shifts (ouverture/fermeture caisse)
  - `prescriptions.py` ✅ - Ordonnances
  - `users.py` ✅ - Gestion utilisateurs
- ⏳ **Routes restantes (fonctionnent en MongoDB)** :
  - `supplies.py` - Approvisionnements
  - `pending_sales.py` - Ventes en attente
  - `debts.py` - Dettes
  - `inventory.py` - Inventaire
  - `reports.py` - Rapports
  - `shift_schedules.py` - Planification shifts

### 1er Février 2026 - Migration PostgreSQL Phase 2 (TERMINÉE)
- ✅ **Couche d'abstraction créée** (`/app/backend/database/data_access.py`)
  - Classes DataAccess pour MongoDB et PostgreSQL
  - Basculement automatique via `DATABASE_TYPE` dans .env
  - Testé: les deux modes fonctionnent
- ✅ **Refactoring imports** 
  - Renommé `database.py` → `db_connection.py` (éviter conflit avec dossier)
  - Tous les imports mis à jour dans les routes
- ⏳ **EN COURS**: Adapter les routes pour utiliser DataAccess au lieu de `db` direct
  - Actuellement: routes utilisent encore MongoDB direct
  - Prochaine étape: migration progressive route par route
- **Note**: L'app fonctionne avec `DATABASE_TYPE=mongodb` (comportement actuel)
  - Pour activer PostgreSQL: changer à `DATABASE_TYPE=postgresql` dans .env
  - Nécessite d'adapter les routes une par une

### 1er Février 2026 - Restrictions d'accès Pharmaciens
- ✅ **Bug fix: Déclaration dupliquée isAdmin dans Products.js**
  - Suppression de la ligne 425 (déclaration en double)
  - Page Products fonctionne à nouveau
- ✅ **FEATURE: Restrictions d'accès pour Pharmaciens**
  - Pages `/products`, `/suppliers`, `/prescriptions` restreintes hors horaires
  - Bannière "Accès restreint - Hors horaires de travail" affichée
  - Tests automatisés: 7/7 passés (iteration_30.json)

### 1er Février 2026 - Planification des Shifts
- ✅ **FEATURE: Calendrier de planification des shifts**
  - Backend: Modèle `ShiftSchedule` + API complète (`/api/shift-schedules/*`)
  - Frontend: Page `/shift-schedules` avec vues mois/semaine
  - Hook `useShiftEligibility` pour vérification à l'ouverture de caisse
  - Modal d'ouverture modifié pour bloquer les non-planifiés
  - Tests automatisés: 15/15 passés

### 1er Février 2026 - Bug Fix Ventes en attente
- ✅ **Bug fix: Ventes en attente - Affichage agent**
  - Correction de l'affichage du code employé (ex: ADM-001) au lieu de l'email
  - Correction du calcul du total pour les nouvelles ventes en attente
  - Script de migration créé: `/app/backend/migrations/fix_pending_sales_data.py`
  - Tests automatisés: `/app/backend/tests/test_pending_sales.py`

### 31 Janvier 2026 - Session 2
- ✅ **Feature: Ventes en attente**
  - Backend: Modèle `PendingSale` + API complète
  - Frontend: Bouton "Mettre en attente" + Modale gestion
  - Expiration automatique 24h
  - Stock non affecté jusqu'à finalisation
  - Ventes partagées entre utilisateurs

### 31 Janvier 2026 - Session 1
- ✅ Bug fix: Bouton "Confirmer l'abandon" en vert
- ✅ Bug fix: Rafraîchissement automatique du solde après paiement
- ✅ Feature: Différenciation Orange Money / MTN Money
- ✅ Feature: Répartition des ventes mixtes par mode réel
- ✅ Bug fix: Affichage correct ventes partielles (X partielles vs X ventes)
- ✅ Data migration: ventes "mobile_money" converties

### Sessions Précédentes
- ✅ Gestion avancée des shifts (blocage UI, extension par admin)
- ✅ Inventaire physique avec filtre catégorie et impression
- ✅ Fix intégrité données script démo
- ✅ Fix mise à jour approvisionnements (520 error)
- ✅ Fix gestion des prix bulk update (route ordering)
- ✅ Fix calcul stocks théoriques inventaire
- ✅ Fix affichage employee_code dans mouvements stock

## Roadmap

### ✅ P0 - Critique (COMPLÉTÉ)
- [x] Migration backend vers PostgreSQL multi-tenant (100% MongoDB supprimé)
- [x] Scroll infini page Ventes
- [x] Scroll infini page Produits
- [x] Backend paginé pour TOUS les modules (10 endpoints)
- [x] Frontend scroll infini sur 7 pages principales

### P1 - Important
- [ ] Rapports avancés (TVA collectée vs déductible, marges)
- [ ] Export PDF/Excel des rapports
- [ ] Scroll infini sur pages restantes (Dettes dashboard, Pertes)
- [ ] **Inclure Dettes/Avoirs fournisseurs dans les bilans financiers** (pastille dashboard + rapport)

### P2 - Souhaitable
- [ ] Intégration réelle API Mobile Money (remplacer simulation OTP)
- [ ] Recherche publique : horaires + statut « de garde » par pharmacie, affichés dans les résultats
- [ ] Recherche publique : bouton « Itinéraire » (Google Maps) sur chaque pharmacie trouvée
- [ ] Déploiement mobile (Capacitor)
- [ ] Rappels automatiques dettes en retard
- [ ] Notifications expiration ventes en attente
- [ ] Coefficient personnalisé par produit

## Credentials Test
- **Admin**: admin@pharmaflow.com / admin123
- **Pharmacien**: pharmacien@pharmaflow.com / pharma123
- **Caissier**: caissier@pharmaflow.com / caisse123

## Fichiers Clés
- `/app/frontend/src/pages/Sales.js` - Page ventes avec infinite scroll
- `/app/frontend/src/hooks/useSales.js` - Hook infinite scroll pour les ventes
- `/app/frontend/src/pages/ShiftSchedules.js` - Page calendrier planification shifts
- `/app/frontend/src/hooks/usePendingSales.js` - Hooks ventes en attente
- `/app/frontend/src/hooks/useShiftSchedules.js` - Hooks planification shifts
- `/app/frontend/src/components/ShiftModals.jsx` - Modal ouverture caisse avec vérification éligibilité
- `/app/backend/routes/pending_sales.py` - API ventes en attente
- `/app/backend/routes/shift_schedules.py` - API planification shifts
- `/app/backend/models/pending_sale.py` - Modèle ventes en attente
- `/app/backend/models/shift_schedule.py` - Modèle planification shifts
- `/app/backend/database/config.py` - Configuration PostgreSQL (Supabase)
- `/app/backend/database/repositories.py` - Repositories PostgreSQL
- `/app/backend/database/repositories_extended.py` - Repositories étendus (pagination)
- `/app/backend/scripts/generate_all_test_data.py` - Générateur de données PostgreSQL
- `/app/backend/scripts/create_indexes.py` - Script création index DB
- `/app/frontend/src/pages/Dashboard.js` - Tableau de bord
- `/app/backend/routes/reports.py` - API statistiques
- `/app/backend/routes/shifts.py` - API shifts


## 2026-10-24 — Import approvisionnement : fournisseur et N° facture obligatoires
- Dialogue d'import CSV/Excel : champs marqués *, bouton « Créer » désactivé tant qu'ils sont vides, message d'aide.
- Backend `POST /api/supplies` refuse (400) toute création sans fournisseur ou sans N° facture (import et saisie manuelle).
- Testé : API 400 sur les deux cas, UI bouton activé seulement avec les deux renseignés.


## 2026-10-24 — Session par onglet
- Cause du « dernier connecté gagne partout » : une seule session par navigateur (IndexedDB). Le backend (JWT) n'a jamais invalidé les autres sessions.
- Fix `services/indexedDB.js` : la session est épinglée dans `sessionStorage` par onglet ; IndexedDB garde la dernière connexion pour les nouveaux onglets / relance PWA. Déconnexion ne supprime la session IndexedDB que si c'est la même.
- Testé : super-admin onglet 1 + admin onglet 2, chacun conservé après reload.


## 2026-10-24 — Compte connecté visible
- Badge flottant en haut (nom + rôle, `current-user-badge`) à côté de l'indicateur de shift ; titre de l'onglet navigateur = « Nom · Rôle — DynSoft Pharma ».
- Correction : le nom utilisateur (sidebar) utilisait `user.name` inexistant → `displayName` = first_name + last_name (fallback email).


## 2026-10-24 — Date de péremption obligatoire (import + création)
- Aperçu import : lignes sans date / date invalide / date passée → statut erreur, exclues (déjà en place, re-vérifié).
- `POST /api/supplies` refuse désormais (400) tout item sans date de péremption, quel que soit le canal.


## 2026-10-24 — Audit données en dur & fraîcheur des prix (iteration_46)
- Coefficient de référence 1.4 centralisé : `backend/services/pricing.py` (DEFAULT_MARKUP, estimate_purchase_price, default_selling_price) et `frontend/src/lib/pricing.js` (markupOf, estimatePurchasePrice). Tous les fallbacks `×1.3`, `×1.0`, `||1`, `×0.7` remplacés (supplies, prices, reports, stock, Supplies.js, Products.js, PriceManagement.js, useDashboard.js). Défaut catégorie = 1.4 (modèle, repo, pydantic).
- Ligne d'appro sans prix public (import CSV) : prix actuel du produit, sinon cession × coef catégorie — plus jamais 1.3. `update_supply` aligné sur `create_supply` (fournisseur, facture, date péremption obligatoires).
- Supprimé la mise à jour silencieuse PUT /products à l'ajout d'une ligne d'appro (était un no-op : ProductUpdate n'a pas de prix) — le prix ne change qu'à la validation.
- `/api/stock-lots` renvoie markup_coefficient, prix_public_base, category_name, lot_number réel.
- React Query : `queryKeys.stockMovements` corrigé en ['stock-movements'] (était ['stock','movements'] → Mouvements jamais rafraîchis) ; ajout invalidations dashboard / stock-lots / debts / customers / supplier-debts / priceHistory après vente, validation appro, retour, perte, modif lot.
- Données « en dur » restantes = placeholders/valeurs par défaut légitimes (timezone Africa/Conakry, GNF, +224) — aucune URL, identifiant ou prix codé en dur.
- Testing agent iteration_46 : backend 10/10, flux A/B/C UI OK (fraîcheur sans rechargement) ; écart Cat ×1 corrigé ensuite et vérifié à l'écran.


## 2026-10-24 — Correction d'un approvisionnement validé (admin) — iteration_47
- `PUT /api/supplies/{id}/correct` (admin) : motif obligatoire ; lignes rapprochées par id (modif / ajout / suppression) ; stock ajusté par différence avec mouvement ADJUSTMENT reference_type `supply_correction` (« Correction appro APP-xxx : motif ») ; refus 400 si la réduction dépasse le stock disponible (message avec quantité minimale) ; prix produit + price_history pour les lignes nouvelles ou dont un prix a changé ; dette fournisseur recalculée (paiements conservés, statut recalculé) ; trace `[Correction date par CODE] motif` dans les notes de l'appro.
- Frontend : bouton ambre sur les appros validés (admin), bannière + champ motif, bouton « Appliquer la correction » ; hook `useCorrectSupply` ; Mouvements affiche le type « Correction appro ».
- Tests : backend 9/9 (pytest backend/tests/test_supply_correction.py), UI admin OK. Appro de test validé APP-E5F09E3B conservé (non supprimable).


## 2026-10-24 — Fix propagation prix correction appro + reset BD + alignement lots
- Bug corrigé : correction d'appro ne propageait pas un changement de prix d'une ligne existante au produit (comparaison après mutation). Vérifié 900→950→900.
- `scripts/reset_tenant_data.py --schema <public|t_slug> --confirm RESET` : purge ventes/appros/lots/mouvements/dettes/retours/inventaires/shifts/plannings/historiques, stock produits → 0, conserve users/produits/catégories/unités/fournisseurs/clients/settings/promo/règles. Sauvegarde pg_dump ou, à défaut (pg_dump 15 vs serveur 17), copie des tables dans un schéma `bkp_<schema>_<stamp>` en base. Exécuté sur `public` (Ma Pharmacie) à la demande de l'utilisateur → sauvegarde `bkp_public_20261024_173530`.
- Gestion des prix : tous les lots d'un produit affichent/portent le prix produit en vigueur (`selling_price` = product.price, `lot_selling_price` = valeur propre) ; modifier un lot, valider ou corriger un appro aligne tous les lots du produit.


## 2026-10-24 — Réinitialisation des données depuis /platform (super-admin)
- `services/tenant_reset.py` (reset_tenant_data, list_backups, drop_backup) partagé par le script CLI et l'API.
- Endpoints : `POST /api/platform/pharmacies/{slug}/reset-data?confirm=<slug>` (sauvegarde auto en schéma `bkp_<schema>_<stamp>`, transaction unique), `GET .../backups`, `DELETE .../backups/{name}`.
- UI : bouton ambre ↻ par pharmacie → `PharmacyResetDialog` (confirmation par slug, résumé, liste des sauvegardes supprimables). Testé API (403 non super-admin, 400 confirmation, reset + backups + drop) sur un tenant temporaire supprimé ensuite, UI vérifiée.


## 2026-10-24 — Seuil de crédit client : admin seulement + bug édition (iteration_48/49)
- Cause réelle : `GET /api/customers/paginated` ne renvoyait pas `max_debt_limit` → formulaire toujours à 0 et sauvegarde écrasait le seuil. Ajout de `max_debt_limit` et `current_debt` (somme dettes pending/partial, 1 requête).
- Frontend : champ seuil toujours visible, désactivé + cadenas pour non-admin ; mutation via useOfflineMutation format `{...data, id}` (une tentative `{customerId,data}` avait cassé l'édition — corrigée).
- Backend : PUT non-admin avec max_debt_limit → 403 ; POST non-admin → seuil forcé à 0. Agent de test : backend 6/6, UI admin + pharmacien OK.


## 2026-10-24 — Auto-déconnexion, reçu de caisse 80 mm, alerte seuil crédit (iteration_50)
- `hooks/useAutoLogout.js` : veille PC uniquement (délai 15 min d'inactivité retiré le 2026-06) (écart d'horloge > 2 min, tick 20 s), fermeture d'onglet (session = sessionStorage uniquement ; IndexedDB ne restaure plus). Toast « Session fermée automatiquement ».
- Reçu : `lib/receipt.js` (ticket 80 mm, en-tête pharmacie, agent, client, lignes, rabais, total, paiement, reçu/monnaie, code-barres CODE128 jsbarcode, pied paramétrable, « Produit par DynSoft Pharma », window.print) ; `ReceiptPromptDialog` après vente (montant reçu → monnaie) ; settings `pharmacy_address`, `pharmacy_phone`, `receipt_footer`, `receipt_print_prompt` (si false → impression directe). UI Paramètres.
- `CreditLimitAlert` dans la vente : orange ≥ 80 %, rouge > seuil (dette actuelle + dette demandée).
- Bug trouvé/corrigé : le mode de paiement « Crédit » (code `credit`) n'était pas traité comme dette (frontend `isDebtMethod`, backend `DEBT_METHODS`), y compris paiement mixte.
- Agent de test : tout OK (backend + UI + auto-logout a/b/c). Ventes de test réglées, seuil client remis.


## 2026-10-29 — Noms produits MAJUSCULES sans accent + recherche classée
- `services/text.py normalize_product_name` appliqué à POST/PUT /api/products ; script `scripts/normalize_product_names.py` exécuté sur public et t_noormin (111 + 108 renommés, 1 doublon ACEWEL ignoré par schéma).
- `lib/productSearch.js searchProducts` (sans accents/casse ; ordre : commence par → mot commence par → contient → code ; en stock d'abord) utilisé dans Ventes et Approvisionnements. Vérifié : « para » → PARACETAMOL/PARA DENK avant DIPARA ; « paracé » trouve PARACETAMOL.


## 2026-10-29 — Réimpression du reçu
- Bouton imprimante (`receipt-sale-{id}`) dans la liste des ventes + bouton « Réimprimer le reçu » dans le détail (`detail-print-receipt`) ; ticket marqué « *** DUPLICATA *** ». Vérifié : popup ouverte, print() appelé, code-barres, pied, mention DynSoft.


## 2026-10-29 — Reçu de remboursement de dette
- `POST /api/debts/payment/bulk` renvoie receipt_number, client, solde restant, agent. `lib/receipt.js buildDebtPaymentReceiptHtml` (ticket 80 mm : dette avant, montant payé, mode, SOLDE RESTANT, code-barres). Popup « Imprimer le reçu de remboursement ? » dans Dettes (impression directe si receipt_print_prompt=false) ; bouton réimpression dans l'historique (DUPLICATA, « SOLDE ACTUEL » du client). Fix : nom de l'agent dans l'historique (lookup par employee_code).
- Vérifié UI : popup, ticket imprimé, réimpression. Dettes de test soldées.

## 2026-06 — Reçus : logo + ID agent
- Logo en haut à gauche de tous les tickets (vente, remboursement dette) : croix verte par défaut (`/images/receipt-logo.png`), remplaçable par pharmacie dans Paramètres (`receipt_logo`, data URL 160px).
- Ligne « Agent » des tickets = code employé (ex. ADM-001) au lieu du prénom ; historique paiements dette renvoie `created_by_code`.

## 2026-06 — Historique des mouvements (bug)
- La validation d'un appro crée désormais un mouvement « Entrée » (IN) par ligne (réf. supply, lot, agent). Migration tenant `0002_supply_in_mvts` reconstitue les entrées des appros déjà validés (reason « historique reconstitué »), appliquée à tous les schémas au démarrage.
- Filtres dates déplacés côté serveur (`date_from`/`date_to` sur /stock/movements/paginated) : s'appliquent à tout l'historique, plus seulement aux pages chargées.
- Reçu PDF (A4, bouton PDF historique ventes) : logo en haut à gauche (même logo que le ticket), adresse/tél, agent (code), pied configurable + « Produit par DynSoft Pharma » ; impression lancée après chargement du logo.
- Login : l'intercepteur 401 global rechargeait /login même sur un échec de connexion (toast effacé). Exclusion de /auth/login + message inline rouge sous le mot de passe (« Email ou mot de passe incorrect », compte désactivé, pharmacie désactivée, serveur injoignable).


## 2026-06 — Installateur Windows (.exe) + import initial depuis le cloud
- Cloud : `GET /api/cloud-sync/{slug}/export` (header X-Sync-Token) streame en NDJSON la fiche pharmacie (public.tenants, settings sync retirés), l'annuaire des comptes (user_directory du tenant) et toutes les tables du schéma t_<slug>.
- Local : `services/cloud_import.py` + `scripts/import_from_cloud.py [--if-empty|--force]` : import dans un schéma staging puis bascule atomique, upsert tenants/user_directory, sync_state initialisé (cursor = date export), migrations stampées. `CLOUD_IMPORT_ON_START=1` → import auto au démarrage si schéma vide (docker-entrypoint). `deploy/local/importer-depuis-cloud.bat` pour forcer.
- `/api/health` ajouté (sonde de l'installateur via nginx).
- `deploy/windows/DynSoftPharma.iss` (Inno Setup) : assistant (pharmacie+slug, super-admin, URL cloud+jeton+heure, port), génération .env (secrets aléatoires), copie backend/frontend/deploy, post-install.bat (docker compose up --build + attente API), raccourcis, mise à jour (.env conservé), désinstallation (purge/keep). Icône `dynsoft.ico`.
- `.github/workflows/build-installer.yml` : compile le .exe sur windows-latest à chaque tag `v*` (release) ou manuellement.
- Testé : export noormin (3431 lignes) + import dans un schéma de test ; le .iss n'a pas pu être compilé ici (pas de Windows) → à valider via le workflow GitHub.

## 2026-06 — Nettoyage du dépôt
- Supprimés : anciens guides/scripts d'installation Windows native (racine, backend/*.bat, frontend/*.bat, requirements-windows), tests (tests/, backend/tests/, backend_test*.py, test_reports/), scripts one-shot (add_permissions_column, backfill_directory, create_indexes, generate/regenerate_test_data, reset_stock, seed_super_admin, setup_postgresql.sh, update_category_coefficients, audit_async_handlers), database/init_db.py & init_supabase.py, migrer-depuis-supabase (remplacé par l'import cloud), frontend/src/stores (zustand non utilisé), InfiniteScrollLoader, ui/toaster + use-toast, offlineDataService, useOfflineData, images dupliquées, lockfiles vides à la racine, backups vides.
- README racine réécrit ; guide local §8 réécrit (import via jeton). `test_result.md` conservé (fichier de protocole de la plateforme).
- Installateur v2 : page « Première installation / Mise à jour » (radio exclusif) ; installation bloquée si .env présent, mise à jour bloquée si .env absent ; case « importer » supprimée (import auto en installation, jeton obligatoire ; CLOUD_IMPORT_ON_START=0 forcé en mise à jour) ; message final avec le résultat de l'import (import-status.txt écrit par post-install.bat) ; `Randomize` retiré (inexistant en Inno). Import cloud force is_active=True ; init_local_db réactive la pharmacie du schéma dédié si inactive.
- Ventes : la liste filtrait par défaut sur status=completed sans aucun contrôle visible → ventes à crédit/partielles invisibles. Défaut = toutes + filtre « Toutes / Payées / À crédit / Partiellement payées / Annulées » (`sales-status-filter`).
- Dashboard : « Revenu du jour » et « Total du jour » (ventes par mode de paiement) sont désormais nets des retours du jour (`today_returns_total`, `returns_total`, `net_revenue`), avec mention « net de N retour (-X) » / ligne « Retours : -X (brut Y) ». Règle crédit confirmée : vente à crédit refusée si seuil client = 0 ou si dette actuelle + montant > seuil (400 « Crédit insuffisant… »).
- Inventaire : sélection multi-catégories par cases à cocher dans « Nouvelle session » (« Tous les produits » = aucune coche). Backend `category_ids: List[str]` (compat `category_id`).
- Popups standardisés : `components/ConfirmDialog.js` (ConfirmProvider + useConfirm, AlertDialog shadcn, variante destructive rouge) remplace tous les window.confirm (Inventaire, Shifts, Ventes en attente, Settings, SyncQueuePanel) ; alert() de session invalidée → toast.
- Shifts : (1) Décision utilisateur : les ventes d'un admin ne sont JAMAIS rattachées à un shift (dispense conservée) ; migration tenant 0003 rattache les ventes historiques des caissiers/pharmaciens (non admin) au shift du même employé ouvert au moment de la vente. (2) `compute_shift_totals` : caisse attendue = fond + ventes encaissées tous modes HORS part crédit (Debt.original_amount) + remboursements de dettes encaissés par le caissier pendant le shift − retours remboursés ; utilisé par liste paginée (ajout total_*, actual_closing_amount, has_discrepancy), calculate-expected, close, details. UI : lignes « dont vendu à crédit », « Remboursements de dettes », « Retours remboursés ».
- Ticket fin de shift (80 mm) : `buildShiftReceiptHtml` (lib/receipt.js) — fond de caisse, encaissements ventes par mode (sales_by_method, crédit exclu), « vendu à crédit (non encaissé) », remboursements dettes par mode, retours, attendu/compté/écart, note, signature. Prompt après clôture (CloseShiftModal, z-[70] au-dessus du modal d'ouverture ; impression directe si receipt_print_prompt=false) ; réimpression DUPLICATA via bouton « Ticket » dans le détail d'un shift. Backend : compute_shift_totals renvoie sales_by_method / debt_payments_by_method ; POST /shifts/close renvoie les totaux + employee_code + closing_notes.
- Abandon de dettes → comptabilité : `_accounting_data` renvoie `write_offs` {count,total,items[date,client,montant,motif,agent]} et `net_result` = CA net encaissé − créances abandonnées ; lignes « Créances clients abandonnées » + « Résultat net » + section « Détail des créances abandonnées » dans la synthèse (UI, PDF, Excel) ; dashboard `today_write_offs_total/count` affiché sous « Revenu du jour ».
- Abandon de dette → `customer.max_debt_limit = 0` (client insolvable ; un admin peut le relever). Synthèse comptable : section « Trésorerie encaissée » = CA net − ventes à crédit de la période (non encaissées) + remboursements de dettes clients encaissés (par mode) − retours → `cash_collected` (UI + PDF + Excel).
- Fournisseurs en comptabilité : `suppliers.payments_period/by_method` (décaissements), `credits_items`, `write_offs_period/items` (abandons par le fournisseur = gain), `net_cash_flow` = total réellement encaissé − paiements fournisseurs ; section « Fournisseurs — mouvements de la période » + détail avoirs/abandons dans UI, PDF, Excel.
- Dashboard : bloc « Trésorerie du jour » (`components/DailyCashCard.js`) alimenté par /reports/accounting-summary (même date que le sélecteur) → CA brut, rabais, retours, CA net, créances abandonnées, résultat net | CA net, crédit non encaissé, remboursements dettes, total encaissé, paiements fournisseurs, flux net. Cache `['accounting-summary']` invalidé après vente, retour, dette client, dette fournisseur.
- Gestion des prix : la colonne Qté affichait la quantité REÇUE du lot (supply_items.quantity) → écart apparent avec le stock produit. `with_remaining` (routes/stock_lots.py) calcule la quantité restante par lot en FIFO (périmant le plus tôt consommé d'abord) à partir du stock réel du produit sur tous ses lots validés ; renvoie initial_quantity / current_quantity / product_stock. UI « Qté restante » + « reçu N ». Vérifié testing_agent iteration_1 (stock 18 = mouvements IN 20 − OUT 2).
- Clients : les 3 lignes téléphone / email / adresse sont toujours affichées (icône + texte vide) pour aligner les cartes.
- Version affichée dans le pied de page (`Footer.js`, `data-testid="app-version"`) depuis frontend/package.json (1.0.0). Le workflow GitHub de l'installateur réécrit package.json.version avec la version du tag → l'app installée affiche la version du .exe.
- Version pied de page = dernière release GitHub : backend `GET /api/version` lit https://api.github.com/repos/$GITHUB_REPO/releases/latest (cache 10 min, fallback app_version 1.0.0) ; `GITHUB_REPO=hbartho/Pharma-DynSoft` dans backend/.env, docker-compose local (défaut) et .env généré par l'installateur. Footer affiche le tag (lien vers la release), sinon la version package.json.
- Ventes : `resetSaleForm()` + `handleSaleDialogChange` (Sales.js) → le dialogue « Nouvelle vente » est remis à zéro à chaque fermeture (croix, Échap, clic extérieur, bouton Annuler, après mise en attente / validation). Vérifié testing_agent iteration_2 + iteration_3.
- Paiements Mobile Money activés sans OTP (Sales.js, Debts.js, Settings.js) : toute la simulation OTP (états, handlers, sections « Vérification OTP / En cours de développement », numéros OTP par défaut dans Paramètres) supprimée. N° Destinataire pré-rempli avec le téléphone du client sélectionné (vente : 1er et 2e mode mixte ; remboursement de dette : customer_phone), sinon saisie manuelle ; champs obligatoires (N° Destinataire, Réf. Paiement Marchand) validés avant envoi (y compris second mode mixte et remboursement). Backend : migration tenant 0004 ajoute `sales.payment_details` (JSON) persisté depuis SaleCreate ; `payment_details` stocké dans chaque paiement de dette (payment, payment/bulk) et renvoyé dans l'historique ; reçus 80 mm (vente, mixte, remboursement) affichent « N° Mobile Money / Réf. marchand » ; détail de vente affiche la réf (`sale-detail-payment-ref`). Compta vérifiée (curl + testing_agent iteration_4) : by_payment_method = total_revenue, cash_collected cohérent avec Orange/MTN/mixte/crédit/remboursement.

## 2026-06 — Nettoyage + robustesse BD (accès concurrents, index)
- Supprimés : backend/tests, test_reports, scripts/ (génération manuel PDF) + backend/static/manual_screens (le PDF servi par /api/manual est conservé), backend/scripts/normalize_product_names.py (one-shot), frontend/public/DynSoft_Pharma_Diagramme_Classes.docx et public/exemples (non référencés), lockfiles racine, __pycache__.
- Concurrence (plusieurs caissiers) : verrous `SELECT … FOR UPDATE` ajoutés sur dettes clients (payment, write-off + client, payment/bulk : client puis dettes dans le même ordre que la vente à crédit), dettes fournisseurs (payment, write-off, credit), clôture de shift (seulement si encore actif → 409 « déjà clôturé »). Index unique partiel `uq_shift_active_user (user_id) WHERE is_active` : un seul shift ouvert par utilisateur garanti par la BD (migration ferme les doublons éventuels). Handlers globaux : IntegrityError → 409 (message « Vous avez déjà un shift ouvert » pour la contrainte shift), OperationalError deadlock/lock → 409 « Opération simultanée… réessayer », sinon 503.
- Index (migration tenant 0005 + __table_args__ des modèles) : sales(shift_id, customer_id, status+created_at, agent_code), sale_items(sale_id, product_id), supply_items(supply_id, product_id, expiration_date), shifts(user_id+started_at), debts(customer_id+status, status+due_date), stock_movements(product_id+created_at, reference_id, movement_type+validation_status), inventory_items(session_id), supplier_debts(supplier_id), products(category_id).
- Vérifié par script de charge (/tmp, non versionné) : 2 ventes simultanées sur stock 14 (2×8) → 1 OK + 1 « Stock insuffisant », stock final 6 ; 3 remboursements simultanés de la même dette → 1 appliqué, dette 0 ; 3 ouvertures de shift simultanées → 1 OK + 2×409 ; 2 clôtures simultanées → 1 OK + 1×409.
- Mot de passe caissier@pharmaflow.com réinitialisé : Caissier#2026 (test_credentials.md).

## 2026-06 — 4 corrections (vente mixte, import appro, recherche produits, clôture shift)
- Paiement mixte : le second montant = total − premier montant en permanence (1er champ vide ou effacé → second = total, arrondi 2 déc.). Plus de « Le total ne correspond pas » fantôme.
- Approvisionnement : alerte rouge « prix public sera modifié : actuel → nouveau » (1) dans l'aperçu d'import CSV/Excel (badge + bloc + cellule en rouge, `supply-import-price-changes` / `supply-import-price-alert`) et (2) dans la popup de confirmation de validation (`validate-price-change-alert`). Backend : `items[].current_price` ajouté au payload des approvisionnements.
- Produits : `placeholderData: prev` sur `useProductsInfinite` → plus de skeleton plein écran à chaque frappe, le champ de recherche garde le focus.
- Clôture de shift : non-admin → résumé des montants et « Montant attendu » masqués (`shift-cashier-summary`), excédent → aucun message ni explication, manque → alerte « Manque de caisse » (montant visible seulement pour l'admin) + explication obligatoire. Ticket 80 mm sans « ATTENDU / ÉCART » pour un non-admin (`hideExpected`). Toast basé sur `has_shortage` (nouveau champ de POST /shifts/close avec `has_discrepancy`). Le modal d'ouverture de shift n'apparaît qu'après la réponse au popup « Imprimer le ticket ? » (Layout : auto-ouverture conditionnée à `!showCloseShiftModal`).
- Validé testing_agent iteration_1 (4 corrections) + iteration_2/3 (effets de bord shift). Limite connue : l'API /shifts/calculate-expected et /shifts/close renvoient encore le montant attendu au caissier (nécessaire pour détecter le manque côté client) — masqué uniquement dans l'UI/ticket.

## 2026-06 — Recherche publique de pharmacies (page de connexion)
- Endpoint public `GET /api/public/pharmacies/search?product=&location=` (sans token, min 3 caractères, 30 req/min/IP) : parcourt les tenants actifs et autorisés, produits `is_active` et `stock > 0` (nom / référence / code-barres), filtre lieu = tous les mots saisis présents dans l'adresse (Tenant.address ou setting pharmacy_address, sans accents). Retour : nom, adresse, téléphone, 5 premiers produits, total. En installation locale (TENANT_SCHEMA forcé) la recherche est proxifiée vers CLOUD_SYNC_URL.
- Plateforme : `public_search_enabled` (Tenant.settings, défaut true) — switch « Recherche » par pharmacie dans /platform (`toggle-public-search-<slug>`), PharmacyUpdate accepte ce champ.
- UI : composant `PharmacyFinder` (variantes dark/light) ; panneau vert de /login conserve titre + message puis la recherche ; sur mobile bloc sous le formulaire (`pharmacy-finder-mobile`).
- Validé testing_agent iteration_1 (backend 9/9 + frontend desktop/mobile + toggle plateforme). Remarques non traitées : rate limit basé sur request.client.host (IP ingress derrière K8s, pas celle du visiteur) ; une requête BD par tenant à chaque recherche (ok à petite échelle, cache à prévoir).

## 2026-06 — Synchro local → cloud : schéma strict + 3 tentatives max
- `assert_tenant_schema(schema, slug)` (services/cloud_sync.py) appliqué côté local (avant `begin`) et côté cloud (`begin`/`push`/`finish`) : seul `t_<slug>` est accepté, `public` (pharmacie centrale) toujours refusé (409). Le local annonce son schéma dans `begin` (`BeginPayload.schema`) ; le cloud vérifie qu'il est identique au sien (t_noormin local → t_noormin cloud) et le local vérifie le schéma cible renvoyé.
- Scheduler nocturne : `MAX_ATTEMPTS_PER_NIGHT = 3` (compteur journalier `_attempts`, espacement 15 min inchangé) ; après 3 échecs sans connexion on attend la nuit suivante ; le lancement manuel reste possible et n'est pas compté. `/cloud-sync/local/status` expose `attempts_today`, `max_attempts`, `gave_up_today` ; CloudSyncCard les affiche.
- Vérifié par curl côté cloud (preview) : begin avec schéma `t_autre` ou `public` → 409 ; `t_noormin` → OK ; pharmacie_centrale → 409. Note : un jeton de synchro a été régénéré pour `noormin` en preview pendant le test (jamais synchronisée en preview ; production non concernée).

## 2026-06 — Nouveau design page de connexion + annuaire des pharmacies
- Login.js refait selon la maquette : panneau gauche (61 %) avec photo de pharmacie générée (`images/pharmacy-login-bg.jpg`) + dégradé vert, marque (logo + titre + message conservé), onglets « Rechercher un produit » / « Rechercher une pharmacie », carte blanche de recherche, 4 atouts en bas (Recherche rapide, Fonctionne offline, Proximité, Disponibilité). Panneau droit blanc arrondi : marque, carte « Connexion » (labels avec icônes, lien « Changer ? », bouton vert « Se connecter » avec icône). Mobile : carte de recherche sous le formulaire.
- `PharmacyFinder` : 2 onglets ; bouton « ma position » (géolocalisation navigateur + Nominatim OSM pour pré-remplir ville/quartier) ; onglet pharmacie → `GET /api/public/pharmacies?name=&location=` (nouveau) : nom partiel et/ou lieu ; si seul le lieu est renseigné → toutes les pharmacies de la ville/quartier ; 422 si les deux vides ; même filtre actives + autorisées ; proxy cloud en local.
- Vérifié : screenshots desktop/mobile, curl (ratoma → TEST, « ma pharm » → Ma Pharmacie, conakry → 2).

## 2026-06 — Horaires d'ouverture à la création d'une pharmacie (plateforme)
- Dialogue « Nouvelle pharmacie » refait selon la maquette (2 colonnes) : Informations générales (nom, téléphone *, email, adresse * — désormais obligatoires), Compte administrateur (œil mot de passe), Données initiales ; colonne droite `OpeningHoursEditor` (switch « Activer les horaires », 7 jours ouverture/fermeture/Fermé, note info) ; footer « Annuler » / « Enregistrer la pharmacie ».
- Backend : `PharmacyCreate.opening_hours` et `PharmacyUpdate.opening_hours` → `Tenant.settings['opening_hours']` validé par `_clean_hours` (HH:MM, 7 jours, 422 sinon) ; exposé dans `_tenant_to_dict`. Recherche publique : `hours_today` (« 08:00 – 20:00 » / « Fermé aujourd'hui ») et `is_open_now` (fuseau Africa/Conakry) ajoutés aux résultats produit et annuaire ; affichés dans PharmacyFinder (badge Ouvert/Fermé).
- Vérifié : curl (PUT horaires test OK, horaire invalide → 422, annuaire ratoma → hours_today) + capture du dialogue. Page de connexion : croix de pharmacie (SVG) à la place du logo entreprise, logo conservé dans l'app.
- Backlog : édition des horaires par l'admin de la pharmacie dans ses Paramètres (aujourd'hui modifiables par le super admin via PUT /platform/pharmacies/{slug}).

## 2026-06 — Horaires modifiables par la pharmacie + carte résultat redessinée
- Paramètres (admin pharmacie) : section « Fiche publique : horaires et garde » — switch **Pharmacie de garde** (`on_duty`) + `OpeningHoursEditor` ; stockés dans les settings du tenant (`opening_hours`, `on_duty`, validés via `services/opening_hours.clean_hours`, 422 si HH:MM invalide) → synchronisés vers le cloud avec le schéma. La plateforme écrit aussi ces clés à la création (+ pharmacy_address/phone). La recherche publique lit d'abord les settings tenant puis `Tenant.settings`.
- `services/opening_hours.py` : `hours_status` → `is_open_now`, `status_label` (« Ferme à 20h00 », « Ouvre à 08h00 », « Ouvre demain/lundi à … », « De garde — ouverte 24h/24 »), `hours_groups` (jours consécutifs regroupés : « Lun – Ven : 08h00 – 20h00 », « Dim : Fermé »), `on_duty`.
- PharmacyFinder : `PharmacyResultCard` selon la maquette (carte vert foncé ; gauche : croix, nom, adresse, téléphone, produit(s) — masqués pour l'annuaire ; droite : pastille Ouverte/Fermée + libellé, pills horaires ; badges « Disponible » et « De garde »).
- Vérifié : curl (PUT /settings horaires+garde, invalide → 422, recherche publique avec statut/groupes), captures login + settings. Les anciennes clés `hours_today` ne sont plus utilisées.
- Suivi « Horaires non renseignés » (NOORMIN) : cause = pharmacie créée avant la fonctionnalité, aucun horaire saisi. Ajout dans /platform d'un bouton horloge par pharmacie (`edit-hours-<slug>`, ambre si non renseigné) ouvrant l'éditeur d'horaires ; PUT /platform/pharmacies/{slug} écrit désormais `opening_hours` à la fois dans Tenant.settings et dans les paramètres du tenant. Horaires par défaut appliqués à NOORMIN en preview (Lun–Sam 08h–20h, Dim fermé) ; à refaire en production via ce bouton ou par l'admin NOORMIN dans ses Paramètres.

## 2026-06 — Page de résultats publique /recherche (single page)
- Nouvelle route publique `/recherche?type=product|pharmacy&q=&location=&page=` (`pages/PublicSearchResults.js`) selon la maquette : barre de nav verte (Recherche / Produits / Pharmacies / À propos / Connexion), « ← Accueil | Résultats de recherche – Produit/Pharmacie », bandeau résumé (terme + « Résultats dans : lieu », bouton « Modifier la recherche » qui ré-affiche le formulaire PharmacyFinder pré-rempli), compteur, lignes 3 colonnes (identité | En stock + produit | statut Ouverte/Fermée + « Ferme à… ») ; pour les pharmacies : icône boutique, statut, bouton « Détails » (modale avec horaires regroupés). Pagination 10/page (« Affichage de x à y sur N », «, ‹, pages, ›, »).
- PharmacyFinder devient un simple formulaire : soumission → navigate `/recherche` (props initialTab/initialTerm/initialLocation/onClose). Les cartes de résultat vert foncé inline sont supprimées.
- Backend : `page`/`page_size` (≤50) sur `/api/public/pharmacies/search` et `/api/public/pharmacies` → `total`, `page`, `page_size`, `total_pages` (+ `count` conservé), proxy cloud transmet la pagination.
- Vérifié : captures produit + pharmacie (Détails), curl pagination page 1/2.

## 2026-06 — Double authentification SMS (admins / super admin), configurable au déploiement
- Auth existante (JWT/bcrypt) conservée et étendue (recette existing-auth). `TWO_FACTOR_ENABLED=true|false` (défaut false) ; `TWO_FACTOR_SMS_PROVIDER=orange|console` ; `ORANGE_SMS_CLIENT_ID/SECRET` (secrets), `ORANGE_SMS_SENDER=tel:+2240000` ; `SUPER_ADMIN_PHONE`.
- Backend : `services/sms_orange.py` (OAuth2 client_credentials api.orange.com, cache token, retry 401, normalisation +224), `services/two_factor.py` (défis en mémoire : code 6 chiffres HMAC, TTL 5 min, 5 essais, renvoi après 45 s). `routes/auth.py` : login → `TwoFactorChallenge` pour rôles admin/super_admin avec téléphone (sinon jeton direct + warning) ; `POST /auth/2fa/verify`, `/auth/2fa/resend`, `GET /auth/2fa/status`. `phone` ajouté aux modèles User/UserCreate/UserUpdate/UserResponse.
- Frontend : `TwoFactorStep` (6 cases, collage, auto-validation, renvoi avec compte à rebours, retour) dans Login ; AuthContext `verifyTwoFactor` / `resendTwoFactor` ; intercepteur 401 ignoré pour `/auth/2fa/` ; champ Téléphone dans Gestion des utilisateurs.
- Vérifié : curl (challenge, mauvais code 401, resend 429, bon code 200, rejeu 410) + navigateur (étape 2FA, erreur, connexion). Preview laissée en TWO_FACTOR_ENABLED=false ; tests décrits dans /app/auth_testing.md.


## 2026-06 — 2FA : « Se souvenir de cet appareil 30 jours »
- `two_factor.issue_device_token(user_id, phone)` : JWT signé (SECRET_KEY) purpose=trusted_device, lié à l'utilisateur + empreinte du numéro, exp 30 j ; `device_trusted(token, user_id, phone)` le valide (changer le numéro invalide le jeton).
- `POST /auth/2fa/verify` accepte `remember_device` → `Token.device_token` ; `POST /auth/login` accepte `device_token` → si valide, pas de défi SMS (le mot de passe reste obligatoire).
- Frontend : case à cocher dans `TwoFactorStep` (`two-factor-remember-device`) ; AuthContext stocke le jeton en localStorage `dynsoft_trusted_device` et l'envoie à chaque login. La déconnexion ne l'efface pas (appareil de confiance).
- Vérifié : curl (jeton renvoyé, login direct avec jeton, jeton altéré → défi, sans remember → pas de jeton) + navigateur (coche → code → dashboard → nouvelle connexion sans étape 2FA). Preview remise en TWO_FACTOR_ENABLED=false.
- Backlog : bouton « Oublier cet appareil » / révocation côté serveur.

## 2026-07 — Clients assurés (assureurs, entreprises, cartes, ayants droit, créances)
- Tables tenant (migration 0006_insurance) : insurers, employers, insured_members (carte : n°, taux, plafond + période mois/an, validité), insured_dependents, insurance_claims (créance par vente), insurance_statements (bordereaux, paiements JSON). `products.non_refundable`, `sales.insurance_amount`.
- API `/api/insurance/*` (routes/insurance.py) : CRUD assureurs/entreprises/assurés/ayants droit, `members/by-customer/{id}`, `summary`, `claims` (paginé) + `claims/{id}/reject` (rejet partiel/total → dette client optionnelle), `statements` (regroupe les créances en attente d'une période → « envoyé »), `statements/{id}/payments` (règlements partiels → partiel/soldé, créances → réglées), DELETE bordereau sans paiement.
- Vente (`POST /sales` + `insurance:{member_id, dependent_id, coverage_rate}`) : services/insurance.compute_coverage → base remboursable (hors non remboursables, ratio rabais global) × taux, plafonnée au plafond restant ; `amount_paid` = part client ; créance créée. Paiement mixte interdit avec assurance. Contrôle de crédit après déduction assurance. Retours : seule la part client est remboursée, la part assureur est déduite de la créance (et du bordereau).
- Caisse/rapports : la part assurance est exclue des encaissements (shifts.py, reports.py `insurance_sales`).
- Frontend : `/insurance` (Clients assurés : onglets Assurés / Entreprises / Assureurs — admin, pharmacien, caissier en lecture), `/insurance-claims` (Soldes assureurs — admin), bloc assurance dans Nouvelle vente (`SaleInsuranceBlock`), case « Non remboursable » produit, badge/détail/reçu.
- Retour complet d'une vente assurée → créance `cancelled` (exclue des bordereaux, badge « Annulée (retour) »).
- Tests : /app/test_reports/test_insurance_api.py (18 OK, incl. paiement avec date et retour → annulation) + E2E frontend iteration_1 OK.

## 2026-07 — 2FA SMS paramétrable en installation locale
- `deploy/local/.env` : `TWO_FACTOR_SMS=1|0` (mappé sur `TWO_FACTOR_ENABLED` dans docker-compose), `TWO_FACTOR_SMS_PROVIDER`, `ORANGE_SMS_CLIENT_ID/SECRET/SENDER`, `SUPER_ADMIN_PHONE`. Ajouté à env.example, install.bat/.sh, installateur Windows (.iss) et guide (§ Double authentification).
- Identifiants Orange SMS DynSoft préremplis par défaut dans env.example, install.bat/.sh, docker-compose (valeurs par défaut) et l'installateur Windows ; il suffit de passer `TWO_FACTOR_SMS=1`.

## 2026-07 — Installation locale : paramètres en base, détection par la BD, import cloud obligatoire
- `public.local_settings` (modèle `LocalSetting`) + `services/local_settings.py` : `get(key)` = env non vide > base > défaut ; `persist_from_env()`, `is_installed()/mark_installed()` (`INSTALLED_AT`). Consommateurs : config.SECRET_KEY (fallback BD, génération auto si absent), two_factor, sms_orange, cloud_sync (URL/slug/token/heure), public_search, directory, auth (SUPER_ADMIN_PHONE).
- `scripts/local_install.py preflight|finalize|status` ; `docker-entrypoint.sh` : init → preflight (abandon rc≠0 si 1re install sans CLOUD_IMPORT_ON_START=1 / CLOUD_SYNC_*) → 1re install : `import_from_cloud --force` obligatoire (échec = conteneur en erreur) → finalize (copie des clés en base) → uvicorn. Installation antérieure sans `local_settings` reconnue via `tenants.database_name = TENANT_SCHEMA`.
- `install.sh` / `install.bat` / `post-install.bat` : démarrent `db`, lisent `INSTALLED_AT` (ou tenant existant) via psql → mode install/update ; 1re install exige CLOUD_IMPORT_ON_START=1 + CLOUD_SYNC_* ; après finalisation, `.env` réduit à POSTGRES_*, APP_PORT, UVICORN_WORKERS, TENANT_SCHEMA, GITHUB_REPO. Installateur Windows : installation existante = volume Docker `dynpharma_pgdata` (plus le dossier). env.example : CLOUD_IMPORT_ON_START=1.
- Limite : POSTGRES_PASSWORD / APP_PORT restent dans `.env` (nécessaires à Docker pour démarrer la base). Guide § 5 mis à jour.

## 2026-07 — Désactivation cloud → locale (mensualités impayées)
- Cloud : `GET /api/cloud-sync/{slug}/license` (jeton de sync accepté même si la pharmacie est désactivée) → `{is_active, message}` ; les autres endpoints de sync restent refusés (404) quand désactivée.
- Local : `services/cloud_license.py` — vérification au démarrage (+20 s) puis toutes les heures dans le scheduler `cloud_sync._loop` ; applique `tenants.is_active` en local, `local_settings REMOTE_SUSPENDED/_MESSAGE/REMOTE_STATUS_CHECKED_AT` ; sans Internet, dernier état conservé. `init_local_db` ne réactive plus une pharmacie suspendue par le cloud.
- Enforcement : login (`is_tenant_active`, cache 60 s) et `get_current_user` → 403 `TENANT_DISABLED` (sessions ouvertes coupées) ; frontend : interceptor Axios → déconnexion + toast ; `CloudSyncCard` affiche le bandeau « Pharmacie désactivée par le cloud ». Réactivation sur le cloud → rétablie en local à la vérification suivante.

## 2026-07 — Nettoyage
- Supprimés : test_reports/ (pytest assurance + rapport), auth_testing.md, caches __pycache__/*.pyc, 90 fichiers `.emergent/testing/browser_runs/*` retirés du dépôt ; .gitignore étendu (browser_runs, auth_testing.md). Dépôt : 329 fichiers suivis.

## 2026-07 — Assurances dans la comptabilité
- `_accounting_data` : bloc `insurance` (ventes avec prise en charge, part assurance de la période, règlements assureurs encaissés par mode + détail, rejets, bordereaux émis, solde dû) ; `cash_collected` / `net_cash_flow` intègrent désormais les règlements assureurs (+) et excluent la part assurance (−). Export PDF/Excel : section « ASSURANCES — SUIVI DES CRÉANCES ».
- `today-sales-by-payment` : la part assurance d'une vente est ventilée sous « Part assurance (créance assureur) » au lieu d'être comptée dans le mode de paiement du client.
- Frontend : AccountingSummary et DailyCashCard affichent ces lignes.

## 2026-07 — Suivi des mensualités (/platform)
- Table master `subscription_payments` (slug, période AAAA-MM, montant, mode, référence, date, enregistré par) ; paramétrage par pharmacie dans `tenants.settings.subscription = {monthly_fee, start_month}`.
- API super admin `routes/platform_subscriptions.py` : `GET /platform/subscriptions` (statut par pharmacie : overdue / due / ok / unconfigured, mois impayés, mois en retard = mois précédents impayés, montant en retard, dernier paiement, totaux), `PUT /{slug}` (tarif + premier mois), `GET/POST /{slug}/payments`, `DELETE /{slug}/payments/{id}`.
- Frontend `components/platform/SubscriptionsPanel.js` (bas de /platform) : tableau avec retards en rouge, dialogue paramétrage, dialogue paiement (mois impayé prérempli, historique, suppression). Vérifié en preview (API + écran).

## 2026-07 — /platform en classeurs
- Onglets « Pharmacies » / « Mensualités » (data-testid platform-tab-*) au-dessus de la liste ; la liste des pharmacies reste montée (hidden) pour conserver son état.

## 2026-07 — Correctif Planification rapide (shift-schedules)
- Bug (prod + preview) : le frontend envoyait `{user_id, schedules:[{scheduled_date,…}]}` à `POST /shift-schedules/bulk` qui n'acceptait qu'une liste `[{user_code, scheduled_date}]` → 422, aucune planification créée. Le backend accepte désormais les deux formats (résolution `user_id` → `employee_code`).
- Toast : avertissement avec les dates ignorées (doublons) quand rien n'est créé.
- Ajout de `GET /shift-schedules/week?start_date=` (vue semaine) qui répondait 405.

## 2026-12 — Export CSV commande fournisseur (Produits)
- Bouton « Exporter CSV » dans l en-tête de /products (à côté de Unités/Catégories), style du bouton « Importer CSV / Excel » des approvisionnements.
- Dialogue `components/ReorderExportDialog.js` : recherche produit (nom/CIP/référence via /products/paginated), ajout avec quantité suggérée (min_stock - stock), bouton « Ajouter les produits sous le seuil » (/products/alerts, barcode ajouté à la réponse low_stock), bouton Vider, export CSV `CIP;Quantite` (séparateur `;`, BOM UTF-8, fichier commande_YYYY-MM-DD.csv). Lignes sans CIP ou quantité 0 ignorées avec avertissement.
- Testé en preview : export de 3349 lignes OK.
- Correctifs : lignes mémoïsées (plus de lenteur/refresh en tapant dans la recherche), produits sous le seuil ajoutés avec quantité 0, recherche = ajout si absent sinon sélection de la ligne (surlignée, champ quantité focalisé) ; Entrée choisit le 1er résultat.
- Bouton renommé « Réappro CSV », séparateur virgule (`CIP,Quantite`), case « Quantité > 0 seulement », recherche produits : noms commençant par le terme en tête (tri backend /products/paginated, profite aussi à la page Produits).

## 2026-12 — Installation locale : vérification du jeton cloud + conservation des paramètres en mise à jour
- `scripts/local_install.py preflight` (1re installation) appelle `GET /api/cloud-sync/{slug}/license` avec le jeton : abandon si jeton refusé (401), slug inconnu (404), synchro non activée (403), cloud injoignable, pharmacie désactivée, ou si `TENANT_SCHEMA` ≠ schéma de la pharmacie sur le cloud (`schema` ajouté à la réponse /license).
- Mise à jour : `deploy/local/docker-compose.yml` ne fournit plus de valeurs par défaut pour les clés gérées (TWO_FACTOR_*, ORANGE_SMS_*, CLOUD_SYNC_HOUR) → une clé absente/vide du .env laisse la valeur en base (priorité env non vide > base > défaut code). Guide mis à jour.

## 2026-12 — Résultats recherche pharmacie : nouveau design statut + Détails
- `PublicSearchResults.js` : pour les pharmacies, statut en pastille « Ouverte / Fermée / De garde » + ligne horloge (« Ferme à 20h00 », « Ouvre à 08h00 ») ; bouton « Détails » déplie sous la ligne un panneau vert foncé « Horaires d ouverture : » avec pastilles groupées (Lun – Ven : 08h00 – 20h00 | Dim : Fermé en rouge). Modale supprimée. Résultats produits inchangés.
- Ajustement : bouton « Détails » supprimé ; la 3e colonne affiche directement « Horaires d ouverture : » + pastilles sur fond blanc.

## 2026-12 — Paramètres : mise en page compacte
- Les cartes de /settings sont disposées en 2 colonnes « masonry » (CSS columns, break-inside-avoid) au lieu d une grille à lignes alignées : plus d espaces vides sous les cartes courtes (Politique de retours, etc.).

## 2026-12 — Sécurité installation locale : secrets hors .env + chiffrement en base
- `deploy/local/secrets/` (gitignoré, droits restreints) : `db_password` (mot de passe PostgreSQL généré aléatoirement, jamais affiché ; un ancien POSTGRES_PASSWORD du .env y est déplacé) et `master_key` (clé maître). Montés en secrets Docker (`POSTGRES_PASSWORD_FILE`, `MASTER_KEY_FILE`). Le .env final ne contient plus que POSTGRES_USER/DB, APP_PORT, UVICORN_WORKERS, TENANT_SCHEMA, GITHUB_REPO. env.example sans POSTGRES_PASSWORD ni JWT_SECRET_KEY (générés).
- `services/secret_box.py` (Fernet, clé dérivée SHA-256 de master_key) ; `local_settings` chiffre SENSITIVE_KEYS (JWT_SECRET_KEY, CLOUD_SYNC_TOKEN, ORANGE_SMS_CLIENT_ID/SECRET, SUPER_ADMIN_PHONE) au format `enc:v1:` ; `encrypt_existing()` au finalize chiffre les anciennes valeurs en clair ; clé perdue → valeurs vides + erreur explicite → réinstallation depuis le cloud. Sans clé (cloud/preview) : clair, inchangé.
- Entrypoint : lit POSTGRES_PASSWORD_FILE ; exige master_key quand TENANT_SCHEMA est défini. Pepper 2FA = SECRET_KEY de config (plus de constante). Installateurs sh/bat/post-install/.iss et guide mis à jour. Non chiffré : `users.phone` (synchronisé avec le cloud, clé différente).
- Ajustement : POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB sont choisis par l utilisateur à la 1re installation (env.example : postgres/CHANGEZ_MOI/postgres ; assistant Windows : page « Base de données locale »). Le mot de passe saisi est déplacé dans secrets/db_password puis effacé du .env ; généré aléatoirement seulement s il manque. Chiffrement/sécurité inchangés.
- Résultats produit alignés sur résultats pharmacie : colonnes Identité | En stock | statut (pastille + horloge) | Horaires d ouverture (pastilles). Ancien badge déroulant supprimé.

## 2026-12 — Audit sécurité (OWASP) et correctifs
- Audit read-only : SQLi (paramétré, schémas sanitisés), OS/eval, XXE, LDAP, open redirect : RAS. Corrigés : (1) XSS stocké dans impressions Sales.js / Inventory.js / receipt.js (noms produit, client, session, modes de paiement, en-tête) → `esc()` partout ; (2) /api/sync/push : produits réservés admin/pharmacien + allow-list des champs produit/client (fin du setattr libre) ; (3) jeton de sync comparé en temps constant (hmac.compare_digest) ; (4) verrouillage login : IP = dernière entrée X-Forwarded-For (non falsifiable) ; (5) CORS : plus de défaut `*` (liste explicite + regex domaines emergent ; local = même origine via nginx) ; (6) suppression du mot de passe PostgreSQL par défaut codé en dur.

## 2026-12 — Revue accès concurrents / transactions
- Vérifié : pool SQLAlchemy (10+20, pre_ping, recycle), isolation par schema_translate_map (pas de search_path partagé), FOR UPDATE sur ventes (produits triés par id → sans interblocage), stock, dettes, retours, appro, assurance, shifts (index unique shift actif), gestion 409 sur deadlock/lock. Test de charge : 70 ventes simultanées sur un stock de 62 → 62 OK, 8 refus « Stock insuffisant », stock final 0, aucun écart.
- Corrigé (état en mémoire non partagé entre workers uvicorn, UVICORN_WORKERS=2 en local) : défis OTP 2FA → table `public.two_factor_challenges` (FOR UPDATE, compteur d essais atomique) ; verrouillage login → table `public.login_failures` ; synchro cloud nocturne → verrou consultatif PostgreSQL (une seule synchro tous processus confondus) + compteur de tentatives dans local_settings (SYNC_ATTEMPTS). Tables créées automatiquement au démarrage (create_all).

## 2026-12 — Bordereau assurance « Partiellement réglé » alors que soldé
- Cause : part assurance calculée avec centimes (80% × montant → 4155,20) alors que l assureur règle en GNF entiers (4155) → reste 0,20 jamais soldé. Correctifs : part assurance arrondie à l unité (services/insurance.py) ; tolérance 0,5 pour considérer un bordereau soldé et pour le contrôle du montant payé ; auto-correction des bordereaux existants au chargement de la liste (statut → réglé, créances → payées) ; reste affiché 0 si réglé.
- Compte test ajouté : testpharma@testpharma.com / Test#2026 (t_test).

## 2026-12 — Bordereau assurance imprimable (PDF)
- `GET /api/insurance/statements/{id}/pdf` (admin) : PDF A4 paysage (reportlab) — en-tête pharmacie, destinataire assureur (contact, adresse, tél, email), n°/période/émission/statut, tableau des ventes (date, n° vente, bénéficiaire, assuré/carte, taux, montant vente, part assurance, rejeté, net dû) avec totaux, récapitulatif réglé/reste, règlements reçus, observations, zones de signature.
- Frontend `StatementsTab.js` : icône téléchargement sur chaque ligne + bouton « PDF à envoyer à l assureur » dans le détail.

## 2026-12 — Retours sur ventes assurées : impact assuré + assureur
- Table `insurance_credits` (migration tenant 0007, modèle InsuranceCredit) : avoir dû à l assureur quand le retour porte sur une créance déjà réglée ou un bordereau partiellement payé (ou dépasse le solde d un bordereau ayant absorbé des avoirs). Statuts pending → applied (déduit automatiquement du prochain bordereau de l assureur ; ré-ouvert si le bordereau est annulé).
- Retour : part client remboursée en caisse (total_refund), part assureur (GNF entiers) déduite de la créance / du bordereau (statut rafraîchi) ou mise en avoir ; réponse : insurer_deducted / insurer_credit. `POST /api/returns/preview` donne la répartition avant validation (affichée dans le dialogue de retour de /sales + toast). Plafond assuré : avoirs déduits du consommé.
- Bordereau : total = créances − avoirs ; `credits_amount`/`credits[]` ; PDF avec tableau « Avoirs » ; détail frontend ; `GET /api/insurance/credits` ; summary/insurers : credits_pending, solde net. Rapport comptable : lignes retours part assureur, avoirs créés, avoirs à déduire, solde net. Testé par testing agent (15/16 puis 3 bugs corrigés : arrondi, dépassement, annulation bordereau auto-soldé).

## 2026-12 — Avoir assureur remboursé directement
- `POST /api/insurance/credits/{id}/refund` {method, reference, date, notes} (admin) : avoir pending → refunded, détail dans colonne JSON `refund` (migration tenant 0008). Refus si déjà déduit/remboursé.
- Comptabilité : `insurance.credit_refunds_period/count` (sortie de trésorerie à la date du remboursement, déduite du flux net) ; lignes dans résumé, exports et AccountingSummary.js (retours part assureur, avoirs créés, à déduire, remboursés, solde net).
- Frontend `components/insurance/CreditsPanel.js` sur /insurance-claims : tableau des avoirs (statut À déduire / Déduit du bordereau / Remboursé + détail) et bouton « Rembourser » (date, mode, référence, notes). Testé E2E en preview.

## 2026-12 — Relance assureur (bordereaux > 30 j sans règlement)
- Backend : `days_outstanding` / `overdue` sur chaque bordereau (sent/partial, à partir de sent_at), `overdue_count/amount/days` dans /insurance/summary, `insurance_overdue` dans /reports/dashboard (OVERDUE_DAYS=30).
- Frontend : bandeau rouge sur Soldes assureurs (lien vers l onglet Bordereaux), lignes en retard surlignées avec « En retard · N j sans règlement », badge « À relancer » dans le détail, carte rouge « Bordereaux assureurs à relancer » sur le tableau de bord.

## 2026-12 — Vente assurée : taux verrouillé
- Champ renommé « Taux (%) », en lecture seule (valeur = taux de la carte de l assuré) ; backend `routes/sales.py` ignore tout taux envoyé et utilise member.coverage_rate.

## 2026-12 — Accès cloud admins seulement + abonnement annuel
- Login cloud (sans TENANT_SCHEMA) : rôles autres que admin/super_admin → 403 « accès en ligne réservé aux administrateurs ». En local, tous les rôles.
- `services/subscription.py` : abonnement annuel (settings.subscription = {annual_fee, start_date}), paiements par année (period = AAAA), paid_until = années consécutives payées ; statuts ok / expiring (≤30 j) / expired (grâce 30 j) / suspended (>30 j → tenant.is_active=False, auto_suspended) ; réactivation automatique au paiement. `enforce()` appelé dans /platform/subscriptions (liste, config, paiement, suppression), dans /cloud-sync/{slug}/license (payload `subscription`) et dans `GET /api/subscription/status` (cloud : calcul ; local : cache REMOTE_SUBSCRIPTION via cloud_license).
- Frontend : SubscriptionsPanel annuel (onglet « Abonnements »), `SubscriptionBanner` dans Layout pour les admins (amber ≤30 j avant, rouge après échéance avec compte à rebours de désactivation). Les anciens paramétrages mensuels apparaissent « Non paramétré » (à reconfigurer) ; anciens paiements AAAA-MM conservés dans l historique.

## 2026-12 — PDF assureur détaillé, champ CIP produit, renommage DynPharma
- Bordereau PDF (`GET /api/insurance/statements/{id}/pdf`) : sous chaque vente, lignes produit (qté × PU, montant, « Remboursable » / « Non remboursable ») + sous-total remboursable / non remboursable / base remboursable.
- Réappro CSV : la colonne CIP du fichier = champ `barcode` du produit, qui contient le **CIP** depuis l'import initial (fichier Laborex `CIP / Description / DCI / Catégorie`). Un champ `cip` séparé avait été ajouté puis **retiré à la demande de l'utilisateur** (migration 0009 rétrogradée et supprimée). Le libellé de la fiche produit est désormais « CIP / Code-barres ».
- Nom produit : « DynSoft Pharma » → « DynPharma » partout (UI, PDF, manifest, docs, guide PDF régénéré). Les identifiants techniques (`dynsoft-pharma` cache SW, `DynSoftPharmaDB`, `Setup-DynSoftPharma`) sont inchangés ; « DynSoft » seul (l'éditeur) est conservé.

## 2026-12 — Retours ventes assurées : répartition par produit
- `routes/returns.py` (`_insurer_ratio`, `_refundable_line_amount`) : produit **non remboursable** → 100 % remboursé au client ; produit **remboursable** → réparti client / assureur selon la proportion réelle de la vente (part assurance d'origine ÷ total facturé des lignes remboursables, donc plafond et rabais pris en compte ; repli : taux de la carte). Appliqué au retour et à l'aperçu `POST /api/returns/preview`.

## 2026-12 — Gestion des prix : produits manquants (SEKALGIC, t_noormin)
- Cause : `GET /api/stock-lots` tronquait à **500 lots** les plus récents (`limit(500)`) ; t_noormin a 2006 lots en stock, le lot SEKALGIC CP B/12 était au rang 1374 → invisible. Vérifié en lecture seule sur la base.
- Correctif (`routes/stock_lots.py`) : plus de troncature, chargement `joinedload` (fin du N+1), filtres serveur `search` (nom, nom de lot, code CIP/code-barres) et `supply_id`. Frontend (`useStockLots`, `PriceManagement.js`) : la recherche est envoyée au serveur (debounce 300 ms), données précédentes conservées pendant le rechargement.

## 2026-12 — Gestion des prix : pagination serveur
- `GET /api/stock-lots/paginated?page&limit&search&supply_id` → `{items,total,page,limit,pages}` (tri : approvisionnement le plus récent, puis nom). Hook `useStockLotsPaginated` ; `PriceManagement.js` ne charge plus que la page courante (10 lots), la recherche et le filtre approvisionnement sont appliqués côté serveur. Mesuré sur t_noormin : ~1 s par page pour 2 006 lots, indépendant du volume. Les modifications de prix saisies restent conservées en changeant de page jusqu'à « Enregistrer ».

## 2026-12 — Historique carte d'assuré + détail des retours dans le PDF assureur
- `GET /api/insurance/members/{id}/history?start&end` : période par défaut = période du plafond (mois/année) sinon 12 mois ; renvoie ventes assurées (produits remboursables / non, statut, n° bordereau), retours (produits, part client / part assureur), totaux (ventes, part assurance, part client, rejets, avoirs, net assureur) et plafond (montant, consommé, restant).
- UI : bouton « Historique » (icône horloge) sur chaque ligne de Clients assurés → `components/insurance/MemberHistoryDialog.js` (barre de plafond, cartes de synthèse, ventes dépliables, retours, filtre de dates).
- PDF bordereau : sous chaque avoir, lignes des produits retournés avec « Remboursé au client / Part assureur » ; libellé « TOTAL AVOIRS » corrigé (était masqué par le span).

## 2026-12 — Relevé PDF de carte d'assuré
- `GET /api/insurance/members/{id}/history/pdf?start&end` (A4 portrait) : en-tête pharmacie + assuré (carte, assureur, entreprise), synthèse (ventes, part assurance, part assuré, rejets, retours, plafond / consommé / restant), ventes détaillées par produit (remboursable / non, statut, bordereau), retours (produits, remboursé à l'assuré / part assureur). Bouton « Relevé PDF » dans la fenêtre Historique (respecte le filtre de dates).

## 2026-12 — Alerte plafond à la vente
- `SaleInsuranceBlock.js` : dès la sélection d'un client assuré avec plafond, bandeau ambre si (consommé + part assurance de la vente en cours) ≥ 80 % du plafond de la période (« Plafond du mois bientôt atteint : X % consommé, après cette vente : Y % ») ; rouge « Plafond atteint » quand la vente dépasse le reste disponible (part assurance limitée, client paie le surplus). Basé sur `used_in_period` / `ceiling_amount` renvoyés par `/insurance/members/by-customer/{id}`.

## 2026-12 — Bug appro : « Ajouter le produit » inactif sur le poste secondaire
- Cause : `crypto.randomUUID()` (Supplies.js) n'existe qu'en **contexte sécurisé** (HTTPS ou `localhost`). Le poste principal ouvre le serveur local en `localhost`, le poste secondaire en `http://<IP>` → exception silencieuse au clic. Reproduit en preview en supprimant `crypto.randomUUID`.
- Correctif : helper `uuid()` dans `lib/utils.js` (randomUUID si dispo, sinon UUID v4 via getRandomValues), utilisé dans Supplies.js (ajout d'une ligne + duplication d'appro). `navigator.clipboard` rendu optionnel (PromoCodes) pour la même raison.

## 2026-12 — Serveur local sans .env : assistant web d'installation
- Choix utilisateur : assistant web au premier démarrage + valeurs fixes (user/base `dynpharma`, port 80, 2 workers ; réglables dans Paramètres → Serveur local).
- `routes/setup.py` : `GET /api/setup/status` (public), `POST /verify` (contrôle jeton sur cloud → nom/schéma), `POST /install` (enregistre CLOUD_SYNC_*, TENANT_SCHEMA, JWT chiffrés en `local_settings`, lance `scripts/import_from_cloud.py --force` en sous-processus, puis SIGTERM → l'entrypoint redémarre uvicorn avec la pharmacie), `GET /progress`, `GET/PUT /local-config` (admin : workers, heure sync, 2FA, Orange SMS écriture seule, téléphone).
- `docker-entrypoint.sh` : boucle setup-mode (1 worker) → installé → `exec uvicorn`; `scripts/local_install.py env` exporte TENANT_SCHEMA / UVICORN_WORKERS depuis la base (ancien .env repris via persist_from_env). `config.py` : JWT généré et stocké si LOCAL_SERVER=1.
- `docker-compose.yml` : plus aucune variable secrète ; `LOCAL_SERVER=1`, `DEFAULT_CLOUD_URL`. `env.example.txt` supprimé (contenait de vrais identifiants Orange). install.sh/.bat, post-install.bat, .iss réécrits (migration automatique d'un ancien .env → base, .env réduit/supprimé). backup/restore/ouvrir/demarrer tolèrent l'absence de .env.
- Frontend : `SetupGate` dans App.js (`/api/setup/status` → `pages/SetupWizard.js` 4 étapes), `components/LocalServerCard.js` dans Paramètres (serveur local uniquement).
- Testé bout en bout sur un PostgreSQL 15 local vierge : setup → vérification (erreurs jeton/slug explicites) → import t_test (3354 produits) depuis le cloud preview → redémarrage t_test, login, local-config. Le jeton de sync de la pharmacie `test` a été régénéré pour ce test. Guide MD/PDF et READMEs mis à jour.

## 2026-12 — Sauvegarde nocturne de la base locale
- `services/local_backup.py` : thread (serveur local installé uniquement) ; chaque jour à `BACKUP_HOUR` (défaut 3h, local_settings) → `pg_dump --format=custom` de toute la base dans `BACKUP_DIR` (/backups = ./deploy/local/backups), purge > 30 jours, état en local_settings (BACKUP_LAST_*), verrou advisory (multi-workers), rattrapage si le PC était éteint. Routes admin `GET /api/setup/backup/status`, `POST /api/setup/backup/run` ; `backup_hour` dans local-config. UI : section « Sauvegarde nocturne » dans la carte Serveur local.
- Dockerfile backend : `postgresql-client-17` (dépôt PGDG) pour un pg_dump compatible postgres:17 ; compose : volume `./backups:/backups` + `BACKUP_DIR`. Testé sur PostgreSQL 15 local (dump 80 tables, purge d'un fichier de 40 jours).

## 2026-12 — Alerte sauvegarde manquante
- `local_backup.status()` renvoie `stale` (serveur local installé et aucune sauvegarde réussie depuis > 2 jours ; tolérance de 2 jours après l'installation). `components/BackupBanner.js` (Layout, admins) : bandeau rouge avec date de la dernière réussite, dernière erreur et lien vers Paramètres. Inactif sur le cloud.

## 2026-12 — Nettoyage
- Supprimés (jamais importés) : `backend/services/stock_service.py`, `backend/models/stock_lot.py`, `backend/models/stock_movement.py` ; fichiers de tests générés (`backend/tests`, `test_reports/pytest`, `test_insurance_returns.py`), caches `__pycache__` / `.ruff_cache` ; `.gitignore` corrigé (lignes `-e` et doublons issus d'anciens `echo -e`). Les composants shadcn `components/ui/*` non utilisés sont conservés (kit standard).


## 2026-12 — Support des boutiques (DynShop)

### Phase 1 : Migrations DB (sans impact pharmacies existantes)
- `tenants.business_type` VARCHAR(20) : 'pharmacy' (défaut) ou 'shop'
- `products.stock`, `sale_items.quantity`, `supply_items.quantity`, `stock_movements.quantity` : convertis en DOUBLE PRECISION (Float)
- `products.sold_by_weight` BOOLEAN : flag pour vente au poids (quantités décimales)
- `products.min_stock` : devenu nullable (boutiques n'ont pas forcément de seuil)
- `categories.department` VARCHAR(100) : rayon pour organiser les catégories (boutiques)
- Migrations : `0002_business_type.py` (master), `0009_shop_support.py` (tenant)

### Phase 2 : Création boutique dans /platform
- Formulaire de création : choix du type (Pharmacie / Boutique)
- Badge dans la liste des tenants pour distinguer pharmacies (teal) et boutiques (sky)
- Import catalogue désactivé pour les boutiques (pas de produits pharmaceutiques)
- Settings par défaut : `allow_decimal_qty: true` pour les boutiques

### Phase 3 : Vente au poids / quantités décimales
- Champ `sold_by_weight` dans le formulaire produit
- Input quantité avec `step="0.1"` pour les produits au poids
- Affichage "kg" ou "unité" selon le type de produit
- Badge "au poids" dans le panier pour les produits concernés

### Phase 4 : Rayons (categories.department)
- Champ "Rayon" dans le formulaire de catégorie
- Utilisé pour regrouper les catégories par zone dans la boutique

### Phase 5 : Branding conditionnel
- `config/businessVocabulary.js` : vocabulaire adapté (Pharmacien → Vendeur, Médicament → Article)
- `useSettings()` expose `isShop`, `isPharmacy`, `vocabulary`, `appName`
- Menu : pages assurances masquées pour les boutiques
- Dashboard : "Vue d'ensemble de votre boutique/pharmacie"
- Footer : "Made by DynPharma" ou "Made by DynShop" selon le contexte

### Fichiers créés/modifiés
- `frontend/src/config/businessVocabulary.js` (nouveau)
- `backend/migrations/master/versions/0002_business_type.py` (nouveau)
- `backend/migrations/tenant/versions/0009_shop_support.py` (nouveau)
- `backend/database/models_master.py`, `backend/database/models_tenant.py`
- `backend/models/product.py`
- `backend/routes/platform.py`
- `frontend/src/contexts/SettingsContext.js`
- `frontend/src/components/Layout.js`
- `frontend/src/components/Footer.js`
- `frontend/src/pages/Dashboard.js`
- `frontend/src/pages/Products.js`
- `frontend/src/pages/Sales.js`
- `frontend/src/pages/PlatformAdmin.js`

### Boutique de test créée
- Slug: `ma_boutique_test`
- Admin: admin@boutique-test.com / BoutiqueTest#2026
- Type: shop

### Corrections appliquées (12 Décembre 2026)
- **Fix SettingsContext** : Charge les settings via l'API sans vérifier sessionStorage (token stocké dans IndexedDB)
- **Fix sold_by_weight** : Champ correctement sauvegardé et retourné par le backend
- **Fix department** : Champ Rayon correctement sauvegardé et retourné pour les catégories

### Fonctionnalités Boutiques (12 Décembre 2026)
#### Étiquettes Produit
- Composant `PrintLabelDialog.js` avec JsBarcode et react-to-print
- Formats : Petit (40×25mm), Moyen (60×40mm), Grand (80×50mm)
- Affiche : Rayon, Nom, Prix, Code-barres
- Bouton imprimante sur chaque produit

#### Filtrage par Rayon
- Dropdown "Tous les rayons" dans la barre de recherche produits
- Liste les rayons uniques (department) des catégories
- Fonctionne en combinaison avec le filtre catégorie et la recherche texte

#### Unités de Mesure Boutique
- Seed automatique à la création d'une boutique : kg, g, L, mL, pièce, lot, mètre, paquet
- Affichage de l'abréviation dans le panier (ex: "1.5 kg")

#### Import CSV Boutique
- Composant `ShopImportCSVDialog.js`
- Modèle simplifié : nom, prix_achat, prix_vente, catégorie, unité, code_barres, stock, vente_au_poids, rayon
- Téléchargement du modèle vide
- Création automatique des catégories manquantes

### Interface d'Accueil Adaptive (12 Décembre 2026)
#### Switch Pharmacie/Boutique
- Switch en haut à droite de la page de login
- Persisté dans localStorage (loginMode)
- Transition fluide entre les deux modes

#### Mode Pharmacie (Thème Vert)
- Logo croix verte + "DynPharma"
- Recherche de produit/pharmacie (PharmacyFinder)
- Features : Recherche rapide, Offline, Pharmacies de garde, Disponibilité
- Bouton connexion vert (teal)

#### Mode Boutique (Thème Orange)
- Icône magasin + "DynShop"
- Présentation commerce (pas de recherche publique)
- Features : Vente au poids, Étiquettes, Gestion rayons, Rapports
- Bouton connexion orange
- Texte central : "Gérez votre commerce en toute simplicité"

## 2026-12-12 — Accueil v2
- Mode Boutique passé d'orange à bleu/sky (icône magasin, "Gérez votre commerce en toute simplicité")
- Animation au survol du logo (zoom + légère rotation)
- Endpoint public GET /api/public/stats (nombre pharmacies/boutiques actives) affiché sur l'accueil

## 2026-12-12 — Thème boutique connecté
- Palette Tailwind `teal` + `primary` → variables CSS --brand-*; classe `theme-shop` (sky) posée sur <html> quand une boutique est connectée
- SettingsContext recharge les settings à chaque changement d'utilisateur (avant : restait sur pharmacie)
- Routes /insurance et /insurance-claims bloquées pour les boutiques (garde PharmacyOnly)
- Cache React Query vidé à la connexion/déconnexion (évite d'afficher les données du compte précédent)
- Texte modal shift : "Heure de la boutique" en mode shop

## 2026-12-12 — Tickets & libellés boutique
- lib/receipt.js `brandOf(settings)` : DynShop/#0284c7 vs DynPharma/#0d9488 ; tickets thermiques, reçu A4 (Sales), fiche d'inventaire (Inventory) adaptés
- Logo de reçu par défaut boutique : /images/receipt-logo-shop.svg
- Libellés boutique (articles/boutique/Vendeur/Gérant) : Products, Dashboard, Reports, Settings (switch "de garde" masqué), Users, ShiftSchedules, Supplies, Inventory, Sales, OpeningHoursEditor, LocalServerCard, SubscriptionBanner, CloudSyncCard
- Fix backend : GET /api/products 500 si min_stock null (boutiques)

## 2026-12-12 — Fond accueil boutique
- Image rayon de magasin (src/images/shop-login-bg.jpg, Unsplash, stockée localement) en mode Boutique, voile bleu allégé

## 2026-12-12 — Recherche publique boutique
- /api/public/pharmacies/search et /api/public/pharmacies : paramètre business_type (pharmacy par défaut | shop), filtre des tenants
- Recherche insensible aux accents (Paracétamol = Paracetamol)
- PharmacyFinder prop business ; accueil Boutique affiche la recherche articles/boutiques ; /recherche?biz=shop en DynShop bleu
- Switch mobile lisible (fond sombre)

## 2026-12-12 — Nettoyage + onglet Boutiques
- Backend : imports/variables inutilisés supprimés (routes, services) ; scripts de test jetables supprimés (backend/tests/setup_*, cleanup_*, peek_*, toggle_*), test_reports/pytest
- PriceManagement : correction des hooks appelés après un return conditionnel
- /platform : onglets Pharmacies | Boutiques | Abonnements (abonnements inchangés) ; création pré-remplie selon l onglet ; textes boutique (toasts, dialogues, horaires)

## 2026-12-12 — Messages
- DELETE /api/products : 409 clair conseillant la désactivation si l article a un historique (IntegrityError capturée)
- Abonnements : titre « Abonnements annuels », colonne « Commerce »

## 2026-12-12 — Plateforme : filtres
- Abonnements : filtre Tous / Pharmacies / Boutiques (compteurs et encaissé recalculés), badge type par ligne ; API ajoute business_type + paid_this_year par commerce
- Carte CA du mois : total + détail Pharmacies / Boutiques

## 2026-12-12 — Assistant installation locale
- Assistant : heure remontée cloud (défaut 4), import auto au démarrage (défaut 0), 2FA SMS (défaut 0)
- Fournisseur orange + identifiants Orange par défaut fournis par le cloud (secrets cloud ORANGE_SMS_CLIENT_ID / ORANGE_SMS_CLIENT_SECRET / ORANGE_SMS_SENDER) via /api/cloud-sync/{slug}/license (jeton requis), stockés chiffrés en local
- CLOUD_IMPORT_ON_START géré en base ; docker-entrypoint lance import_from_cloud --if-empty si =1

## 2026-12-12 — Installation : commerce + base saisis aux deux endroits
- Installateur Windows (.iss) : pages « Commerce à installer » (CLOUD_SYNC_SLUG, TENANT_SCHEMA saisi à la main, jeton masqué, heure 4) et « Options » (import auto, 2FA SMS) ; ignorées en mise à jour ; écrites dans deploy/local/prefill/setup.env (ACL restreinte) via BeforeInstall
- install.bat / install.sh : mêmes questions en première installation
- docker-compose : volume ./prefill:/prefill, SETUP_PREFILL_FILE ; /api/setup/status renvoie le pré-remplissage (jamais le jeton, seulement has_token) ; fichier supprimé après installation réussie
- Assistant web : champ obligatoire « Nom de la base (TENANT_SCHEMA) », jeton facultatif si fourni par l installateur ; avertissement si différent du schéma cloud ; la base saisie est utilisée comme schéma local
- Fix : Products.js import CSV boutique appelait refetch() inexistant

## 2026-12-12 — Retour à l installation par .env
- deploy/local/env.example.txt (défauts : postgres/postgres, port 80, 2 workers, orange, sender tel:+2240000 ; Orange ID/secret vides, aucun défaut nulle part)
- docker-compose : env_file .env (optionnel), défauts POSTGRES postgres, DEFAULT_CLOUD_URL https://dynpharmagn.com ; prefill supprimé
- Installateur .exe : 4 pages (réseau/base, commerce/cloud, comptes/sécurité, SMS) à l installation ET à la mise à jour ; MAJ = cases vides (valeur conservée) ; écrit deploy\local\.env (BeforeInstall WriteEnvFile)
- Backend : local_install.py auto (vérif cloud + import + installé) appelé par docker-entrypoint si non installé ; échec → assistant web de secours (pré-rempli depuis l env) ; TWO_FACTOR_SMS → TWO_FACTOR_ENABLED ; super admin mis à jour si email+mot de passe saisis ; sms_defaults retirés du cloud
- post-install.bat / install.bat / install.sh : après installation réussie, valeurs sensibles effacées du .env (chiffrées en base) ; installation existante sans POSTGRES_USER → dynpharma conservé

## 2026-12-12 — Installateur : récapitulatif + nom DynPharma - DynShop
- Page « Récapitulatif » après installation (wpInfoAfter) + fichier {app}\recapitulatif-installation.txt ; secrets affichés « saisi » / « inchangé » / « non renseigné »
- AppName « DynPharma - DynShop », .exe Setup-DynPharma-DynShop-<version>.exe (workflow mis à jour), AppURL dynpharmagn.com, ancien raccourci Bureau supprimé ; AppId et dossier C:\DynSoftPharma inchangés (mises à jour OK)
- Textes scripts / désinstallation : commerce (pharmacie ou boutique)

## 2026-12-13 — Installateur : jeton vérifié avant copie + logo
- Page Commerce : CheckCloud (WinHttp) GET {CLOUD_SYNC_URL}/api/cloud-sync/{slug}/license (X-Sync-Token) avant la copie : 401/404/403/inactif/TENANT_SCHEMA différent → blocage ; cloud injoignable → choix de continuer ; jeton obligatoire en 1re installation si slug saisi
- Logo double (croix verte / sac bleu) : deploy/windows/wizard-large(-2x).bmp, wizard-small(-2x).bmp, dynsoft.ico régénéré
- 2026-12-13 : mise à jour avec jeton vide → CheckStoredToken : deploy/windows/check_cloud.py (dontcopy) exécuté dans le conteneur backend existant (docker compose exec -T backend python -) avec le jeton chiffré en base ; OK ; ERR, cloud injoignable ou serveur arrêté → message adapté et blocage (pas de « continuer »)

## 2026-12-13 — Fix build Docker frontend
- Cause : yarn.lock du dépôt (HEAD) en retard sur package.json (jsbarcode, react-to-print) → yarn install --frozen-lockfile échoue
- frontend/Dockerfile : frozen-lockfile puis repli sur yarn install si le lock est désynchronisé (network-timeout 600000)

## 2026-12-13 — Secrets dans Docker
- docker-compose : service secrets-init (postgres:17-alpine) génère db_password + master_key dans le volume dynpharma_secrets (monté :ro sur /run/secrets pour db et backend) ; reprend POSTGRES_PASSWORD d un ancien .env ; plus de dossier secrets/ ni de secrets compose fichiers
- Scripts : ancien dossier secrets\ copié dans le volume (/legacy) puis supprimé après vérification
- Risque documenté : réinitialisation Docker = perte clé + base → réinstallation depuis le cloud
- 2026-12-13 : GITHUB_REPO saisi dans l installateur (page Réseau, défaut hbartho/Pharma-DynSoft, vide en MAJ = valeur du .env conservée, format vérifié) + récapitulatif
- 2026-12-13 : deploy/local/fix-db-user.bat (+ équivalent install.sh) : détecte le rôle/la base réellement présents (psql local trust : .env, dynpharma, postgres) et corrige POSTGRES_USER/DB du .env ; appelé par post-install.bat, install.bat, demarrer.bat
- 2026-12-13 : CLOUD_IMPORT_ON_START=1 → réimport forcé du commerce une fois par passage d installateur (INSTALL_RUN_ID écrit dans .env par post-install.bat / install.bat / install.sh ; LAST_IMPORT_RUN_ID en base ; jamais au simple redémarrage) — local_install.py import-on-start appelé par docker-entrypoint
- 2026-12-13 FIX install « Erreur de connexion » : healthcheck db réaligne le mot de passe du rôle sur /run/secrets/db_password (local trust, marqueur /tmp/.pw_synced) ; Inno conserve POSTGRES_PASSWORD/LOCAL_MASTER_KEY d un ancien .env (repris par secrets-init) ; super admin existant conservé ; local_install.py check-cloud (paramètres en base) appelé par post-install/install.bat/install.sh → statut final ; Login : message 5xx « Serveur indisponible ». Validé par simulation locale complète (PostgreSQL 15 + docker-entrypoint + tenant cloud preview localtest supprimé ensuite)
- 2026-12-13 FIX serveur dédié affichant d autres commerces (Ma Pharmacie, Ma Boutique Test) : cloud_import.purge_foreign_tenants(slug, schema) supprime autres tenants, user_directory, sync_state et schémas t_* (dont __import) — appelé après import et à chaque démarrage (finalize) ; /platform/pharmacies filtré sur FORCED_SCHEMA

## 2026-12-13 — Installation ramenée à la v1.2.0 (tag GitHub)
- deploy/ (local + windows), .github/workflows/build-installer.yml, backend/docker-entrypoint.sh, scripts/local_install.py, scripts/init_local_db.py = v1.2.0 à l identique (identifiants Orange par défaut conservés dans docker-compose comme en v1.2.0, choix utilisateur)
- Conservés : frontend/Dockerfile (repli yarn.lock), backend/Dockerfile (pg_dump 17), cloud_import purge des autres commerces, wizard/secret_box inactifs sans LOCAL_SERVER
- Les entrées 2026-12-12/13 ci-dessus sur l installation (.env 4 pages, secrets Docker, check-cloud, fix-db-user…) sont annulées
- Validé par simulation : 1re install v1.2.0 (.env, CLOUD_IMPORT_ON_START=1 obligatoire) → import, connexion admin + super admin OK
- 2026-12-13 : installation uniquement (mode mise à jour en veille) : preflight → install ; CLOUD_IMPORT_ON_START=1 → import --force (marqueur /tmp/.cloud_import_done dans le conteneur : pas de réimport au redémarrage), 0 → pas d import ; .exe sans page Mode, champ CLOUD_IMPORT_ON_START (défaut 1), jeton requis seulement si 1, accès PostgreSQL d un .env existant repris ; post-install/install.bat/install.sh alignés. Validé par simulation (0, 1, redémarrage)

### MANUELS UTILISATEUR v2.0 (13 Déc 2026) - TERMINÉ
- Deux manuels séparés : backend/static/manuel_utilisation_dynpharma.pdf (23 chap., 31 p.) et manuel_utilisation_dynshop.pdf (22 chap., 29 p., bleu, vocabulaire boutique, sans assurances)
- Contenu : rôles et accès personnalisés, 2FA SMS, ventes (paiement mixte, reçu, scan, poids), rabais, retours, articles (rayons, étiquettes, réappro CSV, import CSV boutique), appro (import CSV/Excel), pertes avec validation, inventaire, gestion des prix, clients/dettes, assurés et bordereaux (pharmacie), fournisseurs, rapports et résumé comptable, utilisateurs, modes de paiement, paramètres, hors-ligne, FAQ, glossaire. Ordonnances retirées (masquées dans l app)
- Toutes les captures refaites (playwright) : scripts/manual/capture.py <URL> pharmacy|shop [noms] ; données démo boutique : scripts/manual/seed_shop_demo.py <URL> ; PDF : python3 scripts/manual/build_manuals.py
- GET /api/manual/download (connexion obligatoire) : le manuel est choisi côté serveur selon business_type du commerce connecté (paramètre type ignoré, super admin 403) ; bouton Paramètres télécharge via la session (blob)
- 13 Déc 2026 : écran Articles DynShop — titre « Articles », bouton « Ajouter un article », dialogue « Nouvel article / Éditer l article », libellés article partout sur la page (pharmacie inchangée) ; manuel DynShop régénéré
- 13 Déc 2026 : DynShop — libellés « article » dans Approvisionnements (formulaire, détail, validation, toasts), import CSV/Excel, Pertes (motifs « Article périmé/endommagé » affichés, validation par un gérant) et Inventaire ; pharmacie inchangée

- 13 Déc 2026 : installation — vérification CLOUD_SYNC_TOKEN (/license) avant toute écriture : OK → valeurs remplies du .env remplacent la base (super admin .env remplace ceux en base si import=0) ; KO → abandon, base inchangée ; redémarrage (.env réduit, clés INSTALL_KEYS absentes) sans vérification ni écriture. Import=1 : schéma TENANT_SCHEMA + fiche/comptes du commerce + super admins du cloud (export master "super_admins", remplacent les locaux). docker-compose : CLOUD_SYNC_HOUR / TWO_FACTOR_* sans défaut (ne masquent plus la base). Validé par simulation (4 scénarios)
- 13 Déc 2026 : « Base non prête » corrigé — deploy/local/sync-db-password.sh (exécuté dans le conteneur db via socket local) aligne le mot de passe PostgreSQL sur POSTGRES_PASSWORD du .env ; appelé par install.bat, install.sh, post-install.bat, demarrer.bat ; init_local_db affiche la vraie cause et s arrête net si accès refusé. .env réduit seulement en fin d installation réussie (déjà le cas, l écran utilisateur venait d anciens scripts d avant v1.2.0)
- 13 Déc 2026 : plus aucun secret généré — .exe : champ « Mot de passe de la base PostgreSQL » obligatoire (pré-rempli .env / secrets\db_password), plus de RandomToken pour POSTGRES_PASSWORD ; recover-secrets.bat / install.sh reprennent secrets\db_password et secrets\master_key dans .env (POSTGRES_PASSWORD, LOCAL_MASTER_KEY) ; backend : plus de chiffrement à l écriture (local_settings en clair), decrypt_existing() au finalize réécrit en clair les valeurs enc:v1 avec LOCAL_MASTER_KEY ; assistant navigateur n exige plus la clé
- 13 Déc 2026 (soir) : installation remise à l état du commit 3440411 (jeton vérifié avant copie, logo pharmacie-boutique, secrets db_password/master_key générés dans le volume Docker dynpharma_secrets, mode mise à jour présent). Conservés : frontend/Dockerfile (yarn install simple), manuels, libellés boutique, filtre FORCED_SCHEMA de platform.py. Retirés : export super_admins, recover-secrets.bat, sync-db-password.sh. Non repris : nettoyage des commerces parasites à l import (e09c9f4), conservation auto utilisateur dynpharma (c9847bd)

- 2026-12-13 : nettoyage « commerce seul » remis après import cloud (`purge_foreign_tenants` dans `backend/services/cloud_import.py`) : autres commerces, leurs comptes, états de synchro et schémas `t_*` supprimés ; super-admin conservé. Testé sur base jetable. Non remis : nettoyage à chaque démarrage, import des super-admins du cloud (retirés par le retour arrière de l’installation).

- 2026-12-13 : nettoyage « commerce seul » aussi à chaque démarrage du serveur local (`_purge_other_tenants` dans `backend/scripts/local_install.py`, appelé par `finalize`). Garde-fou : ignoré si le commerce installé (slug + TENANT_SCHEMA) est absent de la base. Testé sur base jetable ; pas de test Docker.

- 2026-12-13 : garde-fou du nettoyage au démarrage = confirmation par le cloud (`/api/cloud-sync/<slug>/license` avec CLOUD_SYNC_TOKEN : slug + TENANT_SCHEMA doivent correspondre au jeton). Jeton refusé / vide / cloud injoignable → aucun nettoyage, le serveur démarre quand même. `_check_cloud_access` lit désormais .env puis base. Testé avec un faux cloud sur base jetable.

- 2026-12-13 : contrôle cloud bloquant avant installation : `local_install.py check` (valeurs du .env / installateur uniquement : TENANT_SCHEMA, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN) lancé par install.bat / install.sh / post-install.bat avant `docker compose up` ; jeton vide/refusé, schéma différent ou cloud injoignable → installation arrêtée. `.exe` : commerce + jeton toujours obligatoires (plus de vérification avec le jeton en base, `check_cloud.py` supprimé). Nettoyage au démarrage : seulement lors d’une installation (jeton présent dans le .env) ; simple redémarrage = cloud non contacté. Non compilé (.exe) ni testé sous Docker.

- 2026-12-13 : Paramètres en onglets (Serveur local [serveur local seulement] / Informations générales et horaires / Mode Hors Ligne (PWA) / Autres). Serveur local : nouveau bloc « Commerce relié et jeton cloud » (`PUT /api/setup/local-commerce`, vérifié sur le cloud avant enregistrement ; changement de commerce → CLOUD_IMPORT_ON_START=1, appliqué au redémarrage). Nouveau `CLOUD_SYNC_NUM` (1–24 synchros/jour réparties sur 24 h à partir de CLOUD_SYNC_HOUR ; 3 tentatives max par créneau) : .env, installateur (page Réseau), Paramètres. Priorité des réglages sur serveur local : .env pendant une installation (jeton présent dans le .env), sinon base (les réglages faits dans Paramètres survivent au redémarrage). Onglet Serveur local non vérifié visuellement (preview = cloud) ; .exe non compilé.

- 2026-12-14 : clé de chiffrement changée (volume Docker recréé) : le JWT illisible est régénéré à tout démarrage ; le jeton cloud est rechiffré avec la clé actuelle dès qu’il est fourni (.env à l’installation ou Paramètres → Serveur local) ; message « illisible » journalisé une seule fois par paramètre, avec la marche à suivre.

- 2026-12-14 : installation qui laissait l’ancienne application en service. Scripts (.exe/post-install.bat, install.bat, install.sh) : build complet, arrêt d’un conteneur étranger sur le port, `up --force-recreate --remove-orphans`, contrôle de `/version.txt` (APP_BUILD) ; échec affiché en erreur dans le .exe. Service worker v3 : page prise sur le réseau d’abord. Non testé sous Docker/Windows.

- 2026-12-18 : synchro hors ligne automatique ignorée sans session (ou compte plateforme) : plus de rafale de 403 dans le journal backend après installation.

- 2026-12-18 : page de connexion : « Version X · installée le JJ/MM/AAAA à HH:MM » (`login-app-version`) — version = package.json (tag du .exe), date = /version.txt (APP_BUILD, serveur local uniquement).

- 2026-12-18 : installation simplifiée : jeton du .env validé par le cloud → valeurs non vides du .env remplacent la base ; assistant web en veille (`SETUP_ASSISTANT=1` pour le réactiver) ; entrypoint sans boucle assistant (commerce non installé : message au journal, serveur démarré).

- 2026-12-18 : import cloud : accès super-admin du cloud remis (`iter_export` émet `super_admins`, `import_from_cloud` remplace les super-admins locaux) ; avec CLOUD_IMPORT_ON_START=1 le super-admin du .env est ignoré au redémarrage. Testé de bout en bout sur base jetable (faux cloud branché sur la base preview). Nécessite le déploiement du cloud.

- 2026-12-18 : ANNULÉ pour raison de sécurité : l’import cloud ne ramène plus les accès super-admin du cloud (export et import retirés). Le super-admin local vient du .env / de la base locale. Ne pas remettre.

- 2026-12-19 : documentation mise à jour : guide d’installation (md+pdf), deploy/windows/README.md, manuels DynPharma/DynShop (chapitre Paramètres en onglets, captures login + settings refaites, PDF régénérés).

- 2026-12-19 : actions admin depuis le cloud pour un commerce relié à un serveur local (approvisionnements, shifts, horaires de travail, prix des lots) : file `public.remote_commands` (migration master 0003), middleware `relay_to_local_middleware` (server.py), `services/remote_commands.py` (cloud : enqueue/claim/résultat ; local : worker en interrogation longue + exécution sur sa propre API + synchro immédiate), routes `/api/cloud-sync/{slug}/commands*` et `/api/cloud-sync/remote/commands*`, `RemoteOperationsCard` (Paramètres), réponse 202 `relay_pending` gérée dans api.js. Local injoignable → en attente. Testé de bout en bout avec deux instances sur bases jetables. ATTENTION : la base de l’aperçu (Supabase) peut être celle du cloud en ligne : ne jamais y modifier de vraies données pour un test.

- 2026-12-20 : conditions d’installation : `local_install.py check` exige CLOUD_IMPORT_ON_START=1 en 1re installation (commerce absent de public.tenants, détecté par `_first_install`), jeton validé dans tous les cas ; installateur : valeur par défaut 1. Actions cloud : message distinct quand le serveur local n’a jamais interrogé le cloud (`pending_detail`, `never_connected`), journal du worker local en warning. Constat (lecture seule) : la base de l’aperçu EST celle de la production ; 2 changements de prix du commerce test en attente, last_poll_at vide → le serveur local n’exécute pas le worker (version non à jour ?).

- 2026-12-20 : actions cloud : un prix de lot modifié de nouveau avant application remplace l’action en attente (`_replace_pending_prices` dans `services/remote_commands.py`, fusion par lot, actions déjà parties non touchées). Testé sur base jetable.

- 2026-12-20 : serveur local : la création d’un approvisionnement déclenche une synchro immédiate vers le cloud (`cloud_sync.sync_soon()` appelé dans `create_supply`). Déclencheur testé isolément ; pas de test de bout en bout.

- 2026-12-24 : serveur local : modification, correction et validation d’un approvisionnement déclenchent aussi une synchro immédiate (`sync_soon`). Pastille orange du nombre d’approvisionnements à valider sur le menu « Approvisionnements » pour l’admin (`PendingSuppliesBadge`, testids pending-supplies-badge / -mobile / -dot, rafraîchie chaque minute) — visible sur le cloud et en local.

- 2026-12-24 : alerte admin « Nouvel approvisionnement à valider » : notification + double bip quand le nombre en attente augmente (`PendingSuppliesAlert` dans PendingSuppliesBadge.js, monté dans Layout ; vérification toutes les 30 s ; pas d’alerte au 1er chargement ni sur /supplies ; bouton « Voir »).

- 2026-12-24 : bug lignes d’approvisionnement en double sur le cloud après modification : cause = la modification supprime/recrée les lignes en local et la synchro incrémentale ne retirait rien sur le cloud ; de plus `parent_link` choisissait au hasard produit ou document comme parent. Correctif : `OWNER_FK` (lignes rattachées à leur document), `CloudSyncClient._prune` + `POST /api/cloud-sync/{slug}/prune` (`cloud_prune`) pour supply_items / sale_items / inventory_items, `updated_at` forcé à la modification. Testé de bout en bout (2 serveurs d’essai, bases jetables).

- 2026-12-24 : nettoyage / données en dur / sécurité / performance
  - Supprimés : `backend/routes/seed.py` (route de réinitialisation avec comptes de test en dur, non utilisée par l'interface), `frontend/src/pages/Prescriptions.js` (page orpheline), `.ruff_cache`. `scripts/manual/capture.py` lit MANUAL_EMAIL / MANUAL_PASSWORD (plus d'identifiants en dur).
  - Audit sécurité (security_audit_agent). Corrigé : SEC-002 liste blanche du relais cloud→local (chemins exacts, refus de `..`, `%`, `//`) ; ventes : quantité ≤ 0, prix négatif, remise négative ou > total refusés. NON corrigé (décision métier à prendre) : SEC-001 prix de vente et remises fournis par le poste (un caissier peut vendre à un prix libre), ajustements de stock ouverts à tous les rôles ; SEC-003 rôle/is_active lus dans le jeton (24 h), logout sans effet ; SEC-004 assistant d'installation (désactivé par défaut) ; durcissements P3 (2FA admin sans téléphone, CSP/HSTS, mot de passe en paramètre d'URL users.py:187, taille des imports, suffixe `__staging`).
  - Performance local→cloud : petite synchro incrémentale en UN appel (`/api/cloud-sync/{slug}/sync-once`, repli automatique sur begin/push-batch/finish si le cloud est ancien), connexion HTTP gardée ouverte (requests.Session), vérification des tables du schéma une fois par processus au lieu de chaque synchro, entretien de la file d'actions une fois par interrogation, `push-batch` pour les synchros incrémentales volumineuses. Banc d'essai : appels cloud d'une synchro 4,9 s → 1,7 s ; action admin relayée 20 s → 12 s (dont ~8 s dus à la base distante du banc d'essai).

- 2026-12-24 : règles de sécurité demandées par l'utilisateur (testées sur banc d'essai local jetable)
  - Remises (routes/sales.py `check_staff_discount`, `check_configured_discounts`) : non-admin ≤ 5 % du prix de vente (par ligne et au total, rabais manuel + par article), 1 vente avec remise par jour et par employé (compte dans `discount_history`, jour UTC), prix unitaire jamais sous `product.price`, code promo / rabais auto bornés à leur définition. Admin non limité. Frontend Sales.js : mention `staff-discount-limit` + blocage côté écran.
  - Stock (routes/stock.py POST /stock/movement) : non-admin = entrée positive uniquement ; ajustement/sortie = admin.
  - Sessions (auth.py) : rôle, code et is_active relus en base à chaque requête ; table maître `revoked_sessions` (clé `s:<session_id>` au logout, `u:<tenant>:<user>` au reset du mot de passe par l'admin), cache 20 s ; `iat` ajouté aux jetons ; AuthContext appelle POST /auth/logout.
  - PUT /users/{id}/password : mot de passe dans le corps JSON `{new_password}` (plus dans l'adresse), 6 caractères min.
  - Imports : 2 Mo max (supplies_import lecture bornée → 413 ; contrôles écran SupplyImportDialog, ShopImportCSVDialog, logo).
  - Docs : guide d'installation (tableau « Règles de sécurité »), manuels DynPharma (33 p) / DynShop (31 p) régénérés ; correction « l'gérant » dans le manuel boutique.
  - Banc d'essai : pg_dump à travers le pooler (port 6543) vide le search_path des connexions → lancer l'instance locale d'essai avec BACKUP_HOUR=23 (déjà dans /tmp/relay_restart.sh).

- 2026-12-24 : prix public aligné sur TOUS les lots et renvoyé au cloud : `align_lot_selling_price` (services/pricing.py) met à jour les lots du produit et touche `supplies.updated_at` des approvisionnements concernés (les lignes n’ont pas de date de modification, la synchro incrémentale ne renvoyait que le lot affiché). Appelé par Gestion des prix (lot et lot multiple), validation et correction d’approvisionnement et /prices/update (la fiche produit ne modifie pas le prix). Prix d’achat : reste propre à chaque lot. Testé cloud+local sur banc jetable.

- 2026-12-26 : import Excel/CSV de nouveaux produits (pharmacies, admin + pharmacien) : `backend/routes/products_import.py` (GET /api/products/import/template, POST /preview, POST /commit, fichier multipart, 2 Mo max), `frontend/src/components/ProductImportDialog.js`, bouton « Import Excel » (product-import-btn) dans Produits. Colonnes : CIP → code-barres, Description → nom (normalisé), DCI → description, Catégorie (créée si absente). Quantité / prix / péremption ignorés (stock via Approvisionnements). CIP ou nom existant / en double dans le fichier = ignoré et signalé. Testé (iteration_1, données de test supprimées).

- 2026-12-31 : Dépenses : catégorie « Salaires et primes » retirée des listes (saisie et filtre) ; POST/PUT /api/expenses refusent `salaries` (sauf ancienne dépense déjà classée ainsi). Les paies et avances de Gestion de paie restent recopiées dans Dépenses (category=salaries, lecture seule) et comptées dans le total. `MANUAL_CATEGORIES`, `PAYROLL` dans services/expenses.py.
