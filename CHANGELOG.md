# Changelog

## 2.3.3 — 2026-11-29

### Changed

- The OpenAPI examples of channel identifiers read `example-store`, a neutral name.

## 2.3.2 — 2026-11-29

- **Module versions of every installed distribution.** A module without `__version__` now reports the version of the
  distribution that installed it, whatever that distribution is called (`entirius-django-pim` ships `django_pim`),
  editable installs included; before, only a distribution named `django-<x>` was found, so most platform modules
  reported `version: ""` on `GET /api/munin/v2/`. `__version__` still comes first; a module that belongs to no
  distribution still reports `""`. The installed distributions are read once per process at discovery. Schema
  unchanged; the new values land with the next `migrate` or `manage.py discover_modules`.

## 2.3.1 — 2026-11-04

- **Configuration health honors `SILENCED_SYSTEM_CHECKS`.** `GET /api/munin/v2/health/` and
  `POST /api/munin/v2/health/check/` leave out silenced messages, as `manage.py check` does; a code with a silenced
  message gets no `configured` row, also when its probe passes (`email.smtp`, `siteintel.keys`). Without silenced checks
  the rows are unchanged. Schema unchanged.

## 2.3.0 — 2026-10-12

- Access: the module declares its own access areas on its AppConfig and its admin views (copied from the
  entirius-django-access defaults; behaviour unchanged).
- **Toolbox switched off on purpose.** With `AI_TOOLBOX_ENABLED = False` (entirius-django-utils) the
  `toolbox.status` check passes: `GET /api/munin/v2/health/` lists it as one row with `state: disabled` and an
  empty `severity`, after the failing rows and before the `configured` ones; `manage.py check` prints nothing.
  The collector calls every check with `report_state=True`, and a message below `WARNING` becomes such a row.
- `GET /api/munin/v2/` carries `platform.toolbox.state` (`configured`, `unconfigured`, `unreachable` or
  `disabled`; `platform.toolbox` is `null` without the toolbox client), readable without admin credentials.
  `platform.toolbox_status` stays deprecated and may now read `disabled`.
- OpenAPI: `POST health/check/` carries the `Config Health` tag (it fell back to the default tag). Metadata only.

### Security

- `POST /api/munin/v2/health/check/` needs the write level of `munin.config`: it runs the live probes (for example
  an SMTP login) and was mapped to read. The cached `GET /api/munin/v2/health/` stays readable.

## 2.2.0 — 2026-09-30

- **Configuration health.** `GET /api/munin/v2/health/` (IsAdminUser) aggregates every Django system check
  tagged `entirius_config` into rows (`code`, `module`, `state`, `severity`, `title`, `detail`, `fix_url`,
  `scope`); `POST /api/munin/v2/health/check/` adds the live probes (tag `entirius_probe`). The AI toolbox is
  the first check, `toolbox.status`. CLI: `manage.py check --database default --tag entirius_config`.
- **Deprecated:** `platform.toolbox_status` on `GET /api/munin/v2/` — read `toolbox.status` from `health/`
  instead (entirius-pwa-cms does from the same release). Still sent, so an older CMS keeps its toolbox banner
  after a munin upgrade; removed in 3.0.0.

## 2.1.0 — 2026-09-15

- `GET /api/munin/v2/` carries `platform.toolbox_status` (`configured` /
  `unconfigured` / `unreachable`, from `django_utils.toolbox.status()`), so the
  CMS can tell whether AI actions are usable. `null` when the toolbox client
  is not installed (`entirius-django-utils` < 2.1.0). Computed per request,
  outside munin's response cache; `status()` caches its own probe for 60 s.
  Additive: every existing field is unchanged.
- Docs: module overview for the portal (`docs/index.md`), this changelog.
- `.github/CODEOWNERS`: `@entirius/maintainers-backend`.

## 2.0.0 — 2026-07-10

- Initial public release: module discovery (`is_volkanos` AppConfig flag plus
  structural introspection), the `Module` registry with admin-controlled
  `enabled_in_cms` / `display_order` / `config`, and the `ConfigEntry`
  runtime key-value store.
- REST API at `/api/munin/v2/` (public module list, admin config entries)
  with response caching and signal-driven invalidation.
- Discovery runs automatically after every `migrate`; `discover_modules`
  stays available for manual re-scans.
