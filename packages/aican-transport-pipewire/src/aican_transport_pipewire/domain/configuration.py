from dataclasses import dataclass
from typing import Final

_SECTION: Final = "jack.properties = {"
_PROPERTIES: Final = ("node.always-process = false", "jack.default-as-system = true")


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionMissing:
    section: str


def adapted(shipped: str, group: str) -> str | SectionMissing:
    if _SECTION not in shipped:
        return SectionMissing(section=_SECTION)
    return shipped.replace(_SECTION, "\n    ".join((_SECTION, *_PROPERTIES, f"node.group = {group}")), 1)
