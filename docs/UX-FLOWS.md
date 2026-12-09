# Dotnet Scanner - UX flows and navigation

This is the design the UI follows after the navigation rework. It is written
in desktop terms (PySide6), not web terms: the shell replaces PageShell, the
header bar replaces TopBar, and the navigation rail replaces BottomNav.

## 1. Shape of the app

```
+-----------------------------------------------------------------------------+
| HEADER  logo / name / tagline      Refresh  Load previous   [Dark]         |
+-------------+---------------------------------------------------------------+
| NAV RAIL    |  banners (no admin rights, partial scan, staging missing)     |
|  Overview   |                                                               |
|  Detected   |  PAGE STACK                                                   |
|  Installed  |  one page per destination, built once, never rebuilt          |
|  History    |                                                               |
|  ---------- |                                                               |
|  Settings   |                                                               |
|  ---------- |                                                               |
|  About      |                                                               |
+-------------+---------------------------------------------------------------+
| STATUS BAR  message            scan progress [=====] [Cancel]              |
+-----------------------------------------------------------------------------+
```

Rules the layout enforces:

1. **One scan entry point.** The accent **Run a scan** button lives on the
   Overview hero (plus File > New scan, Ctrl+N). The header keeps only
   Refresh and Load previous results, so scanning is not duplicated.
2. **Counts live in the rail**, not in a separate dashboard strip: apps,
   unused candidates (accent), restorable history entries and exclusions.
3. **The rail carries at most seven destinations.** Settings sits below a
   separator because it is configuration, not daily work; About (this README)
   sits below a second separator as reference material.
4. **No page repeats another page's verbs.** Each list owns one action bar.
5. **Nothing destructive is one click.** Safe delete is the visible default;
   permanent delete is behind More and a confirmation.

## 2. Screens

| Screen | Question it answers | Contents |
|---|---|---|
| Overview | Is it safe to clean up? | Hero (unused runtime count + Review candidates / Run a scan), five KPI tiles, scan scope line, recent activity, safety rules |
| Detected apps | Which apps exist and what do they need? | Search + "showing X of Y", table, action bar (Open folder, Ignore, More: Details, Copy path, Export) |
| Installed versions | What can be removed safely? | Runtime and SDK groups, "Only unused candidates" filter (enabled only after a complete scan), two action bars |
| History | Can I undo what happened? | Staging folder strip, history table, action bar (Restore, Refresh) |
| Settings | Where do files go and what is excluded? | Staging folder, default scan options, exclusions table (the always-skipped temp/staging folders are listed as System rows), one **Open settings folder** button |
| About | What is this app and how is it built? | The project README rendered as a page, plus the project link |
| Item detail (dialog) | Why does this row exist? | Facts, used-by/requires list, Open folder, Copy path, Ignore or Restore |
| Scan dialog ("Start a scan") | What should be scanned? | Drives group, options group, progress bar, Start scan/Cancel then Close |

KPI and badge behaviour:

- Clicking **Unused candidates** opens Installed with the unused filter on,
  or the scan dialog when no complete scan exists yet.
- Clicking **Restorable** opens History.
- Badges update from the same calculation as the KPI tiles, so the number in
  the rail and the number on Overview can never disagree.

## 3. Primary journeys

```
Scan:     Overview > [Run a scan] (or Ctrl+N) -> "Start a scan" dialog
          -> status bar progress + Cancel
          complete  -> Detected apps + badges refresh; Close takes the accent
                       colour and keyboard focus
          cancelled -> warning banner "results are partial", statuses Unknown

Reload:   [Load previous results] -> confirm -> Detected apps shows the
          saved list (same landing spot as a finished scan)

Cleanup:  Installed -> tick rows -> action bar shows "N selected"
          Safe delete (move) -> staging dialog -> History gains an entry
          More > Delete permanently -> guard check -> compact confirmation

Undo:     History -> tick moved rows -> Restore selected -> summary dialog

Inspect:  double-click any row (or right-click > Details) -> Item detail
          Esc closes and returns to the same selection
```

## 4. Edge cases

| Screen | Empty | Loading | Error / recovery |
|---|---|---|---|
| Overview | Hero shows an em dash and "Run a scan"; recent activity says nothing has moved yet | Values appear after the table population | No admin: banner with Restart as admin; staging missing: banner with Choose folder |
| Detected apps | "Nothing scanned yet" + Start a scan; a filtered list with no hits says "No apps match this filter" + Clear filter | Skeleton bars while the list settles | Cancelled scan: warning banner + Retry; failed scan: error banner + critical dialog with details |
| Installed versions | Every runtime shows Not scanned yet; the unused filter is disabled with a tooltip explaining why | Local enumeration is fast enough to avoid skeletons | In use / Unmovable rows stay selectable but the delete guards explain the block |
| Exclusions | "Nothing ignored yet" state through Add folders; the Windows temp and staging folders still appear as Always skipped | - | Restore failures are reported by the existing summary dialog |
| History | "No moves or deletions yet" | Skeleton rows | A missing staged folder is labelled and cannot be restored; staging path is shown in the strip |
| Item detail | A row whose folder vanished disables Open folder with the reason | - | Ignore/Restore delegates to the same guarded actions as the lists |

## 5. Code layout

```
dotnet_scanner/
  main.py            controller: data, scan/delete flows, dialogs, wiring
  ui/
    shell.py         AppShell, HeaderBar, NavRail, banner slot
    theme.py         light + dark palettes, QPalette, application stylesheet
    pages/
      overview.py    hub
      apps.py        detected apps
      installed.py   runtimes + SDKs
      history.py     restorable history
      settings.py    staging, scan defaults, exclusions
      about.py       project README rendered as a page
      common.py      page heading + card helpers
    widgets/
      action_bar.py  selection count + verbs per table
      kpi_strip.py   clickable KPI tiles
      banner.py      dismissible recovery banners
      empty_state.py empty state + skeleton rows
      table_stage.py table / empty / skeleton switching
    dialogs/
      item_detail.py row detail dialog
```

`MainWindow` remains the single owner of business logic. It exposes the
former widget attributes as read-only properties (apps_table, runtime_table,
sdk_table, ignored_table, deleted_table, app_search_edit, scan_button, ...)
so the existing scan, delete and guard code did not have to move.

## 6. Theme

The app has a small **Dark / Light** switch in the header (right of Load
previous results). It applies a matching QPalette *and* a full widget
stylesheet, then persists the choice as `theme` in
`%LOCALAPPDATA%\DotnetScanner\config.json`. The palette matters as much as
the stylesheet: under the Windows dark OS theme, unstyled widgets would
otherwise render white text on our light surfaces. Every colour comes from
`theme.py` (`theme.c("key")` at runtime), so tables, checkboxes, line edits,
menus, banners and the progress bar all repaint together, and table cells with
status colours are rebuilt on toggle.
