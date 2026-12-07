from typing import Final

TOOLS_LEFT_AFTER_A_STOP: Final = (
    "الأدوات التي تظل تعمل هي reply و TaskStop و ToolSearch لتحميله و SubagentHandback وأدوات "
    "تطبيقات المستخدم التي تبدأ أسماؤها بـ mcp__tool-."
)

SAY_IT: Final = (
    "كتب هذا الدور نصًا دون أن يقوله باستخدام reply: ليس لدى المستخدم شاشة ولم يسمعه. "
    "قله الآن باستخدام reply، مكتوبًا للأذن. إن اخترت الصمت، فأنهِ الدور دون أن تكتب شيئًا."
)
