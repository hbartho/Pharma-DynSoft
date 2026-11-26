# Tests de l'authentification (JWT existant + 2FA SMS)

1. Lire /app/memory/test_credentials.md.
2. 2FA désactivée (TWO_FACTOR_ENABLED=false) : login admin/caissier/super admin → jeton direct (comportement historique).
3. 2FA activée (TWO_FACTOR_ENABLED=true, TWO_FACTOR_SMS_PROVIDER=console, redémarrer le backend) :
   - caissier → jeton direct (non concerné) ;
   - admin avec téléphone → réponse `two_factor_required` ; code dans le log backend (`grep "2FA console"`) ; page de connexion affiche l'étape 6 chiffres (data-testid two-factor-step / two-factor-digit-0..5 / two-factor-error / two-factor-resend / two-factor-back) ;
   - mauvais code → 401 « Code incorrect » (reste sur l'étape) ; 5 erreurs → 429 ; bon code → Token ; rejeu → 410 ;
   - resend avant 45 s → 429 ;
   - admin sans téléphone → jeton direct + warning dans le log.
4. Remettre TWO_FACTOR_ENABLED=false après les tests.
