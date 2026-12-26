# Tests automatiques du serveur

Ils créent et suppriment des commerces fictifs : utilisez une base PostgreSQL vide, dont le nom contient « test ».

```
pip install -r requirements.txt -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://utilisateur:motdepasse@localhost:5432/dynpharma_test python -m pytest autotests -q
```

Tests de l'interface : `cd frontend && yarn test --watchAll=false`
