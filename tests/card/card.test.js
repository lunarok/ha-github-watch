// Rendering tests of the card, on fixed data, with Node.js only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  STRINGS,
  escapeHtml,
  highlight,
  normalizeConfig,
  renderContent,
  safeUrl,
  selectWatches,
  strings,
} from "../../custom_components/github_watch/frontend/github-watch-card.js";

const WATCHES = JSON.parse(readFileSync(new URL("./watches.json", import.meta.url), "utf8"));

test("watches are sorted by last change, newest first, never changed last", () => {
  const names = selectWatches(WATCHES, {}).map((watch) => watch.name);
  assert.deepEqual(names, ["YOLO", "Model", "Crash", "Fix PR", "Broken", "Docs"]);
});

test("filter, only_pending, max_items and entry", () => {
  assert.deepEqual(
    selectWatches(WATCHES, { filter: ["issue", "pull"] }).map((w) => w.name),
    ["Crash", "Fix PR", "Docs"],
  );
  assert.deepEqual(
    selectWatches(WATCHES, { only_pending: true }).map((w) => w.name),
    ["YOLO", "Model"],
  );
  assert.equal(selectWatches(WATCHES, { max_items: 2 }).length, 2);
  assert.equal(selectWatches(WATCHES, { entry: "other" }).length, 0);
  assert.equal(selectWatches(WATCHES, { entry: "entry1" }).length, 6);
});

test("configuration is checked", () => {
  assert.deepEqual(normalizeConfig({ filter: "release", max_items: "3" }), {
    filter: ["release"],
    max_items: 3,
  });
  assert.throws(() => normalizeConfig({ max_items: 0 }));
  assert.throws(() => normalizeConfig({ filter: ["discussion"] }));
  assert.deepEqual(normalizeConfig(undefined), {});
});

test("English rendering: badges, instruction, Seen button, excerpt", () => {
  const html = renderContent(WATCHES, {}, "en");
  assert.match(html, /<h1 class="card-header">GitHub Watch<\/h1>/);
  assert.match(html, /<span class="badge new_release">New release<\/span>/);
  assert.match(html, /<span class="badge closed_completed">Resolved<\/span>/);
  assert.match(html, /<span class="badge merged">Merged<\/span>/);
  assert.match(html, /<span class="badge keyword_found">Keyword found<\/span>/);
  assert.match(html, /<span class="badge unavailable">Unavailable<\/span>/);
  // Instruction and Seen button only for the watches to do.
  assert.match(html, /Compare before upgrading/);
  assert.equal((html.match(/data-ack=/g) || []).length, 2);
  assert.match(html, /data-ack="w-yolo">Seen<\/button>/);
  assert.doesNotMatch(html, /Switch the image back/);
  // The keyword without instruction says "To do".
  assert.match(html, /<span class="instruction-text muted">To do<\/span>/);
  assert.match(html, /Adds a <mark>YOLO model for the Coral<\/mark> TPU/);
  assert.match(html, /Found in v1\.1/);
  assert.match(html, /octo-org\/example#7 · Detector crashes at startup/);
  assert.match(html, /v1\.1 · previous: v1\.0/);
  assert.match(html, /data-entity="sensor\.model_latest_release"/);
  assert.match(html, /releases\/tag\/v1\.2" target="_blank" rel="noreferrer noopener">Fixed in v1\.2<\/a>/);
  assert.match(html, /<div class="fix">Fixed by #9, not released yet<\/div>/);
});

test("French rendering and custom title", () => {
  const html = renderContent(WATCHES, { title: "Suivi" }, "fr-FR");
  assert.match(html, /<h1 class="card-header">Suivi<\/h1>/);
  assert.match(html, />Nouvelle version</);
  assert.match(html, />Non retenu</);
  assert.match(html, />Vu<\/button>/);
  assert.match(html, /précédente : v1\.0/);
  assert.match(html, /Corrigé dans v1\.2/);
  assert.doesNotMatch(renderContent(WATCHES, { title: "" }, "fr"), /card-header/);
});

test("empty card and nothing to do", () => {
  assert.match(renderContent([], {}, "en"), /No watch yet/);
  const done = WATCHES.map((watch) => ({ ...watch, pending: false }));
  assert.match(renderContent(done, { only_pending: true }, "fr"), /Rien à faire\./);
  assert.match(renderContent(null, {}, "en"), /<div class="content"><\/div>/);
});

test("texts from GitHub are escaped, links are http(s) only", () => {
  const evil = {
    ...WATCHES[0],
    name: '<img src=x onerror="alert(1)">',
    instruction: "<script>x</script>",
    url: "javascript:alert(1)",
  };
  const html = renderContent([evil], {}, "en");
  assert.doesNotMatch(html, /<img|<script|javascript:/);
  assert.match(html, /&lt;img src=x onerror=&quot;alert\(1\)&quot;&gt;/);
  assert.equal(safeUrl("https://github.com/x"), "https://github.com/x");
  assert.equal(safeUrl("data:text/html,x"), "");
  assert.equal(escapeHtml(null), "");
  assert.equal(highlight("a <b> a", "A"), "<mark>a</mark> &lt;b&gt; <mark>a</mark>");
  assert.equal(highlight("text", ""), "text");
});

test("both languages have the same texts", () => {
  const keys = (object, prefix = "") =>
    Object.entries(object).flatMap(([key, value]) =>
      typeof value === "object" ? keys(value, `${prefix}${key}.`) : [`${prefix}${key}`],
    );
  assert.deepEqual(keys(STRINGS.fr).sort(), keys(STRINGS.en).sort());
  assert.equal(strings("de"), STRINGS.en);
  assert.equal(strings(undefined), STRINGS.en);
});

test("image watch: image, version, previous version and badge", () => {
  const image = {
    id: "w-image",
    entry_id: "entry1",
    type: "image",
    name: "Web server",
    repository: null,
    image: "ghcr.io/octo-org/example:stable",
    url: "https://ghcr.io/octo-org/example",
    instruction: "Pull the new image",
    entity_id: "sensor.web_server_published_version",
    available: true,
    status: "new_image",
    pending: true,
    changed_at: "2026-12-13T10:00:00+00:00",
    tag: "1.2.0",
    previous_tag: "1.1.0",
  };
  const html = renderContent([image], {}, "en");
  assert.match(html, /<span class="badge new_image">New image<\/span>/);
  assert.match(html, /ghcr\.io\/octo-org\/example:stable · 1\.2\.0 · previous: 1\.1\.0/);
  assert.match(html, /icon="mdi:docker"/);
  assert.match(html, /aria-label="Open"/);
  const fr = renderContent([{ ...image, pending: false, status: "image" }], {}, "fr");
  assert.match(fr, /<span class="badge image">Image<\/span>/);
  assert.deepEqual(normalizeConfig({ filter: ["image"] }), { filter: ["image"] });
});

test("installed version shown while an update is available", () => {
  const watch = {
    id: "w-img",
    entry_id: "entry1",
    type: "image",
    name: "Web",
    image: "nginx:latest",
    available: true,
    status: "image",
    pending: false,
    tag: "1.27.3",
    installed: "1.27.2",
    update_available: true,
  };
  assert.match(renderContent([watch], {}, "en"), /1\.27\.3 · installed: 1\.27\.2/);
  assert.match(renderContent([watch], {}, "fr"), /installée : 1\.27\.2/);
  assert.doesNotMatch(
    renderContent([{ ...watch, update_available: false }], {}, "en"),
    /installed:/,
  );
});
