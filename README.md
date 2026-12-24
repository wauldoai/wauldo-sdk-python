<p align="center"><img src="https://wauldo.com/img/logo-wauldo.png" alt="Wauldo" width="88"></p>

<h1 align="center">Wauldo Python SDK</h1>

<h3 align="center">Verified AI agents and fact-checking for Python — answers checked against their sources</h3>

<p align="center">
  <strong>An answer alone does not tell you whether its sources back it.</strong><br>
  <strong>Wauldo checks, then returns a verdict and a support score from 0 to 1.</strong>
</p>

<p align="center">
  Check any text against its source, or run an agent and read its answer together with its verification.
</p>

<p align="center">
  <a href="https://pypi.org/project/wauldo/"><img src="https://img.shields.io/pypi/v/wauldo?style=for-the-badge&logo=pypi&logoColor=white&color=3776ab" alt="PyPI"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.9%2B-3776ab?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/wauldoai/wauldo-sdk-python/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/wauldo?style=for-the-badge&color=22c55e" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="https://wauldo.com/docs">Docs</a> ·
  <a href="https://wauldo.com/leaderboard">Benchmarks</a> ·
  <a href="https://wauldo.com/pricing">Pricing</a>
</p>

<p align="center"><sub>Python 3.9+ · typed · one runtime dependency (pydantic v2) · MIT</sub></p>

---

## What this is

Wauldo is an API for AI agents with verification built in: each agent's answer is checked against your documents and comes back with a verdict and a support score from 0 to 1. This package is its official Python client — agents, fact-checking, answers from your documents and OpenAI-compatible chat.

## Quickstart

```bash
pip install wauldo
```

Create a direct API key in [Wauldo Studio](https://wauldo.com/studio/keys). Keep it on a trusted server and pass it as `api_key`; the SDK sends it as a bearer token.

```python
from wauldo import HttpClient

client = HttpClient(
    base_url="https://api.wauldo.com",
    api_key="YOUR_API_KEY",
)
result = client.fact_check(
    text="Returns are accepted within 60 days.",
    source_context="Returns are accepted within 14 days of purchase.",
)
print(result.verdict, result.action)
print(result.claims[0].reason, "-", result.claims[0].evidence)
```

Example output:

```text
rejected block
numerical_mismatch - Returns are accepted within 14 days of purchase.
```

The source says 14 days and the claim says 60: the claim is rejected, the recommended action is to block it, and the reason comes with the passage that contradicts it.

**Then run an agent** (paid plans, see [pricing](https://wauldo.com/pricing)). A run is checked against the documents you uploaded, so the sample uploads the policy first.

```python
from wauldo import AgentsClient, HttpClient

HttpClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY").rag_upload(
    content="Returns are accepted within 14 days of purchase.",
    filename="returns-policy.txt",
)

agents = AgentsClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")
agent = agents.create(
    "support-bot",
    '[agent]\nname = "support-bot"\n[model]\nprovider = "openrouter"\nname = "auto"',
)
task = agents.run_and_wait(agent.id, "Can I return a shirt 30 days after purchase?")
print(task.result)
if task.verification:  # None when the run failed before it was verified
    print(task.verification.verdict, task.verification.support_score)
```

`task.result` is the answer, `verdict` says how far the sources back it (`SAFE`, `PARTIAL`, `CONFLICT`, `UNVERIFIED`, …) and `support_score` goes from 0 to 1 and rises with the share of its claims that the sources support: 0 when they support none, up to 1 when they support all. With no document uploaded there is nothing to check against: the verdict is `UNVERIFIED` and the score is 0. An agent name is unique, so `create` works once per name: [Agents](#agents) below finds the agent again.

## Features

- **Verified agent runs** — create an agent, run it, and get the answer with a verdict, a support score and the claims that were checked.
- **Fact-check of any text** — send a text and its source; get a verdict, a recommended action, and the reason for each rejected claim.
- **Answers from your documents** — upload text or files, ask a question, and read the answer with the passages it rests on, or a refusal when they do not hold the answer.
- **Streaming, webhooks and human approval** — follow a run state by state, receive it on a webhook, or pause it until someone approves.
- **OpenAI-compatible chat** — completions, streaming and a conversation helper on the same client.

## Authentication

One direct API key works with every client, on `https://api.wauldo.com`: pass it as `api_key=`, sent as `Authorization: Bearer`.

```python
from wauldo import AgentsClient, HttpClient

client = HttpClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")
agents = AgentsClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")
```

Every client defaults to `http://localhost:3000`, so pass `base_url` each time. Plans and limits are on the [pricing page](https://wauldo.com/pricing).

`AgentsClient`, `MemoryClient`, `WorkflowsClient` and `HistoryClient` also take `tenant=` for legacy `tig_live_` credentials. For a managed `wld_live_` key, the SDK omits that override and the server derives the account from the key. `POST /v1/embeddings` is not available to managed client keys; the Python client raises `UnsupportedOperationError` (a `ServerError` with code 403) before sending that request.

With a direct key, `client.get_usage()` (`GET /v1/usage`) reports the account's requests this month (`used`, `limit`, `remaining`) and, on the free plans, today (`daily_used`, `daily_limit`, `daily_remaining`). `limit` is `None` on an unmetered plan.

If the account belongs to an organization, `client.get_org_usage()` (`GET /v1/org/usage`) reports this month's requests of each member account (`total_used`, `accounts[].used`). The API operator's admin credential names the organization instead: `client.get_org_usage("org-id")` (without it, HTTP 400). A key of an account outside the organization, or naming another organization, gets HTTP 403.

## Usage

### Agents

```python
from wauldo import AgentsClient

agents = AgentsClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")
# An agent name is unique: create the agent once, then find it again by name.
agent = next((a for a in agents.list().agents if a.name == "support-bot"), None)
if agent is None:
    agent = agents.create(
        "support-bot",
        '[agent]\nname = "support-bot"\n[model]\nprovider = "openrouter"\nname = "auto"',
        description="Answers questions about the return policy",
        preset="general_task",
    )

task = agents.run_and_wait(agent.id, "Can I return a shirt 30 days after purchase?")
print(task.status, task.result)
verification = task.verification
if verification:
    print(verification.verdict, verification.support_score, verification.message)
    for claim in verification.claims:
        print(claim.supported, claim.text)
```

`run_and_wait` is one call: the server holds the response while the run completes, so a quick run comes back verified in a single round-trip. The verdicts are the constants of `Verdict`: `SAFE`, `PARTIAL`, `UNCERTAIN`, `CONFLICT`, `BLOCK`, `UNVERIFIED` and `INSUFFICIENT_CLAIMS`; `message` gives the context when the verdict is not `SAFE`. `preset` names the built-in workflow the agent follows (`general_task` is the default), and `custom_preset=` takes an inline workflow instead. `create` raises `HttpError` when the name is already taken.

To follow a run while it executes, start it with `run` and stream its states:

```python
run = agents.run(agent.id, "Can I return a shirt 30 days after purchase?")
for event in agents.stream_task(run.task_id):
    print(event.state_name, f"{event.duration_ms} ms")
    if event.is_terminal:  # the last event carries the result and the verification
        payload = event.terminal_payload()  # None when the server withheld the output
        print(payload["result"] if payload else event.condition)
```

An event named `STREAM_LAGGED` is a notice, not a state: the stream fell behind, the run goes on, and the terminal event still comes.

<details>
<summary>Webhooks, sharing and timeouts</summary>

```python
from wauldo import TaskTimeoutError

# No polling: the server POSTs the task to your URL when the run ends.
run = agents.run(
    agent.id,
    "Can I return a shirt 30 days after purchase?",
    webhook_url="https://example.com/hooks/wauldo",
    auto_share=True,  # also publish the run: a public link comes back with it
)
print(run.share_url)

# Waiting has a limit (360 s by default); the task keeps running past it.
try:
    task = agents.wait_for_task(run.task_id, timeout_sec=60)
except TaskTimeoutError as e:  # also a builtin TimeoutError
    print(f"{e.task_id} is still {e.last_status}")
    task = agents.wait_for_task(e.task_id)  # keep waiting
```

The webhook URL must be a public `http(s)` address. A shared link expires 30 days after it is published; `unshare_task` withdraws it earlier. For a long run, pass a larger `timeout_sec`, stream it, or use a webhook.

</details>

<details>
<summary>Human approval</summary>

```python
run = agents.run(agent.id, "Can I return a shirt 30 days after purchase?")
agents.pause_task(run.task_id, reason="check the answer before it is sent")
agents.approve_task(run.task_id)  # it runs again; agents.reject_task(run.task_id) cancels it
task = agents.wait_for_task(run.task_id)
print([(decision.action, decision.reason) for decision in task.decisions])
```

`wait_for_task` and `run_and_wait` return as soon as a task is paused (`task.status == "paused_for_approval"`). A task left paused 7 days without a decision is cancelled.

</details>

<details>
<summary>Failed tasks and error codes</summary>

```python
# A failed task is not an exception: its error is "code: message", parsed for you.
if task.status == "failed":
    info = task.error_info                 # TaskErrorInfo(code, message), or None
    if info and info.code in ("invalid_preset", "invalid_agent_config"):
        print(f"Fix the agent: {info.message}")
    else:                                  # any other code, known or new: transient
        retry = agents.resume_task(task.task_id)  # run it again, as a new task
```

| `error_info.code` | Meaning | What to do |
|---|---|---|
| `invalid_preset` | The agent names a workflow preset that does not exist | Fix the agent |
| `invalid_agent_config` | The agent's inline workflow could not be loaded | Fix the agent |
| `input_too_large` | The request is too large for the model | Shorten the prompt or use fewer or smaller documents |
| `input_refused` | The model provider's content filter refused the request | Rephrase it: the same request is refused again. It still counts against your quota |
| `rate_limited` | The model service is saturated | Retry in a few minutes |
| `timeout` | The run did not finish within its time limit | Retry, or simplify the request. If a model call got no answer, the request does not count against your quota; if the run as a whole ran out of time, it does |
| `model_unavailable` | The model service is temporarily unavailable | Retry later |
| `sources_unavailable` | Your documents could not be read, so no answer was given | Retry later: the request does not count against your quota |
| `run_failed` | The run failed for another reason | Retry in a few minutes; if it keeps failing, contact support with the run's id: the task id, the workflow execution id, or the X-Trace-Id of the request that ran it |

New codes may be added: handle an unknown one like `run_failed`. An error that does not start with a code (a task cancelled after 7 days without an approval decision) has `code` set to `None` and the whole error in `message`.

</details>

### Fact-check any text

```python
from wauldo import HttpClient

client = HttpClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")

result = client.fact_check(
    text="Returns are accepted within 60 days.",
    source_context="Returns are accepted within 14 days of purchase.",
)
print(result.verdict, result.action)  # rejected block
print(f"{result.supported_claims}/{result.total_claims} claims supported")
for claim in result.claims:
    print(claim.verdict, claim.reason, "-", claim.text)
```

`verdict` is `verified`, `weak` or `rejected`; `action` is `allow`, `review` or `block`. The default `mode="lexical"` is the fastest: it accepts a claim on its wording, and a meaning check can still reject it, never accept it; `"hybrid"` and `"semantic"` also accept on meaning. A claim counts as supported (`supported`, `supported_claims`) when it is `verified`, or `weak` once every claim went through that meaning check; never when two sources disagree on it (`conflicting_sources`), nor while `support_check_warning` says the check was incomplete. `guard` is an alias of `fact_check`.

Pass the user's question as `query` to also learn whether the text answers it. A text can be fully verified and still off-topic: `relevance` never changes the factual verdict. Read it through its `verdict`, not through the raw `score`.

```python
result = client.fact_check(
    text="Returns are accepted within 14 days of purchase.",
    source_context="Returns are accepted within 14 days of purchase.",
    query="Can I return a shirt 30 days after purchase?",
)
print(result.verdict)  # verified
if result.relevance:  # None when relevance could not be computed
    print(result.relevance.verdict)  # relevant | partial | off_topic
else:
    print(result.relevance_warning)
```

### Answers from your documents

```python
from wauldo import HttpClient

client = HttpClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")

doc = client.rag_upload(
    content="Returns are accepted within 14 days of purchase.",
    filename="returns-policy.txt",
)
print(doc.document_id, doc.chunks_count)

result = client.rag_query("What is the refund policy?")
print(result.answer)
print(result.get_grounded(), result.get_confidence())
for source in result.sources:
    print(f"{source.score:.2f}", source.content[:80])
```

When the passages do not hold the answer, `answer` says that the documents lack the evidence instead of guessing. `get_grounded()` says whether the answer rests on the retrieved passages, and `get_confidence()` is the estimate, from 0 to 1, that those passages answer the question; `result.audit` holds the rest of the audit trail. In it, `sources_conflicts` lists passages that give two figures for the same thing, on a sentence the answer repeats from one of them or in which it gives both: two sentences to read, not a ruling (`None`: none was found, not that your documents agree), and `degraded` is `True` when the estimate was read by a simpler reader than usual (`reading_method` and `degradation_reason` say which and why). A file (PDF, DOCX, image or text, 10 MB at most) goes through `client.upload_file("returns-policy.pdf", title="Returns policy")`: the server extracts its text. The server replaces the personal data it detects (emails, phone numbers, card numbers, IBANs, social security numbers) with placeholders before indexing; pass `pii_policy="keep"` to store the text as sent. To ask only some documents, pass their ids: `client.rag_query("What is the refund policy?", document_ids=[doc.document_id])`; `result.audit.document_ids` echoes them. For a follow-up question, pass the conversation before it: `client.rag_query("And for the Pro plan?", messages=[{"role": "user", "content": "How much is Starter?"}, {"role": "assistant", "content": "Starter costs 9 euros."}])`; the server rewrites the question to stand alone, then searches and answers that rewrite, and `result.audit.standalone_query` shows the rewrite. To search a part of your documents by subject or date, tag them at upload (`client.rag_upload(text, tags=["hr", "contracts"])`, or `tags=` on `upload_file`) and pass filters: `client.rag_query("What is the notice period?", filters={"tags": ["hr"], "indexed_from": "2025-01-01"})` searches only the documents carrying one of the tags, first indexed on or after that day (`indexed_before` ends the range, excluded); `result.audit.documents_matched` counts the documents selected. To cite a pasted text under the place it comes from, pass it at upload: `client.rag_upload(text, source_url="https://example.com/refunds")`.

To let each of your users read only some documents, give each document the groups allowed to read it (`client.rag_upload(text, access_groups=["hr"])`, or `access_groups=` on `upload_file`; `client.set_document_access(doc_id, ["hr", "management"])` changes them later, `[]` opens the document to everyone) and pass the groups of the person asking: `client.rag_query("What is the notice period?", access=["hr"])` reads only the documents without groups and those allowing one of these. Your application says who belongs to which group; a question without `access` reads every document, and `access=[]` is a person in no group. Chat and agent runs take the same groups: `ChatRequest(..., access=["hr"])` and `agents.run(agent_id, text, access=["hr"])` (also on `run_and_wait`) read, and check their answer against, only the documents open to that person.

### Chat and streaming

```python
from wauldo import ChatRequest, HttpChatMessage, HttpClient

client = HttpClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")

print(client.chat_simple("auto", "Write a one-line greeting for a support chat."))

request = ChatRequest(
    model="auto",
    messages=[
        HttpChatMessage.system("Answer as the support desk of an online shop, in one sentence."),
        HttpChatMessage.user("Write a one-line greeting for a support chat."),
    ],
)
for chunk in client.chat_stream(request):
    print(chunk, end="", flush=True)

conversation = client.conversation(system="Answer in one short sentence.", model="auto")
print(conversation.say("Write a one-line greeting for a support chat."))
print(conversation.say("Make it more formal."))  # the history is sent with each turn
```

`client.chat(request)` returns the whole `ChatResponse` and `client.list_models()` the available models. A `ChatResponse` has no verification field: to check a reply, pass its text to `fact_check` with the source it should rest on.

### More clients

All are imported from `wauldo`. The first three take `base_url`, `api_key` and `tenant` like `AgentsClient`, and `MockHttpClient` takes no argument; the [docs](https://wauldo.com/docs) describe the memory and workflow endpoints.

| Client | What it covers |
|---|---|
| `MemoryClient` | Key-value memory by namespace: `set`, `get`, `list`, `search`, `delete` |
| `WorkflowsClient` | State-machine workflows: `create`, `start_run`, `wait_for_run` |
| `HistoryClient` | The log of finished tasks: `list`, `iter_pages`, `export` (CSV, JSONL or JSON), `delete_task` |
| `MockHttpClient` | A stand-in for `HttpClient` in tests: fixed chat, embedding and document responses, no server |

### Language-specific notes

- The clients are synchronous and built on the standard library, with no HTTP dependency. The package exports no asynchronous HTTP client.
- `get_insights`, `get_analytics` and `get_analytics_traffic` exist only on the asynchronous client, `wauldo.async_client.AsyncHttpClient` (needs `pip install aiohttp`): neither `HttpClient`, `MockHttpClient` nor the TypeScript and Rust SDKs have them, and the two analytics methods need an administrator credential.
- `HttpClient` and `AgentsClient` keep their HTTPS connections open between calls: reuse one client, and close its connections with `client.close()` or a `with` block when you are done (`with HttpClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY") as client:`). The client stays usable after `close()`; without it, the connections close when the garbage collector frees the client.
- Responses are typed (`py.typed` is shipped): pydantic models from `HttpClient`, dataclasses from `AgentsClient`.
- Optional OpenAI middleware: `pip install 'wauldo[openai]'`, then `wauldo.openai.with_verification(client, wauldo_api_key="YOUR_API_KEY")` wraps an OpenAI client so that each completion carries a `.wauldo` attribute with its `verdict` and `support_score`.
- `AgentsClient` (plural) runs deployed agents over the API. `AgentClient` and `AsyncAgentClient` are different: they talk to a local MCP server.

## Error handling

| Exception | Raised when | Also carries |
|---|---|---|
| `WauldoError` | Base class of every error below | `message`, `code` |
| `ServerError` | `HttpClient` got an HTTP error status | `code` (the status) |
| `HttpError` | An HTTP client got an HTTP error status; a `ServerError` and a `urllib.error.HTTPError` | `code`, `body`, `headers` |
| `RateLimitError` | Any HTTP client received a final 429 response | `retry_after`, `limit`, `remaining`, `reset_at`; also an `HttpError` |
| `AgentTimeoutError` | A request of `HttpClient` timed out | |
| `TaskTimeoutError` | A wait on a task ran out; an `AgentTimeoutError` and a builtin `TimeoutError` | `task_id`, `last_status`, `timeout` |
| `AgentConnectionError` | `HttpClient` could not reach the server | |
| `ValidationError` | An argument was refused before anything was sent | `field` |

```python
from urllib.error import URLError

from wauldo import AgentsClient, HttpError, RateLimitError, TaskTimeoutError

agents = AgentsClient(base_url="https://api.wauldo.com", api_key="YOUR_API_KEY")

try:
    task = agents.run_and_wait("YOUR_AGENT_ID", "Can I return a shirt 30 days after purchase?")
except RateLimitError as e:
    print(e.retry_after, e.remaining)
except HttpError as e:
    print(e.code, e.body)  # the HTTP status and the server's JSON error
except TaskTimeoutError as e:
    task = agents.wait_for_task(e.task_id)  # the task is still running: keep waiting
except (URLError, TimeoutError) as e:  # server unreachable, or no answer within `timeout`
    print(f"Network error: {e}")
```

A failed task is not an exception: read `task.error_info` (see "Failed tasks and error codes" under [Agents](#agents)). `fact_check` raises a plain `ValueError` for an empty text, an empty source or an unknown mode. `AgentsClient`, `MemoryClient`, `WorkflowsClient` and `HistoryClient` raise `urllib.error.URLError` when the server cannot be reached and a builtin `TimeoutError` when a request gets no answer within `timeout`; neither is a `WauldoError`.

**Retries.** `AgentsClient` retries up to 3 times (`max_retries=3`): a 429 or 503 on any call, and a 500, 502, 504 or connection failure on a `GET` only, so a `POST` is never replayed after a 500, 502 or 504 and an agent never runs twice. `Retry-After` is honoured, timeouts are not retried, and `max_retries=0` turns retries off. `HttpClient` makes up to 3 attempts in all (`max_retries=3` counts attempts: `1` means no retry) on a 429, 500, 502, 503, 504 or connection failure, whatever the method, and honours `Retry-After` on a 429. `MemoryClient`, `WorkflowsClient` and `HistoryClient` do not retry.

**Timeouts.** Each request has 120 seconds by default (`timeout=`, in seconds; 60 for `MemoryClient` and `HistoryClient`); `chat`, `rag_upload`, `upload_file` and `rag_query` also take `timeout_ms=` for one call. `run_and_wait` and `wait_for_task` wait 360 seconds by default (`timeout_sec=`), then raise `TaskTimeoutError` while the task keeps running.

## Requirements and versioning

[![Release workflow](https://img.shields.io/github/actions/workflow/status/wauldoai/wauldo-sdk-python/publish.yml?style=flat-square&label=release&logo=github)](https://github.com/wauldoai/wauldo-sdk-python/actions/workflows/publish.yml)
[![pydantic v2](https://img.shields.io/badge/pydantic-v2-e92063?style=flat-square&logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)

- Python 3.9 or later. One runtime dependency: pydantic 2.
- The package is in its 0.x series: a minor version can carry a breaking change, and each one is marked in the [changelog](https://github.com/wauldoai/wauldo-sdk-python/blob/main/CHANGELOG.md).

## Contributing

Found a bug? Have a feature request? [Open an issue](https://github.com/wauldoai/wauldo-sdk-python/issues).

---

## Related

- **[wauldo.com](https://wauldo.com)** — the platform
- **[wauldo.com/leaderboard](https://wauldo.com/leaderboard)** — public benchmark, each run listed with its date
- **[wauldo-sdk-js](https://github.com/wauldoai/wauldo-sdk-js)** · **[wauldo-sdk-rust](https://github.com/wauldoai/wauldo-sdk-rust)** — the same API in TypeScript and Rust
- **[wauldo-leaderboard](https://github.com/wauldoai/wauldo-leaderboard)** — the benchmark runner, MIT

---

## License

MIT — see [LICENSE](https://github.com/wauldoai/wauldo-sdk-python/blob/main/LICENSE).

<p align="center"><sub>Built by the Wauldo team. If it is useful to you, a star helps others find it.</sub></p>
