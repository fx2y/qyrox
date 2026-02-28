"""Lookup tool I/O contracts: typed schema pair for the only registered tool."""

from contracts.base import ContractMeta, ContractModel

LOOKUP_TOOL_ID = "lookup"
LOOKUP_IN_CONTRACT_ID = "tool.lookup.query"
LOOKUP_OUT_CONTRACT_ID = "tool.lookup.result"
LOOKUP_IN_V = 1
LOOKUP_OUT_V = 1

LOOKUP_IN_META = ContractMeta(id=LOOKUP_IN_CONTRACT_ID, v=LOOKUP_IN_V)
LOOKUP_OUT_META = ContractMeta(id=LOOKUP_OUT_CONTRACT_ID, v=LOOKUP_OUT_V)


class Query(ContractModel):
    """Typed lookup query. q is the search string; meta carries version."""

    meta: ContractMeta = LOOKUP_IN_META
    q: str


class LookupResult(ContractModel):
    """Typed lookup output. hits is a ranked list of result strings."""

    meta: ContractMeta = LOOKUP_OUT_META
    hits: list[str]
