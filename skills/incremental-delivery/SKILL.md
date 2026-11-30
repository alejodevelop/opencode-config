---
name: incremental-delivery
description: Control scope and deliver small user-testable vertical slices. Use when planning or implementing a feature, UI, workflow, or Plane work item; when selecting the next increment; or before requesting approval to commit.
---

# Incremental Delivery

Deliver the smallest real increment that lets the user exercise the requested behavior. Optimize for early feedback, not layer completion.

## Scope Gate

- Before editing, state scope in at most two short lines: what will change and what nearby area will remain untouched. Omit routine file inventories and Git history.
- Derive scope only from the request, acceptance criteria, repository constraints, and explicit user decisions.
- Do not add speculative infrastructure, abstractions, integrations, security schemes, configurability, or future-proofing.
- If a necessary change falls outside the stated scope, stop and ask in one sentence naming the change, reason, and risk. History and work items provide context, not permission.
- Prefer the simplest maintainable solution for the current requirement. Do not abstract for hypothetical reuse.

## Slice Gate

Select one thin vertical slice that produces an observable behavior, crosses only required layers, and is independently testable. When UI exists, expose an operable interface as early as possible; do not build the database, API, and frontend as separate horizontal phases.

Use production code by default. Use mocks, fakes, or throwaway prototypes only when explicitly agreed or required by an existing test seam, and state the limitation. If supporting work is unavoidable, implement only the narrowest prerequisite and explain why.

## Test And Approval Loop

For each slice:

1. Invoke `tdd` and follow its red-green vertical-slice loop for automatable behavior. Defer refactoring until the slice is green, then review it under the repository's review process.
2. Run fresh focused checks and broader repository-required checks.
3. Never weaken, delete, skip, or rewrite a failing test merely to obtain green. Change it only for a user-approved requirement change or when demonstrably incorrect; explain why first.
4. Present the behavior, verification evidence, and concise manual test steps.
5. Make the changed UI runnable and wait for the user's manual review. Automated UI tests do not replace it.
   - Browser UI: invoke `narrated-browser-review`.
   - Native Windows UI: invoke `narrated-desktop-review`.
   - Use both when the slice changes both surfaces. If a matching skill or its tools are unavailable, report what is missing and ask whether to set it up or proceed with an unrecorded manual review. Other UI uses manual review without a required capture tool.
6. Wait for explicit approval of this slice. That approval authorizes its commit and push to the work-item branch; work-item approval alone does not.
7. After the approved commit and push, synchronize Plane according to `plane-workitem-development` when applicable.
8. Repeat on the same branch until every planned slice for the work item is approved and validated.

Do not continue while approval or corrections are pending. Report blockers to the user; do not write them to Plane unless explicitly requested.

## Work-Item PR Boundary

Use one PR per work item. Create and hand off that PR only after every planned slice is approved, committed, pushed, and validated. If a PR already exists, pushes may update its branch during the loop, but handoff and review wait until the final slice. A request spanning independent work items uses one branch and PR per work item.

## Approval Request

- **Implemented:** observable behavior.
- **Verified:** commands or checks and results.
- **Try it:** exact manual test steps.
- **Awaiting:** explicit approval to commit and push, or corrections.
