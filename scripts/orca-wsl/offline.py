"""Offline Bubblewrap execution with read-only inputs and scoped evidence."""
from pathlib import Path


def bubblewrap():
    return ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/home",
            "--setenv", "HOME", "/home"]


def offline_python(settings):
    environment = settings.python.parent.parent
    interpreter = settings.python.resolve(strict=True)
    python_home = interpreter.parent.parent
    command = bubblewrap()
    if not interpreter.is_relative_to(Path("/usr")):
        command += ["--ro-bind", str(python_home), str(python_home)]
    return command + ["--ro-bind", str(environment), "/venv",
                      "--setenv", "PATH", "/venv/bin:/usr/bin:/bin",
                      "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
                      "--setenv", "PIP_NO_INDEX", "1"]


def offline_command(settings, role, args, *, evidence=False):
    command = offline_python(settings)
    command += ["--ro-bind", str(settings.workspace(role)), "/work", "--chdir", "/work"]
    if evidence:
        command += ["--bind", str(settings.evidence(role)), "/evidence"]
    return command + ["--", *args]
