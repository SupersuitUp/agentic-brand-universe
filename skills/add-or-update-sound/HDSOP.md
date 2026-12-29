---
title: "Find or save one brand sound, so every video uses the same file"
id: HDSOP-ABU-041
version: 0.2
skill: add-or-update-sound
doc_status: drafting
tags: [authoring, canon, craft, brand, sound]
frequency: "whenever a work needs a sound effect, and whenever one is generated"
est_time_per_run: "3 min"
automation_potential: "high"
related_skills: [add-or-update-line, create-style-pack, make-a-work, lint-universe]
related_workflows: []
concepts: [canon, craft-canon, sounds, sound-palette, approver]
---

# Purpose

Use the same saved file when the same moment comes back. Keep the origin of each edit
and the decision about when to play it.

# When to use (Trigger)

A work needs a sound, a take is worth saving, or an approver changes the sound or the score.

# Inputs / Prerequisites

- The target universe, the role or name, and the moment in the work.
- For a new sound, the file, tone, volume, origin and any exceptions.
- For approval, the person's name, date and exact words. For a first add, the approver list.

# Steps

1. Run `abu sound-find <universe> <role or name> --json`. Pass `--pack` for a Style Pack.
   If several match, narrow by id, pack or tone.
2. Found means the file exists. Before playing anything, read `usage`, `for`, `notFor`,
   `status` and the approval in `decided`. Check even a sound the Style Pack names and
   the replacement for a retired sound. Leave the warm sting out if speech has started
   and its guidance calls for silence.
3. On a miss, read the palette's usage and the kit's `noGos` with `abu kit <universe> --json`
   before making a sound. Keep brand refusals in the kit alone. Restore lost files from
   version control. Repeating a prompt makes a different sound.
4. For an edit, keep the raw take in `reference/sounds/takes/` and write a recipe for the
   final file. Record its digest and the paths to the take and its recipe, if any. Keep
   the inputs inside the universe. One take can feed several edits. Never list it in `sounds[]`.
5. Save the file with `abu sound-add`. Give `--for` and optionally `--not-for`. Choose
   `--recipe` for an edit, `--prompt` with each `--setting` for a generation, or `--source`
   for a recording. Give `--approver` on the first add only.
6. Record an approver's yes with `--by` and `--verbatim` on add or `abu sound-bless`.
   Use `abu sound-adjust` to supply a missing `--for` before approval. Recheck step 2.
7. Record the file that played with `abu sound-use <universe> <id> --work <work>`.
8. Change `--for`, `--not-for`, volume, tone or role with `abu sound-adjust`. A golden
   sound needs a new yes. Its history uses `null` for an absent old value. Use
   `abu sound-usage` with approved text for cue count, silence, layering and variation.
9. Save new bytes under a new id. Retire the old sound with `abu sound-retire` and
   `--instead` or `--note`. Keep its file.

# Outputs

Read back `abu sounds <universe>` and run `abu validate <universe>`. Keep the record, the
saved sound, its recipe and all source files together in version control.

# Failure modes

- The right role at the wrong moment, or a candidate used without approval.
- A made-up prompt or approval. Record only the words that were given.
- An edit with a missing take, a stale digest or a path outside the universe.
- A work that plays a sound without listing it. Lint reads `work.json` and cannot hear the work.
