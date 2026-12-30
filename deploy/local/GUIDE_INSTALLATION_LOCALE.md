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
│   └─ frontend  Interface web + proxy (ports 80, 443)        │
└───────────────────────────┬─────────────────────────────────┘
                            │ Wi-Fi / câble local
        ┌───────────┬───────┴───────┬───────────┐
     Caisse 1    Caisse 2       Bureau       Tablette
   https://nom-du-pc        (même adresse sur tous les postes)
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

## 5. Installation et mise à jour (fichier `.env`)

Tous les paramètres sont dans `deploy/local/.env`. **Windows** : l'installateur `.exe` les demande (4 pages) et écrit
le `.env`. **Manuel** : `install.bat` / `./install.sh` crée `.env` depuis `env.example.txt` au premier lancement ;
complétez-le puis relancez le script.

| Valeur | Défaut | Rôle |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_DB` | `postgres` | Base PostgreSQL locale (ne pas changer après la 1re installation) |
| `APP_PORT` | `80` | Port d'accès (`http://localhost`) |
| `HTTPS_PORT`, `LAN_HOSTS` | remplis par l'installation | Port HTTPS (443, ou 8443 si 443 est occupé), nom et adresses IP du PC couverts par le certificat |
| `FORCER_HTTPS` | `0` | `1` = les autres postes sont renvoyés vers https (voir partie 7) |
| `UVICORN_WORKERS` | `2` | Processus serveur (1 à 8) |
| `GITHUB_REPO`, `POSTGRES_HOST`, `POSTGRES_PORT` | `hbartho/Pharma-DynSoft`, `localhost`, `5432` | Écrits par défaut (dans Docker, la base est toujours le conteneur `db`) |
| `TWO_FACTOR_SMS_PROVIDER` | `orange` | Fournisseur SMS |
| `ORANGE_SMS_CLIENT_ID` / `_SECRET` | — | Identifiants Orange SMS (à saisir ; aucun identifiant par défaut) |
| `ORANGE_SMS_SENDER` | `tel:+2240000` | Expéditeur SMS |
| `JWT_SECRET_KEY` | générée si vide | Clé des sessions |
| `SUPERADMIN_EMAIL` / `SUPERADMIN_PASSWORD` | — | Super admin local (mot de passe 8 caractères min.). Les accès super admin du cloud ne sont **jamais** copiés en local |
| `TENANT_SCHEMA` | — | Nom de la base du commerce (ex. `t_test`) |
| `CLOUD_SYNC_URL` | `https://dynpharmagn.com` | Adresse du cloud |
| `CLOUD_SYNC_SLUG` / `CLOUD_SYNC_TOKEN` | — | Identifiant du commerce et jeton (DynSoft `/platform` → commerce → jeton) |
| `CLOUD_SYNC_HOUR` | `4` | Heure de la première remontée vers le cloud |
| `CLOUD_SYNC_NUM` | `1` | Nombre de remontées par jour (1 à 24), réparties sur 24 h à partir de `CLOUD_SYNC_HOUR` (ex. 4 → 4h, 10h, 16h, 22h) |
| `CLOUD_IMPORT_ON_START` | `1` | **Première installation : doit valoir `1`**, sinon l'installation s'arrête (le commerce est importé depuis le cloud). Mise à jour : `1` = import seulement si la base locale du commerce est vide ; `0` = aucun import |
| `TWO_FACTOR_SMS` | `0` | `1` = double authentification par SMS |
| `SUPER_ADMIN_PHONE` | — | Téléphone du super admin pour la 2FA (`+224…`) |

**Contrôle avant installation** (à chaque lancement du `.exe`, de `install.bat` ou de `./install.sh`) : le commerce est
vérifié sur le cloud avec les valeurs du `.env` ou saisies dans l'installateur (`TENANT_SCHEMA`, `CLOUD_SYNC_SLUG`,
`CLOUD_SYNC_TOKEN`). **Jeton vide ou refusé, commerce non reconnu ou cloud injoignable : l'installation s'arrête** et rien
n'est modifié. Ces trois valeurs sont donc à renseigner à chaque installation (le jeton est effacé du `.env` après succès).

**Première installation** : après ce contrôle, le serveur importe le commerce dans `TENANT_SCHEMA` puis démarre (5 à 20 minutes).

**Commerce seul** : après un import depuis le cloud, et à chaque installation confirmée par le cloud, le serveur local ne
garde que son propre commerce (les autres commerces, leurs comptes et leurs bases sont supprimés). Un simple redémarrage du
PC ne contacte pas le cloud et ne supprime rien.

**Réinstallation sur un PC déjà installé** (relancer le `.exe` ou le script) : une fois le jeton validé par le cloud, **toutes les
valeurs non vides du `.env` remplacent celles de la base** ; une case / valeur vide conserve la valeur existante. Le mot de passe du
super admin est remplacé s'il est saisi avec son email. Avec `CLOUD_IMPORT_ON_START=1`, l'import n'a lieu que si la base du commerce
est vide ; pour remplacer des données existantes, utiliser `importer-depuis-cloud.bat`.

**Simple redémarrage du PC** : le cloud n'est pas contacté et le `.env` ne remplace rien ; les réglages faits dans
**Paramètres → Serveur local** sont conservés.

**Fin de l'installateur** : une page **Récapitulatif** liste les valeurs enregistrées (port, base, commerce, cloud, heure,
options, super admin, SMS). Les secrets n'y apparaissent jamais (« saisi » / « inchangé »). Copie dans
`recapitulatif-installation.txt` (dossier d'installation).

**Après une installation réussie**, les valeurs sensibles (`JWT_SECRET_KEY`, `SUPERADMIN_PASSWORD`, `CLOUD_SYNC_TOKEN`,
`ORANGE_SMS_CLIENT_ID`, `ORANGE_SMS_CLIENT_SECRET`, `SUPER_ADMIN_PHONE`) sont **chiffrées en base puis effacées du `.env`**.
Les réglages restent modifiables dans **Paramètres → onglet Serveur local** (visible par l'admin, modifiable uniquement par le super admin, bouton **Paramètres** de sa page) : processus serveur, heure et nombre de
synchros par jour, heure de sauvegarde, double authentification SMS, et le bloc **Commerce relié et jeton cloud** (base du commerce,
identifiant, adresse du cloud, jeton). Ce bloc est vérifié sur le cloud avant enregistrement ; un jeton laissé vide garde celui déjà
enregistré ; changer de commerce déclenche son import au redémarrage et supprime l'ancien du serveur.

### Secrets et chiffrement

- Le mot de passe PostgreSQL et la clé maître de chiffrement sont **générés au premier démarrage dans Docker**
  (volume `dynpharma_secrets`, service `secrets-init`) : aucun fichier sur le disque local, rien à copier.
  Une ancienne installation avec un dossier `secrets\` est reprise automatiquement dans le volume, puis le dossier est supprimé.
- En base, les paramètres sensibles (`JWT_SECRET_KEY`, `CLOUD_SYNC_TOKEN`, identifiants Orange SMS, téléphone du super admin)
  sont **chiffrés** avec cette clé. Les codes OTP ne sont jamais stockés en clair.
- **Attention** : la clé disparaît si Docker est réinitialisé (Docker Desktop → *Troubleshoot* → *Reset to factory defaults*
  ou *Clean / Purge data*, désinstallation de Docker Desktop, réinstallation de Windows / WSL, `docker volume prune`,
  `docker compose down -v`, désinstallation avec « supprimer la base »). La base locale disparaît alors en même temps :
  réinstallez avec l'installateur (jeton du commerce) ; les données reviennent du cloud (dernière synchronisation).
  Une sauvegarde **chiffrée** (`.dump.enc`) restaurée sur une nouvelle installation rend aussi ces paramètres, grâce à la clé de
  récupération. Avec une sauvegarde en clair (`.dump`), ou faite avant cette version, ils sont à ressaisir (jeton, SMS…).
- **Clé changée, base conservée** (journal : « Paramètre … illisible ») : relancer l'installation avec `CLOUD_SYNC_TOKEN` renseigné,
  ou ressaisir le jeton dans **Paramètres → Serveur local**. Il est rechiffré avec la clé actuelle. La clé des sessions est recréée
  automatiquement (les utilisateurs se reconnectent une fois) ; les identifiants SMS sont à ressaisir de la même façon.
  Le jeton ne peut pas être relu sur le cloud : s'il est perdu, en générer un nouveau (`/platform` → nuage), ce qui annule l'ancien.

> **Règle d'installation** : si le jeton du `.env` (ou de l'installateur) est validé par le cloud, **toutes les valeurs non vides du `.env`
> remplacent celles de la base** ; une valeur vide conserve celle de la base. Jeton vide ou refusé, cloud injoignable : l'installation s'arrête.
> L'assistant d'installation dans le navigateur est **en veille** (réactivable avec `SETUP_ASSISTANT=1`).

## 6. Créer la pharmacie

La pharmacie est **créée sur le cloud** par DynSoft (`/platform` → **Nouvelle pharmacie** : nom, slug, compte admin),
qui génère ensuite son jeton de synchronisation. Le serveur local la reçoit à l'installation (section 5) ;
l'admin local se connecte ensuite et crée ses employés, produits, fournisseurs…

## 7. Accès depuis les autres postes

L'installation crée un certificat propre à ce serveur : les postes se connectent en **https**, les mots de passe ne circulent plus
en clair et le mode hors ligne fonctionne aussi sur les caisses secondaires.

1. Sur le PC serveur, l'installation prépare le dossier `deploy/local/certificat` (certificat, script et `adresses.txt`).
   Sur un serveur déjà installé : lancer `activer-https.bat` (ou `./activer-https.sh`).
2. Copier ce dossier sur une clé USB. Sur chaque caisse, lancer **`installer-certificat.bat`** (une seule fois), puis rouvrir le navigateur.
   Sur le PC serveur, le même script se lance aussi depuis `deploy/local`.
   Tablette Android : ouvrir `DynPharma-certificat.crt` depuis *Paramètres → Sécurité → Installer un certificat → Certificat CA*.
3. Ouvrir l'adresse indiquée dans `adresses.txt`, de préférence avec le nom du PC (`https://nom-du-pc`) : elle ne dépend pas de l'adresse IP.
   Avant de quitter l'ancienne adresse `http`, vérifier sur ce poste qu'il ne reste **aucune vente en attente de synchronisation**.
4. Quand tous les postes sont équipés, lancer `activer-https.bat obligatoire` : l'ancienne adresse `http` renvoie alors vers https.
   `activer-https.bat facultatif` revient en arrière. Sur le PC serveur, `http://localhost` reste utilisable.
5. Si l'adresse IP change, le certificat est refait au démarrage par `demarrer.bat` ; rien à refaire sur les postes.
   Si le **nom du PC** change, réinstaller le certificat sur les postes. Il est renouvelé tout seul avant son expiration.

Le certificat ne vaut que pour ce serveur et les adresses du réseau local. Sa clé reste dans Docker (volume `dynpharma_certs-ca`).

6. Dans le navigateur, utiliser **Installer l'application** (bannière PWA) pour avoir une
   icône sur le bureau comme un logiciel classique.
7. Windows : si la page ne s'ouvre pas depuis les autres postes, autoriser Docker Desktop
   dans le pare-feu ou ouvrir les ports 80 et 443 (réseau privé).

## 8. Récupérer la pharmacie depuis le cloud (cloud → local)

À faire une seule fois, avec Internet, depuis le PC serveur. Aucun accès direct à la base
cloud n'est nécessaire : seul le **jeton de synchronisation** de la pharmacie est utilisé.

1. Sur le cloud, le super-admin génère le jeton (`/platform` → nuage → **Générer le jeton**).
2. Sur le serveur local, renseigner `TENANT_SCHEMA`, `CLOUD_SYNC_SLUG`, `CLOUD_SYNC_TOKEN` et `CLOUD_IMPORT_ON_START=1` dans le `.env`
   (ou dans l'installateur `.exe`), puis lancer l'installation.
3. Le backend importe la pharmacie : fiche, comptes des employés et toutes ses données (produits, ventes,
   dettes…). Les autres pharmacies et les accès super admin du cloud ne sont pas copiés. En cas d'échec, l'installation s'arrête avec un message et peut être relancée.
4. Pour remplacer plus tard les données locales par celles du cloud : `importer-depuis-cloud.bat`.

Après l'import, les employés se connectent avec leurs mots de passe habituels.

## 9. Serveur dédié à une seule pharmacie

Un serveur local est **toujours dédié à la pharmacie choisie à l'installation** : son schéma (`TENANT_SCHEMA`, ex. `t_noormin`)
doit correspondre à celui que le cloud renvoie pour le jeton, puis il est mémorisé en base.
Effets : toutes les connexions utilisent ce schéma, les comptes d'autres pharmacies ne peuvent pas se connecter,
la création / suppression de pharmacies depuis `/platform` est bloquée. Les autres commerces éventuellement présents en base
sont supprimés à l'installation et après un import. Pour changer de pharmacie : **Paramètres → Serveur local → Commerce relié et
jeton cloud** (ou réinstaller avec les nouvelles valeurs).

## 10. Sauvegardes (indispensable)

- **Automatique** : le serveur sauvegarde lui-même toute la base chaque nuit (3h par défaut) dans
  `deploy/local/backups` (`dynpharma_AAAAMMJJ_HHMM.dump`, ou `.dump.enc` si elle est chiffrée) et supprime les fichiers de plus de **30 jours**.
  Dans **Paramètres → Serveur local** (super admin pour modifier ou lancer) : dernière sauvegarde, prochaine, erreurs éventuelles,
  bouton **Sauvegarder maintenant** et réglage de l'heure. Si le PC était éteint à l'heure prévue,
  la sauvegarde part dès le démarrage suivant.
- Manuel : `backup.bat` / `./backup.sh` crée le même type de fichier.
- **Chiffrement** : dans **Paramètres → Serveur local**, le super admin clique sur **Activer le chiffrement**, note la **clé de
  récupération** et en recopie la fin. Toutes les sauvegardes suivantes sont chiffrées. Gardez cette clé **hors du PC** : elle seule
  permet de les rouvrir sur un autre PC. Tant qu'elle n'est pas notée, les sauvegardes restent en clair, comme avant.
  Les fichiers `.dump` déjà présents ne sont pas chiffrés ; ils disparaissent au bout de 30 jours.
- **Second support** : brancher une clé USB ou un disque externe, puis lancer `copier-sauvegardes.bat` et indiquer le dossier. Les
  sauvegardes chiffrées y sont copiées chaque jour à 13 h quand la session Windows est ouverte (90 jours conservés). Le résultat
  s'affiche dans **Paramètres → Serveur local**, avec un bandeau d'alerte au bout de 3 jours sans copie. Linux / macOS : copier `backups/` par
  une tâche `cron`.
- Restaurer : `restore.bat backups\fichier` ou `./restore.sh backups/fichier` (`.dump` ou `.dump.enc`). Sur le même PC, rien à saisir ;
  sur un autre PC, la clé de récupération est demandée ; elle rend aussi le jeton cloud et les identifiants SMS.
  Le fichier est vérifié en entier, puis la base actuelle est sauvegardée dans `backups` (`…_avant-restauration`). La restauration se fait
  en une seule fois : à la première erreur, elle est annulée et les données précédentes restent en place.
  Une sauvegarde en clair (`.dump`), ou faite avant cette version, ne contient pas la clé des réglages : sur un autre PC, il faut
  ressaisir le jeton cloud et les identifiants SMS.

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

**Remplacement de l'ancienne version** : l'installation (`.exe` ou script) reconstruit toujours l'application, arrête un éventuel
ancien conteneur qui occupe le port (ses données restent), recrée les conteneurs puis vérifie que l'adresse affiche bien la version
qui vient d'être construite (`http://localhost:<port>/version.txt`). Si l'installation s'arrête avant (jeton refusé, cloud
injoignable, construction en échec), **l'ancienne version continue de fonctionner** et un message d'erreur l'indique.

**Vérifier la version installée** : la page de connexion affiche sous le formulaire « Version X · installée le JJ/MM/AAAA à HH:MM ».
Le numéro est celui du tag du `.exe` (1.0.0 avec `install.bat` / `install.sh`) ; la date change à chaque installation.
Aucun vidage du cache du navigateur n'est nécessaire après une mise à jour.
Sur les postes, la page se met à jour d'elle-même à la prochaine ouverture (plus besoin de vider le cache du navigateur).
Au démarrage, le backend applique automatiquement les migrations de base (Alembic) à
`public` **et à chaque schéma de pharmacie** : nouvelles tables, nouvelles colonnes, etc.
Le journal affiche `Migrations BD : {... 'upgraded' ...}`. Aucune opération manuelle.
Si cette mise à jour échoue, le serveur **s'arrête au lieu de travailler sur une base incomplète** : les postes affichent un bandeau rouge
et aucune vente n'est enregistrée sur le serveur. Les données restent en place ; voir le dépannage ci-dessous.

### Clôture de caisse

Le caissier compte **seulement les espèces**. L'attendu en espèces = fond de caisse + ventes et dettes réglées en espèces − retours
(remboursés en espèces). Orange Money, MTN Money, cartes et chèques ont chacun leur total attendu ; le montant relevé sur le téléphone ou
le terminal est facultatif. Un manque demande une explication. Les clôtures faites avant cette version gardent leur ancien total,
tous moyens confondus. Un administrateur peut vendre sans ouvrir de caisse ; s'il en a ouvert une, ses ventes y sont comptées. DynPharma n'est **pas relié** aux opérateurs : le caissier contrôle la réception avant de valider la vente.

### Règles de sécurité appliquées par le serveur

Ces règles sont contrôlées par le serveur (local et cloud), pas seulement par l'écran :

| Règle | Détail |
|---|---|
| Remises du personnel | Pharmacien / vendeur / caissier : 5 % du prix de vente au plus, une seule vente avec remise par jour et par employé. Prix de vente jamais inférieur au prix enregistré. L'administrateur n'est pas limité. |
| Ajustement de stock | Réservé à l'administrateur. Les autres comptes ne peuvent enregistrer qu'une entrée de stock. |
| Configuration Accès | Une page non cochée est fermée aussi côté serveur : ses données ne peuvent plus être lues ni modifiées par ce compte. Effet immédiat. |
| Compte désactivé ou rôle modifié | Effet immédiat : le rôle et l'état du compte sont relus à chaque requête. |
| Déconnexion | La session est fermée sur le serveur ; son jeton est refusé ensuite. |
| Mot de passe réinitialisé par l'administrateur | Les sessions ouvertes de l'employé sont fermées. Le mot de passe n'apparaît plus dans les journaux. |
| Changement de son propre mot de passe | Les autres appareils connectés avec ce compte sont déconnectés. 8 caractères minimum pour tout nouveau mot de passe ; les anciens restent acceptés. |
| Actions lancées depuis le cloud | La session, le compte, le rôle et les pages de l'administrateur sont revérifiés avant l'envoi au serveur local. |
| Fichiers importés | 2 Mo maximum (approvisionnements CSV / Excel, articles CSV, logo). |

Après une mise à jour qui apporte ces règles, les utilisateurs déjà connectés gardent leur session ; rien n'est à ressaisir.

## 12. Dépannage

| Symptôme | Cause probable / solution |
|---|---|
| `install` échoue immédiatement | Docker Desktop n'est pas lancé |
| Backend : `exec ./docker-entrypoint.sh: no such file or directory` | Fins de ligne Windows dans le script : relancer `install` avec la version à jour du code (le Dockerfile corrige le fichier au build) |
| Page blanche ou « Network Error » | Backend pas encore prêt : attendre 1 min, `docker compose logs backend` |
| Accès impossible depuis une caisse | Mauvaise IP, Wi-Fi différent, ou pare-feu Windows (ports 80 et 443) |
| « Mot de passe incorrect » après migration | Vérifier que l'import s'est terminé (`docker compose logs backend`) |
| Bandeau rouge « base de données non mise à jour » | `docker compose logs backend` donne la cause. Corriger, puis `docker compose restart backend`. Sinon revenir à l'ancien code et restaurer la dernière sauvegarde |
| Disque plein | Supprimer les anciens fichiers dans `backups/` |
| « Votre connexion n'est pas privée » sur un poste | Le certificat n'y est pas installé : lancer `installer-certificat.bat` sur ce poste, puis rouvrir le navigateur |
| Démarrage refusé, port 443 ou 8443 occupé | Mettre un autre `HTTPS_PORT` (ex. `9443`) dans `deploy/local/.env` puis relancer `activer-https.bat` |
| Administrateur bloqué : pas de téléphone pour le code SMS | Un autre administrateur l'ajoute dans *Utilisateurs*, ou sur le PC serveur : `docker compose exec backend python scripts/telephone_admin.py adresse@email 620000000` |
| Port 80 déjà utilisé | Mettre `APP_PORT=8080` dans `deploy/local/.env` (ou dans l'installateur) puis relancer ; accès via `http://IP:8080` |

## 13. Synchronisation automatique vers le cloud DynSoft

Chaque pharmacie peut remonter **tout son schéma** (`t_<slug>` : ventes, stocks, clients,
dettes…) vers le cloud DynSoft, **une ou plusieurs fois par jour, dès qu'Internet est disponible**. Le schéma
`public` du cloud (pharmacies, comptes) n'est jamais modifié.

Principe : local → cloud uniquement. Le serveur de la pharmacie fait foi ; la copie cloud
sert à DynSoft (statistiques, consultation) et passe en **consultation seule**.

1. Sur le cloud, le super-admin ouvre `/platform`, clique sur l'icône nuage de la pharmacie
   puis **Générer le jeton** : un bloc de 4 lignes s'affiche (à copier immédiatement).
2. Sur le serveur local, ces informations sont celles saisies à l'installation : la remontée est active dès la fin de
   l'installation. `CLOUD_SYNC_HOUR` fixe l'heure de la première remontée et `CLOUD_SYNC_NUM` le nombre de remontées par jour,
   réparties sur 24 h (ex. 4 à partir de 4h → 4h, 10h, 16h, 22h) ; les deux se règlent aussi dans **Paramètres → Serveur local**.
3. Vérifier dans **Paramètres → Serveur local** (super admin pour modifier ou lancer) : la carte « Synchronisation vers DynSoft cloud »
   affiche la dernière réussite ; le bouton **Synchroniser maintenant** force un envoi.

**Conditions d'installation.**

- *Première installation* (commerce absent de la base locale) : `CLOUD_IMPORT_ON_START` doit valoir `1`, et `CLOUD_SYNC_TOKEN` doit être
  validé par le cloud et correspondre au commerce installé (`CLOUD_SYNC_SLUG` + `TENANT_SCHEMA`).
- *Mise à jour* (commerce déjà présent) : `CLOUD_SYNC_TOKEN` doit être validé par le cloud et correspondre au commerce installé.

Dans les deux cas, toute condition non remplie arrête l'installation avant toute modification.

**Actions de l'administrateur depuis le cloud.** La copie cloud reste en consultation seule, sauf pour l'administrateur du commerce, qui peut
y créer, modifier et valider les approvisionnements, gérer les shifts, les horaires de travail et les prix. Ces actions ne sont pas
appliquées sur le cloud : elles sont transmises au serveur local (qui interroge le cloud en continu), exécutées sur place, puis les
données remontent aussitôt vers le cloud. Si le serveur local est éteint ou sans Internet, l'action reste **en attente** (message à
l'administrateur) et s'applique à son retour ; elle peut alors être refusée si la situation a changé entre-temps. La liste des opérations
(en attente, appliquées, refusées) et leur annulation sont dans **Paramètres → Informations générales** sur le cloud.

Fonctionnement : première synchronisation complète, puis à chaque créneau seulement ce qui a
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
de ses comptes sont copiés — jamais les autres pharmacies ni les accès super admin du schéma `public`.

- Automatique : avec `CLOUD_IMPORT_ON_START=1`, au démarrage, si le schéma local est vide, le backend importe la pharmacie.
  Avec `CLOUD_IMPORT_ON_START=0`, aucun import n'est fait.
- Manuel / remplacement : `importer-depuis-cloud.bat` (les données locales sont remplacées).

## Installateur Windows (.exe)

`deploy/windows/` contient un script Inno Setup qui produit `Setup-DynPharma-DynShop-<version>.exe`
(port ; génération des secrets ; `docker compose up` ; saisie du commerce et du jeton cloud, vérifiés sur le cloud ;
raccourcis ; désinstallation — aucun secret écrit dans un fichier). Il est compilé automatiquement par
GitHub Actions à chaque tag `v*` (voir `deploy/windows/README.md`). Docker Desktop reste le seul prérequis.

## Double authentification par SMS (2FA)

La connexion des **administrateurs** (et du super admin) peut exiger un code à 6 chiffres envoyé par SMS
après le mot de passe. Elle se règle dans **Paramètres → Serveur local** (super admin pour modifier ou lancer) :

| Réglage | Valeur |
|---|---|
| Double authentification SMS | activée / désactivée (défaut) |
| Orange SMS — Client ID / Client secret | Identifiants de l'application Orange SMS (fournis par DynSoft), **chiffrés en base**, jamais réaffichés |
| Expéditeur SMS Orange | Expéditeur autorisé Orange (`tel:+224…`) |
| Téléphone super-admin | Numéro du super admin local (`+224…`), **obligatoire** pour qu'il puisse se connecter quand la 2FA est activée |

Chaque administrateur doit avoir un **numéro de téléphone** renseigné dans *Gestion des utilisateurs* ;
sans numéro, **sa connexion est refusée** quand la 2FA est activée (dépannage : partie 12). Un code redemandé ne remet pas les essais
à zéro : 5 essais et 3 renvois par connexion, 10 codes faux par numéro sur 15 minutes. Les réglages sont appliqués au prochain redémarrage du serveur
(`demarrer.bat` ou `docker compose restart backend`).
Sur l'écran du code, la case « Se souvenir de cet appareil 30 jours » évite de ressaisir le code sur ce poste.
