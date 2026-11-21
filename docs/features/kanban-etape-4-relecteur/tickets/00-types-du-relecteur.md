# 00: Types du relecteur et squelettes

Status: ready
Blocked by: None
Spec stories: 8, 9, 11, 12
Security boundary: no
Kind: prep

## What to build
Les types partagés de l'étape 4, sans comportement : phase `review` de la carte, issues du juge (`satisfied`, `needs_fixes`), `retouch_count` et `MAX_RETOUCHES`, `AgentRequest.images`, `ReviewMaterial` et `CardFiles.review_material` (squelette dans `LocalCardFiles`), `Critique` et `ReviewResult` (champs bornés, sans validateur), profil `review` (Sonnet, aucun outil, 120 s, 3 tours, 0,15 $).

## Acceptance criteria
- [ ] Les types et le profil existent avec les noms de l'architecture
- [ ] Les squelettes déclarés lèvent `NotImplementedError`
- [ ] Tous les tests existants passent

## Seams under test
Aucun comportement : vérification par `make check` et le contrôle des squelettes déclarés.

## Notes
Prépare les tickets 02, 03, 07 et 08.
