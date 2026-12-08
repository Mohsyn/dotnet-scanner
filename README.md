# Dotnet Scanner

<p align="center">
  <img src="assets/dotnet-scanner.svg" alt="Dotnet Scanner logo" width="110">
</p>

A Windows desktop app (Python + PySide6) that scans the drives you select
for deployed .NET applications, shows which .NET versions they need, lists
every .NET runtime and SDK installed on the machine, and lets you explore
folders and remove or stage specific installed versions that no scanned
app uses.

## Features

- **Installed versions** from `dotnet --list-runtimes` / `dotnet --list-sdks`
  merged with a folder scan of the known dotnet roots.
- **Drive scan** (big **Scan drives ▶** button opens a dialog with drives,
  options and progress): deployed apps via `*.runtimeconfig.json`, else
  `*.deps.json`, else a single-file .exe probe. Apps are resolved against
  installed versions with real .NET roll-forward rules; a runtime is
  **In use** only if some app actually resolves to that exact version,
  otherwise **Not used - deletion candidate**.
- **Load Previous Results** reloads the apps from the last drive scan
  without scanning again. A disclaimer warns that upgrades/moves are not
  reflected, and app folders/files that no longer exist are reported and
  omitted.
- **Checkboxes** on every row: tick items (or highlight rows) to act on
  them - Explore, Delete, Safe delete, Ignore.
- **Resizable, sortable columns**: click any column header to sort, drag
  borders to resize.
- **Live filter** on the Detected apps tab (name, path, version, ...).
- **Right-click menus** everywhere: Explore folder, Copy path, and
  **Ignore from future searches**.
- **Ignored Items tab**: everything you ignored, persisted in
  `%LOCALAPPDATA%\DotnetScanner\ignored-items.json`. **Add folders to
  ignore** picks one or more folders (shown above the other ignored items)
  and prunes them during future scans; ignored runtimes/SDKs stay hidden
  until restored from this tab. The safe-delete staging folder and the
  Windows temp folders are always skipped while scanning.
- **Safe delete (move)**: moves unused version folders into a staging
  folder instead of deleting them. The default is `C:\DotnetScannerStaging`;
  your choice is saved in `%LOCALAPPDATA%\DotnetScanner\config.json`.
  Every move is also recorded in `dotnet-scanner-manifest.json` inside the
  staging folder.
- **Deleted items tab**: history of every folder moved or permanently
  deleted by the app, merged with the `dotnet-scanner-manifest.json` found
  in `C:\DotnetScannerStaging` or your chosen staging folder (when it
  exists). Moved entries have a checkbox and can be restored to their
  original dotnet folder with **Restore selected**. Permanently deleted
  entries remain as a record only.
- **Delete** with a compact confirmation showing only the item count and
  total size. Runtime deletion is blocked unless a complete scan finished
  and the version is proven unused.
- **Export CSV/JSON** report from the bottom of the Detected apps tab.
- **Dashboard chips** (runtimes, SDKs, apps, candidates, ignored, drives)
  with centered labels/values and drives shown as letters (e.g. `C D`),
  plus a **status bar** at the bottom for scan/export/action messages.

## How "unused" is decided (exact-version matching)

An app requesting e.g. 8.0.0 with the default Minor policy resolves to the
lowest installed 8.0.x at or above 8.0.0. Only that concrete version is
"In use"; other patches no app resolves to are candidates. Deleting a
candidate cannot break such an app (it rolls forward to the lowest
remaining patch). SDKs are listed separately as "Unknown": deployed apps
do not use SDKs at runtime, so a scan cannot prove an SDK unused - the
preview dialogs warn about this.

## Deleting / staging - please read

- Deletion removes `dotnet\shared\<framework>\<version>` or
  `dotnet\sdk\<version>` folders directly, with no undo, after a
  count/size confirmation. Guards refuse any path that is not a version
  folder under a dotnet shared/sdk root, or a mismatched framework/version.
- Folders under `Program Files` need Administrator rights; the PyInstaller
  build requests elevation at startup (`uac_admin=True` in
  DotnetScanner.spec). From source, use "Run as administrator" if a
  delete/move fails with a permission error.
- Prefer **Safe delete (move)** while testing: nothing is destroyed, the
  manifest in the staging folder records every move, and the **Deleted
  items** tab can restore a moved folder.
- If Windows reports a locked file, the folder is put back where it was and
  marked **Unmovable**. Items marked **In use** or **Unmovable** are blocked
  from delete/move; delete them directly in Explorer if you are sure, then
  press **Refresh Versions**.

## Run from source

    python -m pip install -r requirements.txt
    python run_app.py

Requires Python 3.10+ and PySide6 on Windows.

## Build the .exe

Double-click `build_exe.bat`, or:

    python -m pip install -r requirements.txt pyinstaller
    python -m PyInstaller --clean --noconfirm DotnetScanner.spec

Output: `dist\DotnetScanner.exe` (asks for Administrator rights at startup;
the Dotnet Scanner logo is embedded as the app/exe icon).

## Scan scope and limitations

- All fixed drives are offered (ticked by default) in the scan dialog.
- The Windows folder is skipped by default; system folders
  ($Recycle.Bin, System Volume Information, Recovery), the Windows/system
  temp folders, the safe-delete staging folder, folders you added to the
  ignore list, and the dotnet install store itself are always skipped.
  Symlinks are not followed.
- Single-file detection is a byte-pattern heuristic
  (.NETCoreApp,Version=vX.Y inside the .exe), labelled in the UI.
- NativeAOT executables need no runtime and are not listed.
- A cancelled scan leaves every status "Unknown" for safety.

## License

MIT License - free to use, modify, distribute and build on. See
[LICENSE](LICENSE) for the full text.

## Tests

    set PYTHONPATH=.
    python -m unittest discover -s tests -v

## Project layout

    run_app.py                 entry point (also the PyInstaller target)
    DotnetScanner.spec         PyInstaller spec (Windows .exe, admin at startup)
    build_exe.bat              one-click .exe build
    assets/
        dotnet-scanner.svg     logo (used in the app header, window and exe icon)
        logo.png               rendered logo
        dotnet-scanner.ico     exe icon
    dotnet_scanner/
        main.py                PySide6 UI (scan dialog, tabs, chips, status bar)
        scanner.py             drive enumeration and deployed-app scan
        installed.py           dotnet CLI + folder scan of installed versions
        versions.py            roll-forward resolution (pure logic)
        analysis.py            cross-reference apps vs installed versions
        deletion.py            path guards, delete, transactional move + restore
        ignored.py             persistent ignored-items store
        config.py              persistent settings (staging folder)
        history.py             persistent deleted/moved items history
        results.py             last scan results (Load Previous Results)
        exporter.py            CSV/JSON report writers
        models.py              shared dataclasses
    tests/                     unit tests
