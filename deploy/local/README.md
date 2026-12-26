# Pack d'installation locale DynPharma

Tout est dans ce dossier. Lire **GUIDE_INSTALLATION_LOCALE.pdf** (ou .md).

| Fichier | Rôle |
|---|---|
| `install.bat` / `install.sh` | Première installation et mises à jour (`docker compose up -d --build`) |
| `env.example.txt` → `.env` | Paramètres (commerce, jeton, super admin, SMS…) ; valeurs sensibles chiffrées en base puis effacées |
| volume Docker `dynpharma_secrets` | Mot de passe PostgreSQL et clé de chiffrement, générés au 1er démarrage (plus de dossier `secrets/`) |
| `docker-compose.yml` | PostgreSQL 17 + backend FastAPI + frontend (nginx, ports 80 et 443) |
| `activer-https.bat` / `.sh`, `preparer-https.ps1` | Accès https sur le réseau local ; prépare le dossier `certificat/` |
| `installer-certificat.bat` | À lancer une fois sur chaque poste (copié dans `certificat/`) |
| `backup.bat` / `backup.sh` | Sauvegarde dans `backups/`, chiffrée si le chiffrement est activé dans l'application |
| `copier-sauvegardes.bat` / `.ps1` | Copie quotidienne des sauvegardes chiffrées sur un second support |
| `restore.bat` / `restore.sh` | Restauration d'une sauvegarde |
| `importer-depuis-cloud.bat` | Copie cloud → local de la pharmacie via le jeton de synchro (`CLOUD_SYNC_*`), sans accès direct à la base cloud |

| `build_guide_pdf.py` | Régénère le PDF depuis le Markdown (`python build_guide_pdf.py`) |
