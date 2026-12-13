"""Minimal Todoist API v1 client (stdlib only)."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional

BASE = "https://api.todoist.com/api/v1"
TIMEOUT = 15


class TodoistError(Exception):
    pass


@dataclass
class Task:
    content: str
    project: str = ""
    due: str = ""
    priority: int = 1
    overdue_days: int = 0


class TodoistClient:
    def __init__(self, token: str) -> None:
        self.token = token.strip()
        self._projects = {}  # id -> name

    # -- http ---------------------------------------------------------
    def _get(self, path: str, params: Optional[dict] = None) -> dict:
        url = BASE + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            raise TodoistError(str(exc)) from exc

    def _pages(self, path: str, params: Optional[dict] = None) -> List[dict]:
        out, cursor = [], None
        while True:
            p = dict(params or {})
            p["limit"] = 200
            if cursor:
                p["cursor"] = cursor
            data = self._get(path, p)
            out.extend(data.get("results", []))
            cursor = data.get("next_cursor")
            if not cursor:
                return out

    # -- data ---------------------------------------------------------
    def projects(self) -> dict:
        if not self._projects:
            self._projects = {p["id"]: p["name"] for p in self._pages("/projects")}
        return self._projects

    def today(self) -> List[Task]:
        """Overdue + today's tasks, most urgent first."""
        if not self.token:
            raise TodoistError("未配置 Todoist Token")
        projects = self.projects()
        now = datetime.now()
        today = now.date()
        tasks: List[Task] = []
        for t in self._pages("/tasks"):
            due = t.get("due") or {}
            raw = due.get("datetime") or due.get("date")
            if not raw:
                continue
            try:
                d = datetime.fromisoformat(raw).date() if "T" in raw else date.fromisoformat(raw)
            except ValueError:
                continue
            if d > today:
                continue
            overdue = (today - d).days
            label = "今天" if overdue == 0 else ("昨天" if overdue == 1 else f"{d.month}/{d.day}")
            if due.get("datetime"):
                label = datetime.fromisoformat(due["datetime"]).strftime("%H:%M")
            tasks.append(Task(
                content=t.get("content", ""),
                project=projects.get(t.get("project_id"), ""),
                due=label,
                priority=int(t.get("priority", 1)),
                overdue_days=overdue,
            ))
        tasks.sort(key=lambda x: (-x.overdue_days, -x.priority, x.due))
        return tasks
