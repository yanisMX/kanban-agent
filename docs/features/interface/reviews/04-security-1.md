# Security review 04, cycle 1

Status: clean

## Sécurité
- [minor] [missing-mitigation] web/src/hooks/usePolling.ts:38 : aucun test ne couvre le montage avec l'onglet déjà caché. C'est le cas d'un onglet ouvert en arrière-plan. La mutation `if (document.visibilityState === "visible") start();` → `start();` reste verte : l'onglet caché lirait alors l'API toutes les 5 s jusqu'au premier `visibilitychange`. Le contrôle est bien dans le code et le débit reste borné à 2 requêtes toutes les 5 s, donc ce n'est pas bloquant. Correction : ajouter au seam 2 un test qui pose `visibilityState = "hidden"` avant `mount`, avance de 20 s et attend zéro requête `/api/cards` (I19).
- [minor] [hardening] web/src/hooks/usePolling.ts:28 : aucun test ne couvre l'appel `stop()` au début de `start()`. La mutation qui le retire reste verte : deux événements « visible » de suite créeraient alors deux minuteries. Un navigateur n'envoie pas ces événements en temps normal, donc il n'y a pas de chemin d'attaque réaliste. Correction : un test qui envoie deux fois `visibilitychange` « visible », puis attend 2 lectures en 10 s.

Note : je ne répète pas le mineur [privacy] de la revue 04-1 (`schedule` gardé après la déconnexion, `web/src/App.tsx:22`). Je le confirme : après une nouvelle connexion, le premier tick, immédiat, remplace la valeur. L'exposition est donc courte, mais réelle sur un appareil partagé.
