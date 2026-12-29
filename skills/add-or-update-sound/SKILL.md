---
name: add-or-update-sound
description: Find, save or change ONE sound of a brand (an intro sting, a transition whoosh, a check tick, an error buzz, a celebration) in a universe's sound palette (SPEC 13.3, craft-canon kind `sounds`). Looks for a saved sound by role or name BEFORE anything is generated, checks when it fits, and saves the file with its origin. Records who approved a sound or the whole palette, when and in what words. Use when a video, app or page needs a sound effect ("what's our intro sound", "use the same whoosh as last time", "add sound effects to this video"), when a sound was just generated and should be kept ("save that sound", "keep that one", "that's our intro"), or when the brand stops using one ("we don't use that sting anymore"). Generic and universe-parameterized: pass the target universe. NOT for generating audio (any tool can make it, this saves it), NOT for narration or music tracks of one work, and NOT for naming a look's sounds by role (create-style-pack).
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

Bring the universe that holds `universe.json`, the moment in the work and a role or sound name.
For example, the role is `intro`. The moment is the title card before anyone speaks.
For an approval, bring the approver's name, date and exact words. Save an unapproved take as
a candidate so the next work can find it.

## Method

1. **Find the file first.** Run `abu sound-find <universe> <role or name> [--tone T] [--pack P] --json`.
   - Exit 0 means the file exists. Go to step 2.
   - Exit 2 lists several matches. Compare their guidance. Narrow by id, tone or pack.
     Ask the person if the choice is still unclear.
   - Exit 1 means no file was found. Read `usage` and the note. Restore a lost file from
     version control. For a new sound, go to step 3.
2. **Check the moment before playing anything.** Read the palette's `usage`, the sound's
   `for` and `notFor`, its `status` and the approval in `decided`. Do this for a sound a
   Style Pack names and for the replacement of a retired sound. A match can be wrong for the
   scene. If speech starts on the opening frame and the warm sting needs a silent title,
   leave it out. If an older sound lacks guidance, establish the intended use first.
   A candidate needs an approver's yes before use in a work. Play the approved file at its
   recorded volume only when it fits. Go to step 6.
3. **Check the kit before making a sound.** Run `abu kit <universe> --json`. The kit's `noGos`
   (§13.1) is the only home for brand refusals such as "no metal sounds". Respect silence
   and the cue count in `usage`. Make a new sound only when the work calls for one.
4. **Save the file and its origin.** For an edit, keep the raw take in
   `reference/sounds/takes/` first. Several sounds can use it. Never add the raw take to
   `sounds[]`. Write a [v1](https://hypercontext.wiki/standards/recipe/v1) or
   [v2 recipe](https://hypercontext.wiki/standards/recipe/v2) for the edit. Record the
   steps, the final file's SHA-256 and the source paths relative to the recipe. Keep
   every referenced file inside the universe. For example, the first add could be

   ```sh
   abu sound-add "$universe" --id warm-sting --name "Warm sting" --role intro --tone warm --volume 0.25 --for "Play once as the opening title appears." --not-for "Stay silent if the speaker has started." --file edit.mp3 --recipe edit.mp3.recipe.json --approver "Ada Reyes"
   ```

   Give `--approver` only on the first add, once for each person whose yes counts. Ask if
   unknown. For an unedited generation replace `--recipe` with the exact `--prompt` and each
   `--setting key=value`. For a recording or licensed sound use `--source` alone for its
   origin. Never invent a prompt. Every add needs `--for`. Use `--not-for` for exceptions.
5. **Record approval.** Use `abu sound-bless <universe> <id> --by B --verbatim V [--on DATE]`
   after an approver hears and approves a candidate. For an older candidate, supply missing
   guidance first with `abu sound-adjust <universe> <id> --for "when to play it"`.
   If approval came before the add, give the same approval flags on the add. Repeat step 2.
6. **Record each use.** Run `abu sound-use <universe> <id> --work <work id>` or use
   `--work <repo>:<path>` for a work outside the universe.
7. **Verify.** Read back `abu sounds <universe>` and run `abu validate <universe>`.
   Keep the record, audio, recipe and its inputs together in version control.

## Changes

- Use `abu sound-usage <universe> --text T --by B --verbatim V [--on DATE] [--record PATH]`
  for the palette's cue count, silence, layers and variation. Every change needs approval.
  The previous text stays in `usage.history`.
- Use `abu sound-adjust <universe> <id>` with `--for`, `--not-for`, `--volume`, `--tone`
  or `--role`. A candidate changes freely. A golden sound needs `--by` and `--verbatim`.
  Its history keeps the old values. A missing old value appears as `null`.
- Save a different edit as a new sound. Use
  `abu sound-retire <universe> <old id> --by B --verbatim V --instead <new id>` or
  `--note "why nothing replaces it"`. Keep the retired file and record for existing works.

## Refusals

- Never regenerate a sound to get it back. If the digest changed, restore the saved file
  or give the new sound its own id. If the bytes already exist, check that sound in step 2.
- Never overwrite a file or hand-edit `sha256`, `history`, `decided` or `approvers`.
  If a recipe input is missing, restore it and check its path before retrying.
- Never compose a yes. If the person is outside the approver list, save a candidate and
  ask an approver. Use `--record` to choose an existing palette when there are several.
- Name the sound itself (`warm-sting`). An id cannot also be a role (`intro`).

<!-- BEGIN GENERATED: report -->
## When this skill misfires, offer to report it

If this skill did not one-shot (a step failed, a check refused something it should not have, an instruction sent you the wrong way, you fixed its output by hand, or it left out an obvious step), the person running it is the only one who knows, and only right now. Offer once, in one line, to report it. On a yes, run it yourself and never show them the command:

    abu report "<what happened>" --expected "<what should have happened, and why>" --command "<the exact command or ask>" --skill abu:add-or-update-sound

Write every field from what you just watched: an issue that says what was expected and how to reproduce it gets fixed, and "it broke" does not. A `check-kit` refusal they believe is wrong is `abu check-kit ... --report`, which attaches the findings and the rule each one broke. It prints a pre-filled GitHub issue and sends nothing: hand them the link to read and submit. Inside Freedom, `freedom:suggest-an-improvement` files it for them. If you maintain ABU itself, fix it through `evolve-abu` instead. If `abu` is not on PATH, run it as `node "${ABU%/}/bin/abu.mjs" report ...`, with `ABU=${CLAUDE_PLUGIN_ROOT:-$(ls -d ~/.claude/plugins/cache/*/abu/*/ 2>/dev/null | sort -V | tail -1)}`.
<!-- END GENERATED: report -->
