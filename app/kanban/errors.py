"""Erreurs métier du tableau.

Le message (`str(exc)`) est en français, destiné à un humain ou à un modèle,
et ne contient ni SQL, ni chemin, ni trace.
"""


class KanbanError(Exception):
    """Mère de tout refus du tableau ; seule erreur dont le message traverse l'adaptateur MCP."""


class InvalidInput(KanbanError):
    """Donnée invalide : valeur hors liste, champ manquant, inconnu ou non modifiable, texte vide ou trop
    long, modification vide, budget non strictement positif ou non fini, coût ou durée négatifs."""


class UnknownActor(KanbanError):
    """Acteur absent ou hors de `Actor` ; le message liste les acteurs connus."""


class CardNotFound(KanbanError):
    """Identifiant de carte inconnu ; le message donne l'identifiant."""


class RunNotFound(KanbanError):
    """Identifiant d'exécution inconnu ; le message donne l'identifiant."""


class TransitionRefused(KanbanError):
    """Déplacement hors de la machine à états ; le message donne le statut actuel, le statut demandé
    et les statuts possibles."""


class EditRefused(KanbanError):
    """Modification hors « À faire », « Besoin de précisions » ou Échec ; le message donne le statut
    actuel et les cas permis."""


class CardLocked(KanbanError):
    """Déplacement, modification ou ouverture d'exécution sur une carte verrouillée ; le message donne
    le numéro de l'exécution en cours."""


class CardFailed(KanbanError):
    """Ouverture d'exécution sur une carte en Échec ; le message donne la raison et le remède
    (acquittement)."""


class RunNotRunning(KanbanError):
    """Clôture d'une exécution déjà clôturée ; le message donne son statut actuel."""


class ActorNotAllowed(KanbanError):
    """Action réservée à un autre acteur : issue d'exécution (seul `triage` déclare une carte prête ou
    à préciser, seul `worker` la livre, seul `reviewer` la juge satisfaisante ou à retoucher) ou
    passage en « Terminé » (seul `user`) ; le message nomme l'acteur attendu."""


class SchemaVersionError(KanbanError):
    """Base d'une version de schéma plus récente que le code ; le serveur refuse de démarrer et le
    message donne les deux versions."""


class AccountConflict(KanbanError):
    """Conflit de comptes : adresse déjà invitée ou liée, invitation consommée, désactivation de soi,
    adresse de l'administrateur prise ; le message ne cite jamais l'adresse."""


class IdentityRefused(KanbanError):
    """Identité refusée par le cœur : adresse non vérifiée par le fournisseur d'identité (401)."""


class AccessDenied(KanbanError):
    """Connexion refusée : sans invitation, compte désactivé ou adresse liée à un autre `uid`.
    Message fixe, identique dans tous les cas (le serveur ne révèle pas l'état d'un compte)."""


class AdminOnly(KanbanError):
    """Route d'administration appelée par un compte qui n'est pas administrateur actif."""


class AccountNotFound(KanbanError):
    """Identifiant de compte inconnu."""


class InvitationNotFound(KanbanError):
    """Identifiant d'invitation inconnu."""
