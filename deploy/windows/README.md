# Installateur Windows (.exe) — DynPharma serveur local

Produit `Setup-DynSoftPharma-<version>.exe` qui installe de bout en bout le serveur local d'une pharmacie
(Docker Desktop doit être installé au préalable ; PostgreSQL tourne **dans** Docker, inutile de l'installer).

## Ce que fait l'installateur
1. Vérifie Docker Desktop (lien de téléchargement si absent).
2. Une seule question : le **port** (80 par défaut). Aucun identifiant, aucun jeton, aucun mot de passe saisi ni écrit
   dans un fichier : **plus de `.env`**.
3. Copie le code (`backend`, `frontend`, `deploy\local`) dans `C:\DynSoftPharma`, génère `deploy\local\secrets\db_password`
   et `secrets\master_key` (fichiers protégés), lance `docker compose up -d --build` puis attend l'API.
4. **Première installation** (détectée par la base : aucune installation enregistrée) → le navigateur s'ouvre sur
   l'**assistant web** : identifiant de la pharmacie + jeton de synchronisation (générés par DynSoft dans `/platform`).
   Le serveur vérifie le jeton sur le cloud, enregistre les paramètres **chiffrés en base**, importe la pharmacie
   (schéma `t_<slug>` + fiche + comptes) puis redémarre sur la pharmacie.
   **Mise à jour** (base existante) → aucune question, images reconstruites, migrations appliquées, rien réimporté.
   Une ancienne installation configurée par `.env` est reprise automatiquement (pharmacie mémorisée en base, `.env` réduit ou supprimé).
5. Raccourcis : Ouvrir, Démarrer, Arrêter, Sauvegarder, Importer depuis le cloud, Journal, Guide PDF.
6. Désinstallation : arrêt des conteneurs, question « supprimer aussi la base ? ».

## Produire le .exe
- **Automatique (GitHub Actions)** : pousser un tag `v1.2.0` (ou lancer manuellement le workflow « Installateur Windows »).
  Le fichier est publié dans la *Release* du tag et en artefact du workflow.
- **Manuel** : installer [Inno Setup 6](https://jrsoftware.org/isdl.php), placer un `dynsoft.ico` ici, puis
  `"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.2.0 deploy\windows\DynSoftPharma.iss`.

## Prérequis côté cloud (une fois par pharmacie, super-admin DynSoft)
- `/platform` → pharmacie → **Générer un jeton de synchronisation** (active le mode miroir) → donner le jeton à l'installateur.
