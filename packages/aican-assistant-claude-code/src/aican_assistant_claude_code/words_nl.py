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

SAY_THE_RESULT: Final = (
    "Deze beurt werd geopend door het einde van een werk op de achtergrond en zei niets: "
    "de gebruiker heeft geen scherm en wacht. "
    "Is het werk klaar, gelukt, mislukt of gestopt, zeg dan nu het resultaat met reply, geschreven voor het oor. "
    "Is het maar een tussenstap, beëindig de beurt zonder iets te schrijven."
)
