"""The judge's one config file. `JUDGE_MODEL` and `JUDGE_PROMPT_VERSION` override the defaults.

There is no choice per environment, as the agent has: the judge runs only in the evals.
"""

from dataclasses import dataclass, field

from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

from harness import RoleModel, UnknownPromptVersion, prompt_hash
from judge.prompts import VERSIONS


class _Variables(BaseSettings):
    """An empty variable counts as not set. The default model is of another family than the agent."""

    model_config = SettingsConfigDict(env_ignore_empty=True)

    judge_model: str = "ollama:gemma4:12b"
    judge_prompt_version: PositiveInt = 1


def _model() -> RoleModel:
    return RoleModel(_Variables().judge_model).with_ollama(reasoning=False, num_ctx=16384, temperature=0)


@dataclass(frozen=True)
class JudgeConfig:
    model: RoleModel = field(default_factory=_model)
    prompt_version: int = field(default_factory=lambda: _Variables().judge_prompt_version)

    def __post_init__(self) -> None:
        if self.prompt_version not in VERSIONS:
            raise UnknownPromptVersion(f"judge has no version {self.prompt_version}; it has {sorted(VERSIONS)}")

    @property
    def template(self) -> str:
        return VERSIONS[self.prompt_version]

    @property
    def prompt_hashes(self) -> dict[str, str]:
        return {"judge": prompt_hash(self.template)}
