#!/usr/bin/env node
// Adds a strict script-src to the Content-Security-Policy <meta> of every
// page in _site/, after the build.
//
// _includes/metadata.liquid writes the policy without script-src. For each
// page, this script lists what that page actually runs:
//   - 'self', for the site's own script files;
//   - the SHA-256 hash of each inline <script> (theme.js, the speculation
//     rules, ...), computed on the final, minified bytes;
//   - the exact URL of any third-party script the page loads (none today;
//     features like Mermaid or MathJax would add one from cdn.jsdelivr.net).
//   - Cloudflare's Web Analytics beacon (EDGE_SCRIPT_SOURCES below).
// Anything else is blocked: an injected <script>, an inline event handler
// (onclick="..."), a javascript: URL.
//
// It also fails the build when a page has something the policy would block,
// so the problem shows up here and not as a silently broken page:
//   - inline event handler attributes (use addEventListener instead);
//   - javascript: URLs.
//
// Runs after `jekyll build` and bin/inline-critical-css.mjs. Data blocks
// such as <script type="application/ld+json"> are not run, so CSP doesn't
// apply to them and they need no hash.
//
// Pages without the CSP <meta> (e.g. a third-party HTML file under assets/)
// are left as they are.

import { createHash } from "node:crypto";
import { promises as fs } from "node:fs";
import path from "node:path";

const SITE_DIR = process.argv[2] ?? "_site";

// Scripts Cloudflare adds to every page at the edge, after this build, so
// they aren't in _site/. Cloudflare already serves the whole page, so
// allowing them trusts no one new.
//   - Web Analytics beacon: loaded from this origin (with an integrity hash).
// Not allowable here: the inline "JavaScript detections" snippet of Bot
// Fight Mode changes on every response, so it has no fixed hash, and
// Cloudflare adds nonces only from a CSP response header. The policy blocks
// it; Cloudflare then records the visit as not having passed JS detection,
// which changes nothing unless a WAF rule uses that field.
const EDGE_SCRIPT_SOURCES = ["https://static.cloudflareinsights.com"];

const CSP_META = /<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]*)"\s*\/?>/i;
const SCRIPT = /<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
// Script types the browser runs, and so CSP checks. The empty string is a
// <script> with no type attribute.
const RUNNABLE_TYPES = new Set(["", "text/javascript", "application/javascript", "module", "speculationrules"]);
// on*="..." attributes inside a start tag. Matching from "<" keeps text such
// as "onion=" in page content from counting.
const EVENT_HANDLER = /<[a-z][^<>]*?\s(on[a-z]+)\s*=/gi;
const JS_URL = /\s(?:href|src|action|formaction)\s*=\s*["']?\s*javascript:/gi;

function attribute(attrs, name) {
  const m = attrs.match(new RegExp(`\\b${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s>]+))`, "i"));
  return m ? (m[1] ?? m[2] ?? m[3]) : undefined;
}

// Browsers hash the script text as parsed, and the HTML parser turns CRLF
// and lone CR into LF first.
function sha256(text) {
  const parsed = text.replace(/\r\n?/g, "\n");
  return `'sha256-${createHash("sha256").update(parsed, "utf8").digest("base64")}'`;
}

async function walkHtml(dir) {
  const out = [];
  for (const entry of await fs.readdir(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...(await walkHtml(p)));
    else if (entry.isFile() && entry.name.endsWith(".html")) out.push(p);
  }
  return out;
}

function scriptSources(html, file) {
  const sources = new Set(["'self'", ...EDGE_SCRIPT_SOURCES]);
  for (const [, attrs, body] of html.matchAll(SCRIPT)) {
    const type = (attribute(attrs, "type") ?? "").trim().toLowerCase();
    if (!RUNNABLE_TYPES.has(type)) continue;
    const src = attribute(attrs, "src");
    if (src === undefined) {
      sources.add(sha256(body));
    } else if (/^(https?:)?\/\//i.test(src)) {
      const url = new URL(src, "https://example.invalid/");
      // CSP source expressions ignore the query string; the path is exact.
      sources.add(`${url.origin}${url.pathname}`);
    } else if (src.startsWith("data:") || src.startsWith("blob:")) {
      throw new Error(`${file}: <script src="${src.slice(0, 40)}..."> can't be allowed by a hash; serve it as a file`);
    }
    // Relative and root-relative URLs are covered by 'self'.
  }
  return [...sources];
}

function checkBlockedMarkup(html, file) {
  // Only markup counts: drop script and style bodies and comments first.
  const markup = html
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/(<script\b[^>]*>)[\s\S]*?(<\/script\s*>)/gi, "$1$2")
    .replace(/(<style\b[^>]*>)[\s\S]*?(<\/style\s*>)/gi, "$1$2");
  const problems = [];
  for (const m of markup.matchAll(EVENT_HANDLER)) problems.push(`inline event handler ${m[1]}=`);
  if (JS_URL.test(markup)) problems.push("javascript: URL");
  JS_URL.lastIndex = 0;
  if (problems.length) {
    throw new Error(`${file}: the Content-Security-Policy would block ${[...new Set(problems)].join(", ")}. Move it into a script file.`);
  }
}

async function main() {
  const files = await walkHtml(SITE_DIR);
  let updated = 0;
  let hashes = 0;

  for (const file of files) {
    const html = await fs.readFile(file, "utf8");
    const meta = html.match(CSP_META);
    if (!meta) continue;
    if (/(^|;)\s*script-src\b/.test(meta[1])) {
      throw new Error(`${file}: the CSP <meta> already has a script-src; this script adds it`);
    }

    checkBlockedMarkup(html, file);
    const sources = scriptSources(html, file);
    hashes += sources.filter((s) => s.startsWith("'sha256-")).length;

    const policy = `${meta[1].replace(/;\s*$/, "")}; script-src ${sources.join(" ")}`;
    const tag = meta[0].replace(meta[1], () => policy);
    await fs.writeFile(
      file,
      html.replace(meta[0], () => tag)
    );
    updated += 1;
  }

  if (updated === 0) throw new Error(`No page in ${SITE_DIR} has the Content-Security-Policy <meta>; was the site built?`);
  console.log(`Added script-src to the CSP of ${updated} page(s) (${hashes} inline script hash(es)).`);
}

main().catch((err) => {
  console.error(err.message ?? err);
  process.exit(1);
});
