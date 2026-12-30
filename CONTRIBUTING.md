# Travailler à deux sur le dépôt

## Propriété des dossiers

| Dossiers | Responsable |
|---|---|
| `backend/`, `pipeline/`, `exploration/`, `ml/`, `sql/`, `docs/`, `tests/` | Amal |
| `frontend/`, `dashboards/` | Amal |

Fichiers partagés (`README.md`, `requirements.txt`, `.gitignore`, `.env.example`, `docker-compose.yml`) :
on prévient l'autre avant de les modifier.

Les tests d’intégration, le rapport et la présentation sont des travaux communs à Amal et Kholoud.

## Cycle de travail

```bash
git switch main
git pull                                   # toujours partir de la dernière version
git switch -c feat/<zone>-<sujet>          # ex. feat/frontend-dashboard, feat/etl-weather
# ... travailler ...
git add <fichiers>
git commit -m "feat(frontend): page de liste des bâtiments"
git push -u origin feat/<zone>-<sujet>
```

Puis ouvrir une Pull Request sur GitHub (`gh pr create --fill`), la relire ensemble, la fusionner dans `main`.
Après la fusion : `git switch main && git pull`, puis supprimer la branche.

## Messages de commit

`type(zone): description courte` avec `type` ∈ `feat`, `fix`, `docs`, `test`, `refactor`, `chore`.
Exemples : `feat(api): endpoint de prévision`, `fix(etl): trou de 6 h interpolé à tort`, `docs: rapport EDA`.

## Ne jamais versionner

`.env` (mots de passe), `data/raw/`, `data/processed/`, les fichiers `.parquet`, `node_modules/`, `.venv/`
(déjà couverts par `.gitignore`). Si un fichier de données est trop gros, le partager par un autre canal (Drive).
