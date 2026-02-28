"""execute_run usecase: invoke model gateway and persist typed artifacts.

Intended as the C1A-level shell; C1B will expand into a full pipeline.
persist_model_call stores ModelCallRecord as JSON blob for audit/replay.
"""

from __future__ import annotations

import json
import uuid

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.codec import pack_contract
from contracts.errors import Err
from contracts.model_call import MODEL_CALL_CONTRACT_ID, MODEL_CALL_V, ModelCallRecord
from contracts.step import BlobMeta
from runtime.ports.model import ModelGateway
from runtime.ports.store import BlobStore

_CALL_META = ContractMeta(id=MODEL_CALL_CONTRACT_ID, v=MODEL_CALL_V)


async def persist_model_call(
    blob_store: BlobStore,
    *,
    run_id: str,
    step_id: str | None,
    model_id: str,
    prompt: str,
    result: RunOutput | Err,
    raw_json: str | None = None,
) -> BlobMeta | Err:
    """Serialize a ModelCallRecord and store it as an immutable blob row."""
    record = ModelCallRecord(
        meta=_CALL_META,
        id=str(uuid.uuid4()),
        run_id=run_id,
        step_id=step_id,
        model_id=model_id,
        prompt=prompt,
        raw_json=raw_json,
        parsed=pack_contract(result) if isinstance(result, RunOutput) else None,
        err=result if isinstance(result, Err) else None,
    )
    data = json.dumps(pack_contract(record)).encode()
    return await blob_store.append_blob(run_id, "application/json; schema=model_call", data)


async def execute_run(
    inp: RunInput,
    model_gw: ModelGateway,
    blob_store: BlobStore,
    *,
    step_id: str | None = None,
) -> RunOutput | Err:
    """Invoke model gateway, persist audit record, return typed output or Err."""
    result = await model_gw.run(inp)
    await persist_model_call(
        blob_store,
        run_id=inp.run_id,
        step_id=step_id,
        model_id=getattr(model_gw, "_model_id", "unknown"),
        prompt=inp.user_text,
        result=result,
    )
    return result
