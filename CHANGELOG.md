# Changelog

The npm package `@supersuit/abu` is the ABU engine at the same version as the `abu` Claude plugin;
both are released by one `vX.Y.Z` tag. The full record of every version is [SAVE-LOG.md](./SAVE-LOG.md).

## 1.57.0 (2026-12-29)

- A brand universe (spec v0.71): `universe.json` names [the brand universe
  standard](https://standards.supersuit.co/brand-universe), and `abu validate` then checks it with every part inside.
  `abu init` writes it for you. A universe without it works as before.
- In such a universe, the look must be there and be one look, everything it names must be inside it, and only a named
  person, on a day, in their own words, can turn off asking real people before they are drawn.
- `abu init` refuses a name that is not kebab-case, or an asset folder outside the universe, before it writes anything.
- `abu validate` names a `universe.json` it cannot read, which used to crash it.
- `lint-universe` and `universe-doctor` accept a look that is a style pack alone. They used to ask for an anchor too.

## 1.56.0 (2026-12-29)

- Characters, places and objects (spec v0.70): a record names [the canon entity
  standard](https://standards.supersuit.co/canon-entity), and `abu check-entity <universe> <id>` holds it to it.
  `abu validate` checks every record that names it. `abu add-entity` writes it for you.
- In such a record, "locked" needs its pictures, the details that must never change, and a person's name with a day. An
  agent's name or a placeholder is refused. `abu lock-shot` says what is missing instead of locking early.
- In such a record, a real person's own approval needs a name and a day, and only the brand universe can waive it. Another
  look of a character, such as a winter coat, must keep a picture of the face.
- `abu lock-shot` finds a picture under `assetRoot`, like every other verb.
- Records without the standard work as before. One whose `realPerson.approval` is plain text is
  now reported by `abu validate`, which used to crash on it.

## 1.55.0 (2026-12-29)

- Style packs (spec v0.69): a pack names [the style pack standard](https://standards.supersuit.co/style-pack), and
  `abu check-pack <pack>` holds any pack to it, with no universe. `abu validate` checks the packs that name it.
- Making a picture through a pack prints the pack's own checks and keeps them in the recipe. A pack that names the
  standard and breaks it is refused before anything is spent, a missing reference picture included. Its
  `anchorSubject` goes into the prompt as a thing not to draw.
- `create-style-pack` checks a pack before it replaces one that works, and takes one picture or more. 3 to 8 is now
  advice. `abu validate` reports a `pack.json` it cannot read.

## 1.54.0 (2026-12-29)

- The kit (spec v0.68): a kit names [the brand kit standard](https://standards.supersuit.co/brand-kit), and an
  archived piece or no-go says when, why and what replaced it. `abu kit` marks it, and `abu validate` refuses a
  live item that points at one.
- `abu check-kit` finds three things it missed: a line added inside an older CSS rule under `--added`, a colour
  after a word in a stylesheet (`border: 1px solid #f00`), and the colours of a wholly archived kit. A surface may
  show findings it did not show before.

## 1.53.0 (2026-12-29)

- Sounds (spec v0.66 and v0.67): a universe keeps each brand sound as a saved file, with when to use it, when not to,
  who approved it and the recipe that made it. `abu sound-find` looks before anything is generated, and
  `abu sound-usage` records how to score with the whole palette. The public page is
  [the sounds standard](https://standards.supersuit.co/sounds).
- `abu check-kit --surface <name>` adds a product surface's own palette for that run.
- Versions 1.50.0 to 1.52.0 never reached npm, because this file's version number was not raised with the plugin's.
  This version carries everything in them, and the release suite now checks that the two numbers match.

## 1.49.1 (2026-10-20)

- `explore-a-personal-brand`: when a site has its own vector logo, the "site is the brand" direction
  now uses it as the mark, on a tile of whichever palette colour it reads against, instead of drawing
  a lettered monogram in its place. A wordmark wider than 2:1 keeps the monogram (it vanishes at
  favicon size) and the direction's sources say why. Found rehearsing on a real site.

## 1.49.1 (2026-10-20)

- `explore-a-personal-brand`: when a site has its own vector logo, the "site is the brand" direction
  now uses it as the mark, on a tile of whichever palette colour it reads against, instead of drawing
  a lettered monogram in its place. A wordmark wider than 2:1 keeps the monogram (it vanishes at
  favicon size) and the direction's sources say why. Found rehearsing on a real site.

## 1.49.0 (2026-10-20)

- New skill `explore-a-personal-brand`: a personal brand exploration that ends in a seeded universe.
  It asks where the operator is starting from (a site that is them, a site that is not, or nothing,
  the default), runs a short voice interview, renders three directions as brand boards in code
  (palette, type, an outlined monogram, a sample page), puts them side by side on the operator's
  phone, refines until they say yes, then writes the universe. Nothing is golden before that yes.
- `abu seed <universe> --from <direction.json>`: writes palette, type, `identity.surfaces`
  (`default`, `artifact`, `artifact-light`), the mark, a favicon, and the brand brief, each with a
  recipe, so `freedom-brand.mjs emit --surface artifact` feeds a self-hosted artifact hub. Inputs are
  validated before anything is written; marks are sanitized.
- Scripts in the skill: `read-site.mjs` (reads a live site's brand in headless Chrome, main-frame
  status only, exit 3 for a thin brand), `render-board.mjs` (board PNG, contrast fixes persisted to
  `<name>.fixed.json`, light-mode accent derived), monogram outlines via `uv run` with pinned
  fonttools.
- Fix: `make-a-book`, `book-doctor` and `land-work` found ABU through a cache path that never
  existed (`cache/garysheng/abu`); they now use `${CLAUDE_PLUGIN_ROOT}` or the newest
  `cache/*/abu/*/`.
- `canon/craft/*.recipe.json` sidecars are no longer loaded as craft records.

## 1.48.0 (2026-10-16)

- `abu check-share <site> [--added <range>]`: refuses a page that would not unfurl as itself, one that
  names no share card or wears another page's card. Any site, no universe needed (Next.js App Router
  and plain HTML). `--added` judges only new pages; `Share-Waiver: <why>` in a commit lets a
  deliberate exception through. Earned when continentalworks.ai/supersuit/computer shipped wearing
  /supersuit's card while every size and URL check passed. SPEC v0.63.

## 1.46.0 (2026-10-14)

- Every ABU skill now ends by offering to report a misfire, not just the front door. The step is one
  generated block (`report`) stamped into each `SKILL.md` by `abu build-docs`, pre-filled with that
  skill's own `--skill abu:<name>`, so a new skill gets it on the next build and a skill without it
  fails the docs gate.
- `build-docs --check` reports a block whose source file is missing instead of crashing.

## 1.45.0 (2026-10-14)

- `abu-allow: <reason>` waives one line in `abu check-kit`, at the end of the line or as a comment by
  itself on the line above. A reason is required; a bare `abu-allow:` waives nothing. Waived lines are
  counted ("clean, 3 waived") and never enter a baseline. For faithful mockups of another product's UI,
  such as an iMessage simulator's iOS blue.
- Every check-kit refusal says how to waive it and how to report it. `--report` prints a pre-filled
  GitHub issue carrying each finding with the rule it broke (refuses, why, instead, who decided it and
  in what words), the command, and the ABU, Python and OS versions.
- `abu report "<what happened>" [--expected] [--command] [--skill] [--details] [--open]` files anything
  ABU got wrong the same way. Nothing is sent until the reporter presses submit.
- The `abu` front door and the steward agent offer the report when a run went wrong, filling every field.

## 1.44.1 (2026-10-14)

- `abu check-kit`'s palette is now the colour VALUES in the kit's `tokensFrom` file (each `hex`, and any
  string that is only a hex), never a hex quoted in prose. The Continental Works record names `#007AFF` in
  a sentence refusing it, and that sentence had put it on the palette, so the refused blue passed.

## 1.44.0 (2026-10-14)

- `abu check-kit --write-baseline <file>` records a surface's existing findings, and `--baseline <file>`
  refuses only new ones (keyed on file, rule, value and line text, so moved code never trips it). This is
  the gate for a CI build, which has no git history to diff against.
- First release published by the version tag alone, through npm trusted publishing.

## 1.43.0 (2026-10-14)

- First npm release. `npm i -D @supersuit/abu` gives any repo the `abu` command, running the bundled
  Python engine (python3 3.9 or later).
- `abu check-kit` refuses off-palette colours (hex, rgb()/rgba(), Tailwind palette classes) against the
  kit's `tokensFrom`, and `--added <range>` judges only the lines a change adds, so a build or a push
  can gate on what it introduces without being blocked by old debt.
