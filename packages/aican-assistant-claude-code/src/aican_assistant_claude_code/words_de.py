from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "Weiterhin laufen reply, TaskStop, ToolSearch zum Laden davon, SubagentHandback und die "
    "Werkzeuge der Anwendungen des Nutzers, deren Namen mit mcp__tool- beginnen."
)

SAY_IT: Final = (
    "Dieser Zug hat Text geschrieben, ohne ihn mit reply zu sagen: "
    "Der Nutzer hat keinen Bildschirm und hat ihn nicht gehört. "
    "Sag ihn jetzt mit reply, fürs Ohr geschrieben. "
    "Wenn du schweigen wolltest, beende den Zug, ohne etwas zu schreiben."
)

SAY_THE_RESULT: Final = (
    "Dieser Zug wurde vom Ende einer Arbeit im Hintergrund eröffnet und hat nichts gesagt: "
    "Der Nutzer hat keinen Bildschirm und wartet. "
    "Ist die Arbeit vorbei, gelungen, gescheitert oder gestoppt, "
    "sag ihr Ergebnis jetzt mit reply, fürs Ohr geschrieben. "
    "Ist es nur ein Zwischenschritt, beende den Zug, ohne etwas zu schreiben."
)
