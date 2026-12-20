# sousbot: Vision

> You are the head chef; the agents run the line.
> This file holds the parts that should rarely change.
> The sequence, current decisions and open questions live in the map issue.

## What it is

An open-source agent system for people who know the problem better than the code.
You plan the product and each feature in conversation. Agents then build, review and
verify on their own, stopping only for decisions that need your expertise. It stays
safe around anything that touches the real world, and it checks that the work is in
real use before moving on.

## Who it is for

People with deep knowledge of a domain (operations, finance, health, retail, research)
who build software for that domain with coding agents, and want the agents to do the
building without giving up control of what matters.

It is not built for professional developers, but nothing stops them using it.

## What it does differently

- **A vision that carries the whole product.** Most agent workflows start from a
  feature or an issue. This one starts from a product vision and keeps it current, so
  an app can be built from scratch over many features without losing the thread.
- **Safe around real-world side effects.** Live writes, deletes, uploads and anything
  tests cannot verify always stop for a person. A per-app stop list is checked in code,
  not left to the agent's judgment.
- **Verification first.** Every claim an agent makes is rechecked by code or by a fresh
  agent before anything moves on.
- **Done means in real use.** A feature is finished when it is being used for real, not
  when it merges.
- **Measured.** Every run records time, turns, usage, your hands-on minutes and the
  outcome, so claims about the system rest on numbers.
- **Built from the best of what exists.** It combines proven practices from Superpowers,
  Matt Pocock's skills, pstack, agent-skills, super-board and yeschef (see CREDITS.md) into one
  loop for building whole apps.

## Success

**For apps built with it**
- A small app reaches a working MVP within 1 to 2 days of an approved brief, and is in
  real use within about a week.
- Stretch: a tiny app reaches MVP the same day.

**For the framework itself**
- No live-write incident on any project built with it.
- Hands-on time per feature is measured against the manual process it replaces, and
  goes down.

**App size** is measured by scope and risk, not by file count:

| Size | Features | Tasks | External systems | Side effects |
|---|---|---|---|---|
| Small | 1 to 2 | up to about 8 | 0 to 1 | reversible |
| Medium | 3 to 6 | about 8 to 25 | 2 to 3 | live writes to one |
| Large | many | 25+ | several | money or users |

## Non-goals

1. **Not a hosted platform or IDE.** It runs on your machine with tools you already have.
2. **Not unattended for one-way doors or live writes.** Agents prepare and check; a
   person runs anything that touches the real world.
3. **Not self-modifying without approval.** Agents propose changes to the framework. A
   person merges them, or the runner does on a verdict the owner's advisor recorded
   under the written charter. Changes that
   loosen hooks, stop rules or the advisor's own powers wait for the owner.
4. **Not a research or writing tool, and its build agents do not run your operations.**
   It builds and maintains software, including apps with agents inside them. It takes in
   domain knowledge from tools such as an LLM wiki.
5. **Not tied to one AI vendor in design.** Roles and handoffs are plain files, so other
   tools can be added.

## Principles

1. **Plan together, build alone.** Product and features are worked out in conversation.
   After a brief is approved, agents work without you until a real decision comes up.
2. **Verify, don't trust.** Every agent claim ("tests pass", "done") is rechecked by code
   or a fresh agent.
3. **Enforce with code, guide with words.** Prefer a script or hook, then a test or lint
   check, then a written rule, and human review last. Every repeated correction becomes
   a check.
4. **Match care to risk.** Stop only for what needs a person: business questions, one-way
   doors, live writes and anything tests cannot verify. Every loop has a brake.
5. **Keep context small, fresh and curated.** Each task gets a fresh agent with only what
   it needs. Skills stay short and are written or approved by a person.
6. **Write everything down.** State, handoffs and decisions live in files and on GitHub,
   so any run can stop and resume and any agent can start fresh.
7. **Done means in real use.** The next feature waits until the last one is used for real.
8. **Measure, don't feel.** Decisions about the framework rest on run-log numbers.

## Licence and ownership

- MIT licence.
- CREDITS.md names every source. Ideas are adapted freely; any copied text keeps its
  original licence notice.
- Private domain knowledge, business details and app specifics stay in each app's own
  private repo, never in this one.
