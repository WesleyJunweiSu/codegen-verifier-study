"""Read-only portable research-skill packaging checks; never runs experiment code."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


def within(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    candidate.relative_to(root.resolve())
    if Path(relative).is_absolute():
        raise ValueError("Expected a repository-relative path")
    return candidate


def audit(root: Path) -> dict:
    errors = []
    checked = {"skills": 0, "local_links": 0, "source_files": 0, "tasks": 0, "commands": 0, "state": 0}

    def check_file(relative):
        try:
            target = within(root, relative)
            if not target.is_file():
                raise ValueError("Missing file")
            return target
        except (ValueError, OSError) as exc:
            errors.append(f"{relative}: {exc}")
            return None

    def read_json(relative):
        path = check_file(relative)
        if path is None:
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            errors.append(f"{relative}: {exc}")
            return {}

    registry = read_json("skills/registry.json")
    names = set()
    for field in ("runbook", "task_queue", "upstream_lock"):
        if not registry.get(field):
            errors.append(f"Missing registry field: {field}")
        else:
            check_file(registry[field])
    for skill in registry.get("skills", []):
        name = skill.get("name", "")
        if not name or name in names:
            errors.append(f"Missing/duplicate skill: {name}")
        names.add(name)
        path = check_file(skill.get("entrypoint", ""))
        if path is None:
            continue
        body = path.read_text(encoding="utf-8")
        if not re.match(r"\A---\nname: " + re.escape(name) + r"\ndescription: .+?\n---", body, re.S):
            errors.append(f"Invalid frontmatter/name: {name}")
        for link in re.findall(r"\]\(([^)]+)\)", body):
            if re.match(r"https?://|#|mailto:", link):
                continue
            target = link.split("#", 1)[0]
            try:
                resolved = (path.parent / target).resolve()
                resolved.relative_to(root.resolve())
                if not resolved.exists():
                    raise ValueError("Missing link target")
                checked["local_links"] += 1
            except (ValueError, OSError) as exc:
                errors.append(f"{name} -> {link}: {exc}")
        checked["skills"] += 1
    if registry.get("base_skill") not in names:
        errors.append("Unknown base skill")
    for skill in registry.get("skills", []):
        for command in skill.get("commands", []):
            script = command.split()[0] if command.split() else ""
            if not script.startswith("scripts/") or check_file(script) is None:
                errors.append(f"{skill.get('name')}: command script missing: {command}")
            else:
                checked["commands"] += 1
    if registry.get("state"):
        state = read_json(registry["state"])
        for field in ("updated_utc", "current_run_status", "next_gate", "protected", "never", "how_to_print"):
            if not state.get(field):
                errors.append(f"state file missing field: {field}")
        for field in ("current_run", "runtime_owner"):  # null is valid: no active run / no owner
            if field not in state:
                errors.append(f"state file missing field: {field}")
        if not state.get("current_run") or check_file(f"runs/{state['current_run']}/plan.json") is not None:
            checked["state"] = 1

    queue = read_json(registry.get("task_queue", "docs/research-agent/task-queue.json"))
    tasks = queue.get("tasks", [])
    task_ids = {task["id"] for task in tasks}
    if len(task_ids) != len(tasks):
        errors.append("Duplicate task IDs")
    dependencies = {}
    for task in tasks:
        dependencies[task["id"]] = task.get("depends_on", [])
        if not set(task.get("skills", [])).issubset(names):
            errors.append(f"Unknown skill in task {task['id']}")
        for dep in task.get("depends_on", []):
            if dep not in task_ids:
                errors.append(f"Unknown prerequisite {dep}")
        for relative in task.get("inputs", []):
            check_file(relative)
        checked["tasks"] += 1
    visiting, visited = set(), set()

    def visit(task_id):
        if task_id in visiting:
            raise ValueError(f"Task dependency cycle at {task_id}")
        if task_id in visited:
            return
        visiting.add(task_id)
        for dep in dependencies.get(task_id, []):
            visit(dep)
        visiting.remove(task_id)
        visited.add(task_id)

    try:
        for task_id in task_ids:
            visit(task_id)
    except ValueError as exc:
        errors.append(str(exc))

    lock = read_json(registry.get("upstream_lock", "docs/research-agent/upstream-lock.json"))
    if not lock.get("sources"):
        errors.append("No pinned upstream sources")
    for source in lock.get("sources", []):
        if not re.fullmatch(r"[0-9a-f]{40}", source.get("commit", "")):
            errors.append(f"Source commit not pinned: {source.get('id')}")
        for record in source.get("files", []):
            path = check_file(record["local_path"])
            if path is not None:
                raw = path.read_bytes()
                if len(raw) != record["bytes"] or hashlib.sha256(raw).hexdigest() != record["sha256"]:
                    errors.append(f"Source snapshot changed: {record['local_path']}")
                checked["source_files"] += 1
    return {"ok": not errors, "scope": "Static packaging only; no runtime/scientific verification", "checked": checked, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    result = audit(args.root.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
