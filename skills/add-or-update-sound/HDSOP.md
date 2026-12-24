---
title: "Find or save one brand sound, so every video uses the same file"
id: HDSOP-ABU-041
version: 0.1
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

The brand's sounds live as files in one typed record, each with how it was made, its role, its
volume under narration and who approved it, so a second video reuses the first one's sound.

# When to use (Trigger)

A video, app or page needs a sound effect; a sound was just generated and should be kept; a person
rules on a sound ("that's our intro", "we don't use that one anymore").

# Inputs / Prerequisites

- The target universe, and the role or name of the sound.
- To save one: the audio file, the exact prompt, the settings, a tone and a default volume.
- For anything golden, the person's yes verbatim with its date; for the universe's first sound,
  the people whose yes counts.

# Steps

1. `abu sound-find <universe> <role or name>`: use what it returns.
2. Nothing saved: make the sound with any tool, then `abu sound-add` it at once.
3. A candidate a person approved: `abu sound-bless`.
4. `abu sound-use <universe> <id> --work <work>` for every work that plays it.
5. A different volume, tone or role: `abu sound-adjust`.
6. A better take: save it as its own sound, then `abu sound-retire <old> --instead <new>`.
7. `abu sounds <universe>` to read it back; commit the record and the audio file by name.

# Outputs

One audio file under `reference/sounds/` and its entry in `canon/craft/brand-sounds.json`. Done
means `abu validate <universe>` prints no line starting `sounds ` and `abu sound-find` returns it.

# Failure modes

- Generating before asking the palette (the brand gets a second intro sound).
- Trying to recover a lost sound from its prompt (it comes back different).
- A made-up prompt or a composed verbatim. No code can tell; both are the record's whole value.
- A work that plays a sound and does not record it: lint reads `work.json`, never the video.
