# Installateur Windows (.exe) — DynPharma - DynShop, serveur local (pharmacie ou boutique)

Produit `Setup-DynPharma-DynShop-<version>.exe` qui installe de bout en bout le serveur local d'une pharmacie
(Docker Desktop doit être installé au préalable ; PostgreSQL tourne **dans** Docker, inutile de l'installer).

## Ce que fait l'installateur
1. Vérifie Docker Desktop (lien de téléchargement si absent).
2. Demande **toutes les valeurs du `.env`** sur 4 pages (réseau et base, commerce et cloud, comptes et sécurité, SMS),
   à l'installation **et** à la mise à jour. 1re installation : valeurs par défaut pré-remplies. Mise à jour : cases vides
   = valeur existante conservée (en base). Le `.env` est écrit dans `deploy\local`.
3. Copie le code dans `C:\DynSoftPharma`, le mot de passe de la base et la clé de chiffrement sont générés dans Docker (volume `dynpharma_secrets`), lance
   `docker compose build` puis `docker compose up -d --force-recreate --remove-orphans` (ancien conteneur sur le port arrêté, version servie vérifiée). 1re installation : vérification du jeton sur le cloud puis import du commerce
   (valeur manquante ou refusée : l'installation s'arrête ; l'assistant web est en veille).
4. Une fois installé : les valeurs sensibles sont chiffrées en base puis **effacées du `.env`**.
5. Fin d'installation : **récapitulatif** des valeurs enregistrées (secrets jamais affichés : « saisi » / « inchangé »),
   aussi enregistré dans `C:\DynSoftPharma\recapitulatif-installation.txt`.
6. Raccourcis : Ouvrir, Démarrer, Arrêter, Sauvegarder, Importer depuis le cloud, Journal, Guide PDF.
7. Désinstallation : arrêt des conteneurs, question « supprimer aussi la base ? ».

## Produire le .exe
- **Automatique (GitHub Actions)** : pousser un tag `v1.2.0` (ou lancer manuellement le workflow « Installateur Windows »).
  Le fichier est publié dans la *Release* du tag et en artefact du workflow.
- **Manuel** : installer [Inno Setup 6](https://jrsoftware.org/isdl.php), placer un `dynsoft.ico` ici, puis
  `"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.2.0 deploy\windows\DynSoftPharma.iss`.

## Prérequis côté cloud (une fois par pharmacie, super-admin DynSoft)
- `/platform` → pharmacie → **Générer un jeton de synchronisation** (active le mode miroir) → donner le jeton à l'installateur.
