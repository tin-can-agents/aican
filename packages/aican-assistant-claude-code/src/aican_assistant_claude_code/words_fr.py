from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "Les outils qui s'exécutent encore sont reply, TaskStop, ToolSearch pour le charger, "
    "SubagentHandback et les outils des applications de l'utilisateur, dont le nom commence par "
    "mcp__tool-."
)

SAY_IT: Final = (
    "Ce tour a écrit du texte sans le dire avec reply : l'utilisateur n'a pas d'écran et ne l'a pas entendu. "
    "Dis-le maintenant avec reply, rédigé pour l'oreille. "
    "Si tu as choisi de te taire, termine le tour sans rien écrire."
)
