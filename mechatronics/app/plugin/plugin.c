// Mechatronics plugin for Mechatronics Studio — a thin, generic bridge between Mechatronics Studio's panels and the
// local engineering engine (mstudio-agent), through the folder the user grants as "bridge".
//
//   view   (read)  : show the latest panel data          <bridge>/panels/<panel>.tsv
//   sync   (edit)  : write the design summary for the engine, then show the latest panel data
//   other  (edit)  : run the Mechatronics Studio commands the engine queued in <bridge>/pre/<entry>.tsv
//                    (with {job} replaced by this run's job id), then write the request
//                    <bridge>/requests/<job>-<entry>.json for the engine, then show the latest data
//
// Panel data lines:  <path> TAB <t|n|i|b|x> TAB <value>      (text escapes: \t \n \\)
#include "gen/panel_plugin.h"
#include <stdlib.h>
#include <string.h>

extern const char *PANEL_IDS[];
extern const int PANEL_COUNT;

static const char *GRANT = "bridge";

// ---------------------------------------------------------------- small string builder
typedef struct { char *p; size_t n, cap; } sb_t;
static void sb_put(sb_t *b, const char *s, size_t n) {
  if (b->n + n + 1 > b->cap) {
    size_t c = b->cap ? b->cap * 2 : 256;
    while (c < b->n + n + 1) c *= 2;
    b->p = realloc(b->p, c);
    b->cap = c;
  }
  memcpy(b->p + b->n, s, n);
  b->n += n;
  b->p[b->n] = 0;
}
static void sb_cat(sb_t *b, const char *s) { sb_put(b, s, strlen(s)); }
static void sb_json_str(sb_t *b, const char *s, size_t n) {
  sb_cat(b, "\"");
  for (size_t i = 0; i < n; i++) {
    unsigned char c = (unsigned char)s[i];
    if (c == '"' || c == '\\') { char e[2] = {'\\', (char)c}; sb_put(b, e, 2); }
    else if (c == '\n') sb_cat(b, "\\n");
    else if (c == '\t') sb_cat(b, "\\t");
    else if (c == '\r') sb_cat(b, "\\r");
    else if (c < 0x20) { char e[7]; const char *h = "0123456789abcdef"; e[0]='\\'; e[1]='u'; e[2]='0'; e[3]='0'; e[4]=h[c>>4]; e[5]=h[c&15]; e[6]=0; sb_cat(b, e); }
    else sb_put(b, (const char *)&c, 1);
  }
  sb_cat(b, "\"");
}
static void u64_str(uint64_t v, char out[24]) {
  char t[24]; int n = 0;
  do { t[n++] = (char)('0' + v % 10); v /= 10; } while (v);
  for (int i = 0; i < n; i++) out[i] = t[n - 1 - i];
  out[n] = 0;
}
static panel_plugin_string_t ps(const char *s) { panel_plugin_string_t r; r.ptr = (uint8_t *)s; r.len = strlen(s); return r; }

static const char *err_text(craft_plugin_types_plugin_error_t *e) {
  switch (e->tag) {
    case CRAFT_PLUGIN_TYPES_PLUGIN_ERROR_PERMISSION_DENIED: return "permission denied (grant the bridge folder in Preferences > Plugins)";
    case CRAFT_PLUGIN_TYPES_PLUGIN_ERROR_COMMAND_FAILED: return "a Mechatronics Studio command failed";
    case CRAFT_PLUGIN_TYPES_PLUGIN_ERROR_LIMIT_EXCEEDED: return "a plugin limit was exceeded";
    case CRAFT_PLUGIN_TYPES_PLUGIN_ERROR_INVALID_INPUT: return "invalid input";
    case CRAFT_PLUGIN_TYPES_PLUGIN_ERROR_CANCELLED: return "cancelled";
    default: return "error";
  }
}
static void log_msg(const char *m) { panel_plugin_string_t s = ps(m); craft_plugin_log_log(CRAFT_PLUGIN_LOG_LEVEL_INFO, &s); }

// ---------------------------------------------------------------- files in the bridge grant
static char *read_text(const char *path, size_t *len_out) {
  panel_plugin_string_t g = ps(GRANT), p = ps(path);
  panel_plugin_list_u8_t data;
  craft_plugin_files_plugin_error_t err;
  if (!craft_plugin_files_read_file(&g, &p, &data, &err)) { craft_plugin_types_plugin_error_free(&err); return NULL; }
  char *s = malloc(data.len + 1);
  if (data.len) memcpy(s, data.ptr, data.len);
  s[data.len] = 0;
  if (len_out) *len_out = data.len;
  panel_plugin_list_u8_free(&data);
  return s;
}
static int write_text(const char *path, const char *text, size_t n) {
  panel_plugin_string_t g = ps(GRANT), p = ps(path);
  panel_plugin_list_u8_t data;
  data.ptr = (uint8_t *)text;
  data.len = n;
  craft_plugin_files_plugin_error_t err;
  if (!craft_plugin_files_write_file(&g, &p, &data, &err)) { log_msg(err_text(&err)); craft_plugin_types_plugin_error_free(&err); return 0; }
  return 1;
}

// ---------------------------------------------------------------- panels
static char *unescape(const char *s, size_t n) {
  char *o = malloc(n + 1); size_t j = 0;
  for (size_t i = 0; i < n; i++) {
    if (s[i] == '\\' && i + 1 < n) {
      char c = s[++i];
      o[j++] = c == 'n' ? '\n' : c == 't' ? '\t' : c;
    } else o[j++] = s[i];
  }
  o[j] = 0;
  return o;
}
static double parse_num(const char *s) {
  double sign = 1, v = 0, scale = 1; int frac = 0, ex = 0, exs = 1;
  if (*s == '-') { sign = -1; s++; } else if (*s == '+') s++;
  for (; *s; s++) {
    if (*s >= '0' && *s <= '9') { if (frac) { scale /= 10; v += (*s - '0') * scale; } else v = v * 10 + (*s - '0'); }
    else if (*s == '.') frac = 1;
    else if (*s == 'e' || *s == 'E') { s++; if (*s == '-') { exs = -1; s++; } else if (*s == '+') s++;
      for (; *s >= '0' && *s <= '9'; s++) ex = ex * 10 + (*s - '0'); break; }
    else break;
  }
  while (ex-- > 0) v = exs > 0 ? v * 10 : v / 10;
  return sign * v;
}
static int64_t parse_int(const char *s) { int64_t v = 0, sg = 1; if (*s == '-') { sg = -1; s++; } for (; *s >= '0' && *s <= '9'; s++) v = v * 10 + (*s - '0'); return sg * v; }

static void render_panel(const char *panel) {
  sb_t path = {0};
  sb_cat(&path, "panels/"); sb_cat(&path, panel); sb_cat(&path, ".tsv");
  size_t n = 0;
  char *t = read_text(path.p, &n);
  free(path.p);
  if (!t) return;  // the engine has not written this panel yet
  size_t cap = 64, cnt = 0;
  craft_plugin_ui_datum_t *d = calloc(cap, sizeof *d);
  char *line = t;
  while (line && *line) {
    char *nl = strchr(line, '\n');
    size_t len = nl ? (size_t)(nl - line) : strlen(line);
    char *tab1 = memchr(line, '\t', len);
    char *tab2 = tab1 ? memchr(tab1 + 1, '\t', len - (size_t)(tab1 + 1 - line)) : NULL;
    if (tab1 && tab2 && tab2 == tab1 + 2) {
      if (cnt == cap) { cap *= 2; d = realloc(d, cap * sizeof *d); }
      craft_plugin_ui_datum_t *x = &d[cnt++];
      panel_plugin_string_dup_n(&x->path, line, (size_t)(tab1 - line));
      char kind = tab1[1];
      size_t vlen = len - (size_t)(tab2 + 1 - line);
      char *v = unescape(tab2 + 1, vlen);
      switch (kind) {
        case 'n': x->value.tag = CRAFT_PLUGIN_TYPES_VALUE_NUMBER; x->value.val.number = parse_num(v); free(v); break;
        case 'i': x->value.tag = CRAFT_PLUGIN_TYPES_VALUE_INTEGER; x->value.val.integer = parse_int(v); free(v); break;
        case 'b': x->value.tag = CRAFT_PLUGIN_TYPES_VALUE_FLAG; x->value.val.flag = v[0] == '1' || v[0] == 't'; free(v); break;
        case 'x': x->value.tag = CRAFT_PLUGIN_TYPES_VALUE_NONE; free(v); break;
        default: x->value.tag = CRAFT_PLUGIN_TYPES_VALUE_TEXT; x->value.val.text.ptr = (uint8_t *)v; x->value.val.text.len = strlen(v); break;
      }
    }
    line = nl ? nl + 1 : NULL;
  }
  free(t);
  panel_plugin_string_t pid = ps(panel);
  craft_plugin_ui_plugin_error_t err;
  if (!craft_plugin_ui_clear_data(&pid, &err)) craft_plugin_types_plugin_error_free(&err);
  craft_plugin_ui_list_datum_t list = {d, cnt};
  if (cnt && !craft_plugin_ui_set_data(&pid, &list, &err)) { log_msg(err_text(&err)); craft_plugin_types_plugin_error_free(&err); }
  craft_plugin_ui_list_datum_free(&list);
}
static void render_all(void) { for (int i = 0; i < PANEL_COUNT; i++) render_panel(PANEL_IDS[i]); }

// ---------------------------------------------------------------- commands
// Runs one Mechatronics Studio command; appends {"command":..., "ok":bool, "result"|"error":...} to out.
static void run_command(const char *cmd, size_t cmdlen, const char *args, sb_t *out) {
  panel_plugin_string_t c; panel_plugin_string_dup_n(&c, cmd, cmdlen);
  panel_plugin_string_t a = ps(args);
  craft_plugin_commands_json_t ret;
  craft_plugin_commands_plugin_error_t err;
  sb_cat(out, "{\"command\":"); sb_json_str(out, cmd, cmdlen);
  if (craft_plugin_commands_run(&c, &a, &ret, &err)) {
    sb_cat(out, ",\"ok\":true,\"result\":");
    if (ret.len) sb_put(out, (const char *)ret.ptr, ret.len); else sb_cat(out, "null");
    craft_plugin_commands_json_free(&ret);
  } else {
    sb_cat(out, ",\"ok\":false,\"error\":");
    const char *why = err_text(&err);
    if (err.tag == CRAFT_PLUGIN_TYPES_PLUGIN_ERROR_COMMAND_FAILED) {
      sb_t m = {0};
      sb_put(&m, (const char *)err.val.command_failed.reason.ptr, err.val.command_failed.reason.len);
      sb_json_str(out, m.p ? m.p : "", m.n);
      free(m.p);
    } else sb_json_str(out, why, strlen(why));
    craft_plugin_types_plugin_error_free(&err);
  }
  sb_cat(out, "}");
  panel_plugin_string_free(&c);
}

static char *replace_job(const char *s, size_t n, const char *job) {
  sb_t b = {0};
  for (size_t i = 0; i < n; i++) {
    if (i + 5 <= n && memcmp(s + i, "{job}", 5) == 0) { sb_cat(&b, job); i += 4; }
    else sb_put(&b, s + i, 1);
  }
  if (!b.p) sb_cat(&b, "");
  return b.p;
}

static void run_pre(const char *entry, const char *job, sb_t *out) {
  sb_t path = {0};
  sb_cat(&path, "pre/"); sb_cat(&path, entry); sb_cat(&path, ".tsv");
  char *t = read_text(path.p, NULL);
  free(path.p);
  sb_cat(out, "[");
  int first = 1;
  for (char *line = t; line && *line;) {
    char *nl = strchr(line, '\n');
    size_t len = nl ? (size_t)(nl - line) : strlen(line);
    char *tab = memchr(line, '\t', len);
    if (tab && line[0] != '#') {
      char *args = replace_job(tab + 1, len - (size_t)(tab + 1 - line), job);
      if (!first) sb_cat(out, ",");
      first = 0;
      run_command(line, (size_t)(tab - line), args, out);
      free(args);
    }
    line = nl ? nl + 1 : NULL;
  }
  sb_cat(out, "]");
  free(t);
}

// ---------------------------------------------------------------- exports
static void ok_json(exports_craft_plugin_entry_json_t *ret, const char *s) { panel_plugin_string_dup(ret, s); }

bool exports_craft_plugin_entry_execute(panel_plugin_string_t *entry, exports_craft_plugin_entry_json_t *params,
                                        exports_craft_plugin_entry_json_t *ret, exports_craft_plugin_entry_plugin_error_t *err) {
  (void)err;
  char name[64];
  size_t n = entry->len < 63 ? entry->len : 63;
  memcpy(name, entry->ptr, n);
  name[n] = 0;

  if (strcmp(name, "view") == 0) {           // read-only: workspace hooks
    render_all();
    ok_json(ret, "{\"ok\":true}");
    return true;
  }
  static uint64_t counter = 0;            // instances may serve several calls: keep job ids unique
  char job[48], cnt[24];
  u64_str(craft_plugin_clock_now(), job);
  u64_str(++counter, cnt);
  strcat(job, "-"); strcat(job, cnt);

  sb_t req = {0};
  sb_cat(&req, "{\"entry\":"); sb_json_str(&req, name, strlen(name));
  sb_cat(&req, ",\"job\":"); sb_json_str(&req, job, strlen(job));
  sb_cat(&req, ",\"params\":");
  if (params->len) sb_put(&req, (const char *)params->ptr, params->len); else sb_cat(&req, "null");
  sb_cat(&req, ",\"pre\":");
  run_pre(name, job, &req);
  if (strcmp(name, "sync") == 0) {           // give the engine the open design's bodies
    sb_t r = {0};
    run_command("document.inspect", 16, "{}", &r);
    write_text("design.json", r.p, r.n);
    free(r.p);
  }
  sb_cat(&req, "}");
  sb_t path = {0};
  sb_cat(&path, "requests/"); sb_cat(&path, job); sb_cat(&path, "-"); sb_cat(&path, name); sb_cat(&path, ".json");
  int wrote = write_text(path.p, req.p, req.n);
  free(path.p);
  render_all();
  sb_t out = {0};
  sb_cat(&out, "{\"ok\":"); sb_cat(&out, wrote ? "true" : "false");
  sb_cat(&out, ",\"job\":"); sb_json_str(&out, job, strlen(job));
  if (!wrote) sb_cat(&out, ",\"error\":\"could not write to the bridge folder; check the plugin's folder grant\"");
  sb_cat(&out, "}");
  ok_json(ret, out.p);
  free(out.p);
  free(req.p);
  return true;
}

bool exports_craft_plugin_ui_provider_on_event(exports_craft_plugin_ui_provider_ui_event_t *event,
                                               exports_craft_plugin_ui_provider_plugin_error_t *err) {
  (void)event; (void)err;
  return true;  // the entry named by the widget receives the same event as its params
}
bool exports_craft_plugin_ui_provider_on_enter(panel_plugin_string_t *ws, exports_craft_plugin_ui_provider_plugin_error_t *err) { (void)ws; (void)err; return true; }
bool exports_craft_plugin_ui_provider_on_exit(panel_plugin_string_t *ws, exports_craft_plugin_ui_provider_plugin_error_t *err) { (void)ws; (void)err; return true; }
