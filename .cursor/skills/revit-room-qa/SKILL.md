---
name: revit-room-qa
description: Read-only Revit room QA via MCP. Use when the user asks for unnamed rooms, missing room numbers, unplaced rooms, pre-schedule room health, or types /revit-room-qa.
---

# Revit room QA (read-only)

Office loop: ask → verify (element IDs) → share. Do **not** rename, create, or delete rooms.

## When to use

- Pre-schedule room QA
- "Which rooms are unnamed / unnumbered?"
- Coordination kickoff room health

## Instructions

1. Use Revit MCP tools if they are available. If MCP is not connected, say so and stop — do not invent rooms.
2. Do not modify the model.
3. List rooms missing Name or Number, and unplaced rooms if detectable.
4. Include level, area if placed, and element id.
5. If a field is unknown, write `n/a`.
6. End with a one-line reminder to verify 2–3 IDs in Revit (select by id / room schedule) before anyone acts on the list.
