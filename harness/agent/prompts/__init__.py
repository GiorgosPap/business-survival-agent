"""The two prompts of the agent, one per LLM step (#30). So far only the street history recipe is tried live.

Each version of a prompt is a `str.format` template in a file of its own, `<prompt>_v<version>.py`. A wording
change is a new file and a new line in `_VERSIONS`. `harness/config.py` says which version each environment uses.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType, ModuleType

from contracts import TOOLS
from harness.agent.prompts import gather_facts_v1, gather_facts_v2, write_answer_v1

MAX_CLAIMS = 8
MAX_FOLLOW_UPS = 3

_VERSIONS: Mapping[str, Mapping[int, ModuleType]] = MappingProxyType(
    {
        "gather_facts": {1: gather_facts_v1, 2: gather_facts_v2},
        "write_answer": {1: write_answer_v1},
    }
)


class UnknownPromptVersion(ValueError):
    """The settings ask for a prompt version that has no file."""


def prompt_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def _pick(prompt: str, versions: Mapping[str, int]) -> ModuleType:
    version = versions.get(prompt)
    if version not in _VERSIONS[prompt]:
        raise UnknownPromptVersion(f"{prompt} has no version {version}; it has {sorted(_VERSIONS[prompt])}")
    return _VERSIONS[prompt][version]


@dataclass(frozen=True)
class Prompts:
    """One version of each prompt. `hashes` identifies the templates and the tool descriptions."""

    versions: Mapping[str, int]
    hashes: Mapping[str, str] = field(init=False)
    _gather_facts: ModuleType = field(init=False, repr=False)
    _write_answer: ModuleType = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if unknown := set(self.versions) - set(_VERSIONS):
            raise UnknownPromptVersion(f"no such prompt: {', '.join(sorted(unknown))}")
        gather, write = _pick("gather_facts", self.versions), _pick("write_answer", self.versions)
        tool_descriptions = json.dumps({name: t.description for name, t in TOOLS.items()}, sort_keys=True)
        object.__setattr__(self, "_gather_facts", gather)
        object.__setattr__(self, "_write_answer", write)
        object.__setattr__(
            self,
            "hashes",
            {
                "gather_facts": prompt_hash(gather.TEMPLATE + gather.CAN_PREDICT + gather.CANNOT_PREDICT),
                "write_answer": prompt_hash(write.TEMPLATE),
                "tools": prompt_hash(tool_descriptions),
            },
        )

    def gather_facts(self, tools: Iterable[str]) -> str:
        tools = list(tools)
        prompt = self._gather_facts
        rule = prompt.CAN_PREDICT if "score_openings" in tools else prompt.CANNOT_PREDICT
        return prompt.TEMPLATE.format(tool_names=", ".join(tools), prediction_rule=rule)

    def write_answer(self) -> str:
        return self._write_answer.TEMPLATE.format(max_claims=MAX_CLAIMS, max_follow_ups=MAX_FOLLOW_UPS)
