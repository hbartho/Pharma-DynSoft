# DynSoft Pharma – Guide d'installation locale (sans Internet)

Ce guide explique comment installer DynSoft Pharma sur un PC de la pharmacie afin que
l'application fonctionne **sans connexion Internet**, accessible depuis tous les postes
du réseau local (Wi-Fi ou câble).

## 1. Principe

```
┌──────────────── PC serveur de la pharmacie ────────────────┐
│  Docker                                                     │
│   ├─ db        PostgreSQL 17 (données, 1 schéma / pharmacie)│
│   ├─ backend   API FastAPI (port interne 8001)              │
│   └─ frontend  Interface web + proxy (port 80)              │
└───────────────────────────┬─────────────────────────────────┘
                            │ Wi-Fi / câble local
        ┌───────────┬───────┴───────┬───────────┐
     Caisse 1    Caisse 2       Bureau       Tablette
   http://192.168.x.x       (même adresse sur tous les postes)
```

- Une seule commande (`install.bat` / `install.sh`) construit et démarre tout.
- Les données restent dans la pharmacie, sur le disque du PC serveur.
- Même fonctionnement et mêmes comptes que la version cloud (multi-pharmacies, super admin, admins locaux).

## 2. Matériel recommandé

| Élément | Minimum | Recommandé |
|---|---|---|
| PC serveur | 4 Go RAM, 2 cœurs, 40 Go disque | Mini-PC 8 Go RAM, SSD 120 Go |
| Système | Windows 10/11 64 bits ou Ubuntu 22.04 | Ubuntu 22.04/24.04 (plus stable en serveur) |
| Alimentation | – | Onduleur (coupures de courant) |
| Réseau | Box Wi-Fi / switch | Adresse IP fixe pour le PC serveur |

Le PC serveur doit rester allumé pendant les heures d'ouverture.

## 3. Installer Docker

**Windows** : télécharger et installer Docker Desktop (https://www.docker.com/products/docker-desktop/),
redémarrer le PC, puis lancer Docker Desktop (icône baleine en bas à droite).

**Ubuntu / Debian** :
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # puis se déconnecter / reconnecter
```

## 4. Récupérer le code

1. Depuis Emergent : bouton **Save to GitHub**, puis télécharger le dépôt (ZIP) depuis GitHub.
2. Décompresser dans un dossier simple, par exemple `C:\DynPharma` ou `/opt/dynpharma`.
3. Le pack d'installation se trouve dans `deploy/local/`.

## 5. Première installation

1. Ouvrir le dossier `deploy/local`.
2. Lancer `install.bat` (Windows) ou `./install.sh` (Linux). À la première exécution,
   un fichier `.env` est créé (et ouvert dans le Bloc-notes sous Windows) puis le script s'arrête.
3. Ouvrir `.env` avec le Bloc-notes et remplacer **toutes** les valeurs `CHANGEZ_MOI` :

   | Variable | Rôle |
   |---|---|
   | `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Accès à la base PostgreSQL locale, choisis par vous (ex. `postgres` / `postgres` / `postgres`). Le mot de passe est ensuite déplacé dans `secrets/db_password` et retiré du `.env` |
   | `SUPERADMIN_EMAIL` | Email du super admin DynSoft créé au premier démarrage |
   | `SUPERADMIN_PASSWORD` | Son mot de passe (8 caractères minimum) |
   | `APP_PORT` | Port d'accès (80 par défaut → `http://IP` sans préciser de port) |
   | `TWO_FACTOR_SMS` | Double authentification par SMS des admins : `1` = actif, `0` = désactivé (voir § Double authentification) |

   Le super admin n'est créé que si la base est vide (pas de compte super admin existant).
   La clé secrète des sessions (`JWT_SECRET_KEY`) n'est plus à saisir : elle est **générée automatiquement**
   (voir § Secrets et chiffrement).
4. Relancer `install.bat` / `./install.sh`. La première construction prend 5 à 15 minutes
   (téléchargement des images Docker : Internet nécessaire **une seule fois**).
5. Ouvrir `http://localhost` sur le PC serveur : la page de connexion s'affiche.

### Première installation ou mise à jour : détection et sécurité du `.env`

- `install.bat` / `install.sh` démarrent d'abord la base de données puis **vérifient dans la base**
  si une installation existe (table `local_settings`, ou pharmacie déjà importée). Ce n'est plus la
  présence d'un dossier ou d'un fichier qui décide : base joignable et installée → **mise à jour**,
  sinon → **première installation**.
- Une première installation exige `CLOUD_IMPORT_ON_START=1` ainsi que `TENANT_SCHEMA`, `CLOUD_SYNC_URL`,
  `CLOUD_SYNC_SLUG` et `CLOUD_SYNC_TOKEN`. Avant tout import, le serveur **vérifie sur le cloud** que le
  jeton est accepté, qu'il appartient bien à la pharmacie `CLOUD_SYNC_SLUG` et que `TENANT_SCHEMA`
  est le schéma de cette pharmacie ; sinon (ou si l'import échoue : Internet, pharmacie désactivée),
  **l'installation est abandonnée** : corrigez le `.env` et relancez.
- Une fois l'installation finalisée, tous les paramètres sensibles (clé JWT, jeton cloud, identifiants
  Orange SMS, 2FA, téléphone du super admin…) sont **enregistrés dans la base, chiffrés**, et **retirés du
  `.env`**, qui ne conserve que des valeurs non secrètes : `POSTGRES_USER`, `POSTGRES_DB`, `APP_PORT`,
  `UVICORN_WORKERS`, `TENANT_SCHEMA`, `GITHUB_REPO`. Aux démarrages suivants, le serveur lit ses paramètres en base.
- Lors d'une **mise à jour**, une clé absente du `.env` ou laissée vide **ne modifie pas** la valeur
  déjà enregistrée en base ; seules les clés renseignées (non vides) la remplacent.
- Pour **modifier un paramètre** plus tard (ex. activer la 2FA) : ajoutez la ligne dans `.env`
  (`TWO_FACTOR_SMS=1`), relancez `install.bat` / `./install.sh` : la valeur est enregistrée en base puis
  de nouveau retirée du fichier.

### Secrets et chiffrement (le `.env` ne contient plus aucun secret)

- À l'installation, `install.bat` / `install.sh` créent le dossier **`deploy/local/secrets/`** (droits
  restreints à l'utilisateur, SYSTEM et Administrateurs) avec deux fichiers, **jamais affichés** :
  - `db_password` : le mot de passe PostgreSQL que vous avez choisi dans le `.env` (ou l'assistant Windows),
    déplacé ici puis **effacé du `.env`** ; généré aléatoirement seulement s'il n'a pas été renseigné ;
  - `master_key` : clé maître de chiffrement, propre à ce PC.
  Docker les monte en *secrets* (`/run/secrets/...`) ; ils ne transitent ni par le `.env`, ni par les
  variables d'environnement.
- En base, les paramètres sensibles (`JWT_SECRET_KEY`, `CLOUD_SYNC_TOKEN`, identifiants Orange SMS,
  téléphone du super admin) sont **chiffrés** (AES, clé dérivée de `master_key`) : un export ou une copie
  de la base ne les révèle pas. Les codes OTP ne sont jamais stockés en clair (empreinte HMAC) et les
  jetons « appareil de confiance » sont signés, non stockés. Les anciennes installations sont chiffrées
  automatiquement à la première mise à jour.
- **Sauvegardez le dossier `secrets/`** avec vos sauvegardes : si `master_key` est perdu (disque changé,
  dossier supprimé), les paramètres chiffrés deviennent illisibles et le serveur refuse de démarrer ;
  la solution est alors une **réinstallation « Première installation »** (les données reviennent du cloud).
  Si `db_password` est perdu, la base locale n'est plus accessible : même réinstallation.

## 6. Créer la pharmacie

1. Se connecter avec le compte super admin défini dans `.env`.
2. Aller sur `/platform` → **Nouvelle pharmacie** : nom, slug, compte admin local.
3. L'admin local se connecte ensuite et crée ses employés, produits, fournisseurs…

Si vous migrez une pharmacie existante depuis le cloud, passez directement à la section 8.

## 7. Accès depuis les autres postes

1. Trouver l'adresse IP du PC serveur : `ipconfig` (Windows) ou `hostname -I` (Linux),
   par exemple `192.168.1.20`.
2. Fixer cette IP dans la box (réservation DHCP) pour qu'elle ne change pas.
3. Sur chaque caisse / tablette connectée au même Wi-Fi, ouvrir `http://192.168.1.20`.
4. Dans le navigateur, utiliser **Installer l'application** (bannière PWA) pour avoir une
   icône sur le bureau comme un logiciel classique.
5. Windows : si la page ne s'ouvre pas depuis les autres postes, autoriser Docker Desktop
   dans le pare-feu ou ouvrir le port 80 (réseau privé).

## 8. Récupérer la pharmacie depuis le cloud (cloud → local)

À faire une seule fois, avec Internet, depuis le PC serveur. Aucun accès direct à la base
cloud n'est nécessaire : seul le **jeton de synchronisation** de la pharmacie est utilisé.

1. Sur le cloud, le super-admin génère le jeton (`/platform` → nuage → **Générer le jeton**).
2. Dans `deploy/local/.env` : `TENANT_SCHEMA=t_<slug>`, `CLOUD_SYNC_URL`, `CLOUD_SYNC_SLUG`,
   `CLOUD_SYNC_TOKEN` et `CLOUD_IMPORT_ON_START=1` (obligatoire), puis `install.bat` / `./install.sh`.
3. Au premier démarrage, le backend importe la pharmacie : fiche, comptes des employés et toutes ses
   données (produits, ventes, dettes…). Les autres pharmacies ne sont pas copiées. En cas d'échec,
   l'installation est abandonnée.
4. Pour remplacer plus tard les données locales par celles du cloud : `importer-depuis-cloud.bat`.

Après l'import, les employés se connectent avec leurs mots de passe habituels.

## 9. Dédier le serveur à une seule pharmacie (`TENANT_SCHEMA`)

Par défaut, le serveur local se comporte comme le cloud : chaque utilisateur est routé vers
sa pharmacie (`public` pour la pharmacie historique, `t_<slug>` pour les autres).

Si ce PC ne sert **qu'une seule pharmacie**, indiquez son schéma dans `.env` :

```
TENANT_SCHEMA=t_noormin
```

Effets :
- toutes les connexions et toutes les opérations utilisent ce schéma, quel que soit le compte ;
- les comptes d'autres pharmacies présents dans une sauvegarde importée ne peuvent plus se connecter ;
- la création / suppression de pharmacies depuis `/platform` est bloquée sur ce serveur ;
- si le schéma n'existe pas encore, il est créé (vide) au démarrage.

Trouver le nom du schéma : `/platform` (colonne « Schéma ») ou `t_` + slug de la pharmacie ;
`public` pour la pharmacie historique. Après modification de `.env` : `docker compose up -d`.

Pour un **nouveau** serveur sans migration : laissez `TENANT_SCHEMA` vide, créez la pharmacie
depuis `/platform`, puis renseignez `TENANT_SCHEMA=t_<slug>` et relancez.

## 10. Sauvegardes (indispensable)

- `backup.bat` / `./backup.sh` crée `backups/dynpharma_AAAAMMJJ_HHMM.dump` (les 30 dernières
  sont conservées sous Linux).
- Copier régulièrement le dossier `backups/` sur une clé USB ou un disque externe.
- Restaurer : `restore.bat backups\fichier.dump` ou `./restore.sh backups/fichier.dump`.

Automatiser (Windows) : Planificateur de tâches → tâche quotidienne 20h → programme
`C:\DynPharma\deploy\local\backup.bat`.
Automatiser (Linux) : `crontab -e` puis `0 20 * * * /opt/dynpharma/deploy/local/backup.sh`.

## 11. Exploitation quotidienne

| Action | Commande (dans `deploy/local`) |
|---|---|
| Démarrer | `docker compose up -d` (automatique au démarrage du PC) |
| Arrêter | `docker compose down` |
| Voir les journaux | `docker compose logs -f backend` |
| Mettre à jour après un nouveau code | `install.bat` / `./install.sh` |
| État des services | `docker compose ps` |

Les données sont conservées dans le volume Docker `dynpharma_pgdata` : arrêter ou
reconstruire les conteneurs ne les efface pas. **Ne jamais** exécuter `docker compose down -v`
(le `-v` supprime les données).

**Mise à jour du code sans perte de données** : `backup` → remplacer le code → `install`.
Au démarrage, le backend applique automatiquement les migrations de base (Alembic) à
`public` **et à chaque schéma de pharmacie** : nouvelles tables, nouvelles colonnes, etc.
Le journal affiche `Migrations BD : {... 'upgraded' ...}`. Aucune opération manuelle.

## 12. Dépannage

| Symptôme | Cause probable / solution |
|---|---|
| `install` échoue immédiatement | Docker Desktop n'est pas lancé |
| Backend : `exec ./docker-entrypoint.sh: no such file or directory` | Fins de ligne Windows dans le script : relancer `install` avec la version à jour du code (le Dockerfile corrige le fichier au build) |
| Page blanche ou « Network Error » | Backend pas encore prêt : attendre 1 min, `docker compose logs backend` |
| Accès impossible depuis une caisse | Mauvaise IP, Wi-Fi différent, ou pare-feu Windows (port 80) |
| « Mot de passe incorrect » après migration | Vérifier que l'import s'est terminé (`docker compose logs backend`) |
| Disque plein | Supprimer les anciens fichiers dans `backups/` |
| Port 80 déjà utilisé | Changer `APP_PORT=8080` dans `.env` puis relancer `install` ; accès via `http://IP:8080` |

## 13. Synchronisation automatique vers le cloud DynSoft

Chaque pharmacie peut remonter **tout son schéma** (`t_<slug>` : ventes, stocks, clients,
dettes…) vers le cloud DynSoft, **chaque nuit, dès qu'Internet est disponible**. Le schéma
`public` du cloud (pharmacies, comptes) n'est jamais modifié.

Principe : local → cloud uniquement. Le serveur de la pharmacie fait foi ; la copie cloud
sert à DynSoft (statistiques, consultation) et passe en **consultation seule**.

1. Sur le cloud, le super-admin ouvre `/platform`, clique sur l'icône nuage de la pharmacie
   puis **Générer le jeton** : un bloc de 4 lignes s'affiche (à copier immédiatement).
2. Sur le serveur local, coller ces lignes dans `deploy/local/.env` :
   ```
   CLOUD_SYNC_URL=https://adresse-du-cloud
   CLOUD_SYNC_SLUG=noormin
   CLOUD_SYNC_TOKEN=le-jeton
   CLOUD_SYNC_HOUR=2
   ```
3. Relancer : `docker compose up -d`.
4. Vérifier dans **Paramètres** (admin) : la carte « Synchronisation vers DynSoft cloud »
   affiche la dernière réussite ; le bouton **Synchroniser maintenant** force un envoi.

Fonctionnement : première synchronisation complète, puis chaque nuit seulement ce qui a
changé ; une copie complète est refaite toutes les semaines (rattrapage des suppressions).
Si Internet est absent à l'heure prévue, une nouvelle tentative a lieu toutes les 15 minutes.
Le super-admin voit sur `/platform` la date de dernière réception de chaque pharmacie.
Pour revenir à un fonctionnement 100 % cloud : `/platform` → nuage → **Désactiver la synchro**.

### Désactivation décidée sur le cloud

Si DynSoft désactive la pharmacie sur le cloud (`/platform`, ex. mensualités impayées), le serveur local
l'apprend à sa prochaine vérification (toutes les heures, Internet nécessaire) : les connexions des
employés sont alors refusées en local aussi (« Cette pharmacie est désactivée. Contactez DynSoft. »).
La réactivation sur le cloud rétablit le serveur local à la vérification suivante.

## Import initial depuis le cloud (pharmacie déjà créée en ligne)

Quand la pharmacie existe déjà sur le cloud (produits, utilisateurs, règles…), le serveur local
peut en récupérer une copie **avec le seul jeton de synchronisation** (aucun accès direct à la
base cloud n'est nécessaire). Seuls le schéma `t_<slug>` de la pharmacie, sa fiche et l'annuaire
de ses comptes sont copiés — jamais les autres pharmacies du schéma `public`.

- Automatique : `CLOUD_IMPORT_ON_START=1` dans `.env` → au démarrage, si le schéma local est vide,
  le backend importe la pharmacie (c'est ce que fait l'installateur Windows `.exe`).
- Manuel / remplacement : `importer-depuis-cloud.bat` (les données locales sont remplacées).

## Installateur Windows (.exe)

`deploy/windows/` contient un script Inno Setup qui produit `Setup-DynSoftPharma-<version>.exe`
(assistant : pharmacie, super-admin, jeton cloud, port ; génération du `.env` ; `docker compose up`
; import cloud ; raccourcis ; mise à jour et désinstallation). Il est compilé automatiquement par
GitHub Actions à chaque tag `v*` (voir `deploy/windows/README.md`). Docker Desktop reste le seul prérequis.

## Double authentification par SMS (2FA)

La connexion des **administrateurs** (et du super admin) peut exiger un code à 6 chiffres envoyé par SMS
après le mot de passe. Elle se règle dans `deploy/local/.env` :

| Variable | Valeur |
|---|---|
| `TWO_FACTOR_SMS` | `1` = actif, `0` = désactivé (défaut) |
| `TWO_FACTOR_SMS_PROVIDER` | `orange` (Orange SMS Guinée, défaut) ou `console` (le code est écrit dans les journaux du serveur — tests uniquement) |
| `ORANGE_SMS_CLIENT_ID` / `ORANGE_SMS_CLIENT_SECRET` | Identifiants de l'application Orange SMS — **préremplis avec le compte DynSoft** |
| `ORANGE_SMS_SENDER` | Expéditeur autorisé Orange — **prérempli** |
| `SUPER_ADMIN_PHONE` | Numéro du super admin local (`+224…`), sinon il se connecte sans 2FA |

Chaque administrateur doit avoir un **numéro de téléphone** renseigné dans *Gestion des utilisateurs* ;
sans numéro, il se connecte sans second facteur. Les valeurs sont enregistrées en base à l'installation (puis retirées du `.env`) ; pour changer un réglage,
remettez la ligne dans `.env` et relancez `install.bat` / `./install.sh`.
Sur l'écran du code, la case « Se souvenir de cet appareil 30 jours » évite de ressaisir le code sur ce poste.
