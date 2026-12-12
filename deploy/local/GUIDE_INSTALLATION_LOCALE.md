# DynPharma – Guide d'installation locale (sans Internet)

Ce guide explique comment installer DynPharma sur un PC de la pharmacie afin que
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

## 5. Première installation (aucun fichier `.env`)

1. Ouvrir le dossier `deploy/local` et lancer `install.bat` (Windows) ou `./install.sh` (Linux).
   Le script ne pose **aucune question** et n'écrit **aucun paramètre dans un fichier** : il génère les deux
   secrets (`secrets/db_password`, `secrets/master_key`), construit les images Docker (5 à 15 minutes la première fois,
   Internet nécessaire) et démarre le serveur.
2. Ouvrir `http://localhost` sur le PC serveur : l'**assistant d'installation** s'affiche (Windows : le navigateur s'ouvre seul).
3. Saisir :

   | Champ | Rôle |
   |---|---|
   | Adresse du cloud | Pré-remplie (plateforme DynPharma en ligne) |
   | Identifiant de la pharmacie | Le *slug* attribué par DynSoft (ex. `noormin`) |
   | Jeton de synchronisation | Généré par DynSoft dans `/platform` → pharmacie → jeton (affiché une seule fois) |

4. **Vérifier sur le cloud** : le serveur contrôle que le jeton est accepté, qu'il appartient bien à cette pharmacie et
   récupère son nom et sa base dédiée (`t_<slug>`). En cas d'erreur (jeton refusé, pharmacie inconnue ou désactivée,
   pas d'Internet) le message est explicite et rien n'est enregistré.
5. **Installer la pharmacie** : les paramètres sont enregistrés **chiffrés dans la base locale**, les produits, stocks,
   ventes, clients et comptes sont importés depuis le cloud (journal visible à l'écran), puis le serveur redémarre
   automatiquement sur la pharmacie. La page de connexion apparaît : les employés utilisent leurs identifiants du cloud.

Valeurs fixes (non sensibles) : utilisateur et base PostgreSQL `dynpharma`, port `80`, 2 processus backend.
L'installateur Windows (et `install.bat` / `install.sh`) demande d'abord l'**identifiant du commerce** (`CLOUD_SYNC_SLUG`, ex. `test`),
le **nom de la base** (`TENANT_SCHEMA`, ex. `t_test`, toujours saisi à la main), le **jeton**, l'heure de remontée et les options.
Ces valeurs pré-remplissent l'assistant web (fichier protégé `prefill/setup.env`, supprimé après l'installation) ; on peut les y corriger.
L'assistant demande aussi, avant l'import : **heure de remontée cloud** (défaut 4 h), **import automatique au démarrage**
(défaut non) et **double authentification SMS** (défaut non). Le fournisseur SMS (Orange) et ses identifiants sont fournis
automatiquement par le cloud DynSoft (rien à saisir) et enregistrés chiffrés.
Ces réglages, le nombre de processus et les identifiants Orange restent modifiables ensuite dans
**Paramètres → Serveur local** (admin). Seul le port HTTP, qui dépend de Docker, peut être changé via un `.env` facultatif
ne contenant que `APP_PORT=8080` (jamais de secret).

### Première installation ou mise à jour : détection par la base

- `install.bat` / `install.sh` démarrent la base puis **vérifient dans la base** si une installation existe
  (`local_settings.INSTALLED_AT`). Base installée → **mise à jour** (images reconstruites, migrations, données et
  paramètres conservés, aucune question) ; sinon → le serveur démarre en **mode assistant** jusqu'à la fin de l'installation.
- Installation antérieure configurée par `.env` : le script récupère `TENANT_SCHEMA` / `UVICORN_WORKERS` dans la base
  et **réduit ou supprime** le `.env` (il ne garde, s'ils diffèrent des valeurs fixes, que `POSTGRES_USER`, `POSTGRES_DB`, `APP_PORT`).

### Secrets et chiffrement

- `deploy/local/secrets/` (droits restreints) contient deux fichiers **générés**, jamais affichés : `db_password`
  (mot de passe PostgreSQL) et `master_key` (clé maître de chiffrement propre à ce PC). Docker les monte en *secrets*
  (`/run/secrets/...`) ; ils ne transitent ni par un fichier de configuration, ni par les variables d'environnement.
- En base, les paramètres sensibles (clé des sessions `JWT_SECRET_KEY`, `CLOUD_SYNC_TOKEN`, identifiants Orange SMS,
  téléphone du super admin) sont **chiffrés** (AES, clé dérivée de `master_key`) : un export ou une copie de la base
  ne les révèle pas. Les codes OTP ne sont jamais stockés en clair et les jetons « appareil de confiance » sont signés.
- **Sauvegardez le dossier `secrets/`** avec vos sauvegardes : si `master_key` est perdu, les paramètres chiffrés
  deviennent illisibles → réinstallation (les données reviennent du cloud). Si `db_password` est perdu, la base locale
  n'est plus accessible : même réinstallation.

## 6. Créer la pharmacie

La pharmacie est **créée sur le cloud** par DynSoft (`/platform` → **Nouvelle pharmacie** : nom, slug, compte admin),
qui génère ensuite son jeton de synchronisation. Le serveur local la reçoit via l'assistant (section 5) ;
l'admin local se connecte ensuite et crée ses employés, produits, fournisseurs…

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
2. Sur le serveur local, après `install.bat` / `./install.sh`, saisir l'identifiant et le jeton dans l'assistant web.
3. Le backend importe la pharmacie : fiche, comptes des employés et toutes ses données (produits, ventes,
   dettes…). Les autres pharmacies ne sont pas copiées. En cas d'échec, l'assistant l'indique et peut être relancé.
4. Pour remplacer plus tard les données locales par celles du cloud : `importer-depuis-cloud.bat`.

Après l'import, les employés se connectent avec leurs mots de passe habituels.

## 9. Serveur dédié à une seule pharmacie

Un serveur local est **toujours dédié à la pharmacie choisie dans l'assistant** : son schéma (`t_<slug>`) est
renvoyé par le cloud lors de la vérification du jeton et mémorisé en base (`TENANT_SCHEMA`) — plus rien à saisir.
Effets : toutes les connexions utilisent ce schéma, les comptes d'autres pharmacies ne peuvent pas se connecter,
la création / suppression de pharmacies depuis `/platform` est bloquée. Pour changer de pharmacie : désinstaller
(suppression de la base) puis réinstaller.

## 10. Sauvegardes (indispensable)

- **Automatique** : le serveur sauvegarde lui-même toute la base chaque nuit (3h par défaut) dans
  `deploy/local/backups/dynpharma_AAAAMMJJ_HHMM.dump` et supprime les fichiers de plus de **30 jours**.
  Dans **Paramètres → Serveur local** (admin) : dernière sauvegarde, prochaine, erreurs éventuelles,
  bouton **Sauvegarder maintenant** et réglage de l'heure. Si le PC était éteint à l'heure prévue,
  la sauvegarde part dès le démarrage suivant.
- Manuel : `backup.bat` / `./backup.sh` crée le même type de fichier.
- Copier régulièrement le dossier `backups/` **et** le dossier `secrets/` sur une clé USB ou un disque externe
  (une sauvegarde sans `secrets/master_key` oblige à ressaisir la liaison cloud à la restauration).
- Restaurer : `restore.bat backups\fichier.dump` ou `./restore.sh backups/fichier.dump`.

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
| Port 80 déjà utilisé | Créer `deploy/local/.env` avec la seule ligne `APP_PORT=8080` puis relancer `install` ; accès via `http://IP:8080` |

## 13. Synchronisation automatique vers le cloud DynSoft

Chaque pharmacie peut remonter **tout son schéma** (`t_<slug>` : ventes, stocks, clients,
dettes…) vers le cloud DynSoft, **chaque nuit, dès qu'Internet est disponible**. Le schéma
`public` du cloud (pharmacies, comptes) n'est jamais modifié.

Principe : local → cloud uniquement. Le serveur de la pharmacie fait foi ; la copie cloud
sert à DynSoft (statistiques, consultation) et passe en **consultation seule**.

1. Sur le cloud, le super-admin ouvre `/platform`, clique sur l'icône nuage de la pharmacie
   puis **Générer le jeton** : un bloc de 4 lignes s'affiche (à copier immédiatement).
2. Sur le serveur local, ces informations sont celles saisies dans l'assistant d'installation : la remontée nocturne
   est active dès la fin de l'installation (heure réglable dans **Paramètres → Serveur local**).
3. Vérifier dans **Paramètres** (admin) : la carte « Synchronisation vers DynSoft cloud »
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

- Automatique : réalisé par l'assistant d'installation (première installation) ; au démarrage, si le schéma local est vide,
  le backend importe la pharmacie (c'est ce que fait l'installateur Windows `.exe`).
- Manuel / remplacement : `importer-depuis-cloud.bat` (les données locales sont remplacées).

## Installateur Windows (.exe)

`deploy/windows/` contient un script Inno Setup qui produit `Setup-DynSoftPharma-<version>.exe`
(port ; génération des secrets ; `docker compose up` ; ouverture de l'assistant web pour la pharmacie et le jeton cloud ;
raccourcis ; mise à jour et désinstallation — aucun secret écrit dans un fichier). Il est compilé automatiquement par
GitHub Actions à chaque tag `v*` (voir `deploy/windows/README.md`). Docker Desktop reste le seul prérequis.

## Double authentification par SMS (2FA)

La connexion des **administrateurs** (et du super admin) peut exiger un code à 6 chiffres envoyé par SMS
après le mot de passe. Elle se règle dans **Paramètres → Serveur local** (admin) :

| Réglage | Valeur |
|---|---|
| Double authentification SMS | activée / désactivée (défaut) |
| Orange SMS — Client ID / Client secret | Identifiants de l'application Orange SMS (fournis par DynSoft), **chiffrés en base**, jamais réaffichés |
| Expéditeur SMS Orange | Expéditeur autorisé Orange (`tel:+224…`) |
| Téléphone super-admin | Numéro du super admin local (`+224…`), sinon il se connecte sans 2FA |

Chaque administrateur doit avoir un **numéro de téléphone** renseigné dans *Gestion des utilisateurs* ;
sans numéro, il se connecte sans second facteur. Les réglages sont appliqués au prochain redémarrage du serveur
(`demarrer.bat` ou `docker compose restart backend`).
Sur l'écran du code, la case « Se souvenir de cet appareil 30 jours » évite de ressaisir le code sur ce poste.
