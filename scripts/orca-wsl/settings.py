"""Load operator-owned isolation configuration, never supplied by a worker."""
import json
import os
from pathlib import Path
import re

ROLES = {"implementation": "codex", "test": "opencode"}


def relative_path(value):
    path = Path(value)
    if path.is_absolute() or value != path.as_posix() or not path.parts or any(
        part in {"..", ".git"} for part in path.parts
    ) or chr(92) in value or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(f"invalid repository-relative path: {value!r}")
    return path


def overlaps(left, right):
    return left == right or left in right.parents or right in left.parents


class Settings:
    def __init__(self):
        source = Path(os.environ["ORCA_WSL_CONFIG"]).resolve(strict=True)
        self.directory = source.parent
        self.data = json.loads(source.read_text())
        self.base = self.data["base"]
        self.contract_sha256 = self.data["contract_sha256"]
        self.state = self.path(self.data["state"])
        self.orca = self.path(self.data["orca"])
        self.python = self.directory / self.data["python"]
        if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", self.base):
            raise ValueError("BASE must be a full Git object ID")
        self.roles = self.data["roles"]
        if set(self.roles) != set(ROLES):
            raise ValueError("exactly the implementation and test roles are required")
        a, b = (self.workspace(role) for role in ROLES)
        if a == b or a in b.parents or b in a.parents:
            raise ValueError("role repositories must be separate")
        for role, config in self.roles.items():
            repo = self.workspace(role)
            entries = self.candidates(role)
            if not entries:
                raise ValueError(f"{role}: at least one candidate path is required")
            seen = set()
            for item in entries:
                path = relative_path(item["path"])
                if path.suffix != ".py" or path in seen or item["operation"] not in {"modify", "create", None}:
                    raise ValueError(f"{role}: invalid or duplicate candidate path: {path}")
                if item["operation"] is None and "candidates" in config:
                    raise ValueError(f"{role}: each candidate requires modify or create")
                seen.add(path)
            if not (repo/".git").is_dir() or (repo/".git").is_symlink():
                raise ValueError(f"{role}: an independent Git object store is required")
            if (repo/".git/objects/info/alternates").exists():
                raise ValueError(f"{role}: shared Git object stores are forbidden")
        profiles = [self.path(self.roles[role]["client"]["profile"]) for role in ROLES]
        left, right = profiles
        if left == right or left in right.parents or right in left.parents:
            raise ValueError("provider profiles must be separate")
        keys = []
        for role, config in self.roles.items():
            profile = self.path(config["client"]["profile"])
            if not profile.is_dir() or profile.stat().st_mode & 0o077:
                raise ValueError(f"{role}: provider profile must be a private directory")
            if any(profile == repo or profile in repo.parents or repo in profile.parents for repo in (a, b)):
                raise ValueError(f"{role}: provider profile must be outside the repositories")
            if key_file := config["client"].get("api_key_file"):
                key = self.path(key_file)
                keys.append(key)
                if not key.is_file() or key.stat().st_mode & 0o077:
                    raise ValueError(f"{role}: provider key must be a private file")
                if any(key.is_relative_to(repo) for repo in (a, b)):
                    raise ValueError(f"{role}: provider key must be outside the repositories")
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.state.stat().st_mode & 0o077:
            raise ValueError("state directory must be private")
        outputs = [self.path(self.roles[role].get("evidence", str(self.role_state(role) / "output")))
                   for role in ROLES]
        inputs = [source, self.path(self.data["contract"]),
                  *(self.path(config["card"]) for config in self.roles.values())]
        private_paths = (a, b, *profiles, *keys, *inputs)
        if overlaps(*outputs) or any(overlaps(path, private) for path in outputs for private in private_paths):
            raise ValueError("role evidence directories must be distinct and outside workspaces and profiles")
        for role, output in zip(ROLES, outputs):
            protected = self.role_state(role)
            if (overlaps(output, protected / "evidence") or output == protected
                    or (protected in output.parents and output != protected / "output")):
                raise ValueError("role output must not expose broker state")
            peer_state = self.role_state(next(other for other in ROLES if other != role))
            if overlaps(output, peer_state) or output in self.state.parents or output == self.state:
                raise ValueError("role output must not expose peer or shared state")
            output.mkdir(mode=0o700, parents=True, exist_ok=True)
            if output.stat().st_mode & 0o077:
                raise ValueError(f"{role}: evidence directory must be private")


    def path(self, value):
        return (self.directory / value).resolve()

    def workspace(self, role):
        return self.path(self.roles[role]["workspace"])

    def role_state(self, role):
        return self.state / role


    def candidates(self, role):
        config = self.roles[role]
        if "candidates" in config:
            if "candidate" in config or not isinstance(config["candidates"], list):
                raise ValueError(f"{role}: candidates must be a list and replace candidate")
            return config["candidates"]
        return [{"path": config["candidate"], "operation": None}]

    def evidence(self, role):
        return self.path(self.roles[role].get("evidence", str(self.role_state(role) / "output")))
