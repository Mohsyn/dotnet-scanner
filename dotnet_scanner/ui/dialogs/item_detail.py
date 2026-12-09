"""In-app detail for one row: the "why" behind an app or a version.

Replaces the old behaviour where double-click jumped straight to Explorer and
left the user with no answer and no way back.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ...versions import runtime_key, version_tuple
from .. import theme


class ItemDetailDialog(QDialog):
    """Read-only facts, a used-by list, and the safe row actions."""

    def __init__(self, controller, kind: str, index: int, parent=None):
        super().__init__(parent or controller)
        self.controller = controller
        self.kind = kind
        self.index = index
        self.setModal(True)
        self.setMinimumWidth(660)
        self.setMaximumWidth(820)

        self._record = self._lookup()
        title, subtitle, status_text, status_colour = self._headline()
        self.setWindowTitle(title)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        kind_badge = QLabel(self._kind_label())
        kind_badge.setObjectName("kindBadge")
        header.addWidget(kind_badge, 0, Qt.AlignmentFlag.AlignTop)
        header.addSpacing(4)

        heading_col = QVBoxLayout()
        heading_col.setSpacing(2)
        title_label = QLabel(title)
        title_font = title_label.font()
        title_font.setPointSize(15)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setWordWrap(True)
        heading_col.addWidget(title_label)

        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setWordWrap(True)
            subtitle_label.setProperty("role", "muted")
            subtitle_label.setStyleSheet("font-size: 12px;")
            heading_col.addWidget(subtitle_label)

        if status_text:
            status_label = QLabel(status_text)
            status_label.setWordWrap(False)
            status_label.setStyleSheet(
                "background-color: %s; color: %s; border-radius: 6px;"
                " padding: 2px 8px; font-size: 11px; font-weight: 700;"
                % (theme.c("accent_soft"), status_colour or theme.c("accent"))
            )
            status_label.setSizePolicy(status_label.sizePolicy().horizontalPolicy(),
                                       status_label.sizePolicy().verticalPolicy())
            row = QHBoxLayout()
            row.addWidget(status_label)
            row.addStretch(1)
            heading_col.addLayout(row)
        header.addLayout(heading_col, 1)
        layout.addLayout(header)

        facts_frame = QFrame()
        facts_frame.setObjectName("card")
        facts_form = QFormLayout(facts_frame)
        facts_form.setContentsMargins(14, 10, 14, 12)
        facts_form.setHorizontalSpacing(16)
        facts_form.setVerticalSpacing(6)
        for label, value in self._facts():
            name = QLabel(label)
            name.setObjectName("factsName")
            name.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            value_label = QLabel(value or "-")
            value_label.setWordWrap(True)
            value_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
                | Qt.TextInteractionFlag.TextSelectableByKeyboard
            )
            value_label.setObjectName("factsValue")
            facts_form.addRow(name, value_label)
        layout.addWidget(facts_frame)

        detail_title, detail_lines = self._explanation()
        if detail_lines:
            box = QFrame()
            box.setObjectName("card")
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(14, 10, 14, 12)
            box_layout.setSpacing(4)
            heading = QLabel(detail_title)
            heading_font = heading.font()
            heading_font.setBold(True)
            heading.setFont(heading_font)
            heading.setObjectName("detailHeading")
            box_layout.addWidget(heading)
            for line in detail_lines[:25]:
                bullet = QLabel("\u2022  " + line)
                bullet.setWordWrap(True)
                bullet.setProperty("role", "body")
                bullet.setStyleSheet("font-size: 12px;")
                box_layout.addWidget(bullet)
            if len(detail_lines) > 25:
                more = QLabel("... and {} more".format(len(detail_lines) - 25))
                more.setProperty("role", "mutedSmall")
                box_layout.addWidget(more)
            layout.addWidget(box)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.open_button = QPushButton("Open folder")
        self.open_button.setToolTip("Open this folder in File Explorer (Enter)")
        self.open_button.clicked.connect(self._open_folder)
        footer.addWidget(self.open_button)

        copy_button = QPushButton("Copy path")
        copy_button.clicked.connect(self._copy_path)
        footer.addWidget(copy_button)

        self.verb_button = QPushButton("")
        self.verb_button.setObjectName("primary")
        self.verb_button.setProperty("compact", True)
        self.verb_button.clicked.connect(self._run_verb)
        self._configure_verb()
        footer.addWidget(self.verb_button)

        footer.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.reject)
        footer.addWidget(buttons)
        layout.addLayout(footer)

        path = self._path()
        if not path or not os.path.exists(path):
            self.open_button.setEnabled(False)
            self.open_button.setToolTip("This folder no longer exists on disk.")

    # -- data --------------------------------------------------------------

    def _lookup(self):
        controller = self.controller
        if self.kind == "app" and 0 <= self.index < len(controller.apps):
            return controller.apps[self.index]
        if self.kind == "runtime" and 0 <= self.index < len(controller.runtimes):
            return controller.runtimes[self.index]
        if self.kind == "sdk" and 0 <= self.index < len(controller.sdks):
            return controller.sdks[self.index]
        if self.kind == "ignored" and 0 <= self.index < len(controller.ignored):
            return controller.ignored[self.index]
        if self.kind == "deleted" and 0 <= self.index < len(controller.deleted_entries):
            return controller.deleted_entries[self.index]
        return None

    def _kind_label(self) -> str:
        return {
            "app": "APP",
            "runtime": "RUNTIME",
            "sdk": "SDK",
            "ignored": "EXCLUDED",
            "deleted": "HISTORY",
        }.get(self.kind, "ITEM")

    def _headline(self):
        record = self._record
        if record is None:
            return "Item not found", "", "", None
        controller = self.controller
        if self.kind == "app":
            resolutions = (
                controller.usage.resolutions[self.index]
                if self.index < len(controller.usage.resolutions)
                else []
            )
            if resolutions and all(resolved for _req, resolved in resolutions):
                status, colour = "All required runtimes are installed", theme.c("success")
            elif resolutions:
                status, colour = "Missing a required runtime", theme.c("danger")
            else:
                status, colour = "Runtime requirement unknown", theme.c("muted")
            return record.name or "App", record.folder, status, colour
        if self.kind == "runtime":
            status, _used_by, colour = controller._runtime_status(record)
            return (
                "{} {}".format(record.framework, record.version),
                record.path,
                status,
                colour,
            )
        if self.kind == "sdk":
            return "SDK " + record.version, record.path, "Build tool - not used at runtime", theme.c("muted")
        if self.kind == "ignored":
            return record.name or record.key, record.path, "Excluded from future scans", theme.c("muted")
        if self.kind == "deleted":
            action = "Moved to staging" if record.get("action") == "moved" else "Permanently deleted"
            name = str(record.get("name") or record.get("kind") or "Item")
            status = str(record.get("status") or record.get("action") or "")
            colour = theme.c("warning") if status == "moved" else theme.c("muted")
            return name, action, "Status: " + status, colour
        return "Item", "", "", None

    def _facts(self):
        record = self._record
        if record is None:
            return [("Record", "The underlying row is no longer available. Refresh and try again.")]
        controller = self.controller
        if self.kind == "app":
            requested = "; ".join(
                "{} {}".format(req.framework, req.version) for req in record.requirements
            )
            resolutions = (
                controller.usage.resolutions[self.index]
                if self.index < len(controller.usage.resolutions)
                else []
            )
            resolved = "; ".join(
                "{} {}".format(req.framework, resolved) if resolved else req.framework + " MISSING"
                for req, resolved in resolutions
            )
            return [
                ("Name", record.name),
                ("Target framework", record.tfm),
                ("Requested", requested),
                ("Resolved", resolved),
                ("Detected by", record.detection),
                ("Folder", record.folder),
            ]
        if self.kind == "runtime":
            status, used_by, _colour = controller._runtime_status(record)
            return [
                ("Framework", record.framework),
                ("Version", record.version),
                ("Status", status),
                ("Used by", "{} app(s)".format(used_by) if used_by not in ("", None) else "-"),
                ("Source", record.source),
                ("Path", record.path),
            ]
        if self.kind == "sdk":
            return [
                ("Version", record.version),
                ("Feature band", record.band),
                ("Apps targeting band", "{}".format(controller._sdk_band_count(record))),
                ("Source", record.source),
                ("Path", record.path),
            ]
        if self.kind == "ignored":
            return [
                ("Kind", record.kind.title()),
                ("Name", record.name),
                ("Framework", record.framework or "-"),
                ("Version", record.version or "-"),
                ("Ignored at", record.ignored_at or "-"),
                ("Path", record.path or record.key),
            ]
        if self.kind == "deleted":
            return [
                ("Action", str(record.get("action") or "")),
                ("Kind", str(record.get("kind") or "")),
                ("Framework", str(record.get("framework") or "-")),
                ("Version", str(record.get("version") or "-")),
                ("Original path", str(record.get("original_path") or "-")),
                ("Staged path", str(record.get("staged_path") or "-")),
                ("Status", str(record.get("status") or "-")),
                ("Date", str(record.get("moved_at") or record.get("restored_at") or "-")[:19]),
            ]
        return []

    def _explanation(self):
        record = self._record
        controller = self.controller
        if record is None:
            return "", []
        if self.kind == "runtime":
            key = runtime_key(record.framework, record.version)
            names = []
            for app_index, resolutions in enumerate(controller.usage.resolutions):
                app_name = controller.apps[app_index].name if app_index < len(controller.apps) else ""
                for requirement, resolved in resolutions:
                    if resolved and runtime_key(requirement.framework, resolved) == key:
                        names.append(app_name)
                        break
            if controller.scan_state != "complete":
                names.append("No complete scan yet - runtimes are treated as unknown, not unused.")
            return "Used by", sorted(set(names))
        if self.kind == "app":
            lines = []
            resolutions = (
                controller.usage.resolutions[self.index]
                if self.index < len(controller.usage.resolutions)
                else []
            )
            for requirement, resolved in resolutions:
                lines.append(
                    "{} {} (roll forward: {}) -> {}".format(
                        requirement.framework,
                        requirement.version,
                        requirement.roll_forward,
                        resolved or "no installed version matches",
                    )
                )
            if not lines:
                lines.append("No runtime requirement was found in runtimeconfig.json.")
            return "Requires", lines
        if self.kind == "sdk":
            band = version_tuple(record.version)[:2]
            names = []
            for app in controller.apps:
                for requirement in app.requirements:
                    if requirement.framework.lower() != "microsoft.netcore.app":
                        continue
                    if version_tuple(requirement.version)[:2] == band:
                        names.append(app.name)
                        break
            if names:
                lines = [name + " targets the same feature band" for name in names]
                lines.append(
                    "Scanned apps deploy against runtimes, so an SDK is never proven unused by a scan."
                )
                return "Apps on this band", lines
            return "Apps on this band", []
        if self.kind == "ignored":
            lines = ["Excluded rows are skipped by the next drive scan."]
            if record.path:
                lines.append("Path: " + record.path)
            return "Exclusion", lines
        if self.kind == "deleted":
            lines = []
            staged = str(record.get("staged_path") or "")
            if staged:
                lines.append(
                    ("Staged copy exists at " + staged)
                    if os.path.exists(staged)
                    else ("Staged copy is missing at " + staged)
                )
            if record.get("note"):
                lines.append(str(record["note"]))
            return "Restore details", lines
        return "", []

    # -- actions -----------------------------------------------------------

    def _path(self) -> str:
        record = self._record
        if record is None:
            return ""
        if self.kind == "app":
            return record.folder
        if self.kind in ("runtime", "sdk", "ignored"):
            return record.path or record.key
        if self.kind == "deleted":
            return self.controller._deleted_path(record)
        return ""

    def _configure_verb(self):
        verbs = {
            "app": "Ignore this app",
            "runtime": "Ignore this version",
            "sdk": "Ignore this SDK",
            "ignored": "Restore from exclusions",
            "deleted": "Restore selected",
        }
        label = verbs.get(self.kind, "")
        if self.kind == "deleted" and self._record is not None:
            if self._record.get("action") != "moved" or self._record.get("status") == "restored":
                label = ""
        self.verb_button.setText(label)
        self.verb_button.setVisible(bool(label))

    def _run_verb(self):
        controller = self.controller
        if self.kind in ("app", "runtime", "sdk"):
            controller._ignore_at(self.kind, self.index)
        elif self.kind == "ignored":
            controller._restore_ignored_at(self.index)
        elif self.kind == "deleted":
            controller._restore_deleted_at(self.index)
        self.accept()

    def _open_folder(self):
        self.controller._open_path(self._path())

    def _copy_path(self):
        path = self._path()
        if path:
            QApplication.clipboard().setText(path)
            self.controller._status("Copied path: " + path)
