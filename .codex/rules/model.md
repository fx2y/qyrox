# AGENT & MODEL (C2E)
SDK: pydantic-ai>=1.0. API: `output_type`, `output_validator`, `result.output`.
Provider: `MODEL_ID` prefix selects provider (`openai:*`, `deepseek:*`). Sign-off matrix = POST + ledger + SSE + CLI.
Preflight: `ensure_model_gateway_config` checks keys before HTTP/DB init. Missing → 503.
Testing: Inject `FunctionModel` via `build_agent(model=...)`. No `TestModel` in prod.
Execution: DBOS workflow calls `step_model_call` step; `run_tracked()` extracts tool calls post-run.
Lookup: Live Wikimedia integration (C1). In C3A+ exposed as FastMCP server; core reused as-is.
Retries: `_MAX_RETRIES=0` in `PydanticAIModelGateway`. DBOS is the only retry layer.
