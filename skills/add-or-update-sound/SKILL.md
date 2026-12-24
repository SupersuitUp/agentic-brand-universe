---
name: add-or-update-sound
description: Find, save or change ONE sound of a brand (an intro sting, a transition whoosh, a check tick, an error buzz, a celebration) in a universe's sound palette (SPEC 13.3, craft-canon kind `sounds`). Looks for a saved sound by role or name BEFORE anything is generated, saves a newly made one as a file with the prompt and settings that made it, and blesses, adjusts or retires one with who said yes, when and in what words. Use when a video, app or page needs a sound effect ("what's our intro sound", "use the same whoosh as last time", "add sound effects to this video"), when a sound was just generated and should be kept ("save that sound", "keep that one", "that's our intro"), or when the brand stops using one ("we don't use that sting anymore"). Generic and universe-parameterized: pass the target universe. NOT for generating audio (any tool can make it, this saves it), NOT for narration or music tracks of one work, and NOT for naming a look's sounds by role (create-style-pack).
---

# Add or update a sound

The same prompt makes a different sound every time, so a sound the brand liked exists only as its
saved file. This skill reuses a saved sound first and saves any new one, through the engine's
verbs. It never edits the record file by hand and it generates nothing.

<!-- BEGIN GENERATED: running-abu -->
## Running `abu`

`abu <verb>` below is the engine CLI. When `abu` is not on PATH (a plugin older than `bin/abu`, or a shell outside Claude Code), run the same verb through the plugin's own entrypoint, from the directory you are already in:

    ABU=${CLAUDE_PLUGIN_ROOT:-$(ls -d ~/.claude/plugins/cache/*/abu/*/ 2>/dev/null | sort -V | tail -1)}
    node "${ABU%/}/bin/abu.mjs" <verb> ...

With no `node`, the engine runs directly: `PYTHONPATH="${ABU%/}/engine" python3 -m agenticstory.cli <verb> ...`. Never `cd` into `engine/` to run it: a relative universe path then resolves inside the plugin.
<!-- END GENERATED: running-abu -->

## Inputs

- The target universe (a path containing `universe.json`).
- What the sound is for: its role (`intro`, `outro`, `transition`, `check`, `error`, `celebration`,
  or the brand's own kebab-case role) and its tone (`warm`, `professional`, `comedic`, ...).
- For anything golden: the person's yes, in their own words, and the date. A sound nobody has
  approved is a candidate, and saving a candidate is right: the next work can still find it.

## Method

1. **Ask the palette first, always.** `abu sound-find <universe> <role or name> [--tone T] [--pack <style pack>]`
   - Exit 0: use the file it prints, at the volume it prints, and go to step 4.
   - Exit 2: several fit. Pick by id, `--tone` or `--pack`; when none decides it, ask the person.
     Never take the first one.
   - Exit 1: nothing is saved. Only now make one, with whatever tool the work uses.
2. **Save what was made, the moment it is made.**
   `abu sound-add <universe> --id <kebab-id> --name "<name>" --role <role> --tone <tone> --volume <0 to 1> --file <path> --prompt "<the exact prompt>" --setting model=<model> --setting seconds=<n>`
   Give every setting that was used. For a recorded or licensed sound use `--source "<where it came
   from>"` in place of the prompt. Add `--by "<name>" --verbatim "<their words>"` when a person
   already said yes. The first sound in a universe also needs `--approver "<Full Name>"`, once per
   person whose yes counts: ask who that is, never guess it.
3. **A person approves a candidate.** `abu sound-bless <universe> <id> --by "<name>" --verbatim "<their words>"`.
4. **Record the use.** `abu sound-use <universe> <id> --work <work id>`, or `--work <repo>:<path>`
   for a video that lives outside the universe.
5. **Change how it sits.** `abu sound-adjust <universe> <id> --volume 0.2` (or `--tone`, `--role`).
   A golden sound needs `--by` and `--verbatim`, and keeps what it was.
6. **A better take, or a sound the brand dropped.** Save the new take as its own sound, then
   `abu sound-retire <universe> <old id> --by "<name>" --verbatim "<their words>" --instead <new id>`,
   or `--note "<why nothing replaces it>"`. The old file stays: finished works still play it.
7. **Read it back** with `abu sounds <universe>`, and commit the record and the audio file by name.

## What the verbs refuse, and what to do

- **"say how the sound was made"**: pass the prompt and at least one setting. If they are lost, say
  that as the source (`--source "generated, prompt not kept"`). Never invent a prompt.
- **"not one of this record's approvers"**: save it as a candidate and put it in front of an
  approver. Never add a name to `approvers` to get past this.
- **"has the same file contents as sound ..."**: it is already saved. Use that id.
- **"already has a sound"** or **"already exists and is not overwritten"**: a different take is a
  new sound with its own id.
- **"is not the sound that was saved"** (from `validate`): the file changed after it was recorded.
  Restore the file from git, or save the new one under its own id.
- **"id is also a role"**: name the sound itself (`warm-sting`), not the job it does (`intro`).
- **"--record selects an existing sounds record"**, **"this universe has N sounds records"**,
  **"who can approve is changed by the operator"**: these are the lines record's own rules. See
  `add-or-update-line`.

## Refusals

- **Never regenerate a sound to get it back.** It will be a different sound.
- **Never make a sound golden on your own reading, and never compose `--verbatim`.** Golden is a
  person's recorded yes to a sound they heard.
- **Never delete a retired sound's file or its record.**
- **Never hand-edit** `sha256`, `history`, `decided` or `approvers`.

<!-- BEGIN GENERATED: report -->
## When this skill misfires, offer to report it

If this skill did not one-shot (a step failed, a check refused something it should not have, an instruction sent you the wrong way, you fixed its output by hand, or it left out an obvious step), the person running it is the only one who knows, and only right now. Offer once, in one line, to report it. On a yes, run it yourself and never show them the command:

    abu report "<what happened>" --expected "<what should have happened, and why>" --command "<the exact command or ask>" --skill abu:add-or-update-sound

Write every field from what you just watched: an issue that says what was expected and how to reproduce it gets fixed, and "it broke" does not. A `check-kit` refusal they believe is wrong is `abu check-kit ... --report`, which attaches the findings and the rule each one broke. It prints a pre-filled GitHub issue and sends nothing: hand them the link to read and submit. Inside Freedom, `freedom:suggest-an-improvement` files it for them. If you maintain ABU itself, fix it through `evolve-abu` instead. If `abu` is not on PATH, run it as `node "${ABU%/}/bin/abu.mjs" report ...`, with `ABU=${CLAUDE_PLUGIN_ROOT:-$(ls -d ~/.claude/plugins/cache/*/abu/*/ 2>/dev/null | sort -V | tail -1)}`.
<!-- END GENERATED: report -->
