Status: clean

## Sécurité
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/sdk_runner.py (`build_options`) : seules les formes en majuscules `HTTPS_PROXY` et `HTTP_PROXY` sont posées. Le SDK fusionne `os.environ` dans l'environnement du CLI, donc un `https_proxy` en minuscules ou un `NO_PROXY` hérité du processus pourrait gagner sur ces valeurs. Aucun chemin d'attaque réaliste : le Compose ne pose ni l'un ni l'autre, et un contournement du proxy échoue fermé, car `agent` est seulement sur le réseau `interne` (E4, E12). Correctif possible plus tard : poser aussi `https_proxy` et `http_proxy`, et vider `NO_PROXY` et `no_proxy` dans `env`.

## Open questions
1. Faut-il compléter `build_options` avec les variantes en minuscules et un `NO_PROXY` vide ? Recommandation : oui, dans un ticket de durcissement plus tard (par exemple `durcissement-reporte.md`), avec un test qui vérifie les quatre clés. Ce n'est pas bloquant, car le réseau interne garde la sortie fermée.
