# 03: Sessions

Status: in-progress
Blocked by: 00, 02
Spec stories: 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 26, 54
Security boundary: yes

## What to build
La première tranche de bout en bout : la connexion de l'administrateur. `POST /api/session` vérifie l'`Origin` et le jeton (par `IdentityVerifier`), applique les règles du cœur (adresse vérifiée, liaison de l'administrateur à son `uid`), puis pose le cookie `__Host-session`. Le cœur hache l'identifiant de session ; la base ne garde que l'empreinte. `DELETE /api/session` ferme la session ; `GET /api/me` rend l'adresse et le rôle. Le gardien de session vérifie l'`Origin` sur toute écriture et répond 401 sans session valide. Expiration : 7 jours d'inactivité, 30 jours au plus ; `last_seen_at` réécrit au plus une fois par heure ; sessions expirées purgées au démarrage. Contrat d'erreurs de base de `/api`.

## Acceptance criteria
- [ ] La première connexion valide de `ADMIN_EMAIL` lie l'`uid` et pose un cookie `__Host-session` `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`, sans `Domain` (critère 1, cas de l'administrateur)
- [ ] Un jeton refusé par le vérificateur, ou d'adresse non vérifiée, répond 401 sans ligne créée (critère 2, par la route) ; clés indisponibles : 503
- [ ] L'identifiant du cookie n'apparaît nulle part en base (critère 5)
- [ ] Avec l'horloge injectée : expiration à 7 jours d'inactivité et à 30 jours ; `last_seen_at` réécrit seulement après une heure (critère 6)
- [ ] `DELETE /api/session` efface la ligne et le cookie ; le cookie répond ensuite 401 (critère 7)
- [ ] Écriture sans `Origin` ou d'une autre origine : 403 sans effet, `POST /api/session` compris (critère 8)
- [ ] `/api` sans cookie : 401 ; un Bearer valide sur `/api` : 401 ; un cookie valide sur `/mcp` et sur `/cards/{id}/deliverable` : 401 (critère 9)
- [ ] `GET /api/me` rend l'adresse et le rôle (critère 10)
- [ ] Tous les tests existants passent

## Seams under test
`create_app(..., verifier=FakeVerifier)` avec `TestClient(base_url="https://<DOMAIN>")` et l'horloge injectée.

## Notes
Le tirage du secret (`secrets.token_urlsafe(32)`) est dans l'adaptateur web ; le hachage dans le cœur (architecture, « Plan »).
