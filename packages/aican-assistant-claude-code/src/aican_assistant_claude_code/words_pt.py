from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "As ferramentas que ainda são executadas são reply, TaskStop, ToolSearch para carregá-la, "
    "SubagentHandback e as ferramentas dos aplicativos da pessoa, cujo nome começa com mcp__tool-."
)

SAY_IT: Final = (
    "Este turno escreveu texto sem o dizer com reply: a pessoa não tem tela e não o ouviu. "
    "Diga-o agora com reply, escrito para o ouvido. "
    "Se você escolheu ficar em silêncio, termine o turno sem escrever nada."
)
