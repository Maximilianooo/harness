"""Load operator-owned isolation configuration, never supplied by a worker."""
import json
import os
from pathlib import Path
import re

ROLES = {"implementation": "codex", "test": "opencode"}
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
            repo, candidate = self.workspace(role), Path(config["candidate"])
            if candidate.is_absolute() or ".." in candidate.parts or candidate.suffix != ".py":
                raise ValueError(f"{role}: candidate must be a relative Python file")
            if not (repo/".git").is_dir():
                raise ValueError(f"{role}: an independent Git object store is required")
            if (repo/".git/objects/info/alternates").exists():
                raise ValueError(f"{role}: shared Git object stores are forbidden")
        profiles = [self.path(self.roles[role]["client"]["profile"]) for role in ROLES]
        left, right = profiles
        if left == right or left in right.parents or right in left.parents:
            raise ValueError("provider profiles must be separate")
        for role, config in self.roles.items():
            profile = self.path(config["client"]["profile"])
            if not profile.is_dir() or profile.stat().st_mode & 0o077:
                raise ValueError(f"{role}: provider profile must be a private directory")
            if any(profile == repo or profile in repo.parents or repo in profile.parents for repo in (a, b)):
                raise ValueError(f"{role}: provider profile must be outside the repositories")
            if key_file := config["client"].get("api_key_file"):
                key = self.path(key_file)
                if not key.is_file() or key.stat().st_mode & 0o077:
                    raise ValueError(f"{role}: provider key must be a private file")
                if any(key.is_relative_to(repo) for repo in (a, b)):
                    raise ValueError(f"{role}: provider key must be outside the repositories")
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.state.stat().st_mode & 0o077:
            raise ValueError("state directory must be private")

    def path(self, value):
        return (self.directory / value).resolve()

    def workspace(self, role):
        return self.path(self.roles[role]["workspace"])

    def role_state(self, role):
        return self.state / role
