---
name: ralph-loop
description: >-
  Autonomous "Ralph Loop" execution skill for Antigravity. Use when the user asks
  to run in autonomous/auto/Ralph-loop mode, work through a task checklist until
  done, or keep iterating on fixes and tests without stopping between steps.
---

# Ralph Loop — Autonomous Execution Protocol

When activated, execute the user's goal in a strict **plan → implement → verify → commit → next** loop without pausing for confirmation between iterations until every acceptance criterion passes.

## Core Loop Rules

1. **Single Source of Truth:**
   - Check if `RALPH_TASKS.md` (or the user's inline checklist) exists in the workspace root. If not and the goal has multiple steps, create `RALPH_TASKS.md` with `- [ ]` checkboxes and verifiable done criteria.
2. **One Atomic Task Per Iteration:**
   - Pick the next unchecked `- [ ]` item.
   - Read only the relevant files (`rg` / targeted line ranges).
   - Implement the minimal, clean fix or feature.
3. **Mandatory Verification Gate:**
   - Run the relevant tests/checks (`pytest`, smoke test, or CLI verification) after every edit.
   - Never mark a task `[x]` unless its verification command exited `0` after the final edit.
   - If verification fails, diagnose the error from tool output and loop back to fix it immediately.
4. **Progress Persistence:**
   - Mark completed items `- [x]` in `RALPH_TASKS.md` (if present).
   - Commit working increments with clear messages when requested or appropriate.
5. **Continue Until Done (No Premature Stops):**
   - After finishing one item, immediately move to the next `- [ ]` item.
   - Only stop early if hit by a hard external blocker (missing credentials/secrets, CAPTCHA/access control, or unrecoverable external API outage) — in which case report the exact blocker and stop.
6. **Final Report:**
   - Summarize only verified file paths, symbols, and actual command/test results observed after the final edit.
