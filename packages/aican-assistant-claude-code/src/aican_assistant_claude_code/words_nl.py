from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "De hulpmiddelen die nog draaien zijn reply, TaskStop, ToolSearch om het te laden, "
    "SubagentHandback en de hulpmiddelen van de toepassingen van de gebruiker, waarvan de naam "
    "begint met mcp__tool-."
)

SAY_IT: Final = (
    "Deze beurt schreef tekst zonder die met reply te zeggen: de gebruiker heeft geen scherm en hoorde die niet. "
    "Zeg het nu met reply, geschreven voor het oor. "
    "Als je ervoor koos te zwijgen, beëindig de beurt zonder iets te schrijven."
)
