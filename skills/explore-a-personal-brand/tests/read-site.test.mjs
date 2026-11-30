import { test, before, after } from "node:test";
import { spawnSync, execFile } from "node:child_process";
import { checkFont } from "../scripts/fonts.mjs";
import { findChrome } from "../scripts/cdp.mjs";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFileSync, mkdtempSync, existsSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { readSite, toDirection } from "../scripts/read-site.mjs";
import { validateDirection } from "../scripts/direction.mjs";

let HAVE_CHROME = true;
try { findChrome(); } catch { HAVE_CHROME = false; }
const T = (name, fn) => test(name, { skip: !HAVE_CHROME && "Chrome not installed" }, fn);

// Independent oklch -> sRGB hex, to check Chrome's answer against the math.
function oklchHex(L, C, hDeg) {
  const h = (hDeg * Math.PI) / 180, a = C * Math.cos(h), b = C * Math.sin(h);
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const lin = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
  return lin.map((v) => { v = Math.min(1, Math.max(0, v)); return Math.round(255 * (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055)); });
}
const near = (hex, rgb, tol = 3) => [1, 3, 5].every((i, k) => Math.abs(parseInt(hex.slice(i, i + 2), 16) - rgb[k]) <= tol);

// An injectable fetch standing in for Google Fonts: 200 for the listed families, 404 otherwise.
const fakeFetch = (ok) => async (url) => {
  const fam = decodeURIComponent(new URL(url).searchParams.get("family")).replace(/\+/g, " ");
  return { status: ok.has(fam) ? 200 : 404 };
};
const SR = (fonts, stacks = {}) => ({
  url: "https://acme.test", name: "Acme Studio", description: "d",
  colors: [{ hex: "#101010", role: "ground" }, { hex: "#eeeeee", role: "text" }, { hex: "#cc5500", role: "accent" }],
  fonts, fontStacks: stacks, unresolved: {},
});

// Async on purpose: spawnSync would freeze this process, and the fixture server lives in it.
const runNode = (args) => new Promise((res) => execFile("node", args, { encoding: "utf8" }, (err, stdout, stderr) => res({ status: err ? err.code : 0, stdout, stderr })));

const FIX = join(dirname(fileURLToPath(import.meta.url)), "fixtures");
const routes = {
  "/dark": ["dark-site.html", "text/html"], "/light": ["light-site.html", "text/html"],
  "/logo.svg": ["logo.svg", "image/svg+xml"], "/favicon.svg": ["favicon.svg", "image/svg+xml"],
  "/favicon.png": ["favicon.png", "image/png"], "/share.png": ["share.png", "image/png"],
  "/touch.png": ["touch.png", "image/png"], "/oklch": ["oklch-site.html", "text/html"], "/inline": ["inline-logo-site.html", "text/html"],
};
let server, base;
before(async () => {
  server = createServer((req, res) => {
    if (req.url === "/gated") { res.writeHead(302, { location: "/login" }); return res.end(); }
    if (req.url === "/login") { res.writeHead(200, { "content-type": "text/html" }); return res.end("<body style='background:#fff'>Sign in</body>"); }
    if (req.url === "/embed-ok") { res.writeHead(200, { "content-type": "text/html" }); return res.end("<body style='background:#101010;color:#eee'><h1>Healthy</h1><iframe src='/missing' width=300 height=100></iframe></body>"); }
    if (req.url === "/embed-bad") { res.writeHead(404, { "content-type": "text/html" }); return res.end("<body style='background:#101010'><h1>Gone</h1><iframe src='/light' width=300 height=100></iframe></body>"); }
    if (req.url === "/transparent") { res.writeHead(200, { "content-type": "text/html" }); return res.end("<body style='color:#123456'><h1>Next-style page</h1><p>no body background</p></body>"); }
    if (req.url === "/missing") { res.writeHead(404, { "content-type": "text/html" }); return res.end("<h1>Not found</h1>"); }
    const r = routes[req.url];
    if (!r) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "content-type": r[1] }); res.end(readFileSync(join(FIX, r[0])));
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${server.address().port}`;
});
after(() => server.close());
const out = () => mkdtempSync(join(tmpdir(), "readsite-"));

T("dark site: colors, font, logo, icons, shots", async () => {
  const dir = out();
  const s = await readSite(base + "/dark", { outDir: dir });
  const by = (r) => s.colors.find((c) => c.role === r)?.hex;
  assert.equal(by("ground"), "#0b0d10");
  assert.equal(by("text"), "#e8e2d6");
  assert.equal(by("accent"), "#d9822b");
  assert.equal(s.fonts.display, "Georgia");
  assert.equal(s.name, "Night Workshop");
  assert.ok(s.logo.endsWith(".svg") && readFileSync(s.logo, "utf8").includes("<svg"));
  assert.ok(s.favicon.endsWith("/favicon.svg"));
  assert.ok(s.touchIcon.endsWith("/touch.png"));
  assert.ok(s.shareImage.endsWith("/share.png"));
  assert.ok(existsSync(s.shots.phone) && existsSync(s.shots.desktop));
  assert.ok(existsSync(join(dir, "site-read.json")));
});

T("light site: png favicon, no logo", async () => {
  const s = await readSite(base + "/light", { outDir: out() });
  assert.ok(s.favicon.endsWith(".png"));
  assert.equal(s.logo, null);
  assert.equal(s.colors.find((c) => c.role === "ground").hex, "#faf7f0");
  assert.equal(s.colors.find((c) => c.role === "accent").hex, "#1f6f8b");
  assert.equal(s.fonts.display, "Playfair Display");
});

T("toDirection gives a valid direction", async () => {
  const s = await readSite(base + "/dark", { outDir: out() });
  const d = await toDirection(s, { fetchFn: fakeFetch(new Set(["Georgia", "Inter"])) });
  assert.deepEqual(validateDirection(d), []);
  assert.equal(d.palette.ground, "#0b0d10");
  assert.equal(d.mark.kind, "svg", "the fixture site has its own square svg logo, so that is the mark");
});

T("validateDirection names a bad hex", () => {
  const d = { name: "x", palette: { ground: "#000", ink: "#fff", accent: "orange" }, type: { display: "A", body: "B" }, mark: { kind: "monogram", letters: "X" } };
  assert.ok(validateDirection(d).some((e) => e.startsWith("palette.accent")));
});

T("oklch colors resolve to the right hex, not a default", async () => {
  const s = await readSite(base + "/oklch", { outDir: out() });
  const by = (r) => s.colors.find((c) => c.role === r)?.hex;
  assert.ok(near(by("ground"), oklchHex(0.18, 0.02, 250)), by("ground"));
  assert.ok(near(by("text"), oklchHex(0.92, 0.03, 90)), by("text"));
  assert.ok(near(by("accent"), oklchHex(0.7, 0.15, 50)), by("accent"));
  assert.deepEqual(s.unresolved, {});
});

T("inline svg logo is saved as a standalone svg", async () => {
  const s = await readSite(base + "/inline", { outDir: out() });
  const svg = readFileSync(s.logo, "utf8");
  assert.match(svg, /xmlns="http:\/\/www\.w3\.org\/2000\/svg"/);
  assert.match(svg, /viewBox="0 0 40 40"/);
  assert.ok(!svg.includes("currentColor"));
  assert.ok(svg.toLowerCase().includes("#b3261e"), "currentColor inlined as the computed color");
  const py = spawnSync("python3", ["-c", "import sys,xml.dom.minidom as m;m.parseString(sys.stdin.read())"], { input: svg });
  assert.equal(py.status, 0, py.stderr.toString());
});

T("a transparent page records why ground is unresolved instead of defaulting", async () => {
  const dir = out();
  const s = await readSite("data:text/html,<body style='color:%23123456'>x</body>", { outDir: dir });
  assert.equal(s.colors.find((c) => c.role === "ground"), undefined);
  assert.match(s.unresolved.ground, /no opaque background/);
  await assert.rejects(() => toDirection(s), /cannot make a direction/);
});

test("toDirection swaps a family not on Google Fonts for the closest one and records it", async () => {
  const f = fakeFetch(new Set(["Inter"]));
  const d = await toDirection(SR({ display: "Acme Grotesk Pro", body: "Inter" }, { display: "'Acme Grotesk Pro', sans-serif" }), { fetchFn: f });
  assert.equal(d.type.display, "Inter");
  assert.deepEqual(validateDirection(d), []);
  assert.ok(d.sources.some((x) => x.choice === "type.display" && x.detail === "site uses Acme Grotesk Pro, not on Google Fonts"));
});

test("toDirection picks the stand-in by classification", async () => {
  const f = fakeFetch(new Set());
  const pick = async (family, stack) => (await toDirection(SR({ display: family, body: family }, { display: stack, body: stack }), { fetchFn: f })).type.display;
  assert.equal(await pick("Foundry Serif", "'Foundry Serif', serif"), "Source Serif 4");
  assert.equal(await pick("Foundry Cut", "'Foundry Cut', monospace"), "IBM Plex Mono");
  assert.equal(await pick("Foundry Cut", "'Foundry Cut', cursive"), "Fraunces");
});

test("toDirection keeps an available family and records nothing", async () => {
  const d = await toDirection(SR({ display: "Fraunces", body: "Inter" }), { fetchFn: fakeFetch(new Set(["Fraunces", "Inter"])) });
  assert.equal(d.type.display, "Fraunces");
  assert.equal(d.sources.length, 1);
});

T("a 404 page is refused, not read as the brand", async () => {
  await assert.rejects(() => readSite(base + "/missing", { outDir: out() }), /HTTP 404/);
});

T("a redirect to a login page is refused", async () => {
  await assert.rejects(() => readSite(base + "/gated", { outDir: out() }), /looks like a login page/);
});

T("an unreachable host fails clearly", async () => {
  await assert.rejects(() => readSite("http://127.0.0.1:1/", { outDir: out() }), /could not load|ERR_/);
});

T("the CLI --direction writes a valid direction for the kept site", async () => {
  const dir = out(), file = join(dir, "d.json");
  const run = await runNode([join(FIX, "../../scripts/read-site.mjs"), base + "/light", "--out", dir, "--direction", file]);
  assert.equal(run.status, 0, run.stderr);
  const d = JSON.parse(readFileSync(file, "utf8"));
  assert.deepEqual(validateDirection(d), []);
  assert.equal(d.palette.ground, "#faf7f0");
  const bad = await runNode([join(FIX, "../../scripts/read-site.mjs"), base + "/missing", "--out", out(), "--direction", join(dir, "x.json")]);
  assert.equal(bad.status, 1);
  assert.match(bad.stderr, /HTTP 404/);
});

test("checkFont: 200 yes, 400/404 no, anything else or a throw is unknown", async () => {
  const f = (status) => async () => ({ status });
  assert.equal(await checkFont("A", { fetchFn: f(200) }), "yes");
  assert.equal(await checkFont("A", { fetchFn: f(404) }), "no");
  assert.equal(await checkFont("A", { fetchFn: f(400) }), "no");
  assert.equal(await checkFont("A", { fetchFn: f(503) }), "unknown");
  assert.equal(await checkFont("A", { fetchFn: async () => { throw new Error("timeout"); } }), "unknown");
});

test("toDirection keeps a family it could not check and says so", async () => {
  const d = await toDirection(SR({ display: "Foundry Serif", body: "Inter" }), { fetchFn: async () => ({ status: 503 }) });
  assert.equal(d.type.display, "Foundry Serif");
  assert.ok(d.sources.some((x) => x.detail === "could not check whether Foundry Serif is on Google Fonts"));
});

T("a healthy page with a broken embed is read, not refused", async () => {
  const s = await readSite(base + "/embed-ok", { outDir: out() });
  assert.equal(s.colors.find((c) => c.role === "ground").hex, "#101010");
});

T("a 404 page with a working embed is still refused", async () => {
  await assert.rejects(() => readSite(base + "/embed-bad", { outDir: out() }), /HTTP 404/);
});

T("a thin brand (transparent body) exits 3 and still writes the read; an error page exits 1", async () => {
  const dir = out();
  const thin = await runNode([join(FIX, "../../scripts/read-site.mjs"), base + "/transparent", "--out", dir, "--direction", join(dir, "d.json")]);
  assert.equal(thin.status, 3, thin.stderr);
  assert.match(thin.stderr, /thin/i);
  assert.ok(existsSync(join(dir, "site-read.json")), "the read is kept as context");
  assert.ok(!existsSync(join(dir, "d.json")));
  const err = await runNode([join(FIX, "../../scripts/read-site.mjs"), base + "/missing", "--out", out(), "--direction", join(dir, "e.json")]);
  assert.equal(err.status, 1);
});

test("monogram letters are letters: punctuation and emoji are skipped", async () => {
  const f = fakeFetch(new Set(["Inter"]));
  const sr = (name, url = "https://acme.test") => ({ ...SR({ display: "Inter", body: "Inter" }), name, url });
  assert.equal((await toDirection(sr("★ Acme & Co", "https://studio.test"), { fetchFn: f })).mark.letters, "AC");
  assert.equal((await toDirection(sr("😀 Zed"), { fetchFn: f })).mark.letters, "Z");
  assert.equal((await toDirection(sr("😀 😀"), { fetchFn: f })).mark.letters, "A", "falls back to the host's first letter");
  assert.equal((await toDirection(sr("Élan Vital"), { fetchFn: f })).mark.letters, "ÉV");
});

// #65: a title's separator stayed in the direction's name ("Acme |"), and the monogram took two
// words' letters when the first word alone is the brand (the site's own host says so).
test("the direction's name drops title separators, and a leading brand token is the monogram", async () => {
  const f = fakeFetch(new Set(["Inter"]));
  const sr = (name, url = "https://acme.test") => ({ ...SR({ display: "Inter", body: "Inter" }), name, url });
  assert.equal((await toDirection(sr("Acme |"), { fetchFn: f })).name, "Acme");
  assert.equal((await toDirection(sr("| Acme Studio —"), { fetchFn: f })).name, "Acme Studio");
  assert.equal((await toDirection(sr("Acme Studio"), { fetchFn: f })).mark.letters, "A", "acme.test says Acme is the brand");
  assert.equal((await toDirection(sr("Acme Studio", "https://www.acme.test/about"), { fetchFn: f })).mark.letters, "A");
  assert.equal((await toDirection(sr("Night Workshop", "https://nw.test"), { fetchFn: f })).mark.letters, "NW", "no host match keeps two words");
});

// The site's own vector logo is the site's mark. Drawing a monogram in its place threw away the
// one thing on the site that was unambiguously theirs (found rehearsing on a real site, 2026-10-20).
test("toDirection uses the site's own svg logo as the mark, on a tile it can be seen against", async () => {
  const dir = mkdtempSync(join(tmpdir(), "logo-"));
  const logo = join(dir, "logo.svg");
  writeFileSync(logo, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 37 32"><defs><style>.a{fill:#111;}</style></defs><path class="a" d="M0 0h37v32H0z"/></svg>');
  const d = await toDirection({ ...SR({ display: "Inter", body: "Inter" }), logo }, { fetchFn: fakeFetch(new Set(["Inter"])) });
  assert.deepEqual(validateDirection(d), []);
  assert.equal(d.mark.kind, "svg");
  assert.match(d.mark.svg, /viewBox="0 0 100 100"/);
  assert.match(d.mark.svg, /fill="#eeeeee"/, "a near-black logo sits on the light ink tile, not the dark ground");
  assert.match(d.mark.svg, /M0 0h37v32H0z/);
  assert.ok(d.sources.some((x) => x.choice === "mark" && x.from === "site"));
  const py = spawnSync("python3", ["-c", "import sys,xml.dom.minidom as m;m.parseString(sys.stdin.read())"], { input: d.mark.svg });
  assert.equal(py.status, 0, py.stderr.toString());
});

test("a raster logo keeps the monogram and the direction says a vector original is needed (#66)", async () => {
  const d = await toDirection({ ...SR({ display: "Inter", body: "Inter" }), logo: "/tmp/logo.png" }, { fetchFn: fakeFetch(new Set(["Inter"])) });
  assert.equal(d.mark.kind, "monogram");
  assert.ok(d.sources.some((x) => x.choice === "mark" && /raster/.test(x.detail) && /vector original/.test(x.detail)));
});

test("toDirection keeps a monogram when the logo is a wide wordmark, and says why", async () => {
  const dir = mkdtempSync(join(tmpdir(), "logo-"));
  const logo = join(dir, "logo.svg");
  writeFileSync(logo, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 40"><path d="M0 0h300v40H0z"/></svg>');
  const d = await toDirection({ ...SR({ display: "Inter", body: "Inter" }), logo }, { fetchFn: fakeFetch(new Set(["Inter"])) });
  assert.equal(d.mark.kind, "monogram");
  assert.ok(d.sources.some((x) => x.choice === "mark" && /wordmark/.test(x.detail)));
});
