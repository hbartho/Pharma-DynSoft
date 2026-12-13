# Pack d'installation locale DynPharma

Tout est dans ce dossier. Lire **GUIDE_INSTALLATION_LOCALE.pdf** (ou .md).

| Fichier | Rôle |
|---|---|
| `install.bat` / `install.sh` | Première installation et mises à jour (`docker compose up -d --build`) |
| `env.example.txt` → `.env` | Paramètres (commerce, jeton, super admin, SMS…) ; valeurs sensibles chiffrées en base puis effacées |
| volume Docker `dynpharma_secrets` | Mot de passe PostgreSQL et clé de chiffrement, générés au 1er démarrage (plus de dossier `secrets/`) |
| `docker-compose.yml` | PostgreSQL 17 + backend FastAPI + frontend (nginx, port 80) |
| `fix-db-user.bat` | Garde l'utilisateur / la base réellement présents (ex. `dynpharma`) et corrige le `.env` |
| `backup.bat` / `backup.sh` | Sauvegarde `pg_dump` dans `backups/` |
| `restore.bat` / `restore.sh` | Restauration d'une sauvegarde |
| `importer-depuis-cloud.bat` | Copie cloud → local de la pharmacie via le jeton de synchro (`CLOUD_SYNC_*`), sans accès direct à la base cloud |

| `build_guide_pdf.py` | Régénère le PDF depuis le Markdown (`python build_guide_pdf.py`) |
