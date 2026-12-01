#!/usr/bin/env node
// supertools_card.mjs <lib-dir> <source>: the newest Supertools card raised as `ask:<source>`,
// read through SUPERSUIT'S OWN STORE MODULE, never by guessing where its files are (issue 70).
//
// `shot_board.py take` runs this. It prints one JSON line:
//   {"state": "closed", "record": {...}, "path": ".../closed/<id>.json", "root": "<workspace>"}
//   {"state": "open", "id": "<id>", "root": "<workspace>"}      the operator has not answered
//   {"state": "none", "looked": ["<workspace>", ...]}            no card under that key
//
// The workspaces are looked at in the order Supersuit's own watch-card.sh uses:
// FREEDOM_WORKSPACE alone when set, else the one this shell is in, the registered one, then
// every workspace on this Mac. present_choice_experience writes where ITS process resolved.
import { existsSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [lib, source] = process.argv.slice(2);
if (!lib || !source || !/^[a-z0-9-]+$/.test(source)) {
  console.error("usage: supertools_card.mjs <lib-dir> <source-slug>");
  process.exit(2);
}
const mod = (name) => import(pathToFileURL(join(lib, name)).href);
const W = await mod("supersuit-workspace.mjs");
const NHA = await mod("recommended-actions.mjs");

const roots = (() => {
  if (process.env.FREEDOM_WORKSPACE) return [W.resolveWorkspace()];
  const all = [];
  for (const f of [() => W.findWorkspace(), () => W.registeredWorkspace()]) {
    try { all.push(f()); } catch { /* none */ }
  }
  try { all.push(...W.discoverWorkspaces()); } catch { /* none */ }
  const seen = new Set();
  const out = [];
  for (const r of all) {
    if (!r || !existsSync(r)) continue;
    let k = r;
    try { k = realpathSync(r); } catch { /* keep r */ }
    if (!seen.has(k)) { seen.add(k); out.push(r); }
  }
  return out;
})();

const key = `ask:${source}`;
const at = (c) => String(c.answeredAt ?? c.closedAt ?? c.raisedAt ?? "");

// An open card under the key wins: a re-ask replaces an older answer.
for (const root of roots) {
  const d = NHA.dir(root);
  if (!existsSync(d)) continue;
  for (const f of readdirSync(d)) {
    if (!f.endsWith(".json")) continue;
    let c;
    try { c = JSON.parse(readFileSync(join(d, f), "utf8")); } catch { continue; }
    if (c?.key === key) {
      console.log(JSON.stringify({ state: "open", id: c.id, root }));
      process.exit(0);
    }
  }
}

let best = null;
for (const root of roots) {
  const c = NHA.listClosed({ root, key })[0];
  if (c && (!best || at(c) > at(best.record))) best = { record: c, root };
}
if (!best) {
  console.log(JSON.stringify({ state: "none", looked: roots }));
  process.exit(0);
}
const path = join(NHA.dir(best.root), "closed", `${best.record.id}.json`);
console.log(JSON.stringify({ state: "closed", record: best.record, path, root: best.root }));
