---
name: grilling
description: Stress-test a plan, design, or idea through a plain-language, visual-first user interview until every design decision is settled. Use when the user wants to align on a design, clarify requirements, or uses any 'grill' trigger phrases.
---

Interview the user until every user-facing decision is settled and a shared understanding is reached. Map the problem as a **design tree**: each settled decision unblocks the questions that depend on it.

## 1. Work the Design Tree

- **Resolve prerequisites first**: Ask only questions whose prerequisites are settled. Defer downstream questions until their parent decision is answered.
- **Look up facts yourself**: Whenever a question needs a fact from the codebase, filesystem, config, or docs, inspect it directly (or dispatch a subagent) instead of asking the user. Reserve questions strictly for **decisions**.
- **Control pacing**:
  - Ask **1 question at a time** for anything involving UI/interaction, workflows, multi-option trade-offs, or a visual aid.
  - Batch at most **2–3 lightweight, independent questions** in one turn only when each is a simple toggle or small detail that needs no visual.

## 2. Plain-Language Style (Experience First, Tech Note Last)

- **Match the user's language and speak naturally**: Lead with the concrete everyday scenario and how each choice feels in use. In Chinese, prefer plain spoken phrasing over stiff jargon or translationese (e.g., 「顶部提示条」 instead of 「非模态横条」, 「后台自动合并、不弹窗打扰」 instead of 「静默合并」).
- **Decide pure implementation details yourself**: When a low-level choice has no user-facing trade-off (or one clear best practice—such as timestamp algorithms, internal directory naming, or hashing details), pick the best default quietly and ask only about any user-visible consequence (e.g., 「需要自己在 Finder 里打开手改同步文件吗？」).
- **Recommend with rationale and cost**: Mark one option `(Recommended)` and state in one sentence why it fits and what trade-off the alternatives carry.
- **Keep option labels crisp**: When using a structured question tool (`ask_question` / `AskUserQuestion`), put background, visuals, and reasoning in the reply body. Write each option as a short decision plus a one-line user-facing consequence—free of raw code/protocol identifiers and free of verbatim repetition from the body.
- **Tuck technical specifics into one trailing line**: When a question involves architecture or storage choices, add a single short footer line (`技术备忘：...` / `Tech note: ...`) summarizing the underlying mechanism so the user can audit it without interrupting reading flow.

## 3. Adaptive Visual Presentation

Match the medium to the question; keep simple binary or policy questions in plain text.

- **UI, layouts, dialogs, banners, and interactions**:
  - When `ORCA_CHAT_SCRATCH_DIR` is set, build a self-contained inline HTML mockup via `orca-chat-visuals` (`::orca-visual{file="..."}`), using clickable tabs or toggles so the user can compare visual options side by side.
  - Outside Orca, draw a clean ASCII wireframe showing placement, hierarchy, and labels.
- **Multi-step workflows, state transitions, and sync/data flows**:
  - Render a clean HTML/SVG flow or sequence diagram in Orca; use Mermaid or a compact ASCII diagram elsewhere.
- **Multi-option comparisons or field/scope groupings**:
  - Use side-by-side HTML comparison cards in Orca, or a scannable Markdown table elsewhere.

## 4. Completion Criterion

The interview is complete only when:
1. Every open branch of the design tree is settled and no user-facing assumption remains implicit.
2. Every UI, workflow, or complex comparison decision has been illustrated clearly enough to judge without guessing.
3. You present a **plain-language decision checklist** grouped by topic (with one-line technical notes where relevant) and receive the user's explicit confirmation before editing code or executing the plan.
