/**
 * GitHub Watch card for Home Assistant.
 *
 * Loaded by the integration (no Lovelace resource to add). One line per
 * watch, its state as a coloured badge, the instruction while a change is
 * "to do", and a "Seen" button that acknowledges it.
 *
 * The watches come from the websocket command ``github_watch/subscribe``,
 * sent again by the integration each time a watch changes. The rendering is
 * made of pure functions (exported) so that it can be tested with Node.js
 * without a browser.
 */

export const CARD_TYPE = "github-watch-card";
export const TYPES = ["release", "issue", "pull", "keyword", "image"];

export const STRINGS = {
  en: {
    name: "GitHub Watch",
    description: "Your GitHub watches, their instructions and a Seen button.",
    title: "GitHub Watch",
    empty: "No watch yet. Add one on the GitHub Watch integration page.",
    nothing_to_do: "Nothing to do.",
    not_loaded: "GitHub Watch is not loaded.",
    seen: "Seen",
    to_do: "To do",
    open_github: "Open on GitHub",
    open_link: "Open",
    found_in: "Found in {tags}",
    previous: "previous: {tag}",
    installed: "installed: {version}",
    fixed_in: "Fixed in {tag}",
    fixed_by: "Fixed by #{pull}, not released yet",
    status: {
      release: "Release",
      new_release: "New release",
      open: "Open",
      closed_completed: "Resolved",
      closed_not_planned: "Not planned",
      merged: "Merged",
      keyword_found: "Keyword found",
      keyword_not_found: "Not found",
      image: "Image",
      new_image: "New image",
      unavailable: "Unavailable",
    },
    types: {
      release: "Releases",
      issue: "Issues",
      pull: "Pull requests",
      keyword: "Keywords in release notes",
      image: "Container images",
    },
    editor: {
      entry: "GitHub Watch entry (optional)",
      title: "Title",
      filter: "Types shown (none: all)",
      only_pending: "Only the watches to do",
      max_items: "Most watches shown",
    },
  },
  fr: {
    name: "Veille GitHub",
    description: "Vos veilles GitHub, leurs consignes et un bouton Vu.",
    title: "Veille GitHub",
    empty: "Aucune veille. Ajoutez-en une sur la page de l'intégration Veille GitHub.",
    nothing_to_do: "Rien à faire.",
    not_loaded: "Veille GitHub n'est pas chargée.",
    seen: "Vu",
    to_do: "À faire",
    open_github: "Ouvrir sur GitHub",
    open_link: "Ouvrir",
    found_in: "Trouvé dans {tags}",
    previous: "précédente : {tag}",
    installed: "installée : {version}",
    fixed_in: "Corrigé dans {tag}",
    fixed_by: "Corrigé par #{pull}, pas encore publié",
    status: {
      release: "Version",
      new_release: "Nouvelle version",
      open: "Ouvert",
      closed_completed: "Résolu",
      closed_not_planned: "Non retenu",
      merged: "Fusionnée",
      keyword_found: "Mot-clé trouvé",
      keyword_not_found: "Absent",
      image: "Image",
      new_image: "Nouvelle image",
      unavailable: "Indisponible",
    },
    types: {
      release: "Versions",
      issue: "Tickets",
      pull: "Pull requests",
      keyword: "Mots-clés dans les notes de version",
      image: "Images de conteneurs",
    },
    editor: {
      entry: "Entrée Veille GitHub (facultatif)",
      title: "Titre",
      filter: "Types affichés (aucun : tous)",
      only_pending: "Seulement les veilles à faire",
      max_items: "Nombre maximum de veilles",
    },
  },
};

const ICONS = {
  release: "mdi:tag-outline",
  issue: "mdi:record-circle-outline",
  pull: "mdi:source-pull",
  keyword: "mdi:text-search",
  image: "mdi:docker",
};

/** Strings in the language of the user (English by default). */
export function strings(language) {
  const lang = String(language || "en").split("-")[0].toLowerCase();
  return STRINGS[lang] || STRINGS.en;
}

/** Escape a text for HTML (text and attribute values). */
export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/** Only keep http(s) links. */
export function safeUrl(url) {
  return /^https?:\/\//i.test(String(url ?? "")) ? String(url) : "";
}

/** The excerpt, escaped, with every occurrence of the text found highlighted. */
export function highlight(excerpt, text) {
  const source = String(excerpt ?? "");
  const needle = String(text ?? "");
  if (!needle) return escapeHtml(source);
  const lowerSource = source.toLowerCase();
  const lowerNeedle = needle.toLowerCase();
  let html = "";
  let from = 0;
  for (;;) {
    const at = lowerSource.indexOf(lowerNeedle, from);
    if (at < 0) break;
    html += escapeHtml(source.slice(from, at));
    html += `<mark>${escapeHtml(source.slice(at, at + needle.length))}</mark>`;
    from = at + needle.length;
  }
  return html + escapeHtml(source.slice(from));
}

function format(template, values) {
  return template.replace(/\{(\w+)\}/g, (_, key) => values[key] ?? "");
}

/** Time of the last change of a watch, for the sort and the line. */
export function changedAt(watch) {
  return watch.changed_at || watch.closed_at || watch.published_at || null;
}

/** Normalise the configuration of the card. */
export function normalizeConfig(config) {
  const conf = { ...(config || {}) };
  if (conf.filter !== undefined && !Array.isArray(conf.filter)) {
    conf.filter = [conf.filter];
  }
  if (conf.max_items !== undefined && conf.max_items !== null && conf.max_items !== "") {
    const max = Number(conf.max_items);
    if (!Number.isInteger(max) || max < 1) {
      throw new Error("max_items must be a positive whole number");
    }
    conf.max_items = max;
  }
  for (const type of conf.filter || []) {
    if (!TYPES.includes(type)) {
      throw new Error(`Unknown type in filter: ${type} (${TYPES.join(", ")})`);
    }
  }
  return conf;
}

/** Watches to show: filtered, sorted by last change (newest first), limited. */
export function selectWatches(watches, config) {
  const filter = config.filter && config.filter.length ? config.filter : null;
  const list = (watches || [])
    .filter((watch) => !config.entry || watch.entry_id === config.entry)
    .filter((watch) => !filter || filter.includes(watch.type))
    .filter((watch) => !config.only_pending || watch.pending);
  list.sort((a, b) => {
    const left = changedAt(a);
    const right = changedAt(b);
    if (left && right && left !== right) return Date.parse(right) - Date.parse(left);
    if (left && !right) return -1;
    if (right && !left) return 1;
    return String(a.name).localeCompare(String(b.name));
  });
  return config.max_items ? list.slice(0, config.max_items) : list;
}

function formatDate(value, language) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  try {
    return new Intl.DateTimeFormat(language || "en", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(date);
  } catch {
    return date.toISOString().slice(0, 16).replace("T", " ");
  }
}

function details(watch, t) {
  const parts = [];
  if (watch.type === "issue" || watch.type === "pull") {
    parts.push(`${watch.repository}#${watch.number}`);
    if (watch.title) parts.push(watch.title);
  } else {
    parts.push(watch.type === "image" ? watch.image : watch.repository);
    if (watch.tag) parts.push(watch.tag);
    if ((watch.type === "release" || watch.type === "image") && watch.pending && watch.previous_tag) {
      parts.push(format(t.previous, { tag: watch.previous_tag }));
    }
    if (watch.update_available && watch.installed) {
      parts.push(format(t.installed, { version: watch.installed }));
    }
  }
  return parts.map(escapeHtml).join(" · ");
}

function renderWatch(watch, t, language) {
  const status = watch.available ? watch.status : "unavailable";
  const label = (status && t.status[status]) || "";
  const date = changedAt(watch);
  const url = safeUrl(watch.url);
  const badge = label
    ? `<span class="badge ${escapeHtml(status)}">${escapeHtml(label)}</span>`
    : "";
  const open = url && !url.startsWith("https://github.com/") ? t.open_link : t.open_github;
  const link = url
    ? `<a class="link" href="${escapeHtml(url)}" target="_blank" rel="noreferrer noopener"
         title="${escapeHtml(open)}" aria-label="${escapeHtml(open)}"><ha-icon icon="mdi:open-in-new"></ha-icon></a>`
    : "";
  let extra = "";
  if (watch.fix && watch.fix.pull) {
    const release = safeUrl(watch.fix.release_url);
    const text = watch.fix.release
      ? escapeHtml(format(t.fixed_in, { tag: watch.fix.release }))
      : escapeHtml(format(t.fixed_by, { pull: watch.fix.pull }));
    extra += release
      ? `<div class="fix"><a href="${escapeHtml(release)}" target="_blank" rel="noreferrer noopener">${text}</a></div>`
      : `<div class="fix">${text}</div>`;
  }
  if (watch.status === "keyword_found" && watch.match) {
    const tags = (watch.match.tags || []).join(", ");
    extra += `<div class="excerpt">${highlight(watch.match.excerpt, watch.match.text)}</div>`;
    if (tags) {
      extra += `<div class="secondary">${escapeHtml(format(t.found_in, { tags }))}</div>`;
    }
  }
  if (watch.pending) {
    const instruction = watch.instruction
      ? `<span class="instruction-text">${escapeHtml(watch.instruction)}</span>`
      : `<span class="instruction-text muted">${escapeHtml(t.to_do)}</span>`;
    extra += `<div class="instruction">${instruction}
      <button class="seen" data-ack="${escapeHtml(watch.id)}">${escapeHtml(t.seen)}</button></div>`;
  }
  return `<div class="watch${watch.pending ? " pending" : ""}">
    <ha-icon class="type" icon="${ICONS[watch.type] || ICONS.release}"></ha-icon>
    <div class="body">
      <div class="head">
        <span class="name" data-entity="${escapeHtml(watch.entity_id || "")}">${escapeHtml(watch.name)}</span>
        ${badge}
      </div>
      <div class="secondary">${details(watch, t)}${
        date ? ` · <span class="date">${escapeHtml(formatDate(date, language))}</span>` : ""
      }</div>
      ${extra}
    </div>
    ${link}
  </div>`;
}

/** HTML of the content of the card. ``watches`` is ``null`` while loading. */
export function renderContent(watches, config, language) {
  const t = strings(language);
  const title = config.title === undefined ? t.title : config.title;
  const header = title ? `<h1 class="card-header">${escapeHtml(title)}</h1>` : "";
  if (watches === null) {
    return `${header}<div class="content"></div>`;
  }
  const shown = selectWatches(watches, config);
  let body;
  if (shown.length) {
    body = shown.map((watch) => renderWatch(watch, t, language)).join("");
  } else {
    const empty = config.only_pending && watches.length ? t.nothing_to_do : t.empty;
    body = `<div class="empty">${escapeHtml(empty)}</div>`;
  }
  return `${header}<div class="content">${body}</div>`;
}

export const STYLE = `
  :host { display: block; }
  ha-card { overflow: hidden; color: var(--primary-text-color); }
  .card-header { margin: 0; padding: 16px 16px 4px; font-size: var(--ha-card-header-font-size, 24px);
    font-weight: normal; color: var(--ha-card-header-color, var(--primary-text-color)); }
  .content { padding: 4px 16px 16px; }
  .watch { display: flex; align-items: flex-start; gap: 12px; padding: 10px 0;
    border-bottom: 1px solid var(--divider-color); }
  .watch:last-child { border-bottom: none; }
  .type { color: var(--state-icon-color, var(--secondary-text-color)); flex: none; margin-top: 2px; }
  .pending .type { color: var(--primary-color); }
  .body { flex: 1; min-width: 0; }
  .head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .name { font-weight: 500; color: var(--primary-text-color); cursor: pointer; }
  .secondary { color: var(--secondary-text-color); font-size: 0.875em; overflow-wrap: anywhere; }
  .badge { font-size: 0.75em; font-weight: 500; padding: 1px 8px; border-radius: 10px;
    color: #fff; background: var(--disabled-color, #9e9e9e); white-space: nowrap; }
  .badge.open { background: var(--success-color, #2e7d32); }
  .badge.closed_completed, .badge.merged { background: #8250df; }
  .badge.closed_not_planned, .badge.keyword_not_found, .badge.release, .badge.image,
  .badge.unavailable {
    background: var(--disabled-color, #9e9e9e); }
  .badge.new_release, .badge.new_image { background: var(--info-color, #0969da); }
  .badge.keyword_found { background: var(--warning-color, #e36209); }
  .excerpt { margin-top: 6px; padding: 6px 8px; border-radius: 6px; font-size: 0.875em;
    background: var(--secondary-background-color); color: var(--primary-text-color);
    overflow-wrap: anywhere; white-space: pre-line; }
  mark { background: var(--warning-color, #e36209); color: #fff; border-radius: 3px; padding: 0 2px; }
  .instruction { margin-top: 6px; display: flex; align-items: center; gap: 8px;
    padding: 6px 8px; border-radius: 6px; border-left: 3px solid var(--primary-color);
    background: var(--secondary-background-color); }
  .instruction-text { flex: 1; overflow-wrap: anywhere; white-space: pre-line; }
  .muted { color: var(--secondary-text-color); }
  .seen { flex: none; cursor: pointer; border: none; border-radius: 16px; padding: 4px 14px;
    font: inherit; font-weight: 500; color: var(--text-primary-color, #fff);
    background: var(--primary-color); }
  .seen:disabled { opacity: 0.5; cursor: default; }
  .link { color: var(--secondary-text-color); flex: none; }
  .link:hover { color: var(--primary-color); }
  .empty { color: var(--secondary-text-color); padding: 8px 0; }
  .fix { margin-top: 4px; font-size: 0.875em; font-weight: 500; color: #8250df; }
  .fix a { color: inherit; }
`;

function userLanguage(hass) {
  return hass?.locale?.language || hass?.language || "en";
}

function defineCard() {
  class GitHubWatchCard extends HTMLElement {
    constructor() {
      super();
      this._config = {};
      this._watches = null;
      this._error = null;
      this._unsub = null;
      this._language = null;
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (event) => this._onClick(event));
    }

    static getStubConfig() {
      return {};
    }

    static getConfigForm() {
      const language = userLanguage(document.querySelector("home-assistant")?.hass);
      const t = strings(language);
      return {
        schema: [
          { name: "entry", selector: { config_entry: { integration: "github_watch" } } },
          { name: "title", selector: { text: {} } },
          {
            name: "filter",
            selector: {
              select: {
                multiple: true,
                mode: "list",
                options: TYPES.map((value) => ({ value, label: t.types[value] })),
              },
            },
          },
          { name: "only_pending", selector: { boolean: {} } },
          { name: "max_items", selector: { number: { min: 1, max: 100, mode: "box" } } },
        ],
        computeLabel: (schema) => t.editor[schema.name],
      };
    }

    setConfig(config) {
      this._config = normalizeConfig(config);
      this._resubscribe();
      this._render();
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      const language = userLanguage(hass);
      if (first) {
        this._subscribe();
      }
      if (first || language !== this._language) {
        this._language = language;
        this._render();
      }
    }

    get hass() {
      return this._hass;
    }

    connectedCallback() {
      this._subscribe();
    }

    disconnectedCallback() {
      this._unsubscribe();
    }

    getCardSize() {
      const count = this._watches ? selectWatches(this._watches, this._config).length : 1;
      return 1 + Math.max(1, count);
    }

    getGridOptions() {
      return { columns: 12, min_columns: 6 };
    }

    _subscribe() {
      if (this._unsub || !this._hass || !this.isConnected) return;
      const message = { type: "github_watch/subscribe" };
      if (this._config.entry) message.entry_id = this._config.entry;
      this._unsub = this._hass.connection
        .subscribeMessage((event) => {
          this._error = null;
          this._watches = event.watches || [];
          this._render();
        }, message)
        .catch((err) => {
          this._unsub = null;
          this._error = err;
          this._render();
          return null;
        });
    }

    _unsubscribe() {
      const unsub = this._unsub;
      this._unsub = null;
      if (unsub) unsub.then((stop) => stop && stop()).catch(() => {});
    }

    _resubscribe() {
      if (!this._unsub) return;
      this._unsubscribe();
      this._subscribe();
    }

    async _onClick(event) {
      const button = event.target.closest("[data-ack]");
      if (button) {
        button.disabled = true;
        try {
          await this._hass.callWS({
            type: "github_watch/acknowledge",
            watch_id: button.dataset.ack,
          });
        } catch (err) {
          button.disabled = false;
          console.error("GitHub Watch: acknowledge failed", err);
        }
        return;
      }
      const name = event.target.closest("[data-entity]");
      if (name && name.dataset.entity) {
        this.dispatchEvent(
          new CustomEvent("hass-more-info", {
            detail: { entityId: name.dataset.entity },
            bubbles: true,
            composed: true,
          }),
        );
      }
    }

    _render() {
      if (!this.shadowRoot) return;
      const t = strings(this._language);
      let content;
      if (this._error) {
        content = `<div class="content"><div class="empty">${escapeHtml(t.not_loaded)}</div></div>`;
      } else {
        content = renderContent(this._watches, this._config, this._language);
      }
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${content}</ha-card>`;
    }
  }

  if (!customElements.get(CARD_TYPE)) {
    customElements.define(CARD_TYPE, GitHubWatchCard);
  }
  window.customCards = window.customCards || [];
  if (!window.customCards.some((card) => card.type === CARD_TYPE)) {
    const t = strings(navigator.language);
    window.customCards.push({
      type: CARD_TYPE,
      name: t.name,
      description: t.description,
      preview: true,
      documentationURL: "https://github.com/lunarok/ha-github-watch/blob/main/docs/en/README.md#lovelace-card",
    });
  }
}

if (typeof window !== "undefined" && typeof customElements !== "undefined") {
  defineCard();
}
