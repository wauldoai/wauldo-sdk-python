# Changelog

All notable changes to the Wauldo Python SDK.

## [0.27.0] - 2026-12-24

### Added
- `AgentsClient.update(agent_id, name=...)` renames an agent, which keeps its id. A name another agent of the account holds is refused (HTTP 409). An older server ignores it: compare the `name` of the returned agent.

## [0.26.0] - 2026-12-24

### Added
- `rag_upload(..., source_url=...)` (sync, async and mock): where a text comes from, a URL or any reference. Answers cite the document's passages under it, in place of the file name. Blank: not sent. `upload_file` does not take it.
- Responses keep more of what the server sends: `RagUploadResponse.indexed_at`, `content_type` and `trace_id` (and `quality`, which a text upload leaves `None`); `OrchestratorResponse.journal` (the run's record, a dict), `result_reuse_hit`, `semantic_cache_hit`, `model_tier` and `prompt_tokens`; `Agent.custom_preset_json`, `head_rev` and `active_rev`; `StateTransition.model`, `temperature`, `seed` and `tool_calls` (the tool calls of a state, as dicts). `None`, 0 or empty from an older server. On `Agent` and `StateTransition` they are attributes now and no longer in `_extra`.
- `RagAuditInfo.sources_conflicts` (`list[SourcesConflict]`): passages that contradict each other on what the answer states, one entry per answer sentence (`statement`, `evidence`, `conflicting_evidence`). Two sentences to read, not a ruling. `None` when none was found.
- `RagAuditInfo.reading_method`, `degraded`, `degradation_reason`: how `confidence` was read, and whether a configured reader was missing. `None` from older servers and on a greeting; unknown values are kept as strings.
- `ChatRequest.max_completion_tokens`: OpenAI's newer name for `max_tokens`. The server now applies `max_tokens`, `temperature`, `top_p` and `stop` to every chat answer, and refuses a value out of bounds (400).
- Fact-check responses keep what the server sends beside the verdict: `ClaimResult.conflicting_evidence` and `.caveat`, `FactCheckResponse.support_check_warning`. They were dropped.
- `RagAuditInfo` has `hierarchical`, `compression_ratio`, `parent_fallback`, `routing` (`RoutingInfo`, `ProviderFallback`, whose `from` reads `from_`), `entity_coverage` (`EntityCoverage`), `fast_path` and `answer_generated`; `RagQueryResponse` has `retrieval_mode` and `trace_id`. All optional; they were dropped.
- `ChatRequest(..., access=[...])` (sync, async and streaming chat) and `AgentsClient.run(..., access=[...])` / `run_and_wait(..., access=[...])`: the groups of the person asking, sent as `{"groups": [...]}`; the answer draws on, and is checked against, only the documents without groups and those allowing one of these. Malformed groups raise `ValidationError` before any request, also when set past pydantic's validator (`chat_simple(..., access=...)`, attribute assignment): `chat` and `chat_stream` check them again (`ChatRequest.checked()`).
- `rag_upload(..., access_groups=[...])` and `upload_file(..., access_groups=[...])` (sync, async and mock): the groups allowed to read the document (at most 20 of 128 characters, no comma). `set_document_access(document_id, groups)` replaces them later (`[]`: every question reads it) and returns `DocumentAccessResponse`. `rag_query(..., access=[...])` reads only the documents without groups and those allowing one of the groups of the person asking (at most 100; `[]`: a person in no group); `RagAuditInfo.documents_matched` counts the documents left. Groups over the limits raise `ValidationError`; `MAX_DOCUMENT_GROUPS`, `MAX_READER_GROUPS` and `MAX_GROUP_CHARS` are exported. CLI: `wauldo upload --access-groups`, `wauldo query --groups`.
- `UploadFileResponse.content_type` can read `spreadsheet` (XLSX, XLSM, XLS) or `pptx`: `upload_file` now indexes those files. `wauldo upload` sends them, GIF and WebP as files (they were read as text, which failed).
- `rag_upload(..., tags=[...])` and `upload_file(..., tags=[...])` (sync, async and mock): the document's tags (at most 20 of 64 characters, no comma; `MAX_TAGS` and `MAX_TAG_CHARS` are exported). `rag_query(..., filters={"tags": [...], "indexed_from": ..., "indexed_before": ...})` searches only the documents carrying one of the tags, first indexed in the range (ISO 8601 strings, `date` or `datetime`; a naive datetime is taken as UTC); `RagAuditInfo.documents_matched` counts the documents selected. An empty or malformed filter, or tags over the limits, raise `ValidationError`. `MockHttpClient.rag_upload` also takes `pii_policy` now.
- `rag_query(..., messages=[...])` on `HttpClient`, `AsyncHttpClient` and `MockHttpClient`: the conversation before a follow-up question, oldest first, as `{"role": "user" | "assistant", "content": str}` (at most 20 messages of 4,000 characters). The server rewrites the question to stand alone, then searches and answers that rewrite; `RagAuditInfo.standalone_query` shows the rewrite, `None` when the question was used as asked. Messages over the limits raise `ValidationError`; `MAX_MESSAGES` and `MAX_MESSAGE_CHARS` are exported.
- `TaskErrorCode.INPUT_REFUSED` (`input_refused`), in `TASK_ERROR_CODES`: a failed task whose input the model provider's content filter refused. Rephrase it; the request still counts against your quota.
- `TaskErrorCode.SOURCES_UNAVAILABLE` (`sources_unavailable`), in `TASK_ERROR_CODES`: a failed task whose documents could not be read, so no answer was given. Retry later; the request does not count against your quota.
- `TaskClaim.reason` (`Optional[str]`): why the sources contradict a claim of a task or agent run (`negation_conflict`, `numerical_mismatch` or `contradicted`), or disagree on it (`conflicting_sources`: one states it, another gives another value); absent on a claim they support or do not state.
- `HistoryClient.list()` items carry `cost_known`: whether `cost_micro_usd` is the whole cost of the run. `False`, or absent from a server that predates the field: the amount is a minimum, and 0 does not mean the run was free.

### Changed
- `wauldo upload --tags hr,contracts` (CLI) sends its tags; it used to accept and ignore them.
- README and package metadata: the RapidAPI option is gone. Create an API key in [Wauldo Studio](https://wauldo.com/studio/keys) and use it on `https://api.wauldo.com`. The quickstart says that agent runs need a paid plan. No code change.
- A redirect answer is raised as an error (its HTTP status) instead of being followed, by every client, streams and `wauldo.openai` included: the API key and the `tenant` header were sent on to the new address. Set `base_url` to the final address (`https://`, no redirecting proxy path). An opener installed with `urllib.request.install_opener()` is no longer consulted; proxies set in the environment still are.

### Fixed
- `wauldo guard` prints a claim's conflicting source and caveat, and the support check warning; it showed the verdict alone.
- `AsyncHttpClient.chat_stream` raises `HttpError` (`RateLimitError` on a 429) for an HTTP error, like `HttpClient.chat_stream`; it raised a bare `Exception`.
- The docs of `rag_query(..., top_k=...)` say that the service counts a value above 10 as 10; they announced 1 to 100. The check is unchanged.
- The docs of `rag_query(..., debug=True)` no longer promise details this SDK does not return: the retrieval funnel is in `audit`.
- `WorkflowsClient.wait_for_run` gave up after 90 s by default, while the server lets a workflow run for up to 180 s: a run still going was reported as timed out. The default is now 200 s.

## [0.25.1] - 2026-12-07

### Fixed
- `orchestrate_parallel` (sync and async) reads the event stream `/v1/orchestrator/parallel` answers and returns the run's output; it used to parse that stream as one JSON document and fail on every call. A failed run or a stream cut before its result raises `ServerError`.
- `MockHttpClient.embeddings` reports `model="wauldo-lexical-hash-v1"`, like the server, instead of echoing the requested model.

## [0.25.0] - 2026-12-07

### Added
- `rag_query(..., document_ids=[...])` on `HttpClient`, `AsyncHttpClient` and `MockHttpClient`: ask only these documents (at most 100); `RagAuditInfo.document_ids` echoes them, `None` from a server that predates the filter (it searched every document). An empty list, or one that is not of `str` ids, raises `ValidationError`; `MAX_DOCUMENT_IDS` is exported.
- `HttpClient.get_org_usage(org_id=None)` and `AsyncHttpClient.get_org_usage(org_id=None)` (`GET /v1/org/usage`), returning `OrgUsageResponse` and `OrgAccountUsage` (exported from `wauldo`): this month's requests of each account of an organization (`total_used`, `accounts[].used`). With a member account's Wauldo Studio API key, leave `org_id` unset; the API operator's admin credential passes it. `MockHttpClient.get_org_usage()` mirrors it.

### Changed
- `AsyncHttpClient.get_analytics()`: the server no longer returns the `cost` block (`total_cost_usd`, `cost_per_hour_usd`), a flat-rate estimate rather than a cost; code reading `result["cost"]` gets a `KeyError`. `minutes` is ignored by the server and kept for compatibility.

## [0.24.0] - 2026-12-05

### Added
- `TaskErrorCode.INPUT_TOO_LARGE` (`input_too_large`), in `TASK_ERROR_CODES`: a failed task whose input every model refused as too large. Shorten the prompt or use fewer or smaller documents; retrying it unchanged fails again.
- `HttpClient.get_usage()` and `AsyncHttpClient.get_usage()` (`GET /v1/usage`), returning `UsageResponse` (exported from `wauldo`): the account's requests this month and, on the free plans, today. For a Wauldo Studio API key (`wld_live_`). `MockHttpClient.get_usage()` mirrors it.
- `RateLimitError`, exported from `wauldo`, for a final HTTP 429 across `HttpClient`, `AgentsClient`, `MemoryClient`, `WorkflowsClient` and `HistoryClient`. It remains an `HttpError` and `urllib.error.HTTPError`, and exposes `retry_after`, `limit`, `remaining` and `reset_at` when the response provides them.
- Quota 429 responses expose `details.reset_at_unix` alongside the existing human-readable `details.reset_at`; `RateLimitError.reset_at` reads the Unix timestamp.
- `wauldo.openai`: `WauldoFactCheck.message` (why the verdict is not `SAFE`, `None` on `SAFE`) and `WauldoFactCheck.support_check_warning` (set when the check that the prompt states each claim did not run on all of them, even under `SAFE`), read from the server's response; `None` when the server does not send them.
- `HttpClient.close()` and `AgentsClient.close()`, and both clients work as context managers (`with HttpClient(...) as client:`): they close the connections the clients keep open between calls since 0.23.1; the client stays usable. Without it, a client's connections close when the garbage collector frees it. `MockHttpClient` has them too.

### Changed
- `UnsupportedOperationError` (raised locally by `embeddings` for a `wld_live_` key) is now a `ServerError` with code 403, the error the TypeScript and Rust SDKs raise for the same refusal: `except ServerError` catches it in all three.
- A retry after a 429, 503 or 5xx reuses the connection of the failed attempt when its error body is small and of known length (up to 64 KiB), instead of opening a new one with a new TCP + TLS handshake.

### Deprecated
- `AgentClient.reason()` and `AsyncAgentClient.reason()`: the MCP server has no reasoning tool (`reason_tree_of_thought`), so every call failed with a server error. They now validate their arguments, emit a `DeprecationWarning` and raise `ToolNotFoundError("reason_tree_of_thought")` without calling the server. Removed in the next major version; ask a model through `HttpClient.chat()` instead.

### Fixed
- `HttpClient` and `AsyncHttpClient`: a `Retry-After` longer than 30 s (a daily quota answers with the hours left until it resets) raises the `RateLimitError` at once instead of sleeping through it inside the call; `retry_after` says when to come back. Shorter waits are still honoured.
- `AsyncHttpClient.get_insights()`, `get_analytics()` and `get_analytics_traffic()` always raised `ImportError`: they imported response models that do not exist in the package. They now return the route's decoded JSON as a `dict`.
- `HttpClient(max_retries=0)` and `AsyncHttpClient(max_retries=0)` sent no request and failed every call: `max_retries` counts attempts, and a value below 1 now means one attempt.
- Doc comments: `support_score` rises with the share of claims the sources support (0 when none are, up to 1 when all are); depending on the verification path it is that share or a stricter function of it, and it is capped when the verdict is downgraded. `AsyncHttpClient` needs `aiohttp` installed separately: there is no `wauldo[async]` extra, and the error raised without it now says `pip install aiohttp`.
- `AsyncAgentClient` on Python 3.9: creating the client outside a running event loop (for example after an earlier `asyncio.run()` had returned) raised `RuntimeError: There is no current event loop`, and a client created in one `asyncio.run()` failed when reused in the next. The transport now creates its lock on the first request, inside the loop that runs it.
- `HttpClient`: after a retry, the connection of the failed attempt stayed open until the garbage collector ran (the transport kept the error, and with it the unread response). It is now reused, or closed at once.

### Documentation
- Quickstart now starts with a direct API key from Wauldo Studio; RapidAPI remains documented as a legacy `HttpClient` option.
- `TaskVerification.verification_retries`: always 0, kept for compatibility; the verification never starts a new run of the agent.
- `wauldo.openai`: `response.wauldo.verdict` can be `UNCERTAIN` or `INSUFFICIENT_CLAIMS` too, and `SAFE` now means every claim is supported by the prompt (support score 1.0); the example showed `SAFE` with 0.94. An answer with most of its claims supported, but not all, is `UNCERTAIN` (server change).
- `Verdict.INSUFFICIENT_CLAIMS`: the answer states nothing that can be checked (empty, only greetings, opinions or code, or a statement that the sources do not cover the question); it used to say "too short or empty". The server no longer lists such sentences as claims.

## [0.23.1] - 2026-11-23

### Changed
- `HttpClient` and `AgentsClient` keep their HTTPS connections open between calls instead of opening a new one, with a new TCP + TLS handshake, for every request. `wait_for_task` now polls over a single connection. Headers, timeouts, TLS verification, retries and exceptions are unchanged.
- A kept connection idle for more than 50 s is closed instead of reused. One the server closed in the meantime is replaced, and the request is sent again only if it could not be sent or is a `GET`/`HEAD`: a `POST` is never sent twice.
- Still on `urllib.request.urlopen`, one connection per request: requests that go through a proxy set in the environment (`HTTP_PROXY`/`HTTPS_PROXY`, `NO_PROXY` honored), and streams (`chat_stream`, `stream_task`). An opener installed with `urllib.request.install_opener()` no longer applies to the other requests of these two clients.

## [0.23.0] - 2026-11-23

### Added
- `HttpClient.upload_file(file_path, title=None, *, timeout_ms=None, pii_policy=None)`: upload a PDF, DOCX, image or text file (`POST /v1/upload-file`, multipart, 10 MB at most for the whole request: file, file name and form fields) from the synchronous client, as `AsyncHttpClient.upload_file` already did. A missing or empty file, or one whose request would exceed the limit, raises `ValidationError` before anything is sent (same rule in `AsyncHttpClient.upload_file`). `MockHttpClient.upload_file` mirrors it.
- `Verdict.INSUFFICIENT_CLAIMS`: the verdict of an answer too short or empty to extract a claim to verify.
- `STREAM_LAGGED`: the `state_name` of the notice the server sends when the stream fell behind the run. It is not a workflow state and not terminal: the run goes on, the terminal event still comes, and `get_task` holds the full run. `stream_task` passes it on and keeps reading.
- `TaskVerification.honesty_signals` (`HonestySignals`), `contract_attestation` (`ContractAttestation`), `failure_reason` and `failure_stage`; `Task.share_id`, `Task.share_url` and `Task.race_result` (`RaceResult`, `RaceCandidate`). All optional, `None` when the server does not send them; the new types are exported from `wauldo`.

### Fixed
- `rag_upload` (sync and async) checked the length of the text in characters against the 10 MB limit, but the limit applies to the request body in bytes: a text of 4 million CJK characters (12 MB) passed the check and was refused by the server. The check now measures the body exactly as it is sent (file name included) and raises `ValidationError` before sending. The body is sent as UTF-8 JSON, like the TypeScript and Rust SDKs (it escaped non-ASCII characters, up to 12 bytes each).
- `AsyncHttpClient.upload_file` set its multipart `Content-Type` on the whole client while the upload was in flight, so a concurrent request of the same client could be sent with it instead of JSON. The content type now goes with the upload's own request only. The upload is also encoded like the synchronous one (a random boundary, quotes and line breaks in the file name replaced, an empty file refused), the file is closed after reading, and it is read off the event loop.
- `wauldo upload` on a `.pdf`, `.docx` or image file raised `AttributeError` (the synchronous client had no `upload_file`), and passed a `tags` argument the upload does not take. It now uploads the file; `--tags` is accepted and ignored, as documents are not tagged.

## [0.22.0] - 2026-11-22

### Added
- `AgentsClient.run_and_wait(agent_id, input, ...)`: run an agent and get the settled `Task` back in one call. The server holds the response for up to `MAX_WAIT_SEC` (50 s), so a quick run comes back verified in a single round-trip; a longer one is followed with `wait_for_task`.
- `AgentsClient.run(..., wait_sec=)` and `get_task(..., wait_sec=)`: the server holds the response until the task settles or the delay elapses (`?wait=`). `AgentRunResponse.task` carries the task when `wait_sec` was given.
- `Task.is_settled` and `TaskStatus.PAUSED_FOR_APPROVAL`.
- `AgentsClient(max_retries=3, retry_backoff_sec=0.5)`: transient failures are retried — 429 and 503 on any call, 500/502/504 and connection failures on `GET` only, so a replayed `POST` can never run an agent twice and a replayed cancel never answers 409 for a cancel that worked. `Retry-After` is honoured (capped at 30 s), the wait otherwise doubles from `retry_backoff_sec` (capped at 8 s, with jitter); timeouts are never retried. `max_retries=0` disables.
- `a2a_invoke` goes through the same request path as the other calls (retries, errors).
- `StateTransition.is_terminal` and `StateTransition.terminal_payload()`: the stream's last event (`TASK_COMPLETED` / `TASK_FAILED` / `TASK_CANCELLED`) carries `task_id`, `status`, `result`, `error` and `verification`, so a streaming client has nothing left to fetch.
- `run(..., webhook_url=, max_retries=, auto_share=)` (and the same keywords on `run_and_wait`): the server POSTs the task to `webhook_url` when the run completes or fails (a private or internal address is refused with a 400); `max_retries` sets the retries of the run on the server (default 3, capped at 10 — not the client's HTTP retries); `auto_share=True` publishes the run at creation and `AgentRunResponse.share_id` / `share_url` carry the link.
- `create(..., custom_preset=)`: an inline workflow at creation, used from the agent's first run (it used to need `create` then `create_revision`).
- `pause_task`, `approve_task`, `reject_task` (optional `reason`), returning `HitlResponse(task_id, previous_status, new_status)`: pause a queued or running task for a human decision, then approve it (it is queued and runs again) or reject it (cancelled). The `reason` (at most 1000 characters) is stored with the decision and listed in `Task.decisions` (`TaskDecision(action, at, reason)`), which keeps the 20 most recent decisions. A task left paused 7 days without a decision is cancelled by the server (`Task.error` is `PAUSED_EXPIRED_ERROR`); approving or rejecting it then answers HTTP 409.
- `resume_task(task_id)`: run a failed or cancelled task again, as a new task (`AgentRunResponse` with the new `task_id`).
- `get_task(..., include_journal=False)`: leave the execution journal out of the response. Not sent by default.
- `AgentsClient` and its companions are exported from `wauldo` (`from wauldo import AgentsClient, Task, TaskVerification, StateTransition, ...`), as are `MemoryClient` and `WorkflowsClient`; `from wauldo.agents import AgentsClient` keeps working. The README's agents section uses the root import and says how `AgentsClient` (deployed agents) differs from `AgentClient` (local MCP server).
- `Task.error_info` and `TaskErrorInfo.parse(error)`: a failed task's `error` (`code: message`) split into its stable `code` and its `message` (`TaskErrorCode`, `TASK_ERROR_CODES`: `invalid_preset`, `invalid_agent_config`, `rate_limited`, `timeout`, `model_unavailable`, `run_failed`). An unknown code is kept as sent; an error that does not start with a code has `code=None`. `Task.error` is unchanged.
- `HttpError`: what `AgentsClient`, `MemoryClient` and `WorkflowsClient` raise on an HTTP error status. It is a `ServerError` (so `except WauldoError` catches it) and still a `urllib.error.HTTPError` with the same message, so existing `except HTTPError` code keeps working; `body` holds the response body.
- `TaskTimeoutError` (exported from `wauldo`), with `task_id`, `last_status` and `timeout`: raised when a wait runs out. It is both an `AgentTimeoutError` and a builtin `TimeoutError`, so existing `except TimeoutError` code keeps working. Its message starts as before, then says the task may still be running and how to keep waiting (`wait_for_task(task_id)` again).

### Fixed
- `cancel_task` sent `DELETE /v1/tasks/:id`, which the server maps to *deleting a finished task*: a running task could not be cancelled, and a finished one was erased. It now sends `PUT` (the server's cancel) and returns the cancelled `Task`. The old behaviour is available as `delete_task`.
- `wait_for_task` and `run_and_wait` gave up after 180 s by default: slower runs were reported as timed out although the server went on to finish them. The default is now 360 s (`DEFAULT_WAIT_TIMEOUT_SEC`), which covers ordinary runs; it is not a bound on how long a run may take. For a long run, pass a larger `timeout_sec`, use `stream_task`, or give the run a `webhook_url`. Each request inside the wait is still a 30 s long poll; the HTTP timeout is unchanged.
- `wait_for_task`, `run_and_wait` and the fallback of `stream_task` raised a bare builtin `TimeoutError`, which `except AgentTimeoutError` (the SDK's documented timeout error) did not catch. They raise `TaskTimeoutError`.
- `stream_task` always ends on the terminal event. When the server has no stream for the task (404: still queued, server restarted) or the stream closes before its last event (connection cut, 30-minute limit), the task is long-polled until it settles (`STREAM_FALLBACK_TIMEOUT_SEC`, waiting out the 429/5xx/refused connections of a server restarting) and a terminal event built from it is yielded — condition `"Already finished"`, same payload, with the verification exactly as the server sent it, and `WITHHELD_RESULT` in place of the result when the stream withheld the run's output (`Task.output_withheld`) — so a loop that stops on `is_terminal` always gets the result. It used to raise the 404, or end without the result. A task paused for approval ends the stream without a terminal event: approve it, then stream again.
- `StateTransition.is_terminal` also requires a terminal `condition` (`"terminal"` or `"Already finished"`, `TERMINAL_CONDITIONS`): a workflow state named `TASK_COMPLETED` no longer ends `stream_task` before the run's real terminal event.
- `Task.output_withheld`: true when the run's stream withheld its output.
- README: the failed-task example sent an unknown or missing code to "Fix the agent". Only `invalid_preset` and `invalid_agent_config` need a change to the agent; every other code, including one this version does not know, is retried, as in the other SDKs.

### Changed
- `AsyncClient.get_analytics_traffic()` requires an administrator credential: the endpoint reports traffic across every account of the server, so any other key or token gets HTTP 403 (`ServerError`, `code=403`).
- **BREAKING:** `wait_for_task` returns a task that is `paused_for_approval` (the caller has to act) instead of raising `TimeoutError` on it. It also long-polls the server (`LONG_POLL_SEC`, 30 s per request) instead of sleeping `poll_interval_sec` between polls, so the result arrives the moment it lands; the sleep remains as the fallback against a server that answers at once.

## [0.21.1] - 2026-11-15

### Changed
- README and package metadata: the RapidAPI example now uses the RapidAPI host (a free-plan key does not work on `api.wauldo.com`), the free tier is 500 verifications/month, claims that could not be checked were removed, and benchmarks link to the public weekly page. No code change.

## [0.21.0] - 2026-11-15

### Added
- `rag_upload` (sync + async) and `upload_file` (async): optional `pii_policy` — `"redact"` (server default) or `"keep"` to store contact details as sent. Unknown values raise `ValidationError`.

### Fixed
- `chat_stream` (sync + async): a failure reported by the server mid-stream (`data: {"error": {...}}`) now raises `ServerError` carrying the server's message and error body. It was skipped, so the stream ended as an empty, apparently successful answer.

### Removed
- **Breaking:** `agents_md` and `mcp_json` are removed from agent create/update and from the agent type. The server never used them and now ignores them; requests that still send them are accepted unchanged.
- **Breaking (async `upload_file`):** the `tags` argument is removed (the server never stored it), and `timeout_ms` / `pii_policy` are keyword-only.

## [0.20.0] - 2026-06-10

### Added
- `fact_check` / `guard` (sync + async): optional `query` and `relevance_mode` params — when `query` is provided, the response carries a `relevance` block (`RelevanceResult`: `score`, `verdict` relevant/partial/off_topic, `rationale`) scoring how well the text answers the question, fully decoupled from the factual verdict. `relevance_warning` explains when relevance could not be computed. Only `relevance_mode="fast"` is supported server-side today.

## [0.19.1] - 2026-06-07

### Fixed
- `fact_check` / `guard`: `source_context` is now **required** (was optional). The server rejects a missing context with 400, so the optional form always failed at runtime. Surfaced by a live dogfooding pass.
- `HttpClient` (sync) now exposes `guard()` — it was missing while the async / TS / Rust clients all had it.
- Async client now raises a clear `ImportError` ("pip install 'wauldo[async]'") when `aiohttp` is missing, instead of a raw `ModuleNotFoundError`.

### Added
- Client-side validation on `fact_check` (empty `text`, empty `source_context`, invalid `mode`) — fails fast with `ValueError` / `ValidationError` instead of a server round-trip.

## [0.19.0] - 2026-06-07

### Added
- `HttpClient.fact_check(text, source_context=None, mode="lexical")` (sync) and `HttpClient.verify_citation(text, sources=None, threshold=None)` — public verify surface on the sync client, mirroring the async client. Targets `POST /v1/fact-check` and `POST /v1/verify`.
- Typed response models `FactCheckResponse`, `ClaimResult`, `VerifyCitationResponse`, `CitationDetail`, `UploadFileResponse` — aligned with the real server DTOs. All exported from `wauldo`.

### Fixed
- `AsyncHttpClient` was unimportable: it referenced `FactCheckResponse` / `VerifyCitationResponse` / `UploadFileResponse`, none of which were defined (`ImportError`). All three now exist.

### Changed
- `AsyncHttpClient.fact_check` is the canonical name; `guard()` kept as a deprecated back-compat alias.

## [0.18.0] - 2026-05-16

### Added
- `WorkflowsClient.update(workflow_id, name, start_at, states, description=None)` — edit a workflow in place via `PATCH /v1/workflows/:id`. Body shape identical to `create`. Server keeps id/tenant_id/created_at, bumps `updated_at` and the monotonic `version`. Closes the SDK-parity gap left when the PATCH endpoint shipped in monorepo commit `54d533b` without the matching SDK method.

## [0.17.0] - 2026-05-14

### Added
- `wauldo.workflows.WorkflowsClient` — six methods covering the Wauldo Workflow Runtime surface (`create`, `list`, `get`, `delete`, `start_run`, `get_run`) plus a `wait_for_run` polling helper. Mirrors the `/v1/workflows*` endpoints shipped in rev 63 (Phase 1+2 runtime: Task / Choice / Wait / Pass / Fail / Succeed state machines).

## [0.16.0] - 2026-05-08

### Added
- **`auto_share=True`** on `wauldo.openai.with_verification(...)`. When set, every verified completion is auto-published as a public share BEFORE returning, and the URL lands on `response.wauldo.share_url` (or `stream.wauldo.share_url` for streaming responses). Honours the per-tenant cap + 30-day TTL (free tier).
- **`tenant=...`** parameter on `with_verification` — passes through to the upstream as `X-RapidAPI-User`. Required when the upstream Wauldo instance has `RAPIDAPI_SECRET` set (production).
- `WauldoFactCheck.share_url: Optional[str]` field surfaced on the response.

### Changed
- The middleware now calls `POST /v1/external-runs` instead of `POST /v1/fact-check`. The new endpoint runs the same fact-check engine + persists the run as a Task + optionally publishes — single round-trip for the full happy path. Fixes a v0.14 / 0.15 wire bug : the middleware was sending `{answer, context}` but the legacy endpoint expected `{text, source_context}`, so prod calls would have surfaced as 400 had they reached real traffic.
- `WauldoFactCheck.from_response` reads `support_score` / `halluc_rate` directly (Task-style verdict shape) instead of mapping from `trust_score` / `hallucination_rate`. Test fixtures using the old keys must be updated.

## [0.15.0] - 2026-05-08

### Changed
- **`wauldo.openai` middleware now supports streaming.** When `stream=True`, the wrapper buffers every chunk's delta content, yields chunks unchanged to the consumer, and computes the verdict ONCE the stream is fully consumed. Access the verdict on the stream object after the loop : `stream.wauldo.verdict`. Async clients (`AsyncOpenAI`) work the same via `async for`.
- Breaking : streaming consumers that previously read `response.wauldo` (always `None` in 0.14.0) should now read `stream.wauldo` AFTER iteration. Consumers who break out of the loop early will see `stream.wauldo == None` (a partial answer would be misleading to fact-check, so the absence is intentional).
- The stream wrapper passes through every other attribute access (`stream.close()`, `stream.response`, etc.) to the underlying iterator unchanged — existing tooling that reads those keeps working.

## [0.14.0] - 2026-05-08

### Added
- `wauldo.openai` — drop-in middleware for the OpenAI SDK. `with_verification(client, wauldo_api_key=...)` wraps any `OpenAI` / `AsyncOpenAI` client so every `chat.completions.create()` call returns a completion with a `.wauldo` attribute carrying `verdict`, `support_score`, `halluc_rate`, `claims_count`, `fact_check_mode`. Fail-open by default (Wauldo down → `response.wauldo.error` set, OpenAI response untouched). Streaming is pass-through (no verdict on a stream — v2 feature). Install via `pip install 'wauldo[openai]'`.

## [0.13.0] - 2026-05-08

### Added
- `AgentsClient.share_task(task_id) -> ShareResponse` — publish a verified run as a public URL (`https://wauldo.com/r/<id>`). Idempotent ; free tier gets a 30-day TTL, paid tenants get `expires_at = None`.
- `AgentsClient.unshare_task(task_id)` — revoke a published run.
- `wauldo.agents_types.ShareResponse` dataclass.

## [0.12.0] - 2026-05-05

### Added
- `AgentsClient.create_revision()`, `list_revisions()`, `get_revision()`, `set_active_revision()` — ECS-style immutable revisions for `custom_preset` agents (O(1) rollback, no LLM cost).
- Types: `AgentRevision`, `CreateRevisionResponse`, `ListRevisionsResponse` in `wauldo.agents_types`.

## [0.11.0] - 2026-04-30

### Added
- `src/wauldo/agents.py` + `agents_types.py` — Tasks API client.
- `src/wauldo/memory.py` — agent memory bindings.
- `src/wauldo/async_client.py` + `async_transport.py` — async HTTP path.
- `src/wauldo/cli.py` — CLI helper.
- `tests/test_agents_memory.py`, `test_agents_types.py`.
- `PUBLISH.md` — release procedure for PyPI.

### Changed
- Repository URL migrated to github.com/wauldoai.

## [0.1.0] - 2026-03-16

### Added
- `HttpClient` — REST API client (OpenAI-compatible)
  - `chat()`, `chat_simple()`, `chat_stream()`, `list_models()`, `embeddings()`
  - `rag_upload()`, `rag_query()`, `rag_ask()`
  - `orchestrate()`, `orchestrate_parallel()`
- `AgentClient` / `AsyncAgentClient` — MCP client (sync + async)
  - `reason()`, `extract_concepts()`, `plan_task()`
  - `chunk_document()`, `retrieve_context()`, `summarize()`
  - `search_knowledge()`, `add_to_knowledge()`
- `Conversation` — automatic chat history management
- `MockHttpClient` — offline testing without server
- Retry with exponential backoff (429/503/network errors)
- Structured logging via `logging.getLogger("wauldo")`
- Pydantic v2 response validation on all endpoints
- Full type hints + py.typed (PEP 561)
- Per-request `timeout_ms` override on `chat()`, `chat_simple()`, `rag_upload()`
- Event hooks: `on_request`, `on_response`, `on_error` callbacks
