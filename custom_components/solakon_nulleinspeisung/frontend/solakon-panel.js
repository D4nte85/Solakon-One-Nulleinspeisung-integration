/**
 * Solakon ONE Nulleinspeisung — Sidebar Panel
 */

const DOMAIN = "solakon_nulleinspeisung";

// Text für den Einsatz in HTML maskieren.
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Bedingung eines `dimIf`: `key` (Wahrheitswert), `!key` (verneint) oder `key=wert` (Auswahlwert); liefert [Schlüssel, Prüfung].
const dimRule = (dimIf) => {
  if (dimIf.startsWith("!")) return [dimIf.slice(1), (v) => !v];
  const [key, want] = dimIf.split("=");
  return [key, want === undefined ? (v) => !!v : (v) => v === want];
};

// Wert mit Einheit, ohne Wert der Platzhalter „—“.
const withUnit = (v, unit) => v != null ? `${v} ${unit}` : "—";

// Zone colors and icons — not translated
const ZONE_STYLE = {
  0: { color: "#f59e0b", icon: "☀️" },
  1: { color: "#16a34a", icon: "⚡" },
  2: { color: "#0891b2", icon: "🔋" },
  3: { color: "#dc2626", icon: "⛔" },
};

const TABS = [
  { id: "status"   },
  { id: "pi"       },
  { id: "zones"    },
  { id: "entities" },
  { id: "surplus"  },
  { id: "ac"       },
  { id: "tariff"   },
  { id: "dynoff"   },
  { id: "night"    },
  { id: "target"   },
  { id: "debug"    },
];

// Layout der Verteilungsseite: Karten mit Feldern wie im Settings-Layout. `lk` ist der Textschlüssel
// unter `dist` (`<lk>_lbl`, `<lk>_desc`, `<lk>_ph`); `full` nur bei mindestens zwei geladenen Instanzen
// der Netzgruppe; `activeIf` dimmt die Karte außerhalb dieses Modus; `inst` ist ein Feld je Instanz.
// Grenzen, Defaults und Modi liefert get_schema.
const DIST_LAYOUT = [
  { hdr: "global_hdr", color: "#0891b2", fields: [{ k: "global_max_power", t: "num", lk: "global_max" }] },
  { hdr: "mode_hdr", color: "#7c3aed", full: true, fields: [{ k: "distribution_mode", t: "enum", lk: "mode" }] },
  { hdr: "cap_hdr", color: "#059669", full: true, desc: "cap_sensor_desc", activeIf: "capacity",
    inst: { k: "capacity_sensor", t: "entity", lk: "cap_sensor" } },
  { hdr: "soc_switch_hdr", color: "#ea580c", full: true, activeIf: "soc_switch",
    fields: [{ k: "soc_switch_divergence", t: "num", lk: "soc_switch_divergence" }] },
  { hdr: "global_sensors_hdr", color: "#0284c7", full: true, desc: "global_sensors_desc", fields: [
    { k: "global_pv_forecast_today_sensor",    t: "entity", lk: "global_pv_today" },
    { k: "global_pv_forecast_tomorrow_sensor", t: "entity", lk: "global_pv_tomorrow" },
    { k: "global_surplus_lock_sensor",         t: "entity", lk: "global_surplus_lock" },
    { k: "global_tariff_price_sensor",         t: "entity", lk: "global_tariff_price" },
    { k: "global_tariff_cheap_entity",         t: "entity", lk: "global_tariff_cheap" },
    { k: "global_tariff_exp_entity",           t: "entity", lk: "global_tariff_exp" },
  ] },
];
// Textschlüssel je Verteilungsfeld aus DIST_LAYOUT.
const DIST_TEXT_KEYS = Object.fromEntries(DIST_LAYOUT.flatMap(c => (c.fields || []).map(f => [f.k, f.lk])));
// Schlüssel eines Felds je Instanz in der Verteilung: `inst_<entry_id>_<feld>`.
const DIST_INST_KEY = /^inst_(.+)_([a-z_]+_sensor)$/;

// Tab icons — not translated
const TAB_ICONS = {
  status:   "📊",
  pi:       "🎛️",
  zones:    "🔋",
  entities: "🔌",
  surplus:  "☀️",
  ac:       "⚡",
  tariff:   "💹",
  dynoff:   "📈",
  night:    "🌙",
  target:   "🎯",
  debug:    "🔧",
};

// Sensorgebundenes Feature: Schalter, Sensorhinweis, dann das Schwellenfeld `<prefix>_<k>`.
const sensorFeatureFields = (prefix, k) => [
  { k: `${prefix}_enabled`,     t: "bool" },
  { k: `${prefix}_sensor_note`, t: "note" },
  { k: `${prefix}_${k}`,        t: "num" },
];

// Spaltenkarte eines dynamischen Offsets mit den Feldern `dyn_<prefix>_*`.
const dynOffSection = (tk, prefix, icon, color) => ({
  tk, icon, color,
  fields: [
    { k: `dyn_${prefix}_enabled`,  t: "bool" },
    { k: `dyn_${prefix}_min`,      t: "num" },
    { k: `dyn_${prefix}_max`,      t: "num" },
    { k: `dyn_${prefix}_noise`,    t: "num" },
    { k: `dyn_${prefix}_factor`,   t: "num" },
    { k: `dyn_${prefix}_negative`, t: "bool" },
  ],
});

// Layout: Feldschlüssel und Darstellungsart. Grenzen liefert get_schema, Texte die Übersetzungsdateien.
const TAB_LAYOUT = {
  pi: {
    top: [
      { k: "tolerance", t: "num" },
      { k: "wait_time", t: "num" },
    ],
    cols: [
      {
        tk: "pi_ctrl", icon: "🎛️", color: "#0891b2",
        fields: [
          { k: "pi_enabled", t: "bool" },
          { k: "p_factor",  t: "num", dimIf: "pi_enabled" },
          { k: "i_factor",  t: "num", dimIf: "pi_enabled" },
        ],
      },
      {
        tk: "pi_saw", icon: "🎯", color: "#7c3aed",
        fields: [
          { k: "self_adjust_enabled",   t: "bool" },
          { k: "self_adjust_tolerance", t: "num" },
        ],
      },
      {
        tk: "periodic", icon: "⏱️", color: "#475569",
        fields: [
          { k: "periodic_enabled",  t: "bool" },
          { k: "periodic_interval", t: "num" },
        ],
      },
      {
        tk: "remote", icon: "📡", color: "#0f766e",
        fields: [
          { k: "remote_timeout", t: "num" },
        ],
      },
    ],
  },

  zones: {
    cols: [
      {
        tk: "zones_soc", icon: "🔋", color: "#0891b2",
        fields: [
          { k: "pv_only_enabled", t: "bool" },
          { k: "zone1_limit", t: "num" },
          { k: "zone3_limit", t: "num" },
          { k: "pv_reserve",  t: "num" },
        ],
      },
      {
        tk: "zones_power", icon: "⚙️", color: "#b45309",
        fields: [
          { k: "hard_limit_z0",            t: "num" },
          { k: "hard_limit_z1",            t: "num" },
          { k: "discharge_max",            t: "num" },
          { k: "export_limit_mode",        t: "enum" },
          { k: "export_limit_value",       t: "num", dimIf: "export_limit_mode=fixed" },
        ],
      },
      {
        tk: "zones_offsets", icon: "🎯", color: "#7c3aed",
        fields: [
          { k: "offset_1", t: "num" },
          { k: "offset_2", t: "num" },
        ],
      },
      {
        tk: "zones_night_offset", icon: "🌙", color: "#4338ca",
        fields: [
          { k: "z1_night_enabled", t: "bool" },
          { k: "offset_1_night",   t: "num" },
        ],
      },
      {
        tk: "zones_force", icon: "🌙", color: "#4338ca",
        fields: [
          ...sensorFeatureFields("zone1_force", "threshold"),
          { k: "zone1_force_min_soc",      t: "num" },
        ].map(f => ({ ...f, dimIf: "!pv_only_enabled" })),
      },
    ],
  },

  entities: {
    cols: [
      {
        tk: "entities_all", descKey: "entities_all", icon: "🔌", color: "#0284c7",
        fields: [
          { k: "pv_forecast_sensor",  t: "entity" },
          { k: "zone1_force_sensor",  t: "entity" },
          { k: "surplus_lock_sensor", t: "entity" },
          { k: "tariff_price_sensor", t: "entity" },
          { k: "tariff_cheap_entity", t: "entity" },
          { k: "tariff_exp_entity",   t: "entity" },
        ],
      },
    ],
  },

  surplus: {
    top: [
      { k: "surplus_enabled", t: "bool" },
    ],
    enabledKey: "surplus_enabled",
    cols: [
      {
        tk: "surplus_soc", icon: "🔋", color: "#0891b2",
        fields: [
          { k: "surplus_soc_threshold", t: "num" },
          { k: "surplus_soc_hyst",      t: "num" },
        ],
      },
      {
        tk: "surplus_pv", icon: "☀️", color: "#f59e0b",
        fields: [
          { k: "surplus_pv_hyst", t: "num" },
        ],
      },
      {
        tk: "surplus_forecast", icon: "🌤️", color: "#65a30d",
        fields: sensorFeatureFields("surplus_forecast", "threshold"),
      },
      {
        tk: "surplus_lock", icon: "⛅", color: "#dc2626",
        fields: sensorFeatureFields("surplus_lock", "factor"),
      },
    ],
  },

  ac: {
    top: [
      { k: "ac_enabled", t: "bool" },
    ],
    enabledKey: "ac_enabled",
    cols: [
      {
        tk: "ac_entry", icon: "⚡", color: "#7c3aed",
        fields: [
          { k: "ac_soc_target",  t: "num" },
          { k: "ac_power_limit", t: "num" },
          { k: "ac_min_power",   t: "num" },
          { k: "ac_hysteresis",  t: "num" },
          { k: "ac_offset",      t: "num" },
        ],
      },
    ],
  },

  tariff: {
    top: [
      { k: "tariff_enabled",           t: "bool" },
      { k: "tariff_price_sensor_note", t: "note" },
    ],
    enabledKey: "tariff_enabled",
    cols: [
      {
        tk: "tariff_thresholds", icon: "💹", color: "#0891b2",
        fields: [
          { k: "tariff_cheap_threshold",     t: "num" },
          { k: "tariff_exp_threshold",       t: "num" },
          { k: "tariff_dynamic_entities_note", t: "note" },
        ],
      },
      {
        tk: "tariff_charge", icon: "🔋", color: "#16a34a",
        fields: [
          { k: "tariff_soc_target", t: "num" },
          { k: "tariff_soc_hyst",   t: "num" },
          { k: "tariff_power",      t: "num" },
        ],
      },
      {
        tk: "tariff_forecast", icon: "☀️", color: "#f59e0b",
        fields: sensorFeatureFields("pv_forecast", "threshold"),
      },
    ],
  },

  dynoff: {
    top: [
      { k: "stddev_window",     t: "num" },
      { k: "stddev_trim_count", t: "num" },
    ],
    cols: [
      dynOffSection("dynoff_z1", "z1", "⚡", "#16a34a"),
      dynOffSection("dynoff_z1_night", "z1_night", "🌙", "#4338ca"),
      dynOffSection("dynoff_z2", "z2", "🔋", "#0891b2"),
      dynOffSection("dynoff_ac", "ac", "⚡", "#7c3aed"),
    ],
  },

  night: {
    top: [
      { k: "night_enabled", t: "bool" },
      { k: "night_hysteresis", t: "num" },
    ],
  },

  target: {
    top: [
      { k: "target_charge_enabled", t: "bool" },
      { k: "target_charge_note",    t: "note" },
    ],
    cols: [
      {
        tk: "target_goal", icon: "🎯", color: "#16a34a",
        fields: [
          { k: "target_soc", t: "num" },
        ],
      },
      {
        tk: "target_sources", icon: "🔌", color: "#7c3aed",
        fields: [
          { k: "target_battery_priority", t: "bool" },
          { k: "target_source_ac",        t: "bool" },
          { k: "target_source_tariff",    t: "bool" },
          { k: "target_grid_charge",      t: "bool" },
          { k: "target_grid_power",       t: "num" },
        ],
      },
    ],
  },
};

// ── Multi-Instance State ─────────────────────────────────────────────────────

// Konfiguration mit Änderungspuffer: `saved` ist der gespeicherte Stand, `dirty` die ungespeicherten Änderungen.
class ConfigBuffer {
  constructor() { this.reset(); }

  // Wert lesen: Puffer vor Gespeichertem.
  get(key) { return key in this.dirty ? this.dirty[key] : this.saved[key]; }

  // Änderung puffern.
  set(key, value) { this.dirty[key] = value; }

  // Gepufferte Änderung verwerfen.
  discard(key) { delete this.dirty[key]; }

  // True, solange ungespeicherte Änderungen anliegen.
  get isDirty() { return Object.keys(this.dirty).length > 0; }

  // Gespeicherten Stand setzen und Puffer leeren; `loaded` erst nach einem erfolgreichen Laden.
  reset(saved = {}, loaded = false) { this.saved = saved; this.dirty = {}; this.loaded = loaded; this.loadError = false; }

  // Gespeicherten Stand nach dem Speichern von `sent` übernehmen; Änderungen, die während der
  // Anfrage hinzukamen oder ein gesendetes Feld erneut änderten, bleiben im Puffer.
  commit(saved, sent) {
    this.saved = saved;
    for (const [key, value] of Object.entries(sent)) {
      if (key in this.dirty && this.dirty[key] === value) delete this.dirty[key];
    }
  }

  // Gespeicherter Stand mit den Änderungen darüber.
  merged() { return { ...this.saved, ...this.dirty }; }
}

class SolakonPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._initialized    = false;
    this._cfg            = new ConfigBuffer();
    this._status         = null;
    this._activeTab      = "status";
    this._polling        = null;
    this._t              = {};
    // HA-Übersetzung: Zustandstexte und Entitätsnamen
    this._et             = {};
    this._textsMissing   = false;
    // Multi-Instance
    this._instances      = [];
    this._activeInstance = null;
    this._allStatuses    = {};
    // Netzgruppen — Instanzen mit gleichem grid_power_sensor
    this._groups          = [];
    this._groupInfo       = [];
    this._activeGroup     = null;
    // Verteilungs-Config je Netzgruppe: {groupKey: ConfigBuffer}
    this._dist           = {};
    // Typ, Bereich und Schrittweite je Schlüssel, aus get_schema
    this._schema         = { settings: {}, distribution: {} };
  }

  set panel(val) {
    this._panel = val;
    if (val?.config !== undefined) { this._checkInit(); }
  }

  set hass(val) { this._hass = val; this._checkInit(); }

  _checkInit() {
    if (this._hass && !this._initialized) {
      this._initialized = true;
      this._loadTranslations().then(() => {
        this._build();
        this._loadInstances();
      });
    }
  }

  async _loadTranslations() {
    const lang = (this._hass.language || "en").split("-")[0].toLowerCase();
    const supported = ["de", "en"];
    const locale = supported.includes(lang) ? lang : "en";
    this._locale = locale;
    // Englisch als Basis, Landessprache darüber: ein Schlüssel, der nur in einer der
    // beiden Dateien steht, kommt aus der anderen.
    this._t  = await this._loadLocale("panel", locale);
    this._et = await this._loadLocale("entity", locale);
    this._textsMissing = Object.keys(this._t).length === 0;
  }

  // Übersetzungsdatei `<prefix>.<locale>.json` über `<prefix>.en.json` legen.
  async _loadLocale(prefix, locale) {
    return this._merge(await this._fetchJson(`${prefix}.en.json`),
                       locale === "en" ? {} : await this._fetchJson(`${prefix}.${locale}.json`));
  }

  async _fetchJson(file) {
    try {
      const res = await fetch(`/${DOMAIN}/${file}`, { cache: "no-cache" });
      if (res.ok) { return await res.json(); }
    } catch (_) { /* fehlt — der Aufrufer entscheidet */ }
    return {};
  }

  // Basis mit der Landessprache überlagern, verschachtelt
  _merge(base, over) {
    const out = Array.isArray(base) ? base.slice() : { ...base };
    for (const [k, v] of Object.entries(over || {})) {
      out[k] = (v && typeof v === "object" && !Array.isArray(v))
        ? this._merge(base?.[k] || {}, v)
        : v;
    }
    return out;
  }

  // Zustandstext einer Entität aus der HA-Übersetzung
  _es(key, state) {
    return this._et.entity?.sensor?.[key]?.state?.[state] || state || "—";
  }

  // Angezeigter Name einer Entität aus der HA-Übersetzung
  _en(key) {
    return this._et.entity?.sensor?.[key]?.name || "";
  }

  // Shorthand: look up a field's label or description
  _fl(key) { return this._t.fields?.[key]?.l || key; }
  _fd(key) { return this._t.fields?.[key]?.d || ""; }

  // Gültigkeit einer händisch eingetragenen Entity-ID: err = existiert nicht,
  // warn = existiert, aber unknown/unavailable oder ohne Zahlenwert, ok = liefert eine Zahl.
  _entityDotClass(entityId) {
    if (!entityId) return "";
    const st = this._hass?.states?.[entityId];
    if (!st) return "err";
    if (st.state === "unknown" || st.state === "unavailable") return "warn";
    if (Number.isNaN(Number(st.state))) return "warn";
    return "ok";
  }

  async _ws(cmd, extra = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${cmd}`, entry_id: this._entryId, ...extra });
  }

  // ── Multi-Instance Methoden ───────────────────────────────────────────────

  // Schema einmal je Panel laden; ohne Antwort bleiben die Felder ohne Grenzen.
  async _loadSchema() {
    try {
      this._schema = await this._hass.callWS({ type: `${DOMAIN}/get_schema` });
    } catch (_) { /* Felder ohne Grenzen */ }
  }

  async _loadInstances() {
    await this._loadSchema();
    try {
      const [res, grp] = await Promise.all([
        this._hass.callWS({ type: `${DOMAIN}/get_all_instances` }),
        this._hass.callWS({ type: `${DOMAIN}/get_groups` }),
      ]);
      this._instances = res.instances || [];
      this._groupInfo = grp.groups || [];
    } catch (_) {
      this._instances = [];
      this._groupInfo = [];
      this._computeGroups();
      this._renderInstBar();
      this._setInstanceChrome(false);
      const c = this.shadowRoot.getElementById("content");
      if (c) c.innerHTML = `<p style="font-size:.88em;color:var(--error-color,#db4437);padding:12px 0">${this._t.status?.instances_load_error || ""}</p>`;
      return;
    }
    this._computeGroups();
    // Abfrage im Sekundentakt erst mit geladener Instanzliste, sonst fehlt ihr die entry_id.
    this._polling ??= setInterval(() => this._loadStatus(), 1000);
    if (this._instances.length > 0 && !this._activeInstance) {
      this._activeInstance = this._instances[0].entry_id;
      this._entryId        = this._instances[0].entry_id;
    }
    if (this._groups.length > 1 && !this._activeGroup) {
      const g = this._groupOf(this._activeInstance);
      if (g) this._activeGroup = g.key;
    }
    this._renderInstBar();
    // Verteilungs-Config aller Gruppen vorab laden — die Übersicht liest daraus
    // SOC-Mittelwert und Verteilungs-Modus je Gruppe.
    const distPreload = Promise.all(this._groups.filter(g => g.isGroup).map(g => this._loadDistConfig(g.key)));
    await Promise.all([this._loadConfig(), distPreload]);
  }

  // Bereichsname einer Entität: direkt zugewiesener Bereich, sonst der Bereich
  // ihres Geräts. Gibt null zurück, wenn keiner von beiden gesetzt ist.
  _areaNameFor(entityId) {
    const ent = this._hass?.entities?.[entityId];
    if (!ent) return null;
    const areaId = ent.area_id || this._hass?.devices?.[ent.device_id]?.area_id;
    return areaId ? (this._hass?.areas?.[areaId]?.name || null) : null;
  }

  // Netzgruppen aus get_groups; Instanzen in der Reihenfolge der Instanzliste. Eine Instanz,
  // die dort fehlt (zwischen den beiden parallelen Abfragen geladen), bildet eine eigene Gruppe.
  // Anzeigename ist der Bereich des Netzsensors, sonst sein Anzeigename, sonst die Entity-ID —
  // der Schlüssel bleibt die Entity-ID.
  // `isGroup`: mindestens zwei eingerichtete Instanzen, auch nicht geladene (deaktivierte).
  _computeGroups() {
    const info = (this._groupInfo || []).map(g => ({ ...g, members: new Set(g.members) }));
    const groups = info.map(g => ({
      key: g.grid_sensor, number: g.number ?? null, configured: g.configured,
      instances: this._instances.filter(i => g.members.has(i.entry_id)),
    }));
    for (const inst of this._instances) {
      if (info.some(g => g.members.has(inst.entry_id))) continue;
      groups.push({ key: inst.grid_sensor || `__ungrouped__${inst.entry_id}`, number: null, configured: 1, instances: [inst] });
    }
    this._groups = groups.filter(g => g.instances.length).map(g => ({
      ...g,
      label: this._areaNameFor(g.key) || this._hass?.states?.[g.key]?.attributes?.friendly_name || g.key,
      isGroup: g.configured > 1,
    }));
    this._groups.sort((a, b) => a.label.localeCompare(b.label));
  }

  // Eine Instanz der Gruppe läuft, eine weitere ist eingerichtet, aber nicht geladen:
  // Das Gesamtlimit existiert als Entität, wirkt aber noch nicht.
  _sisterDown(g) {
    return !!g && g.isGroup && g.instances.length === 1;
  }

  // Netzgruppe, die die Instanz `entryId` enthält.
  _groupOf(entryId) {
    return this._groups.find(g => g.instances.some(i => i.entry_id === entryId));
  }

  // Aktive Netzgruppe als Objekt.
  _activeGroupObj() {
    return this._groups.find(g => g.key === this._activeGroup);
  }

  // Verteilungsmodi aus dem Schema, in Anzeigereihenfolge.
  _distModes() { return this._schema.distribution.distribution_mode?.choices || []; }

  _modeLabel(mode) {
    const dt = this._t.dist || {};
    return (this._distModes().includes(mode) && dt[`mode_${mode}`]) || mode;
  }

  // Attribute min, max und step eines Zahlenfelds aus dem Anzeigebereich des Schemas.
  _numAttrs(field) {
    const ui = field?.ui || [];
    return ["min", "max", "step"].map((a, i) => ui[i] != null ? `${a}="${ui[i]}"` : "").filter(Boolean).join(" ");
  }

  // Zeigt den konfigurierten Modus, ergänzt um den tatsächlich angewandten,
  // wenn der Coordinator diesen Zyklus mangels gültigem Fremdinstanz-Sensor
  // degradiert hat (z. B. Kapazitätsgewichtet → SOC-gewichtet).
  _modeText(t) {
    const configured = this._modeLabel(t.distModeConfigured);
    if (!t.distModeEffective || t.distModeEffective === t.distModeConfigured) return configured;
    return `${configured} → ${this._modeLabel(t.distModeEffective)} ⚠️`;
  }

  // Aggregierte Kennzahlen einer Netzgruppe (Output-Summe, Netzwert, SOC-Mittel,
  // Verteilungs-Modus) für die Übersichtskarte — von _renderOverview() und
  // _updateOverviewCards() gemeinsam genutzt. SOC-Mittel ist kapazitätsgewichtet
  // (Σ SOC_i × Kapazität_i / Σ Kapazität_i), fällt bei fehlendem/ungültigem
  // Kapazitätssensor irgendeiner Instanz auf den ungewichteten Mittelwert
  // zurück — dieselbe Degradationslogik wie beim Verteilungs-Modus "capacity".
  _groupTotals(g) {
    let totalOutput = 0, socSum = 0, socCount = 0, capWeightedSum = 0, capSum = 0;
    let distModeEffective = null;
    for (const inst of g.instances) {
      const st = this._allStatuses[inst.entry_id] || {};
      if (st.actual_power != null) totalOutput += st.actual_power;
      if (distModeEffective == null && st.dist_mode_effective) distModeEffective = st.dist_mode_effective;
      if (st.soc != null) {
        socSum += st.soc;
        socCount++;
        const capNum = st.capacity_kwh ?? NaN;
        capWeightedSum += st.soc * capNum;
        capSum += (Number.isFinite(capNum) && capNum > 0) ? capNum : NaN;
      }
    }
    const gridState  = this._hass?.states?.[g.key];
    const gridNum    = gridState ? parseFloat(gridState.state) : NaN;
    const socWeighted = Number.isFinite(capSum) && capSum > 0;
    return {
      totalOutput,
      gridVal: Number.isFinite(gridNum) ? gridNum : null,
      socAvg:  socCount === 0 ? null : (socWeighted ? capWeightedSum / capSum : socSum / socCount),
      socWeighted,
      distModeConfigured: this._distBuf(g.key).saved.distribution_mode || "equal",
      distModeEffective,
    };
  }

  _renderInstBar() {
    const bar    = this.shadowRoot.getElementById("inst-bar");
    const subBar = this.shadowRoot.getElementById("group-sub-bar");
    if (!bar) return;
    bar.innerHTML = "";
    if (subBar) subBar.innerHTML = "";
    const single = this._instances.length <= 1;
    if (single && !this._groups.some(g => g.isGroup)) return;

    const dt = this._t.dist || {};
    const mkTab = (container, id, label, active) => {
      const el = document.createElement("div");
      el.className = "inst-tab" + (active ? " active" : "");
      el.textContent = label;
      el.addEventListener("click", () => this._switchInstance(id));
      container.appendChild(el);
    };

    const mkDistAndInstanceTabs = (container, instances) => {
      mkTab(container, "__dist__", dt.tab_lbl || "", this._activeInstance === "__dist__");
      for (const inst of instances) {
        mkTab(container, inst.entry_id, inst.instance_name, this._activeInstance === inst.entry_id);
      }
    };

    // Eine einzelne laufende Instanz mit eingerichteter Schwester: nur Verteilung und Instanz.
    if (!single) mkTab(bar, "__overview__", this._t.ov?.btn || "", this._activeInstance === "__overview__");

    if (this._groups.length <= 1) {
      // Ein-Gruppen-Fall (Normalfall): flache Leiste, Verteilung als eigener Tab
      // direkt nach Übersicht — kein Gruppen-Wrapper nötig, es gibt nur eine Gruppe.
      mkDistAndInstanceTabs(bar, this._instances);
      return;
    }

    // Mehrere Gruppen: oberste Ebene zeigt nur Gruppen (kein eigener Inhalt),
    // die aktive Gruppe öffnet eine zweite Tab-Ebene [Verteilung | Instanzen...].
    for (const g of this._groups) {
      mkTab(bar, `__group__${g.key}`, `${dt.group_prefix || ""}: ${g.label}`, this._activeGroup === g.key);
    }
    if (this._activeGroup && subBar) {
      const g = this._activeGroupObj();
      if (g) mkDistAndInstanceTabs(subBar, g.instances);
    }
  }

  _switchInstance(id) {
    if (id.startsWith("__group__")) {
      this._activeGroup = id.slice("__group__".length);
      id = "__dist__"; // Gruppen-Tab selbst hat keinen Inhalt, springt direkt zur Verteilung
    } else if (id === "__overview__") {
      // Übersicht zeigt alle Gruppen gleichzeitig — kein einzelner Gruppen-Tab
      // bleibt aktiv.
      this._activeGroup = null;
    } else if (this._groups.length > 1 && id !== "__dist__") {
      // Direktsprung auf eine Instanz außerhalb des aktuellen Gruppen-Kontexts —
      // Gruppen-Tab passend nachziehen.
      const g = this._groupOf(id);
      if (g) this._activeGroup = g.key;
    }

    this._activeInstance = id;
    this._renderInstBar();

    const tabBar  = this.shadowRoot.getElementById("tabs");
    const c       = this.shadowRoot.getElementById("content");

    if (id === "__overview__") {
      this._setInstanceChrome(false);
      if (c) this._renderOverview(c);
      return;
    }

    if (id === "__dist__") {
      this._setInstanceChrome(false);
      if (c) { c.innerHTML = ""; this._renderVerteilung(c); }
      return;
    }

    this._setInstanceChrome(true);
    this._entryId   = id;
    this._cfg.reset();
    this._status    = null;
    this._activeTab = "status";
    // Aktiven Tab im Balken markieren.
    if (tabBar) tabBar.querySelectorAll(".tab").forEach(x => x.classList.toggle("active", x.dataset.id === "status"));
    this._loadConfig();
  }

  // Top-Card und Tab-Leiste ein- oder ausblenden; ausgeblendet auch die Speicherleiste.
  _setInstanceChrome(visible) {
    const topCard = this.shadowRoot.querySelector(".top-card");
    const tabBar  = this.shadowRoot.getElementById("tabs");
    const saveBar = this.shadowRoot.getElementById("save-bar");
    if (topCard) topCard.style.display = visible ? "" : "none";
    if (tabBar)  tabBar.style.display  = visible ? "" : "none";
    if (!visible && saveBar) saveBar.style.display = "none";
  }

  // Zustandsklassen der Übersichtskarte: inaktive Regelung und anliegender
  // Fehler, beide unabhängig von der Zonenfarbe im Kartenkopf.
  _ovStateClass(st) {
    return (st.regulation_enabled === false ? " ov-card-off" : "")
         + (st.last_error ? " ov-card-err" : "");
  }

  // Immer von der Verteilung getrennt (auch im Ein-Gruppen-Fall) — Instanzen
  // untereinander nach Netzgruppe sortiert, mit Gesamt-Karte je Gruppe mit
  // >1 Instanz. Gruppen-Kopfzeile (Label) nur ab 2 Gruppen sichtbar, sonst
  // eine einzige unbeschriftete Sektion.
  _renderOverview(c) {
    const ov = this._t.ov || {};
    const showGroupHdr = this._groups.length > 1;

    const groupsHtml = this._groups.map(g => {
      const showTotal = g.instances.length > 1;
      const row = (label, id, labelId) =>
        `<div class="ov-row"><span${labelId ? ` id="${labelId}"` : ""}>${label}</span><strong id="${id}"></strong></div>`;
      const cardsHtml = g.instances.map(inst => {
        const id = inst.entry_id;
        return `<div class="ov-card" id="ov-card-${id}" data-eid="${id}">
          <div class="ov-hdr" id="ov-hdr-${id}">
            <span id="ov-icon-${id}"></span> ${esc(inst.instance_name)}<span id="ov-err-${id}"></span>
          </div>
          <div class="ov-body">
            ${row(ov.soc || "", `ov-soc-${id}`)}
            ${row(ov.output || "", `ov-output-${id}`)}
            ${row(ov.grid || "", `ov-grid-${id}`)}
            ${row(ov.state || "", `ov-state-${id}`)}
          </div>
        </div>`;
      }).join("");

      const headerHtml = showGroupHdr ? `
        <div class="ov-group-hdr">
          <span>${ov.group_prefix || ""}: ${esc(g.label)}</span>
        </div>` : "";

      // Gesamtwerte in derselben Karten-/Zeilenform wie die Einzelgeräte.
      // Pro Gruppe sichtbar sobald sie >1 Instanz hat.
      const totalCardHtml = showTotal ? `<div class="ov-card ov-card-total">
          <div class="ov-hdr" style="background:#0891b2">${ov.total_output || ""}</div>
          <div class="ov-body">
            ${row("", `ov-total-soc-${g.key}`, `ov-total-soc-label-${g.key}`)}
            ${row(ov.output || "", `ov-total-output-${g.key}`)}
            ${row(ov.grid || "", `ov-total-grid-${g.key}`)}
            ${row(ov.dist_mode || "", `ov-total-mode-${g.key}`)}
          </div>
        </div>` : "";

      return `<div class="ov-group">${headerHtml}<div class="ov-grid">${totalCardHtml}${cardsHtml}</div></div>`;
    }).join("");

    c.innerHTML = groupsHtml;
    c.querySelectorAll(".ov-card:not(.ov-card-total)").forEach(card => {
      card.addEventListener("click", () => this._switchInstance(card.dataset.eid));
    });
    this._updateOverviewCards();
  }

  // Anzeigetexte der Übersicht als {id: text}: je Instanzkarte und je Gesamtkarte.
  _overviewTexts() {
    const ov = this._t.ov || {};
    const texts = {};
    for (const inst of this._instances) {
      const st = this._allStatuses[inst.entry_id] || {};
      const id = inst.entry_id;
      Object.assign(texts, {
        [`ov-icon-${id}`]:   (ZONE_STYLE[st.zone] ?? ZONE_STYLE[2]).icon,
        [`ov-err-${id}`]:    st.last_error ? " ⚠️" : "",
        [`ov-soc-${id}`]:    withUnit(st.soc, "%"),
        [`ov-output-${id}`]: withUnit(st.actual_power, "W"),
        [`ov-grid-${id}`]:   st.grid != null ? `${st.grid.toFixed(0)} W` : "—",
        [`ov-state-${id}`]:  this._es("operating_state", st.operating_state),
      });
    }
    for (const g of this._groups) {
      const t = this._groupTotals(g);
      Object.assign(texts, {
        [`ov-total-soc-label-${g.key}`]: `${ov.soc || ""}${t.socWeighted ? " ⌀" : ""}`,
        [`ov-total-soc-${g.key}`]:       t.socAvg != null ? `${t.socAvg.toFixed(0)} %` : "—",
        [`ov-total-output-${g.key}`]:    `${t.totalOutput.toFixed(0)} W`,
        [`ov-total-grid-${g.key}`]:      t.gridVal != null ? `${t.gridVal.toFixed(0)} W` : "—",
        [`ov-total-mode-${g.key}`]:      this._modeText(t),
      });
    }
    return texts;
  }

  // Texte aus `{id: text}` in die Elemente des Shadow-DOM schreiben; fehlende IDs werden übergangen.
  _applyTexts(texts) {
    for (const [id, text] of Object.entries(texts)) {
      const el = this.shadowRoot.getElementById(id);
      if (el) el.textContent = text;
    }
  }

  // Live-Werte der Übersicht setzen: Texte, Zonenfarbe im Kopf, Zustandsklassen und Fehler-Tooltip.
  _updateOverviewCards() {
    this._applyTexts(this._overviewTexts());
    for (const inst of this._instances) {
      const st = this._allStatuses[inst.entry_id] || {};
      const hdr = this.shadowRoot.getElementById(`ov-hdr-${inst.entry_id}`);
      if (hdr) hdr.style.background = (ZONE_STYLE[st.zone] ?? ZONE_STYLE[2]).color;
      const card = this.shadowRoot.getElementById(`ov-card-${inst.entry_id}`);
      if (card) {
        card.className = `ov-card${this._ovStateClass(st)}`;
        card.title     = st.last_error || "";
      }
    }
  }

  // ── Config / Status Laden ─────────────────────────────────────────────────

  async _loadConfig() {
    try {
      await this._forInstance(() => this._ws("get_config"), settings => {
        this._cfg.saved = settings;
        this._renderActiveTab();
      });
    } catch (e) { console.error("Solakon: config load failed", e); }
  }

  // `fn` abwarten; `apply(ergebnis)` nur, wenn die aktive Instanz noch dieselbe ist wie beim Start.
  // Gibt true zurück, wenn angewandt.
  async _forInstance(fn, apply) {
    const targetId = this._entryId;
    const result = await fn();
    if (this._entryId !== targetId) return false;
    apply?.(result);
    return true;
  }

  // true, wenn sich der Änderungszähler `rev` von `key` (Art `kind`: Settings oder Verteilung) seit dem letzten Abruf geändert hat.
  _revChanged(kind, key, rev) {
    const seen = ((this._revs ??= {})[kind] ??= {});
    const changed = key in seen && seen[key] !== rev;
    seen[key] = rev;
    return changed;
  }

  // Abfrage im Sekundentakt; eine neue beginnt erst, wenn die vorige fertig ist.
  async _loadStatus() {
    if (this._statusBusy) return;
    this._statusBusy = true;
    try {
      await this._loadStatusOnce();
    } finally {
      this._statusBusy = false;
    }
  }

  // Eine Statusabfrage für Übersicht, Verteilung oder die aktive Instanz.
  async _loadStatusOnce() {
    if (this._activeInstance === "__overview__") {
      for (const inst of this._instances) {
        try {
          this._allStatuses[inst.entry_id] = await this._hass.callWS(
            { type: `${DOMAIN}/get_status`, entry_id: inst.entry_id, language: this._locale }
          );
        } catch (_) {}
      }
      if (this._activeInstance !== "__overview__") return;
      const c = this.shadowRoot.getElementById("content");
      if (c) {
        if (c.querySelector(".ov-grid")) this._updateOverviewCards();
        else this._renderOverview(c);
      }
      return;
    }
    if (this._activeInstance === "__dist__") {
      const g = this._activeGroupObj() ?? this._groups[0];
      const inst = g?.instances[0];
      if (!inst) return;
      try {
        const status = await this._hass.callWS({ type: `${DOMAIN}/get_status`, entry_id: inst.entry_id });
        if (this._revChanged("dist", g.key, status.dist_rev) && !this._distBuf(g.key).isDirty) {
          await this._loadDistConfig(g.key);
          this._rerenderDist();
        }
      } catch (_) { /* ignore polling errors */ }
      return;
    }
    try {
      await this._forInstance(() => this._ws("get_status", { language: this._locale }), status => {
        this._status = status;
        // Regelung serverseitig umgeschaltet (Fall ZE, Schalter-Entität) oder Settings von außen
        // geändert (number-Entität) und keine ungespeicherte Eingabe: Settings neu laden.
        const revChanged = this._revChanged("settings", this._entryId, status.settings_rev);
        if (status.regulation_enabled !== this._cfg.saved.regulation_enabled
            || (revChanged && !this._cfg.isDirty)) this._loadConfig();
        const g = this._groupOf(this._entryId);
        if (g && this._revChanged("dist", g.key, status.dist_rev) && !this._distBuf(g.key).isDirty) this._loadDistConfig(g.key);
        this._updateStatusView();
        this._updateRegBanner();
      });
    } catch (e) { /* ignore polling errors */ }
  }

  // ── Build ─────────────────────────────────────────────────────────────────

  _build() {
    const tc  = this._t.top_card   || {};
    const sb  = this._t.save_bar   || {};
    const reg = this._t.regulation || {};

    const prioRows = (tc.prio_rows || []).map(([p, m, b]) =>
      `<tr><td>${p}</td><td>${m}</td><td>${b}</td></tr>`
    ).join("");

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
          color: var(--primary-text-color, #333);
          background-color: var(--primary-background-color, #fafafa);
        }
        .wrap { max-width: 940px; margin: 0 auto; padding: 16px; }
        .texts-missing {
          background: #b91c1c; color: #fff; border-radius: 6px;
          padding: 10px 12px; margin-bottom: 12px; font-size: 13px;
        }

        /* ── App bar ─────────────────────────────────────────────────────── */
        .app-bar {
          position: sticky; top: 0; z-index: 20;
          background: var(--app-header-background-color, var(--primary-color, #03a9f4));
          color: var(--app-header-text-color, #fff);
          display: flex; align-items: center; height: 56px; padding: 0 4px;
        }
        .menu-btn { background: none; border: none; color: inherit; cursor: pointer; padding: 10px 12px; border-radius: 50%; font-size: 1.4em; line-height: 1; display: flex; align-items: center; }
        .menu-btn:hover { background: rgba(255,255,255,0.12); }
        .app-bar-title { font-size: 1.05em; font-weight: 500; flex: 1; padding-left: 4px; }

        /* ── Instanz-Leiste (Multi-Instance) ─────────────────────────────── */
        .inst-bar { display: flex; flex-wrap: wrap; gap: 4px; padding: 8px 16px 0;
          background: var(--secondary-background-color, #f0f0f0);
          border-bottom: 1px solid var(--divider-color, #ddd); }
        .inst-bar:empty { display: none; }
        .inst-tab { padding: 7px 13px; border-radius: 8px 8px 0 0; cursor: pointer;
          background: var(--card-background-color, #fff);
          border: 1px solid var(--divider-color, #ddd);
          border-bottom: 2px solid var(--card-background-color, #fff);
          font-size: .82em; white-space: nowrap; position: relative; bottom: -1px;
          transition: background .15s; }
        .inst-tab:hover:not(.active) { background: var(--secondary-background-color, #f5f5f5); }
        .inst-tab.active { background: var(--primary-color, #03a9f4); color: #fff;
          border-color: var(--primary-color, #03a9f4);
          border-bottom-color: var(--primary-color, #03a9f4); font-weight: 600; }

        /* ── Übersichts-Karten ───────────────────────────────────────────── */
        .ov-group { margin-bottom: 16px; }
        .ov-group:last-child { margin-bottom: 0; }
        .ov-group-hdr { display: flex; flex-wrap: wrap; gap: 6px; padding: 6px 2px; font-size: .85em; font-weight: 600; color: var(--secondary-text-color, #666); }
        .ov-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
        .ov-card { border: 1px solid var(--divider-color, #ddd); border-radius: 10px;
          overflow: hidden; cursor: pointer; transition: box-shadow .15s; }
        .ov-card:hover { box-shadow: 0 2px 10px rgba(0,0,0,.12); }
        .ov-card-off { opacity: .55; }
        .ov-card-off .ov-hdr { filter: grayscale(1); }
        .ov-card-err { border-color: #dc2626; box-shadow: 0 0 0 1px #dc2626; }
        .ov-card-err:hover { box-shadow: 0 0 0 1px #dc2626, 0 2px 10px rgba(0,0,0,.12); }
        .ov-card-total { cursor: default; }
        .ov-card-total:hover { box-shadow: none; }
        .ov-hdr  { padding: 10px 14px; color: #fff; font-weight: 600; font-size: .92em; }
        .ov-body { padding: 10px 14px; background: var(--card-background-color, #fff);
          display: flex; flex-direction: column; gap: 6px; }
        .ov-row  { display: flex; justify-content: space-between; font-size: .85em; }
        .ov-row span   { color: var(--secondary-text-color, #666); }
        .ov-row strong { color: var(--primary-text-color, #333); }

        /* ── Top card ────────────────────────────────────────────────────── */
        .top-card { border: 1px solid var(--divider-color, #ddd); border-radius: 10px; overflow: hidden; margin-bottom: 14px; }
        .top-card-hdr { background: var(--primary-color, #03a9f4); color: #fff; padding: 12px 16px; font-size: 1.1em; font-weight: 600; display: flex; align-items: center; gap: 8px; }
        .top-card-body { padding: 12px 16px; background: var(--card-background-color, #fff); display: flex; flex-direction: column; gap: 10px; }

        /* ── Regulation bar ──────────────────────────────────────────────── */
        .reg-bar { display: flex; align-items: center; gap: 12px; padding: 10px 14px; border-radius: 8px; cursor: pointer; user-select: none; }
        .reg-bar.on  { background: #16a34a22; border: 1px solid #16a34a; }
        .reg-bar.off { background: #dc262622; border: 1px solid #dc2626; }
        .reg-dot { width: 12px; height: 12px; border-radius: 50%; flex-shrink: 0; }
        .reg-bar.on  .reg-dot { background: #16a34a; }
        .reg-bar.off .reg-dot { background: #dc2626; }

        /* ── Global info accordion ───────────────────────────────────────── */
        .global-info { border: 1px solid var(--divider-color, #ddd); border-radius: 8px; overflow: hidden; }
        .global-info summary, .info-details summary { padding: 9px 14px; cursor: pointer; font-weight: 600; font-size: .88em; background: var(--secondary-background-color, #f5f5f5); color: var(--primary-color, #03a9f4); list-style: none; display: flex; align-items: center; gap: 8px; user-select: none; }
        .global-info summary::-webkit-details-marker, .info-details summary::-webkit-details-marker { display: none; }
        .global-info summary::before, .info-details summary::before { content: "▶"; font-size: .7em; transition: transform .2s; }
        .global-info[open] summary::before, .info-details[open] summary::before { transform: rotate(90deg); }
        .global-info .global-body { padding: 12px 14px; font-size: .83em; line-height: 1.7; color: var(--secondary-text-color, #555); border-top: 1px solid var(--divider-color, #ddd); display: flex; flex-direction: column; gap: 8px; }
        .global-info .global-body strong { color: var(--primary-text-color, #333); }
        .prio-table { width: 100%; border-collapse: collapse; font-size: .82em; margin-top: 4px; }
        .prio-table th { background: var(--secondary-background-color, #f0f0f0); padding: 5px 8px; text-align: left; font-weight: 600; border-bottom: 1px solid var(--divider-color, #ddd); }
        .prio-table td { padding: 4px 8px; border-bottom: 1px solid var(--divider-color, #eee); }
        .prio-table tr:last-child td { border-bottom: none; }

        /* ── Tab panel ───────────────────────────────────────────────────── */
        .tab-panel { border: 1px solid var(--divider-color, #ddd); border-radius: 10px; overflow: hidden; margin-bottom: 14px; }
        .tab-bar { background: var(--secondary-background-color, #f0f0f0); border-bottom: 2px solid var(--divider-color, #ddd); display: flex; flex-wrap: nowrap; overflow-x: auto; scrollbar-gutter: stable; padding: 8px 8px 0; gap: 2px; scrollbar-width: thin; scrollbar-color: var(--divider-color, #bbb) transparent; }
        .tab-bar::-webkit-scrollbar { height: 7px; }
        .tab-bar::-webkit-scrollbar-track { background: transparent; }
        .tab-bar::-webkit-scrollbar-thumb { background: var(--divider-color, #bbb); border-radius: 4px; }
        .tab { padding: 7px 11px; border-radius: 8px 8px 0 0; cursor: pointer; background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-bottom: 2px solid var(--card-background-color, #fff); font-size: .82em; white-space: nowrap; position: relative; bottom: -2px; transition: background .15s; }
        .tab:hover:not(.active) { background: var(--secondary-background-color, #f5f5f5); }
        .tab.active { background: var(--primary-color, #03a9f4); color: #fff; border-color: var(--primary-color, #03a9f4); border-bottom-color: var(--primary-color, #03a9f4); font-weight: 600; }
        .tab-content { background: var(--card-background-color, #fff); padding: 16px; min-height: 200px; }

        /* ── Info accordion (inside tab) ─────────────────────────────────── */
        .info-details { margin-bottom: 14px; border: 1px solid var(--divider-color, #ddd); border-radius: 8px; overflow: hidden; }
        .info-details .info-body { padding: 11px 14px; font-size: .83em; line-height: 1.65; color: var(--secondary-text-color, #555); white-space: pre-wrap; border-top: 1px solid var(--divider-color, #ddd); }

        /* ── Column grid layout ──────────────────────────────────────────── */
        .col-grid { display: grid; gap: 12px; }
        .col-grid.cols-1 { grid-template-columns: 1fr; }
        .col-grid.cols-2 { grid-template-columns: repeat(2, 1fr); }
        .col-grid.cols-3 { grid-template-columns: repeat(3, 1fr); }
        @media (max-width: 700px) { .col-grid.cols-2, .col-grid.cols-3 { grid-template-columns: 1fr; } }
        .col-grid.disabled { opacity: .45; pointer-events: none; }
        .col-card { border: 1px solid var(--divider-color, #ddd); border-radius: 10px; overflow: hidden; }
        .col-card.top-item { margin-bottom: 12px; }
        .col-header { padding: 8px 14px; color: #fff; font-weight: 600; font-size: .88em; }
        .col-body { padding: 12px 14px; background: var(--card-background-color, #fff); display: flex; flex-direction: column; gap: 10px; }

        /* ── Fields ──────────────────────────────────────────────────────── */
        .field { display: flex; flex-direction: column; gap: 4px; }
        .field.dimmed, .stat.dimmed { opacity: .45; }
        .field.dimmed { pointer-events: none; }
        .field label { display: flex; align-items: center; gap: 8px; font-size: .9em; font-weight: 500; cursor: pointer; }
        .field input[type="number"], .field input[type="text"] { padding: 6px 10px; border: 1px solid var(--divider-color, #ddd); border-radius: 6px; background: var(--secondary-background-color, #f5f5f5); color: var(--primary-text-color, #333); font-size: .9em; width: 100%; box-sizing: border-box; }
        .field input[type="checkbox"] { width: 16px; height: 16px; cursor: pointer; accent-color: var(--primary-color, #03a9f4); }
        .entity-row { display: flex; align-items: center; gap: 6px; }
        .entity-row input { flex: 1; min-width: 0; }
        .entity-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; background: #6b7280; }
        .entity-dot.ok   { background: #16a34a; }
        .entity-dot.warn { background: #f59e0b; }
        .entity-dot.err  { background: #dc2626; }
        .desc { font-size: .78em; color: var(--secondary-text-color, #888); line-height: 1.5; }
        .field-note .desc { font-style: italic; }

        /* ── Status tab ──────────────────────────────────────────────────── */
        .zone-banner { padding: 12px; border-radius: 8px; color: #fff; font-weight: 600; font-size: 1.1em; margin-bottom: 12px; text-align: center; }
        .stat-col-grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
        .stat-col-card { border: 1px solid var(--divider-color, #ddd); border-radius: 10px; overflow: hidden; }
        .stat-col-header { padding: 8px 14px; color: #fff; font-weight: 600; font-size: .88em; }
        .stat-col-body { padding: 12px 14px; background: var(--card-background-color, #fff); display: flex; flex-direction: column; gap: 8px; }
        .stat-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
        .stat { padding: 7px 10px; border-radius: 6px; background: var(--secondary-background-color, #f0f0f0); }
        .stat .val { font-size: 1.15em; font-weight: 600; }
        .stat .lbl { font-size: .76em; color: var(--secondary-text-color, #888); margin-top: 2px; }
        .stat-full { padding: 7px 10px; border-radius: 6px; background: var(--secondary-background-color, #f0f0f0); }
        .stat-full .val { font-size: 1.15em; font-weight: 600; }
        .stat-full .lbl { font-size: .76em; color: var(--secondary-text-color, #888); margin-top: 2px; }
        .stat-full .lbl-src { font-size: .76em; color: var(--secondary-text-color, #888); margin-top: 1px; font-style: italic; }
        .offset-src-tag { display: inline-block; padding: 2px 7px; border-radius: 10px; font-size: .75em; font-style: normal; margin-right: 4px; font-weight: 500; }
        .offset-src-tag.active   { background: #16a34a22; color: #16a34a; }
        .offset-src-tag.inactive { background: #6b728022; color: #6b7280; }

        /* ── Flags ───────────────────────────────────────────────────────── */
        .flag-row { display: flex; flex-wrap: wrap; gap: 5px; }
        .flag { padding: 3px 9px; border-radius: 12px; font-size: .8em; font-weight: 500; }
        .flag.on  { background: #16a34a22; color: #16a34a; }
        .flag.off { background: #6b728022; color: #6b7280; }

        /* ── Mode labels ─────────────────────────────────────────────────── */
        .mode-lbl { color: var(--secondary-text-color, #888); margin-bottom: 2px; font-size: .85em; }
        .mode-val { font-size: .88em; color: var(--primary-text-color, #333); }
        .mode-err { font-size: .88em; color: #dc2626; }

        /* ── Buttons ─────────────────────────────────────────────────────── */
        .btn { padding: 8px 18px; border: none; border-radius: 6px; cursor: pointer; font-size: .9em; font-weight: 500; }
        .btn-secondary { background: var(--secondary-background-color, #eee); color: var(--primary-text-color, #333); }

        /* ── Save bar ────────────────────────────────────────────────────── */
        .save-bar { display: none; position: sticky; bottom: 0; background: var(--primary-color, #03a9f4); color: #fff; padding: 10px 16px; border-radius: 8px; margin-top: 12px; align-items: center; justify-content: space-between; z-index: 10; }
        .save-bar button { background: #fff; color: var(--primary-color, #03a9f4); border: none; padding: 6px 16px; border-radius: 6px; cursor: pointer; font-weight: 600; }
        #toast { display: none; position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%); padding: 10px 24px; border-radius: 8px; color: #fff; z-index: 999; font-size: .9em; }
      </style>

      <div class="app-bar">
        <button class="menu-btn" id="menu-btn">☰</button>
        <span class="app-bar-title">Solakon ONE</span>
      </div>
      <div id="inst-bar" class="inst-bar"></div>
      <div id="group-sub-bar" class="inst-bar"></div>
      <div class="wrap">
${this._textsMissing ? `
        <div class="texts-missing">
          Panel texts could not be loaded (/${DOMAIN}/panel.en.json). Labels stay empty
          until the file is reachable again.
        </div>` : ""}

        <div class="top-card">
          <div class="top-card-hdr">${tc.title || ""}</div>
          <div class="top-card-body">
            <div class="reg-bar off" id="reg-bar">
              <div class="reg-dot"></div>
              <span id="reg-text">${reg.inactive || ""}</span>
            </div>
            <details class="global-info">
              <summary>${tc.info_summary || ""}</summary>
              <div class="global-body">
                <p>${tc.p1 || ""}</p>
                <p>${tc.p2 || ""}</p>
                <p>${tc.p3 || ""}</p>
                <p><strong>${tc.prio_heading || ""}</strong></p>
                <table class="prio-table">
                  <tr>
                    <th>${tc.prio_priority || ""}</th>
                    <th>${tc.prio_module   || ""}</th>
                    <th>${tc.prio_blocks   || ""}</th>
                  </tr>
                  ${prioRows}
                </table>
                <p style="margin-top:4px">${tc.prio_note || ""}</p>
              </div>
            </details>
          </div>
        </div>

        <div class="tab-panel">
          <div class="tab-bar" id="tabs"></div>
          <div class="tab-content" id="content"></div>
        </div>

        ${this._saveBarHtml("save-bar", sb, "_saveSettings", false)}
      </div>
      <div id="toast"></div>
    `;

    this.shadowRoot.getElementById("reg-bar").addEventListener("click", () => this._toggleRegulation());
    this.shadowRoot.getElementById("menu-btn").addEventListener("click", () => {
      this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
    });

    const tabWrap = this.shadowRoot.getElementById("tabs");
    for (const t of TABS) {
      const el = document.createElement("div");
      el.className = "tab" + (t.id === this._activeTab ? " active" : "");
      el.textContent = `${TAB_ICONS[t.id] || ""} ${this._t.tabs?.[t.id] || t.id}`;
      el.dataset.id = t.id;
      el.addEventListener("click", () => {
        this._activeTab = t.id;
        tabWrap.querySelectorAll(".tab").forEach(x => x.classList.toggle("active", x.dataset.id === t.id));
        this._renderActiveTab();
      });
      tabWrap.appendChild(el);
    }
  }

  // ── Tab rendering ─────────────────────────────────────────────────────────

  _renderActiveTab() {
    // Rendert nur den Instanz-Tab-Inhalt — bei aktiver Übersicht/Verteilung kein Effekt.
    if (this._activeInstance === "__overview__" || this._activeInstance === "__dist__") return;

    const c = this.shadowRoot.getElementById("content");

    if (this._activeTab === "status") {
      this._renderStatus(c);
      this._updateStatusView();
      this._updateSaveBar();
      return;
    }

    if (this._activeTab === "debug") {
      this._renderDebug();
      this._updateStatusView();
      this._updateSaveBar();
      return;
    }

    c.innerHTML = "";

    const doc = this._t.tab_docs?.[this._activeTab];
    if (doc) {
      const details = document.createElement("details");
      details.className = "info-details";
      details.innerHTML = `<summary>ℹ️ ${doc.summary}</summary><div class="info-body">${doc.text}</div>`;
      c.appendChild(details);
    }

    const layout = TAB_LAYOUT[this._activeTab];
    if (layout) this._renderLayout(c, layout);
    this._updateSaveBar();
  }

  _renderLayout(container, layout) {
    const enabledKey = layout.enabledKey || null;

    if (layout.top?.length) {
      const topCard = this._cardEl("#475569", this._t.general_section || "", { extraClass: "top-item" });
      for (const f of layout.top) topCard.lastChild.appendChild(this._makeField(f));
      container.appendChild(topCard);
    }

    if (!layout.cols?.length) return;

    const colGrid = document.createElement("div");
    colGrid.className = `col-grid cols-${Math.min(layout.cols.length, 3)}`;
    colGrid.id = "col-grid-main";
    if (enabledKey && !this._cfg.get(enabledKey)) colGrid.classList.add("disabled");

    for (const col of layout.cols) {
      const introDesc = col.descKey ? this._t.col_descs?.[col.descKey] : "";
      const card = this._cardEl(col.color, `${col.icon} ${this._t.col_titles?.[col.tk] || col.tk}`, {
        body: introDesc ? `<div class="desc" style="margin-bottom:8px">${introDesc}</div>` : "",
      });
      for (const f of col.fields) card.lastChild.appendChild(this._makeField(f));
      colGrid.appendChild(card);
    }

    container.appendChild(colGrid);

    for (const dimIf of new Set(layout.cols.flatMap(c => c.fields.map(f => f.dimIf).filter(Boolean)))) {
      const [key, active] = dimRule(dimIf);
      container.querySelector(`[data-key="${key}"]`)?.addEventListener("change", (e) => {
        const value = e.target.type === "checkbox" ? e.target.checked : e.target.value;
        container.querySelectorAll(`[data-dim-if="${dimIf}"]`).forEach(el => el.classList.toggle("dimmed", !active(value)));
      });
    }

    if (enabledKey) {
      const masterCb = container.querySelector(`input[data-key="${enabledKey}"]`);
      if (masterCb) {
        masterCb.addEventListener("change", (e) => {
          container.querySelector("#col-grid-main")?.classList.toggle("disabled", !e.target.checked);
        });
      }
    }
  }

  // Quelle der Settings-Felder für `_makeField`: Puffer, Schema und Texte unter `fields`.
  _settingsSource() {
    return {
      get: k => this._cfg.get(k),
      set: (k, v) => { this._cfg.set(k, v); this._updateSaveBar(); },
      discard: k => { this._cfg.discard(k); this._updateSaveBar(); },
      schema: this._schema.settings,
      label: f => this._fl(f.k),
      desc: f => this._fd(f.k),
      placeholder: () => "sensor.xxx",
      choice: (c, f) => this._t.fields?.[f.k]?.c?.[c] || c,
      attr: f => f.t === "bool" || f.t === "enum" ? `data-key="${f.k}"` : "",
    };
  }

  // Quelle der Verteilungsfelder für `_makeField`: Puffer der Netzgruppe, Schema und Texte unter `dist`.
  _distSource() {
    const dt = this._t.dist || {};
    return {
      get: k => this._distVal(k),
      set: (k, v) => this._setDistVal(k, v),
      discard: k => { this._distBuf().discard(k); this._rerenderDist(); },
      schema: this._schema.distribution,
      label: f => f.label ?? (dt[`${f.lk}_lbl`] || f.k),
      desc: f => f.label != null ? null : (dt[`${f.lk}_desc`] || "").replace(/\n/g, "<br>"),
      placeholder: f => dt[`${f.lk}_ph`] || "",
      choice: c => dt[`mode_${c}`] || c,
      attr: f => f.inst ? `data-dist-inst="${f.inst}" data-dist-key="${f.field}"` : `data-dist-key="${f.k}"`,
    };
  }

  // Feld des Layouts; `src` liefert Wert, Speichern, Schema und Texte (Standard: Settings).
  _makeField(f, src = this._settingsSource()) {
    const cur = src.get(f.k);
    let div = document.createElement("div");
    div.className = "field";
    const label = src.label(f);
    const desc  = src.desc(f);
    const field = src.schema?.[f.k];

    if (f.t === "bool") {
      div.innerHTML = `<label class="toggle"><input type="checkbox" ${src.attr(f)} ${cur ? "checked" : ""}/> ${label}</label><div class="desc">${desc}</div>`;
      div.querySelector("input").addEventListener("change", (e) => src.set(f.k, e.target.checked));
    } else if (f.t === "num") {
      div = this._htmlEl(this._fieldHtml(label, desc,
        `<input type="number" ${src.attr(f)} ${this._numAttrs(field)} value="${cur ?? field?.default}"/>`));
      div.querySelector("input").addEventListener("change", (e) => {
        // Leeres Feld: Änderung verwerfen, gespeicherten Wert wieder anzeigen.
        if (e.target.value.trim() === "") {
          src.discard(f.k);
          e.target.value = src.get(f.k) ?? field?.default;
          return;
        }
        src.set(f.k, parseFloat(e.target.value));
      });
    } else if (f.t === "enum") {
      div = this._htmlEl(this._fieldHtml(label, desc,
        `<select ${src.attr(f)}>${(field?.choices || []).map(c =>
          `<option value="${c}"${cur === c ? " selected" : ""}>${src.choice(c, f)}</option>`).join("")}</select>`));
      div.querySelector("select").addEventListener("change", (e) => src.set(f.k, e.target.value));
    } else if (f.t === "entity") {
      const eid = `ep_${f.k}`;
      div = this._htmlEl(this._fieldHtml(label, desc,
        this._entityRowHtml(cur || "", `${src.attr(f)} list="${eid}_list" placeholder="${src.placeholder(f)}"`)
        + `<datalist id="${eid}_list"></datalist>`));
      const inp = div.querySelector("input");
      const dot = div.querySelector(".entity-dot");
      const dl  = div.querySelector("datalist");
      if (this._hass?.states) {
        const domains = this._schema.numeric_domains || [];
        Object.keys(this._hass.states).filter(e => domains.includes(e.split(".")[0])).sort().forEach(e => {
          const opt = document.createElement("option");
          opt.value = e;
          const name = this._hass.states[e]?.attributes?.friendly_name || "";
          if (name) opt.label = name;
          dl.appendChild(opt);
        });
      }
      this._bindEntityDot(inp, dot);
      inp.addEventListener("change", () => src.set(f.k, inp.value));
    } else if (f.t === "note") {
      div.className = "field field-note";
      div.innerHTML = `<div class="desc">${desc}</div>`;
    }
    if (f.dimIf) {
      const [key, active] = dimRule(f.dimIf);
      div.dataset.dimIf = f.dimIf;
      div.classList.toggle("dimmed", !active(src.get(key)));
    }
    return div;
  }

  // Erstes Element aus einem HTML-String.
  _htmlEl(html) {
    const tpl = document.createElement("template");
    tpl.innerHTML = html.trim();
    return tpl.content.firstElementChild;
  }

  // Karte mit farbigem Kopf; `kind` wählt die Klassen `<kind>-card/-header/-body`, `body` ist HTML.
  _cardEl(color, title, { body = "", extraClass = "", kind = "col", style = "" } = {}) {
    const card = document.createElement("div");
    card.className = extraClass ? `${kind}-card ${extraClass}` : `${kind}-card`;
    if (style) card.setAttribute("style", style);
    const hdr = document.createElement("div");
    hdr.className = `${kind}-header`;
    hdr.style.background = color;
    hdr.textContent = title;
    const bodyEl = document.createElement("div");
    bodyEl.className = `${kind}-body`;
    bodyEl.innerHTML = body;
    card.append(hdr, bodyEl);
    return card;
  }

  // Karte als HTML-String, für Aufrufer, die Markup zusammensetzen.
  _cardHtml(color, title, body, opts = {}) {
    return this._cardEl(color, title, { ...opts, body }).outerHTML;
  }

  // Feld „Label, Beschreibung, Eingabe“; `desc` null lässt die Beschreibung weg.
  _fieldHtml(label, desc, controlHtml) {
    const descHtml = desc == null ? "" : `<div class="desc">${desc}</div>`;
    return `<div class="field"><label>${label}</label>${descHtml}${controlHtml}</div>`;
  }

  // Entity-Eingabe mit Status-Dot; `attrs` sind zusätzliche Attribute des Eingabefelds.
  _entityRowHtml(value, attrs = "") {
    return `<div class="entity-row">
      <input type="text" ${attrs} value="${esc(value)}" style="width:100%;box-sizing:border-box"/>
      <span class="entity-dot ${this._entityDotClass(value)}"></span>
    </div>`;
  }

  // Status-Dot bei jeder Eingabe neu bewerten.
  _bindEntityDot(input, dot) {
    input.addEventListener("input", () => {
      dot.className = `entity-dot ${this._entityDotClass(input.value)}`;
    });
  }

  // ── Status tab ────────────────────────────────────────────────────────────

  _renderStatus(c) {
    const s = this._t.status || {};
    c.innerHTML = `
      <div class="zone-banner" id="zone-banner">${s.loading || ""}</div>
      <div class="stat-col-grid">

        ${this._cardHtml("#0891b2", s.measurements_hdr || "", `
            <div class="stat-row">
              <div class="stat"><div class="val" id="st-grid">—</div><div class="lbl">${s.grid_lbl   || ""}</div></div>
              <div class="stat"><div class="val" id="st-soc">—</div> <div class="lbl">${s.soc_lbl    || ""}</div></div>
            </div>
            <div class="stat-row">
              <div class="stat"><div class="val" id="st-actual">—</div><div class="lbl">${s.output_lbl || ""}</div></div>
              <div class="stat"><div class="val" id="st-solar">—</div> <div class="lbl">${s.solar_lbl  || ""}</div></div>
            </div>`, { kind: "stat-col" })}

        ${this._cardHtml("#7c3aed", s.ctrl_hdr || "", `
            <div class="stat-row">
              <div class="stat"><div class="val" id="st-stddev-raw">—</div><div class="lbl">${s.stddev_raw_lbl || ""}</div></div>
              <div class="stat"><div class="val" id="st-stddev">—</div><div class="lbl">${s.stddev_lbl   || ""}</div></div>
            </div>
            <div class="stat-row">
              <div class="stat"><div class="val" id="st-alloc">—</div><div class="lbl">${s.alloc_lbl || ""}</div></div>
              <div class="stat"><div class="val" id="st-int">—</div>   <div class="lbl">${this._en("integral")}</div></div>
            </div>
            <div class="stat-full">
              <div class="val" id="st-offset-val">—</div>
              <div class="lbl" id="st-offset-lbl">${s.offset_lbl || ""}</div>
              <div class="lbl-src" id="st-offset-src">—</div>
            </div>
            <div class="stat-row">
              <div class="stat"><div class="val" id="st-elapsed">—</div>     <div class="lbl">${s.elapsed_lbl      || ""}</div></div>
              <div class="stat"><div class="val" id="st-mode-elapsed">—</div><div class="lbl">${s.mode_elapsed_lbl || ""}</div></div>
            </div>`, { kind: "stat-col" })}

        ${this._cardHtml("#b45309", s.modules_hdr || "", `
            <div>
              <div class="mode-lbl">${s.active_modules_lbl || ""}</div>
              <div class="flag-row" id="st-flags"></div>
            </div>
            <div id="st-target-cell">${this._modeCellHtml(s.target_lbl || "", "st-target")}</div>
            ${this._modeCellHtml(this._en("active_fall"), "st-active-fall")}
            ${this._modeCellHtml(this._en("mode_label"), "st-mode")}
            ${this._modeCellHtml(this._en("last_action"), "st-action")}
            ${this._modeCellHtml(s.error_lbl || "", "st-error", "mode-err")}`, { kind: "stat-col" })}

      </div>
    `;
  }

  // Beschriftete Statuszelle mit Platzhalter „—“ im Wertfeld `id`.
  _modeCellHtml(label, id, valueClass = "mode-val") {
    return `<div>
              <div class="mode-lbl">${label}</div>
              <div class="${valueClass}" id="${id}">—</div>
            </div>`;
  }

  _fmt_elapsed(ts) {
    if (!ts) return "—";
    const el = Math.round(Date.now() / 1000 - ts);
    if (el < 0)    return "—";
    if (el < 60)   return `${el} s`;
    if (el < 3600) return `${Math.floor(el / 60)} min ${el % 60} s`;
    return `${Math.floor(el / 3600)} h ${Math.floor((el % 3600) / 60)} min`;
  }

  // Anzeigetexte von Status-Tab und Debug-Zonenzustand als {id: text}.
  _statusTexts(st) {
    const s = this._t.status || {};
    const d = this._t.debug || {};
    const offsetZoneKey = { ac: "offset_zone_ac", z1: "offset_zone_1", z1_night: "offset_zone_1_night" }[st.offset_zone] || "offset_zone_2";
    const offsetStatic  = st.offset_static ?? "—";
    const phase = this._es("operating_state", st.operating_state);
    return {
      "st-target":       st.operating_state === "target_charging"
                           ? `${phase} (${withUnit(st.soc, "%")} / ${withUnit(this._cfg.saved.target_soc, "%")})` : phase,
      "st-active-fall":  this._es("active_fall", st.active_fall?.toLowerCase()),
      "st-grid":         st.grid != null ? `${st.grid.toFixed(0)} W` : "—",
      "st-actual":       withUnit(st.actual_power, "W"),
      "st-solar":        withUnit(st.solar, "W"),
      "st-soc":          withUnit(st.soc, "%"),
      "st-int":          this._cfg.saved.pi_enabled !== false ? `${(st.integral ?? 0).toFixed(2)}` : "—",
      "st-stddev":       `${(st.stddev ?? 0).toFixed(1)} W`,
      "st-stddev-raw":   `${(st.stddev_raw ?? 0).toFixed(1)} W`,
      // Ohne Zuteilung: „Einzel“ nur, wenn die Netzgruppe höchstens eine geladene Instanz hat;
      // sonst steht die Instanz außerhalb des Entlade-Pools.
      "st-alloc":        st.allocated_power != null ? `${st.allocated_power} W`
                           : (this._groupOf(this._activeInstance)?.instances.length ?? 1) <= 1 ? (s.alloc_single || "—") : "—",
      "st-elapsed":      this._fmt_elapsed(st.last_output_ts),
      "st-mode-elapsed": this._fmt_elapsed(st.mode_label_ts),
      // In Panelsprache aus dem Schlüssel; der unbekannte Modus trägt den Rohwert nur im Backend-Text.
      "st-mode":         st.mode_key && st.mode_key !== "unknown"
                           ? this._es("mode_label", st.mode_key) : (st.mode_label || "—"),
      "st-action":       st.last_action || "—",
      "st-error":        st.last_error  || (s.no_error || "—"),
      "st-offset-val":   `${st.offset_dynamic ? (st.offset_value ?? 0).toFixed(0) : offsetStatic} W`,
      "st-offset-lbl":   `${s.offset_lbl || ""} — ${s[offsetZoneKey] || offsetZoneKey}`,
      "dbg-zone-state":  st.cycle_active ? (d.zone1_state || "") : (d.zone2_state || ""),
    };
  }

  // Status-Tab und Debug-Zonenzustand aus `this._status` setzen; ohne Status unverändert.
  _updateStatusView() {
    const st = this._status;
    if (!st) return;
    const s  = this._t.status || {};

    const zs    = ZONE_STYLE[st.zone] || ZONE_STYLE[2];
    // Kurzform für den Panel-Kopf, eigener Text neben der Langform zone_label.
    const zLabel = this._t.zone_cfg?.[st.zone] ?? `Zone ${st.zone}`;
    const b = this.shadowRoot.getElementById("zone-banner");
    if (b) { b.textContent = `${zs.icon} ${zLabel}`; b.style.background = zs.color; }

    const piOn = this._cfg.saved.pi_enabled !== false;
    this.shadowRoot.getElementById("st-int")?.parentElement.classList.toggle("dimmed", !piOn);
    this.shadowRoot.getElementById("st-stddev")?.parentElement.classList.toggle("dimmed", !(this._cfg.saved.stddev_trim_count > 0));

    const fl = this.shadowRoot.getElementById("st-flags");
    // Ein Chip für die Lade-Session: Name der Art, ohne Session der Ruhetext.
    const sessionText = { ac_charge: s.flag_ac, tariff_charge: s.flag_tariff, grid_charge: s.flag_grid_charge };
    if (fl) fl.innerHTML = [
      [s.flag_pi          || "",         piOn],
      [s.flag_cycle       || "",         st.cycle_active],
      [s.flag_surplus     || "",        st.surplus_active],
      [s.flag_pv_only     || "",        !!this._cfg.saved.pv_only_enabled],
      [sessionText[st.charge_session] ?? s.flag_charge ?? "", (st.charge_session ?? "none") !== "none"],
      [s.flag_night       || "",          st.is_night],
      [s.flag_pv_tariff   || "",      st.forecast_tariff_suppressed],
      [s.flag_pv_surplus  || "",     st.forecast_surplus_forced],
      [s.flag_exit_lock   || "",      st.forecast_exit_lock],
      [s.flag_zone1_forced || "",     st.forecast_zone1_forced],
    ].map(([n, v]) => `<span class="flag ${v ? "on" : "off"}">${v ? "●" : "○"} ${n}</span>`).join("");

    this._applyTexts(this._statusTexts(st));
    const targetCell = this.shadowRoot.getElementById("st-target-cell");
    if (targetCell) targetCell.style.display = this._cfg.saved.target_charge_enabled ? "" : "none";
    const srcEl = this.shadowRoot.getElementById("st-offset-src");
    const staticLbl = `${s.static_tag || ""}: ${st.offset_static ?? "—"} W`;
    if (srcEl) srcEl.innerHTML = st.offset_dynamic
      ? `<span class="offset-src-tag active">${s.dyn_tag || ""}</span><span class="offset-src-tag inactive">${staticLbl}</span>`
      : `<span class="offset-src-tag inactive">${s.dyn_inactive || ""}</span><span class="offset-src-tag active">${staticLbl}</span>`;
  }

  // ── Debug tab ─────────────────────────────────────────────────────────────

  _renderDebug() {
    const c  = this.shadowRoot.getElementById("content");
    const d  = this._t.debug || {};

    c.innerHTML = `
      <div class="col-grid cols-2">

        ${this._cardHtml("#7c3aed", d.pi_hdr || "", `
            <p style="font-size:.85em;color:var(--secondary-text-color,#888);margin:0 0 12px">
              ${d.pi_desc || ""}
            </p>
            <button class="btn btn-secondary"
              onclick="this.getRootNode().host._resetIntegral()">
              ${d.reset_btn || ""}
            </button>`)}

        ${this._cardHtml("#0891b2", d.zone_hdr || "", `
            <p style="font-size:.85em;color:var(--secondary-text-color,#888);margin:0 0 4px">
              ${d.zone_desc || ""}
            </p>
            <p style="font-size:.85em;margin:0 0 12px">
              ${d.zone_current || ""}<strong id="dbg-zone-state">—</strong>
            </p>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn" style="background:#16a34a;color:#fff"
                onclick="this.getRootNode().host._toggleCycle(true)">
                ${d.zone1_btn || ""}
              </button>
              <button class="btn" style="background:#0891b2;color:#fff"
                onclick="this.getRootNode().host._toggleCycle(false)">
                ${d.zone2_btn || ""}
              </button>
            </div>`)}

        ${this._cardHtml("#dc2626", d.rest_hdr || "", `
            <p style="font-size:.85em;color:var(--secondary-text-color,#888);margin:0 0 8px">
              ${d.rest_desc || ""}
            </p>
            <p style="font-size:.85em;color:#dc2626;font-weight:600;margin:0 0 12px">
              ${d.rest_warn || ""}
            </p>
            <div class="field">
              <label class="toggle">
                <input type="checkbox" id="dbg-rest-discharge" ${this._cfg.saved.rest_in_discharge ? "checked" : ""}
                  onchange="this.getRootNode().host._toggleRestInDischarge(this.checked)"/>
                ${d.rest_toggle || ""}
              </label>
            </div>`)}

      </div>
    `;
  }

  // ── Shared helpers ────────────────────────────────────────────────────────

  _updateRegBanner() {
    const on  = this._cfg.saved.regulation_enabled;
    const reg = this._t.regulation || {};
    const bar = this.shadowRoot.getElementById("reg-bar");
    const txt = this.shadowRoot.getElementById("reg-text");
    if (bar) bar.className = `reg-bar ${on ? "on" : "off"}`;
    if (txt) txt.textContent = on ? (reg.active || "") : (reg.inactive || "");
  }

  _updateSaveBar() {
    const bar = this.shadowRoot.getElementById("save-bar");
    if (bar) bar.style.display = this._cfg.isDirty ? "flex" : "none";
  }

  // Speicherleiste mit Hinweis `texts.unsaved` und Knopf `texts.save`, der die Methode `onSave` ruft.
  _saveBarHtml(id, texts, onSave, visible) {
    return `<div id="${id}" class="save-bar" style="display:${visible ? "flex" : "none"}">
      <span>${texts.unsaved || ""}</span>
      <button onclick="this.getRootNode().host.${onSave}()">${texts.save || ""}</button>
    </div>`;
  }

  // `fn` ausführen; bei Fehler `onError` und Fehler-Toast.
  async _wsAction(fn, onError) {
    try { return await fn(); } catch (e) {
      onError?.();
      this._showToast("❌ " + this._errorText(e), true);
    }
  }

  // Fehlertext: abgewiesene Settings je Befund mit Feldbezeichnung, sonst die Meldung.
  _errorText(e) {
    if (e.code !== "invalid_settings") return e.message;
    const errors = this._t.errors || {};
    const dt = this._t.dist || {};
    return JSON.parse(e.message).map(({ key, reason, min, max }) => {
      const inst = key.match(DIST_INST_KEY);
      const label = this._t.fields?.[key]?.l || dt[`${DIST_TEXT_KEYS[key]}_lbl`]
        || (inst && `${this._instances.find(i => i.entry_id === inst[1])?.instance_name ?? inst[1]}: ${dt.cap_hdr || ""}`) || key;
      // Offene Grenze: nur die gesetzte Seite nennen.
      const kind = reason === "range" && max == null ? "range_min" : reason === "range" && min == null ? "range_max" : reason;
      return (errors[kind] || reason).replace("{label}", label).replace("{min}", min).replace("{max}", max);
    }).join(" • ");
  }

  _showToast(msg, err = false) {
    const t = this.shadowRoot.getElementById("toast");
    t.textContent = msg;
    t.style.background = err ? "#dc2626" : "#16a34a";
    t.style.display = "block";
    setTimeout(() => { t.style.display = "none"; }, 3000);
  }

  async _saveSettings() {
    if (!this._cfg.isDirty) return;
    const toast = this._t.toast || {};
    await this._wsAction(async () => {
      const sent = { ...this._cfg.dirty };
      await this._forInstance(() => this._ws("save_config", { changes: sent }), res => {
        this._cfg.commit(res.settings, sent);
        this._renderActiveTab();
      });
      this._showToast(toast.settings_saved || "");
    });
  }

  // Schalter-Setting sofort speichern; true, wenn die Instanz noch die angezeigte ist.
  async _saveSwitch(key, on, toastOn, toastOff) {
    const toast = this._t.toast || {};
    const current = await this._forInstance(() => this._ws("save_config", { changes: { [key]: on } }), res => {
      const coupled = Object.keys(res.settings).some(k => k !== key && res.settings[k] !== this._cfg.saved[k]);
      this._cfg.saved = res.settings;
      if (coupled) this._renderActiveTab();
    });
    this._showToast(on ? (toast[toastOn] || "") : (toast[toastOff] || ""));
    return current;
  }

  async _toggleRegulation() {
    await this._wsAction(async () => {
      const on = !this._cfg.saved.regulation_enabled;
      if (await this._saveSwitch("regulation_enabled", on, "regulation_on", "regulation_off")) {
        this._updateRegBanner();
      }
    });
  }

  async _toggleRestInDischarge(on) {
    await this._wsAction(
      () => this._saveSwitch("rest_in_discharge", on, "rest_discharge_on", "rest_discharge_off"),
      () => {
        const el = this.shadowRoot.getElementById("dbg-rest-discharge");
        if (el) el.checked = !on;
      },
    );
  }

  async _resetIntegral() {
    const toast = this._t.toast || {};
    await this._wsAction(async () => {
      await this._ws("reset_integral");
      this._showToast(toast.integral_reset || "");
    });
  }

  async _toggleCycle(activate) {
    const toast = this._t.toast || {};
    await this._wsAction(() => this._forInstance(async () => {
      await this._ws("set_cycle", { active: activate });
      this._showToast(activate ? (toast.zone1_activated || "") : (toast.zone2_activated || ""));
      return this._ws("get_status", { language: this._locale });
    }, status => {
      this._status = status;
      this._updateStatusView();
    }));
  }

  // ── Verteilung ───────────────────────────────────────────────────────────
  // Config je Netzgruppe als ConfigBuffer in this._dist.

  _distGroupKey() {
    return this._activeGroup || (this._groups[0]?.key ?? "");
  }

  // Änderungspuffer der Verteilungs-Config einer Netzgruppe, bei Bedarf angelegt.
  _distBuf(gk = this._distGroupKey()) {
    return (this._dist[gk] ??= new ConfigBuffer());
  }

  // Rendert die Verteilungsseite neu, direkt in #content — nicht über
  // _renderActiveTab().
  _rerenderDist() {
    // Rendert nur, wenn die Verteilungsseite noch aktiv ist.
    if (this._activeInstance !== "__dist__") return;
    const c = this.shadowRoot.getElementById("content");
    if (c) { c.innerHTML = ""; this._renderVerteilung(c); }
  }

  async _loadDistConfig(gk = this._distGroupKey()) {
    const buf = this._distBuf(gk);
    try {
      const res = await this._hass.callWS({ type: `${DOMAIN}/get_distribution_config`, grid_sensor: gk });
      buf.reset(res.distribution || {}, true);
    } catch (_) {
      // Kein erneuter Versuch beim Rendern; der nächste Seitenaufruf lädt neu.
      buf.loadError = true;
    }
  }

  async _saveDistConfig() {
    const gk      = this._distGroupKey();
    const buf     = this._distBuf(gk);
    const sent    = { ...buf.dirty };
    const saved   = buf.merged();
    const toast   = this._t.toast || {};
    await this._wsAction(async () => {
      await this._hass.callWS({ type: `${DOMAIN}/save_distribution_config`, grid_sensor: gk, distribution: sent });
      buf.commit(saved, sent);
      this._showToast(toast.dist_saved || "");
      this._rerenderDist();
    });
  }

  _distVal(key) { return this._distBuf().get(key); }

  _setDistVal(key, value) {
    this._distBuf().set(key, value);
    this._rerenderDist();
  }

  _renderVerteilung(c) {
    const dt = this._t.dist || {};
    const shownGroup = this._groups.length > 1 ? this._activeGroupObj() : this._groups[0];
    if (!shownGroup?.isGroup) {
      c.innerHTML = `<p style="font-size:.88em;color:var(--secondary-text-color,#888);padding:12px 0">
        ${dt.single_instance_note || ""}</p>`;
      return;
    }
    const sisterDown = this._sisterDown(shownGroup);
    // Modus, Kapazitäts- und globale Sensoren nur, wenn mindestens zwei Instanzen der Gruppe laufen.
    const fullDist = shownGroup.instances.length > 1;

    const gk = this._distGroupKey();
    const buf = this._distBuf(gk);
    if (buf.loadError) {
      buf.loadError = false;
      c.innerHTML = `<p style="font-size:.88em;color:var(--error-color,#db4437);padding:12px 0">${dt.load_error || ""}</p>`;
      return;
    }
    if (!buf.loaded && !buf.isDirty) {
      this._loadDistConfig().then(() => this._rerenderDist());
      c.innerHTML = `<p style="font-size:.88em;color:var(--secondary-text-color,#888);padding:12px 0">${dt.loading || ""}</p>`;
      return;
    }

    const mode = this._distVal("distribution_mode");
    const groupNumber = shownGroup.number != null ? (dt.group_number || "").replace("{n}", shownGroup.number) : "";
    const groupsNote = this._groups.length > 1
      ? `<p class="desc" style="padding:0 0 8px">${dt.groups_note || ""} — <strong>${dt.group_prefix || ""}: ${esc(shownGroup.label)}</strong>${groupNumber ? ` · ${groupNumber}` : ""}</p>`
      : groupNumber ? `<p class="desc" style="padding:0 0 8px"><strong>${groupNumber}</strong></p>` : "";
    c.innerHTML = groupsNote;

    const src = this._distSource();
    for (const card of DIST_LAYOUT) {
      if (card.full && !fullDist) continue;
      const el = this._cardEl(card.color, dt[card.hdr] || "", {
        extraClass: "top-item",
        style: card.activeIf && mode !== card.activeIf ? "opacity:.4;pointer-events:none" : "",
        body: card.desc ? `<div class="desc" style="margin-bottom:8px">${dt[card.desc] || ""}</div>` : "",
      });
      const body = el.lastChild;
      const fields = card.inst
        ? shownGroup.instances.map(inst => ({ ...card.inst, k: `inst_${inst.entry_id}_${card.inst.k}`,
            field: card.inst.k, inst: inst.entry_id, label: esc(inst.instance_name) }))
        : card.fields;
      for (const f of fields) body.appendChild(this._makeField(f, src));
      if (card.hdr === "global_hdr" && sisterDown) {
        body.insertAdjacentHTML("beforeend",
          `<div class="desc" style="margin-top:8px;color:var(--warning-color,#f59e0b)">⚠️ ${dt.global_max_inactive || ""}</div>`);
      }
      c.appendChild(el);
    }
    c.insertAdjacentHTML("beforeend", this._saveBarHtml("dist-save-bar", dt, "_saveDistConfig", buf.isDirty));
  }

  disconnectedCallback() {
    if (this._polling) { clearInterval(this._polling); this._polling = null; }
  }
}

customElements.define("solakon-panel", SolakonPanel);
