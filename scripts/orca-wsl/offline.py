"""Offline Bubblewrap execution with a role repository and read-only Python."""
from pathlib import Path

def bubblewrap():
    return ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/home",
            "--setenv", "HOME", "/home"]

def offline_command(settings, role, args):
    environment = settings.python.parent.parent
    interpreter = settings.python.resolve(strict=True)
    python_home = interpreter.parent.parent
    command = bubblewrap()
    if not interpreter.is_relative_to(Path("/usr")):
        command += ["--ro-bind", str(python_home), str(python_home)]
    command += ["--ro-bind", str(environment), "/venv",
                "--bind", str(settings.workspace(role)), "/work", "--chdir", "/work",
                "--setenv", "PATH", "/venv/bin:/usr/bin:/bin",
                "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
                "--setenv", "PIP_NO_INDEX", "1"]
    return command + ["--", *args]
