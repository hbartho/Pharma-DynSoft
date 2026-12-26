# Installateur Windows (.exe) — DynPharma - DynShop, serveur local (pharmacie ou boutique)

Produit `Setup-DynPharma-DynShop-<version>.exe` qui installe de bout en bout le serveur local d'une pharmacie
(Docker Desktop doit être installé au préalable ; PostgreSQL tourne **dans** Docker, inutile de l'installer).

## Ce que fait l'installateur
1. Vérifie Docker Desktop (lien de téléchargement si absent).
2. Demande **toutes les valeurs du `.env`** sur 4 pages (réseau et base, commerce et cloud, comptes et sécurité, SMS),
   à chaque lancement. `TENANT_SCHEMA`, `CLOUD_SYNC_SLUG` et `CLOUD_SYNC_TOKEN` sont **obligatoires** et vérifiés sur le cloud ;
   les autres cases laissées vides conservent la valeur existante en base. La page « Réseau » demande aussi l'heure de la première
   synchro (`CLOUD_SYNC_HOUR`) et le nombre de synchros par jour (`CLOUD_SYNC_NUM`). Le `.env` est écrit dans `deploy\local`.
3. Copie le code dans `C:\DynSoftPharma`, le mot de passe de la base et la clé de chiffrement sont générés dans Docker (volume `dynpharma_secrets`), lance
   `docker compose build` puis `docker compose up -d --force-recreate --remove-orphans` (ancien conteneur sur le port arrêté, version servie vérifiée). Le jeton est vérifié sur le cloud avant tout démarrage
   (valeur manquante ou refusée, cloud injoignable : l'installation s'arrête avec une fenêtre d'erreur et l'ancienne version reste en service ;
   l'assistant web est en veille). Avec `CLOUD_IMPORT_ON_START=1` et une base vide, le commerce est importé ; les accès super admin
   du cloud ne sont jamais copiés. Les autres commerces présents en base locale sont supprimés.
4. Une fois installé : les valeurs sensibles sont chiffrées en base puis **effacées du `.env`**.
5. Fin d'installation : **récapitulatif** des valeurs enregistrées (secrets jamais affichés : « saisi » / « inchangé »),
   aussi enregistré dans `C:\DynSoftPharma\recapitulatif-installation.txt`.
6. La page de connexion affiche « Version X · installée le … » pour vérifier la mise à jour.
7. Raccourcis : Ouvrir, Démarrer, Arrêter, Sauvegarder, Copier les sauvegardes, Activer HTTPS, Importer depuis le cloud, Journal, Guide PDF.
8. Désinstallation : arrêt des conteneurs, question « supprimer aussi la base ? ».

## Produire le .exe
- **Automatique (GitHub Actions)** : pousser un tag `v1.2.0` (ou lancer manuellement le workflow « Installateur Windows »).
  Le fichier est publié dans la *Release* du tag et en artefact du workflow.
- **Manuel** : installer [Inno Setup 6](https://jrsoftware.org/isdl.php), placer un `dynsoft.ico` ici, puis
  `"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.2.0 deploy\windows\DynSoftPharma.iss`.

## Prérequis côté cloud (une fois par pharmacie, super-admin DynSoft)
- `/platform` → pharmacie → **Générer un jeton de synchronisation** (active le mode miroir) → donner le jeton à l'installateur.
