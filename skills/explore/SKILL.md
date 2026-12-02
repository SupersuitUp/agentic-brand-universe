---
name: explore
description: Render a comparison SET that isolates one variable, so a human can decide a visual question by looking instead of by reading a description. Use when the answer is a matter of taste rather than canon: what material, which register, how much shine, which form factor, which of several readings of a vague brief. Fans out N variants of one subject in parallel through the provider adapter, stages every roll with its prompt beside it, and hands back a labelled set. Trigger phrases: "explore what X could look like", "give me visual options", "I'm not sure, show me", "what are the ways this could go", "5-6 different ways", or any moment you are about to build your best guess and ask whether it is right. NOT for producing a finished asset (on-brand-image), NOT for an entity's reference matrix (shoot-references), NOT for re-running a recorded recipe (reroll-slot).
---

# Explore

The framework had verbs for making a thing you had already decided on (`on-brand-image`,
`shoot-references`, `compose-spread`) and no verb for **deciding**. That gap is why every
taste question got improvised: write some prompt files, fan out a loop, stage the outputs,
open them. Four times in one session before it got built.

## When you are in this skill

The tell is that you are about to type a hedge: *I think he means*, *this should be what
you want*, *let me know if this is the right direction*. A wrong guess costs a full render
cycle plus the correction, and a second wrong guess reads as not listening.

Ship the comparison instead. Two variants side by side settle in one round what three
sequential attempts do not.

Also reach for it when the operator says outright that they do not know. "Idk" and "give me
visual options" are not stalls, they are a request for this verb.

## The one law: isolate the variable

**Everything except the axis under study must be identical across the set.** Same subject,
same framing, same light, same material, same everything. If two things change between
rolls, the operator cannot attribute the difference and the set has told them nothing.

That is what `--subject-file` is for: it holds the INVARIANT half of the prompt and is
concatenated in front of every variant. Put the axis in the variants file and everything
else in the subject.

Corollary worth stating because it is counterintuitive: when exploring **form**, hold the
material constant, even if the material is also unsettled. When exploring **material**, hold
the form constant. Two open questions get two passes, never one grid.

**A canon element with a reference implementation is NOT an open question.** If the
subject includes a motif or prop whose `structured.implementation` names code or a locked
render (SPEC §4.1.1), hold it constant as that original (bind it with `--entity`, which
passes the captured original first) and explore something else. Exploring what an
implemented element "could look like" produces reinterpretations of a thing that is
already decided.

## Run it

```bash
python3 skills/explore/scripts/explore.py \
  --subject-file subject.txt \
  --variants variants.txt \
  --out-dir ~/scratch/explore-<question> \
  --style-pack <path/to/pack> \
  [--entity <universe>:<id>[@look] ...] [--no-wardrobe] [--entity-required-only] \
  [--universe <path>] [--no-register] \
  [--ref <locked-plate> ...] [--ref-first] \
  [--size 1536x1024] [--quality high] [--concurrency 3] \
  [--at-size 64,240] [--background '#FBF5E7']
```

**Exploring a canon entity: pass `--entity`, never hand-picked plates.** A comparison set of
the same person (six gym outfits, three chairs for him) is worthless if the six rolls come back
as six different people, and that is exactly what happens when her identity plates are not on
every roll. `--entity <universe>:<id>` hands the adapter the entity, and the adapter resolves
her locked sheets, alt-looks and invariants from canon the same way `on-brand-image` does. Add
`@<look>` to explore inside an alt look. **When the axis under study IS the wardrobe, add
`--no-wardrobe`**, or the adapter's automatic wardrobe resolution pins the clothes you are
trying to vary. Earned 2026-09-06 on the Continental Works gym outfits: eight rolls with three
plates hand-passed as `--ref`, which worked, and which the next caller would have done
differently.

**In zsh, write the entity as `${U}:<id>`, never `"$U:<id>"`.** zsh reads `$U:t` (and other
letters after a colon) as a path modifier, so `"$U:the-watch"` silently becomes a different
string and the adapter is handed the wrong entity (#58).

**A set made inside a universe carries that universe's register (#69).** explore finds the
universe from `--universe`, else the `--entity`'s universe, else the nearest `universe.json` at
or above the working directory. It then passes the register on every roll: a register sourced
from a Style Pack goes as that pack, and an inline register goes as its anchor (first ref) plus
its name and rejected poles. You never paste the register sentence into the subject file. A
`--style-pack` you pass is the look for the set, and the register is not added on top of it.
**A universe whose register is not locked refuses before any render**, the same refusal every
other render gives. When the set is FOR deciding the register, pass `--no-register`. explore
also checks the provider key once before the fan-out (the environment, then the operator's
credentials file, through the providers' shared reader), so a missing key is one message, not
one failure per roll.

`variants.txt` is one variant per line, `id: text`. Ids become filenames, so make them
readable (`A-ducted-sphere`, not `v1`), because the id is how the operator will answer.

**Exploring something that is shown SMALL (an avatar, an icon, a thumbnail, a favicon-sized
mark): pass `--at-size` and `--background`.** `--at-size 64,240 --background '#FBF5E7'` adds
`AT-SIZE-SHEET.png`, every roll at exactly 64 and 240 px on the surface's ground, beside the
ordinary sheet. Judge the direction there, not on the big sheet: detail that sells a portrait
at 690 px on white is mud at 64 px on paper. Earned 2026-10-15 (#59), when reader portraits
needed this view and a one-off script drew it. Give the sizes the surface actually uses.

Each roll writes `<id>.png`, `<id>.prompt.txt` and `<id>.log` into the out-dir. Use
`--dry-run` to print the assembled commands and spend nothing.

**Concurrency 3.** Higher queues server-side and times rolls out together, and a timeout
means no image AND no recipe.

## Once one is chosen, EDIT it. Do not re-roll it.

Exploring ends the moment the operator picks a frame. Everything after that is a targeted
change to THAT image, and a targeted change is an edit rather than a fresh generation:

```bash
python3 skills/on-brand-image/scripts/generate.py \
  --out <out>.png --no-open --no-wardrobe \
  --ref <the chosen roll>.png --ref-first \
  --size 1536x1024 --quality high \
  --prompt "Edit this photograph. Change only <the one thing>. Leave everything else
            identical: the same face, the same expression, the same light, the same
            wardrobe, the same background."
```

**Go through the ADAPTER, not the provider.** This section told you to call
`gpt-image-2/generate_image.py` directly for a week, and that was wrong: the adapter
already forwards every `--ref` to the provider as `--input-image`, so a single `--ref`
IS an edit. The difference is that the adapter writes the `.recipe.json` and the
provider does not, so the documented bypass produced edits with no provenance, which is
the one thing this framework exists to prevent. Corrected 2026-09-06 after four edits
came back with recipes that the instruction said were impossible.

**A render is not reproducible, so re-rolling spends what was already approved.** The
operator picked that frame for its face, its light, its colour and its composition. A fresh
generation re-rolls all of them alongside the one thing being fixed, so every pass trades a
solved problem for a new one and the set never converges. The tell is an operator repeating
a correction they already gave, because the thing they fixed two rounds ago came back.

Earned across roughly a dozen rounds on one photograph, ending with the operator saying it
plainly: *"Try again dude you didn't follow my instructions ... just modify this image."* The
edit landed both changes on the first attempt with the rest of the frame untouched.

**Say what stays, not just what changes.** An edit prompt that names only the change invites
the model to reinterpret everything it was not told to keep. List the invariants explicitly.

## Showing the set

- **Send the images, do not just open them.** If the operator is on Remote Control they are
  not at the machine, and a Preview window on their desktop is useless. `SendUserFile` with
  all of them in one call.
- **Name the order in the same message**, in id order, one clause each. The operator answers
  with an id, so the ids have to be legible from the caption alone.
- **Look at the leading candidates yourself first.** You are the one who can catch a defect
  that has nothing to do with the axis (a missing limb, invented lettering, a broken
  reflection). Do not hand over a set with a fatal flaw in it and make the operator find it.
- **The locked picture outweighs the words. Check every feature the master does not show.**
  When the subject text (or a new invariant) gives an entity something its locked master
  lacks, such as a smile on a face the master drew with no mouth, the model copies the master
  and silently drops the words. Crop the feature at full size on EVERY roll, not one. Where it
  is missing, fix it by an edit of that roll (below) BEFORE the set goes out, and propose
  re-locking the master with the feature so the next render inherits it. Earned 2026-11-30:
  five season rolls of Pluma came back with no smile because her master has none; the set
  went out with a note instead of the fix, and the operator found the missing mouths.

## Every roll is kept

A render is not reproducible: the OpenAI image models (gpt-image-2.5 included) take no seed, so a candidate that is deleted is
gone. Stage them all, and prune only after a winner is locked. Losing a good roll to
tidiness is a real and permanent loss.

When a winner is chosen, **the chosen file IS the golden**. Do not regenerate "a clean
version" of it from the same prompt; you will get a different image and the operator's
approval will not transfer to it. Copy the blessed file into canon as-is.

## After the pick

An explore that ends in a picture and no canon change was a conversation, not a decision.
Close it:

1. Copy the winner into the entity's sheet, or into a style pack's refs. For a pack, never copy
   by hand: `create-style-pack/scripts/scaffold.py --from-explore <out-dir> --pick <id>
   --decided-by "<who>" --verbatim "<their words>"` promotes the picked roll of every subject,
   blesses each, and records the pick (SPEC §4.7 v0.62). A look picked for some uses only gets
   `--scope-use`, and a different medium from the register also gets a register exception.
2. Write what won into the entity's `invariants` and `render.always`, so the next render
   inherits it instead of depending on someone remembering this thread.
3. Add a gate assertion for anything that could silently regress (a finish, a proportion, a
   material) so the losing direction fails read-back rather than shipping quietly.

## Not this skill

- Making a finished asset in a settled look: `on-brand-image`.
- Filling an entity's reference matrix: `shoot-references`.
- Re-running an existing recipe with a small delta: `reroll-slot`.

<!-- BEGIN GENERATED: report -->
## When this skill misfires, offer to report it

If this skill did not one-shot (a step failed, a check refused something it should not have, an instruction sent you the wrong way, you fixed its output by hand, or it left out an obvious step), the person running it is the only one who knows, and only right now. Offer once, in one line, to report it. On a yes, run it yourself and never show them the command:

    abu report "<what happened>" --expected "<what should have happened, and why>" --command "<the exact command or ask>" --skill abu:explore

Write every field from what you just watched: an issue that says what was expected and how to reproduce it gets fixed, and "it broke" does not. A `check-kit` refusal they believe is wrong is `abu check-kit ... --report`, which attaches the findings and the rule each one broke. It prints a pre-filled GitHub issue and sends nothing: hand them the link to read and submit. Inside Freedom, `freedom:suggest-an-improvement` files it for them. If you maintain ABU itself, fix it through `evolve-abu` instead. If `abu` is not on PATH, run it as `node "${ABU%/}/bin/abu.mjs" report ...`, with `ABU=${CLAUDE_PLUGIN_ROOT:-$(ls -d ~/.claude/plugins/cache/*/abu/*/ 2>/dev/null | sort -V | tail -1)}`.
<!-- END GENERATED: report -->
