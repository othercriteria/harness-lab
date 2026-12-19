"""The function envelope shared by the tool builders.

Only the outer parameter object is uniform. Individual properties may contain
nested schemas, enums or references and are validated by their own tools.
"""

from typing import Literal, TypedDict


class Parameters(TypedDict):
    type: Literal["object"]
    additionalProperties: Literal[False]
    required: list[str]
    properties: dict[str, dict[str, object]]


class Function(TypedDict):
    name: str
    description: str
    parameters: Parameters


class FunctionTool(TypedDict):
    type: Literal["function"]
    function: Function
