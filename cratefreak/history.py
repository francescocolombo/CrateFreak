"""One history for everything the user does, with Annulla / Ripeti (⌘Z / ⇧⌘Z).

Two kinds of steps:
- "preview": a change to the preview (Freaky, a field typed by hand, store data, a cover,
  Dal nome del file, Ripristina…). Undo puts the preview back as it was, redo again as after.
- "disk": Applica or Organizza, which changed files. Undo puts the files back (from the
  backup copies / where they were); it cannot be redone, Applica again does that.

The history lives as long as the app is open; the last Applica and the last Organizza
are kept on disk too (their journals), so those can be undone after a restart.
"""
from __future__ import annotations

import time

MAX_STEPS = 100
MERGE_SECONDS = 4          # typing in a field: one step, not one per pause


class History:
    def __init__(self):
        self.undo: list[dict] = []
        self.redo: list[dict] = []

    def push(self, step: dict):
        step.setdefault("time", time.time())
        top = self.undo[-1] if self.undo else None
        if (step.get("merge") and top and top.get("merge") == step["merge"] and not self.redo
                and step["time"] - top["time"] < MERGE_SECONDS):
            top["time"] = step["time"]          # same field(s) of the same tracks: one step
            return top
        self.undo.append(step)
        del self.undo[:-MAX_STEPS]
        self.redo.clear()
        return step

    def find(self, kind: str, batch: str) -> dict | None:
        """The disk step of a batch being written in several requests."""
        top = self.undo[-1] if self.undo else None
        return top if top and top.get("kind") == kind and top.get("batch") == batch else None

    def labels(self) -> dict:
        u = self.undo[-1] if self.undo else None
        r = self.redo[-1] if self.redo else None
        return {"undo": u and {"label": u["label"], "kind": u["kind"], "disk": u.get("disk", "")},
                "redo": r and {"label": r["label"], "kind": r["kind"]}}
