"""User-facing errors.

Every failure carries three answers for the technician: what happened, whether anything was
modified, and what to do next. The technical detail is kept apart for the logs and the advanced
panel.
"""
from __future__ import annotations

from dataclasses import dataclass

NOTHING_CHANGED = "Nothing was modified."


@dataclass(frozen=True)
class _Entry:
    title: str
    what: str
    next_steps: str
    modified: str = NOTHING_CHANGED


# The steps of a model are in its definition: whoever shows the error adds them.
_REFLASH = ("Until a write completes, the stagebox will not start normally. Bring it into its USB update mode again and repeat "
            "the operation.")

CATALOG: dict[str, _Entry] = {
    "NO_DEVICE": _Entry(
        "No stagebox detected",
        "No stagebox in USB update mode was found on this computer.",
        "Bring the stagebox into its USB update mode. The (i) beside the button shows the steps.",
    ),
    "MULTIPLE_DEVICES": _Entry(
        "Several stageboxes are connected",
        "More than one stagebox is in USB update mode.",
        "Select the stagebox to work on, or disconnect the others.",
    ),
    "UNSUPPORTED_DEVICE": _Entry(
        "This stagebox is not supported",
        "The connected stagebox was identified, but no validated firmware exists for it.",
        "Use a supported model. This stagebox was not modified.",
    ),
    "UNKNOWN_REVISION": _Entry(
        "Hardware revision not recognised",
        "The stagebox answers on USB, but its identification does not match any known hardware revision.",
        "Do not force the installation. Report it to the ATSB project, with a diagnostic report.",
    ),
    "AMBIGUOUS_DEVICE": _Entry(
        "The stagebox model is ambiguous",
        "More than one box definition of ATSB Flasher matches the connected stagebox, so its model is not certain.",
        "Do not force the installation. Report it to the ATSB project, with a diagnostic report.",
    ),
    "CONTROLLER_OUTDATED": _Entry(
        "The original firmware must be updated first",
        "The firmware relies on another version of the original controller firmware than the one in this stagebox.",
        "Write the original firmware first: it brings the controller up to date. Then install this firmware again.",
    ),
    "NO_FIRMWARE": _Entry(
        "No firmware is available for this stagebox yet",
        "ATSB Flasher has no firmware for the connected model and hardware revision.",
        "Add a firmware package, menu File, or use a newer ATSB Flasher.",
    ),
    "WRONG_PACKAGE": _Entry(
        "This firmware does not match the stagebox",
        "The firmware package is not made for the connected model or hardware revision.",
        "Select the stagebox again, or use a release of ATSB Flasher that supports it.",
    ),
    "RESOURCE_CORRUPTED": _Entry(
        "ATSB Flasher is damaged",
        "A file of ATSB Flasher failed its integrity check.",
        "Copy ATSB Flasher again from its original download and compare its SHA-256 checksum.",
    ),
    "IMAGE_MISSING": _Entry(
        "The firmware file is not on this computer",
        "This copy of ATSB Flasher was made without the images of the firmwares.",
        "Get the image from the project of this firmware, then select it, or use a release that has it inside.",
    ),
    "TERMS_NOT_ACCEPTED": _Entry(
        "The disclaimer has not been accepted",
        "Nothing is written before the disclaimer has been read and accepted.",
        "Open Help, Shortcuts and disclaimer, and accept it.",
    ),
    "PACKAGE_INVALID": _Entry(
        "This firmware package cannot be used",
        "The selected file is not a complete firmware package.",
        "Select the manifest (.json) with its image in the same folder. For an image without a manifest, use “Add firmware…”.",
    ),
    "LOCAL_PACKAGE_DAMAGED": _Entry(
        "The firmware file is missing or was changed",
        "A firmware package added on this computer no longer matches its manifest.",
        "Choose the file of this firmware again, or make its package again.",
    ),
    "DEVICE_BUSY": _Entry(
        "The stagebox is in use by another program",
        "The USB connection to the stagebox could not be opened.",
        "Close any other update tool, including a second ATSB Flasher or OpenStagebox Manager, then try again.",
    ),
    "COMM_TIMEOUT": _Entry(
        "The stagebox stopped answering",
        "The stagebox did not confirm a block of data after several attempts.",
        _REFLASH,
        "The firmware memory is only partly written.",
    ),
    "DEVICE_LOST": _Entry(
        "The stagebox was disconnected while being programmed",
        "The USB connection or the power was lost before the end.",
        _REFLASH,
        "The firmware memory is only partly written.",
    ),
    "VERIFY_FAILED": _Entry(
        "Verification failed",
        "The installed content does not match the expected content.",
        "Run the operation again. If it fails twice, export a diagnostic report.",
        "Files were written, but they are not correct.",
    ),
    "FACTORY_FILE_INVALID": _Entry(
        "This is not a recognised factory firmware file",
        "The selected file is not a recognised official update.",
        "Download the official update from the website of the manufacturer and select it unchanged.",
    ),
    "ORIGINAL_NEEDED": _Entry(
        "The official update is needed first",
        "This stagebox takes a firmware only together with the official update of its manufacturer, which is not on this computer yet.",
        "Download the official update from the website of the manufacturer and select it unchanged.",
    ),
    "FACTORY_UNAVAILABLE": _Entry(
        "Factory firmware not available for this stagebox",
        "No official update is known for this model and hardware revision.",
        "Use the official updater of the manufacturer for this stagebox.",
    ),
    "OPERATION_IN_PROGRESS": _Entry(
        "Another operation is running",
        "Only one operation can run at a time, across all windows of ATSB Flasher and OpenStagebox Manager.",
        "Wait for the other operation to finish.",
    ),
    "USB_SUPPORT_MISSING": _Entry(
        "USB access is not available",
        "The USB component of ATSB Flasher could not be loaded.",
        "Copy ATSB Flasher again from its original download, then export a diagnostic report if it persists.",
    ),
    "UPDATE_UNREACHABLE": _Entry(
        "The update server cannot be reached",
        "The server did not answer as expected.",
        "Check the internet connection, then try again later.",
    ),
    "UPDATE_REFUSED": _Entry(
        "The update list was refused",
        "The update list of the server is not valid.",
        "Try again later. Nothing from this list was used.",
    ),
    "UPDATE_DAMAGED": _Entry(
        "A downloaded file is not correct",
        "The file differs from the signed update list. It was deleted.",
        "Try the download again later.",
    ),
    "UPDATE_NOT_SAVED": _Entry(
        "The download could not be saved",
        "The file could not be written to the data folder.",
        "Free disk space or check the permissions of the data folder, then try again.",
    ),
    "NOT_MOVED": _Entry(
        "ATSB Flasher could not be moved",
        "It still works from where it is, but it cannot update itself there.",
        "Move it to Applications in the Finder, then open it from there.",
    ),
    "UPDATE_NOT_INSTALLED": _Entry(
        "The update could not be installed",
        "The new version could not take the place of this one. This version still works as before.",
        "Show the downloaded file, open it, and move the new ATSB Flasher to the place of the old one yourself.",
    ),
    "PROGRAM_OUTDATED": _Entry(
        "Update ATSB Flasher first",
        "A newer ATSB Flasher is available. This version no longer writes ATSB firmware.",
        "Download the new version: Help > Check for updates. The original firmware can still be written.",
    ),
    "DOWNLOAD_DAMAGED": _Entry(
        "The downloaded firmware file is missing or was changed",
        "A downloaded firmware file no longer matches its manifest.",
        "Download it again: Help > Check for updates.",
    ),
    "CANCELLED": _Entry(
        "Operation cancelled", "You cancelled the operation before it changed anything.", "No action is needed."
    ),
    "ACKNOWLEDGEMENT_MISSING": _Entry(
        "Confirmation required",
        "The operation needs an explicit confirmation before it starts.",
        "Review the summary and tick the confirmations.",
    ),
    "INTERNAL": _Entry(
        "Unexpected software fault",
        "ATSB Flasher encountered an unexpected condition.",
        "Report it to the ATSB project, with a diagnostic report, before you try again.",
        "It is not known whether anything was modified.",
    ),
}


class ManagerError(Exception):
    """An actionable error. `code` is stable and appears in logs and reports."""

    def __init__(self, code: str, detail: str = "", *, what: str | None = None,
                 modified: str | None = None, next_steps: str | None = None):
        entry = CATALOG[code]
        self.code = code
        self.detail = detail
        self.title = entry.title
        self.what = what or entry.what
        self.modified = modified or entry.modified
        self.next_steps = next_steps or entry.next_steps
        super().__init__(f"{code}: {self.what}" + (f" [{detail}]" if detail else ""))

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("code", "title", "what", "modified", "next_steps", "detail")}
