# Security review 09, cycle 1

Status: clean

## Sécurité
- Aucun nouveau constat. I1 et I17 sont en place et testés. J'ai rejoué deux mutations : sans le rôle dans `App`, puis sans le rôle sur le lien de `TopBar`. Chacune fait échouer son test. `AdminOnly` du serveur (C14) reste le contrôle qui fait autorité.
