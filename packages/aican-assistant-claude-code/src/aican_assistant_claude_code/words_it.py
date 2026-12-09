from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "Gli strumenti che vengono ancora eseguiti sono reply, TaskStop, ToolSearch per caricarlo, "
    "SubagentHandback e gli strumenti delle applicazioni della persona, il cui nome inizia con "
    "mcp__tool-."
)

SAY_IT: Final = (
    "Questo turno ha scritto del testo senza dirlo con reply: la persona non ha uno schermo e non l'ha sentito. "
    "Dillo ora con reply, scritto per l'orecchio. "
    "Se hai scelto di tacere, termina il turno senza scrivere nulla."
)

SAY_THE_RESULT: Final = (
    "Questo turno è stato aperto dalla fine di un lavoro in background e non ha detto nulla: "
    "la persona non ha uno schermo e aspetta. "
    "Se il lavoro è finito, riuscito, fallito o fermato, dinne ora il risultato con reply, scritto per l'orecchio. "
    "Se è solo un passo intermedio, termina il turno senza scrivere nulla."
)
