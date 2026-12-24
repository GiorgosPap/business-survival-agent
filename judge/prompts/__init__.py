"""The judge prompt, one `str.format` template per version. A wording change is a new file and a new line in `VERSIONS`."""

from collections.abc import Mapping
from types import MappingProxyType

from judge.prompts import judge_v1

VERSIONS: Mapping[int, str] = MappingProxyType({1: judge_v1.TEMPLATE})
