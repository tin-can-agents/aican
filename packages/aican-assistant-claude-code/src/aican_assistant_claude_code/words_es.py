from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "Las herramientas que siguen ejecutándose son reply, TaskStop, ToolSearch para cargarla, "
    "SubagentHandback y las herramientas de las aplicaciones de la persona, cuyo nombre empieza por "
    "mcp__tool-."
)

SAY_IT: Final = (
    "Este turno escribió texto sin decirlo con reply: la persona no tiene pantalla y no lo oyó. "
    "Dilo ahora con reply, escrito para el oído. "
    "Si elegiste callar, termina el turno sin escribir nada."
)

SAY_THE_RESULT: Final = (
    "Este turno lo abrió el final de un trabajo en segundo plano y no dijo nada: "
    "la persona no tiene pantalla y espera. "
    "Si el trabajo terminó, con éxito, con error o detenido, "
    "di su resultado ahora con reply, escrito para el oído. "
    "Si solo es un paso intermedio, termina el turno sin escribir nada."
)
