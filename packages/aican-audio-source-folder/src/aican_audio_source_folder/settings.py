from pathlib import Path
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

type Directories = Annotated[
    tuple[Annotated[Path, Field(strict=False), AfterValidator(Path.expanduser)], ...], Field(min_length=1)
]


class FolderSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    directories: Directories = Field(
        strict=False,
        description=(
            "Folders whose audio files are read, at least one, a leading `~` standing for the home directory."
        ),
    )
    subfolders: bool = Field(default=True, description="Whether the files of their subfolders are read too.")
