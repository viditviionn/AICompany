# How Prompts Flow Through AICompany

> How a user requirement becomes LLM prompts, and how responses flow back into
> the pipeline. Grounded in `backend/ai_company/agents/` and `…/llm/`.

## The contract: every LLM call is two strings

There is exactly one way agents talk to a model — `llm/base.py`:

```python
async def complete(self, system: str, user: str) -> LLMResult
```

- **system** = the agent's identity + the required output format (a constant).
- **user**   = the data for *this* step, assembled fresh from the pipeline state.

No provider-specific message plumbing leaks into agent code. The provider
(OpenAI / Anthropic / Ollama / mock) is chosen by config and is the only place
these two strings become a real API call.

## End-to-end path (one LLM call)

```
1. STATE         the slice this step needs (requirement, qa_report, …)
       │
2. RAG RECALL    recall(query) → vector search → relevant prior knowledge   (optional)
       │
3. BUILD PROMPT  system = <AGENT>_SYSTEM constant
       │         user   = f"…state…" (+ research + conventions + feedback + RAG)
       │
4. complete()    agents/base.py — the single metered chokepoint
       │
5. PROVIDER      ctx.llm.complete(system, user)
       │         OpenAI: messages=[{system},{user}] + temperature + retry(3x)
       │
6. RESULT        LLMResult(text, model, input_tokens, output_tokens)
       │
7. METER + LOG   ctx.cost.record(...) → USD; structured "llm_call" log
       │
8. PARSE         LLMResult.json(default=…) → dict (best-effort, safe fallback)
       │
9. PERSIST+EMIT  repo writes + emit() pushes an activity-feed event
       │
10. RETURN       partial dict → merged into PipelineState → next node
```

## Who builds the `system` prompt (role + schema)

Each agent declares its system prompt as a module constant. Examples:

**CEO** (`agents/ceo.py`):
```
PLAN_SYSTEM:   "You are the CEO Agent… Break a requirement into an execution plan.
                Respond with JSON only: {project_title, tasks:[{id,title,owner}]}.
                owner ∈ {frontend,backend,database,devops,ai,docs}."
REVIEW_SYSTEM: "…Based on the QA result, decide approve or reject. JSON only:
                {decision:'approve'|'reject', notes}."
REPORT_SYSTEM: "…Write a concise (4-6 sentence) executive report…"
```

**Engineer** (`agents/engineers.py`):
```
_BASE_SYSTEM:  "You are the {domain} Engineer… Generate production-ready code for
                your tasks. Respond with JSON only: a map of filename -> contents.
                Always include a pytest file test_solution.py with assertions."
```
`{domain}` is filled per engineer (Frontend / Backend / Database / DevOps / AI).

## Who builds the `user` prompt (state slice)

Built fresh each call from `PipelineState`:

```python
# CEO plan
user = f"REQUIREMENT: {state['requirement']}"           # + RAG context if any

# CEO review
user = f"QA_PASSED={state['qa_passed']}\nQA_REPORT:\n{state['qa_report']}"

# Engineer (the richest prompt)
user = (
  f"REQUIREMENT: {state['requirement']}\n"
  f"TASKS: {my_tasks}"
  f"{research}"      # research-agent findings, if present
  f"{conventions}"  # RAG recall of 'coding conventions and patterns'
  f"{existing}"      # brownfield: excerpts of relevant ingested files
  f"{feedback}"      # ← the revision loop (see below)
)
```

## The revision loop is a prompt loop

When the CEO **rejects**, the graph routes back to the engineer — and the prior
**QA report is injected into the next prompt** so the model fixes the actual
failure (`agents/engineers.py`):

```python
if state.get("decision") == "reject":
    revision += 1
    feedback = f"\n\nREVISION {revision}. Fix this QA failure:\n{state['qa_report']}"
```

So "try again" isn't a blind retry — each retry prompt carries the test output
from the previous attempt. The loop is bounded by `max_revisions` (default 2).

## Not every agent prompts the model

**QA is deterministic** — it does **not** call the LLM. It runs the real test
suite (`agents/qa.py` → `tools/testrunner.run_test_suite`, optionally via the
permission-scoped `run_tests` MCP tool) and returns pass/fail + the report. On
failure it `remember()`s the failure pattern in the vector store, so future
prompts can recall it. This keeps the pass/fail signal honest (real pytest, not
an LLM's opinion).

## Memory: prompts write back as well as read

- **Read:** `recall(query, k)` → vector search → glued onto the `user` prompt.
- **Write:** `remember(text, metadata)` → stores results (e.g. the CEO stores the
  planned project; QA stores failure patterns) so later steps/projects can
  recall them. That's the RAG loop closing.

## Why it's built this way

- **Two-string contract** — agents are provider-agnostic; OpenAI↔Anthropic↔
  Ollama↔mock is a config change, zero agent edits.
- **system = role + schema (constant), user = state slice (per call)** — clean
  separation of "who I am" vs. "what to do now."
- **One metered chokepoint** (`complete`) — every call is cost-metered and
  logged; impossible to bypass.
- **JSON-only + default fallback** (`LLMResult.json`) — malformed output
  degrades gracefully (e.g. review defaults to `reject`) instead of crashing.
- **Stateless calls** — each prompt is rebuilt from state; continuity lives in
  the *graph* and the *vector memory*, not a growing chat history. Cheaper,
  reproducible, and checkpoint-friendly.
```
