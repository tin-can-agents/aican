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

SAY_THE_RESULT: Final = (
    "Este turno foi aberto pelo fim de um trabalho em segundo plano e não disse nada: a pessoa não tem tela e espera. "
    "Se o trabalho acabou, com sucesso, com erro ou interrompido, "
    "diga o resultado agora com reply, escrito para o ouvido. "
    "Se for só uma etapa intermediária, termine o turno sem escrever nada."
)
