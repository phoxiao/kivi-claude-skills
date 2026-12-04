---
name: wayfinder
description: Plan a huge chunk of work (more than one agent session can hold) as a shared map of decision tickets on your issue tracker, and resolve them one at a time until the way to the destination is clear.
disable-model-invocation: true
---

A loose idea has arrived, too big for one agent session, and wrapped in fog: the way from here to the **destination** isn't visible yet. Wayfinding is about finding that way, not charging at the destination. This skill charts the way as a **shared map** on the repo's issue tracker, then works its **decision tickets** (questions whose resolution is a decision, not slices of a build to execute) one at a time until the route is clear.

The destination varies per effort, and naming it is the first act of charting: it shapes every ticket. It might be a spec to hand off and iterate on, a decision to lock before planning starts, or a change made in place like a data-structure migration. The map is domain-agnostic: engineering work, course content, whatever fits the shape.

## Plan, don't do

Wayfinder is **planning** by default: each ticket resolves a decision, and the map is done when the way is clear, with nothing left to decide before someone goes and does the thing. The pull to just do the work is usually the signal you've reached the edge of the map and it's time to hand off. An effort can override this in its **Notes**, carrying execution into the map itself, but absent that, produce decisions, not deliverables.

## Human-facing presentation

Wayfinder coordinates both **humans** (who orient, decide, and judge trade-offs) and **future agent sessions** (who rely on exact technical facts). Keep the two layers distinct:

- **Refer by name**: Every map and ticket has a **name** (its title). In everything the human reads (narration, summaries, `Decisions so far`), refer to it by title with its link inside—never by a bare id, number, or slug.
- **Plain language at the surface, precision in depth**:
  - Match the user's language. Keep internal mechanism terms (`HITL`, `AFK`, `frontier`, `fog of war`, `wayfinder:*`) in tracker metadata and agent reasoning; translate them into natural everyday phrasing when speaking to the user (e.g., in Chinese: 「需要和你一起拍板」「我先后台查清楚」「现在就能推进」「后面再细化」「不在本次范围」).
  - Frame ticket titles, `## Question` openings, `Decisions so far` entries, and chat summaries around the concrete user/product impact first (what is being decided, what is feasible, what changes in practice). When protocol or architecture specifics matter, tuck them into a single trailing `技术备忘：` / `Tech note:` line.
  - Keep **full technical precision** (exact constraints, API behavior, file paths, primary-source citations) inside the ticket's `## Answer` and linked research docs so downstream sessions never lose fidelity.
  - Defer live interview mechanics (pacing, option labels, per-question mockups, confirmation checklists) to the `grilling` skill whenever it runs.
- **Visual map overview**: At three moments—**before creating the map/tickets (chart preview)**, **when opening a map the human hasn't oriented to in this session**, and **after closing a ticket**—render a visual status & dependency overview (Destination, Done, Ready now, Blocked, Not yet specified, Out of scope, and blocking links):
  - When `ORCA_CHAT_SCRATCH_DIR` is set, build a self-contained inline HTML map/dependency board via `orca-chat-visuals` (`::orca-visual{file="..."}`) with status grouping, dependency links, and clickable ticket takeaways.
  - Outside Orca, render a clean Mermaid dependency graph (`flowchart LR` or `flowchart TD`, quoting labels that contain punctuation) or a compact Markdown status table with dependencies.
  - Always include this in chat—especially for `local-markdown` trackers that lack a visual issue-tracker UI.

## The Map

The map is a single issue on this repo's issue tracker, labelled `wayfinder:map`, the canonical artifact. Its tickets are child issues of the map.

The map is an **index**, not a store. It lists the decisions made and points at the tickets that hold their detail; a decision lives in exactly one place, its ticket, so the map never restates it, only gists it and links.

**Where the map, its child tickets, blocking, and frontier queries physically live is tracker-specific.** The issue tracker should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`. Consult the tracker doc's "Wayfinding operations" section for how _this_ repo expresses them. If no tracker has been provided, default to the local-markdown tracker.

### The map body

The whole map at low resolution, loaded once per session. Open tickets are **not** listed: they are open child issues, found by query.

```markdown
## Destination

<what reaching the end of this map looks like: the spec, decision, or change this effort is finding its way to. One or two lines; every session orients to it before choosing a ticket.>

## Notes

<domain; skills every session should consult; standing preferences for this effort>

## Decisions so far

<!-- the index: one line per closed ticket — plain-language takeaway first (what this means for the product/plan) + optional short tech note, linking the ticket for full detail -->

- [<closed ticket title>](link): <plain-language gist of the answer; optional short tech note>

## Not yet specified

<!-- see "Fog of war": in-scope fog you can't ticket yet; graduates as the frontier advances -->

## Out of scope

<!-- see "Out of scope": work ruled beyond the destination; closed, never graduates -->
```

### Tickets

Each ticket is a **child issue** of the map; the tracker's issue id is its identity. Its body is the question, sized to one 100K token agent session:

```markdown
## Question

<the decision or investigation this ticket resolves — lead with the concrete user/product question, plus an optional short tech note>
```

Each ticket carries a `wayfinder:<type>` label (or `Type:` field in local-markdown), one of `research`, `prototype`, `grilling`, `task` (see [Ticket Types](#ticket-types)). `wayfinder:` labels are the only labels a map and its tickets carry, never a triage label like `ready-for-agent`: they are decisions, not implementation work.

A session **claims** a ticket by assigning it to the dev driving the map (or setting `Status: claimed` in local-markdown), **first**, before any work, so concurrent sessions skip it. That assignee/claim _is_ the lock: an open, unassigned ticket is unclaimed.

Blocking uses the tracker's **native** dependency relationship when available, so tracker UIs render the frontier visually. Trackers without native blocking fall back to a body convention (such as `Blocked by:` in local-markdown), and the chat-side [Visual map overview](#human-facing-presentation) bridges the gap. A ticket is **unblocked** when every ticket blocking it is closed; the **frontier** is the open, unblocked, unclaimed children, the edge of the known.

The answer isn't part of the initial body; it's recorded on resolution (see [Work through the map](#work-through-the-map)). Assets created while resolving a ticket are linked from the issue, not pasted in.

## Ticket Types

Every ticket is either **HITL** (human in the loop, worked _with_ a human who speaks for themselves) or **AFK**, driven by the agent alone. A HITL ticket only resolves through that live exchange; the agent never stands in for the human's side of it (a grilling agent that answers its own questions has broken this).

- **Research** (AFK): Reading documentation, third-party APIs, or local resources like knowledge bases to surface a fact a decision waits on. Resolved by a subagent that invokes the `research` skill. Use when knowledge outside the current working directory is required. Keep full primary-source detail in the research doc and ticket `## Answer`, and report back to the user (and `Decisions so far`) with the plain-language takeaway first + optional short tech note.
- **Prototype** (HITL): Raise the fidelity of the discussion by making a cheap, rough, concrete artifact to react to (an outline, a rough take, a stub, or UI/logic code) by invoking the `prototype` skill. Links the prototype as an asset. Use when "how should it look" or "how should it behave" is the key question.
- **Grilling** (HITL): Conversation. The default case. Always invoke both the `grilling` and `domain-modeling` skills.
- **Task** (HITL or AFK): Manual work that must happen before a _decision_ can be made: nothing to decide, prototype, or research, but the discussion is blocked until it's done. Signing up for a service so its API can be judged, provisioning access, moving data so its shape can be seen. This is the one type that _does_ rather than decides, and it earns its place by unblocking a decision, not by delivering the destination. The agent drives it alone where it can (AFK); otherwise it hands the human a precise checklist (HITL). Resolved when the work is done; the answer records what was done and any resulting facts (credentials location, new URLs, row counts) later tickets depend on, summarized in plain language in `Decisions so far`.

## Fog of war

The map is _deliberately_ incomplete: don't chart what you can't yet see. Beyond the live tickets lies the **fog of war**: the dim view of decisions and investigations you can tell are coming but can't yet pin down, because they hang on questions still open. Resolving a ticket clears the fog ahead of it, graduating whatever's now specifiable into fresh tickets, one at a time, until the way to the destination is clear and no tickets remain.

The map's **Not yet specified** section is where that dim view is written down: the suspected question, the area to revisit later. It's the undiscovered frontier _toward_ the destination: everything here is in scope, just not sharp enough to ticket. Write as loosely or as fully as the view allows; it doubles as a signpost for collaborators reading where the effort is headed.

**Fog or ticket?** The test is whether you can state the question precisely now, _not_ whether you can answer it now.

- **Ticket when** the question is already sharp, even if it's blocked and you can't act on it yet.
- **Not yet specified when** you can't yet phrase it that sharply. Don't pre-slice the fog into ticket-sized pieces: it's coarser than a ticket, and one patch may graduate into several tickets, or none, once the frontier reaches it.

**Not yet specified** excludes what's already decided (`Decisions so far`), what's already a live ticket, and what's out of scope (the next section).

## Out of scope

Fog only ever gathers _toward_ the destination. The destination fixes the scope, so work beyond it is **out of scope**: it isn't fog, and it doesn't belong in **Not yet specified**. It gets its own **Out of scope** section on the map: work you've consciously ruled out of _this_ effort. Scope, not sharpness, lands it here.

Out-of-scope work never graduates (the frontier stops at the destination), so it returns only if the destination is redrawn, and then as a fresh effort, not a resumption.

Ruling something out of scope is a scoping act, not a step on the route. When a ticket that already exists turns out to sit past the destination (mis-scoped in while charting, or exposed by a resolution), **close it** (a closed ticket is unambiguously off the frontier) and leave one line in the **Out of scope** section: the gist plus why it's out of scope, linking the closed ticket. It stays out of **Decisions so far**, which records the route actually walked; a scope boundary isn't a step on it.

## Invocation

Two modes. Either way, **never resolve more than one ticket per session**, with the exception of research tickets.

### Chart the map

User invokes with a loose idea.

1. **Name the destination.** Invoke both the `grilling` and `domain-modeling` skills to pin down what this map is finding its way to: the spec, decision, or change. The destination fixes the scope, so settle it first.
2. **Map the frontier.** Run `grilling` **breadth-first**: scan across the whole space rather than diving deep on any one thread, surfacing the open decisions and the first steps takeable now—while still honoring `grilling`'s pacing (walk one boundary or topic at a time rather than dumping a batch of heavy questions). **If this surfaces no fog** (the way to the destination is already clear, the whole journey small enough for one session), you don't need a map. Stop and ask the user how they'd like to proceed.
3. **Preview and confirm the map.** Share a plain-language [Visual map overview](#human-facing-presentation) of the planned map (Destination, initial tickets & dependencies, background research to launch, Not yet specified, and Out of scope) and get the user's nod before bulk-creating issues and firing subagents.
4. **Create the map and tickets.** Create the map (`wayfinder:map`) with Destination, Notes, empty Decisions-so-far, and the fog in **Not yet specified**. Create the tickets you can specify now as child issues of the map, then wire blocking edges in a **second pass** (issues need ids before they can reference each other). Write cross-references in that pass too, with real ids: a placeholder `#<n>` auto-links to an unrelated issue. Wiring sorts them into ready and blocked; everything you can't yet specify stays in **Not yet specified**.
5. **Fire the research subagents.** For each `research` ticket you just created, launch a fresh-context subagent that invokes the `research` skill to resolve it in parallel. Capture its detailed findings per the repo's convention—on a throwaway `research/<name>` branch pushed with no PR in git-backed trackers, or in the local research folder for `local-markdown` workspaces—with a context pointer from the ticket. When research finishes, update the map and report back with the plain-language takeaway first + optional short tech note.
6. **Stop.** If research tickets resolved and changed the map, share the refreshed [Visual map overview](#human-facing-presentation); otherwise link to the created map and stop: charting is one session's work; it hand-resolves nothing.

### Work through the map

User invokes with a map (URL, path, or number). A ticket is **optional**: without one, you pick the next decision, not the user.

1. Load the **map**: the low-res view, not every ticket body. If the human hasn't seen the map's current state in this session, briefly orient them with a plain-language status and [Visual map overview](#human-facing-presentation).
2. Choose the ticket. If the user named one, use it. Otherwise take the first frontier ticket in order. **Claim it** before any work.
3. Resolve it as the type its `wayfinder:<type>` label (or `Type:` field) names (see [Ticket Types](#ticket-types)). Read the type metadata, not just the body: the body never states the type. **Zoom as needed**: fetch the full body of any related or closed ticket on demand; invoke whichever skills the `## Notes` block names. If in doubt, invoke both `grilling` and `domain-modeling`.
4. Record the resolution: post the complete, precise answer (for future sessions) as a **resolution comment** / `## Answer`, **close** the issue, and **append a plain-language context pointer** (+ optional short tech note) to the map's `Decisions so far`.
5. Update the frontier and wrap up: add newly-surfaced tickets (create-then-wire); graduate any fog the answer has made specifiable, clearing each graduated patch from **Not yet specified** so it lives only as its new ticket. If the answer reveals that a ticket (this one or another) sits beyond the destination, **rule it out of scope** rather than resolving it on the route. If the decision invalidates other parts of the map, update or delete those tickets. Finish with a concise plain-language summary and updated [Visual map overview](#human-facing-presentation) showing what closed, what just unlocked, and the recommended next ticket.

The user may run unblocked tickets in parallel, so expect other sessions to be editing the tracker concurrently.
