# AGENT & MODEL
SDK: pydantic-ai>=1.0. API: `output_type`, `output_validator`, `result.output`.
Provider: `MODEL_ID` prefix selects provider (`openai:*`, `deepseek:*`). Sign-off matrix = POST + ledger + SSE + CLI.
Preflight: `ensure_model_gateway_config` checks keys before HTTP/DB init. Missing -> 503.
Testing: Inject `FunctionModel` via `build_agent(model=...)`. No `TestModel` in prod.
Execution: `run_tracked()` extracts tool calls post-run. `execute_run` independent of tool-store specifics via `ToolCallInfo`.
Lookup: Live Wikimedia integration. Strips HTML, returns `LookupResult`.
