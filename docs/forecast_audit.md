# Vérification chronologique des prévisions

L’audit se relance depuis la racine du dépôt avec `python -m ml.audit` après la création de la table de variables (`python -m ml.features`). Il conserve les artefacts d’entraînement et les résultats en base.

Les modèles sont entraînés sur janvier à juin 2016 et comparés sur juillet à septembre selon la médiane du CV(RMSE) horaire par bâtiment. La forêt aléatoire arrive en tête selon ce critère avec 18,26 %, suivie du boosting par histogrammes avec 18,31 %. Le boosting obtient une erreur globale plus faible sur cette période (RMSE de 60,40 kWh contre 64,90 kWh).

L’architecture retenue est ensuite réentraînée sur janvier à septembre et évaluée d’octobre à décembre sur les mêmes 151 660 heures mesurées pour chaque scénario.

| Scénario | MAE horaire | RMSE horaire | WAPE |
| --- | ---: | ---: | ---: |
| Référence à la même heure la veille | 10,85 kWh | 39,01 kWh | 12,80 % |
| Forêt aléatoire avec la météo observée | 9,37 kWh | 30,37 kWh | 11,06 % |
| Forêt aléatoire avec la météo de la veille | 9,53 kWh | 31,43 kWh | 11,24 % |

Le scénario météo de la veille décale les variables météo de 24 heures et réentraîne la forêt avec ces entrées. Son gain de RMSE horaire sur la référence atteint 19,4 %. Les tableaux de bord montrent le backtest existant avec la météo observée. La validation couvre les bâtiments de 2016. Elle laisse ouverte la performance sur une autre année ou avec un service de prévisions météorologiques.
