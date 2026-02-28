"""finalize_output: pure step3 function. Maps RunOutput|Err to serializable dict."""

from contracts.agent import RunOutput
from contracts.codec import pack_contract
from contracts.errors import Err


def finalize_output(result: RunOutput | Err) -> dict[str, object]:
    """Map pipeline result to a final output dict. Pure; no side effects."""
    return pack_contract(result)
