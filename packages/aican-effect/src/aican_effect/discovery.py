from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_effect.ports import EffectAdapter

GROUP: Final = "aican.effects"


def effect_adapter(name: str, /) -> EffectAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, EffectAdapter)


def effect_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
