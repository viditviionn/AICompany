# How the AI Company Runs a Project (LangGraph, in plain English)

> A one-page, non-technical guide to how AICompany turns a requirement into a
> pull request. For the deep version, see the architecture doc.

## The big idea: it's a board game, not a to-do list

- There's **one shared board** (the "state") — it holds the requirement, the
  task list, whether tests passed, the decision, the revision count.
- Each **square** is a worker (an agent): Research, CEO, Engineers, QA, Docs.
- **Arrows** say which square comes next.
- A **referee** (LangGraph) moves the piece around, updating the board at each
  square, until it reaches the end.

LangGraph = the referee + the board + the arrows.

## The flow

```
                ┌──────────┐
   START  ─────▶│ RESEARCH │   gather facts to ground the work
                └────┬─────┘
                     ▼
                ┌──────────┐
                │   PLAN   │   CEO splits the requirement into tasks
                └────┬─────┘
                     ▼
              ⏸ (optional) PLAN APPROVAL  ── a human can edit/approve the plan
                     ▼
                ┌──────────┐
            ┌──▶│  BUILD   │   each task → the right engineer
            │   └────┬─────┘      (frontend / backend / database / devops / ai)
            │        ▼
            │   ┌──────────┐
            │   │   TEST   │   QA runs the tests (pass / fail)
            │   └────┬─────┘
            │        ▼
            │   ┌──────────┐
            │   │  REVIEW  │   CEO reviews   ⏸ (optional) human approval
            │   └────┬─────┘
            │        │
            │   not good? ───┐
            └────────────────┘   go BACK and try again
                     │              (give up after 2 tries)
                 looks good
                     ▼
                ┌──────────┐
                │   DOCS    │   README / API / changelog
                └────┬─────┘
                     ▼
                ┌──────────┐
                │ OPEN PR   │   DevOps opens the pull request
                └────┬─────┘
                     ▼
                ┌──────────┐
                │  REPORT   │   CEO writes the final summary
                └────┬─────┘
                     ▼
                    END
```

## Why a "board game" and not a straight script

Because the flow **loops and branches**:

- **Loop:** if the tests/review fail, it goes **back to BUILD** and tries again
  (up to a limit). A plain step-1-2-3 script can't loop back cleanly.
- **Branch:** after REVIEW it goes one of three ways — approve → docs, reject →
  retry, or give up after too many tries.

Drawing this as arrows keeps the logic readable instead of buried in code.

## The one clever idea inside

- The **shared board** holds only **plain facts** (text, true/false, numbers) —
  things you could write on paper.
- The **live tools** (database, the AI model, the live activity feed) are kept
  **separate** and handed to each worker on the side.

Why split them? So the game can **pause, save the board, and resume later** —
you can save facts on paper, but you can't "save" a live database connection.

## Where we are today (honest version)

- We use LangGraph for the **shape** — the board, the squares, the loop. ✅
- We don't yet use its fancier built-ins (auto save/resume, streaming); we built
  simple hand-made versions instead.
- It's structured so we can adopt the real powers **later, without a rewrite** —
  that's the main reason it's there.

## One-line summary

LangGraph is the **board-game referee**: it knows the arrows, moves the piece,
updates the shared board, and sends players **back a few squares** when QA fails.
