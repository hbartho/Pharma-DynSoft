# Credentials de Test DynPharma/DynShop (multi-tenants)

## Super Admin Plateforme (DynSoft) — gère les pharmacies et boutiques sur /platform
- **Super Admin**: superadmin@dynsoftgn.com / DynSoft#2026

## Pharmacie Centrale (legacy, schéma public)
- **Admin**: admin@pharmaflow.com / admin123
- **Pharmacien**: pharmacien@pharmaflow.com (mdp inconnu, réinitialisable)
- **Caissier**: caissier@pharmaflow.com / Caissier#2026

Note: la "Pharmacie Test Kaloum" a été supprimée via l'interface /platform.


## Double authentification (2FA SMS) — admins / super admin
- Activation : `TWO_FACTOR_ENABLED=true|false` dans backend/.env (preview : **false** par défaut pour ne pas bloquer les tests).
- `TWO_FACTOR_SMS_PROVIDER=console` (preview) : le code est journalisé dans /var/log/supervisor/backend.err.log (`grep "2FA console"`) ; `orange` en production (clés ORANGE_SMS_CLIENT_ID / ORANGE_SMS_CLIENT_SECRET, expéditeur ORANGE_SMS_SENDER=tel:+2240000).
- Super admin : numéro dans `SUPER_ADMIN_PHONE`. Admin pharmacie : champ Téléphone de l'utilisateur (admin@pharmaflow.com a +224 622 00 00 01).
- Endpoints : POST /api/auth/login → `{two_factor_required, challenge_id, phone_hint}` ; POST /api/auth/2fa/verify {challenge_id, code} → Token ; POST /api/auth/2fa/resend ; GET /api/auth/2fa/status.

## Pharmacie TEST (t_test)
- **Admin**: testpharma@testpharma.com / Test#2026

## Boutique Test (t_ma_boutique_test) - Type: shop
- **Admin (Gérant)**: admin@boutique-test.com / BoutiqueTest#2026
- **business_type**: shop
- **allow_decimal_qty**: true (quantités décimales activées)
- **Vendeur**: vendeur@boutique-test.com / Boutique#2026
- **Caissier**: caissier@boutique-test.com / Boutique#2026
