"""The harness's own to-do store as a source for the Unified Reader (KH-45): every task in the
normalised item shape (`docs/22-data-model.md` section 3), read from the files on disk."""

from __future__ import annotations

from knowledgeharness.reader.items import AdapterRead, RawItem, Window
from knowledgeharness.todos.grammar import Task
from knowledgeharness.todos.store import TodoStore

_STATUS = {" ": "open", "/": "in-progress", "x": "done", "-": "cancelled"}


class TodoStoreAdapter:
    item_kind = "todo"
    route = "todo-store"
    adapter = "todo-store"
    adapter_version = "0.1"

    def __init__(self, store: TodoStore, source: str) -> None:
        self.store, self.source = store, source

    def read(self, window: Window) -> AdapterRead:
        return AdapterRead([self._map(t) for t in self.store.tasks()])

    @staticmethod
    def _map(task: Task) -> RawItem:
        return RawItem(
            task.id,
            task.action,
            None,
            False,
            {
                "due": task.due,
                "status": _STATUS.get(task.status, task.status),
                "src": task.field("src"),
                "cal": task.field("cal"),
                "checked": True if task.field("checked") else None,
                "evidence": task.field("evidence"),
            },
        )
