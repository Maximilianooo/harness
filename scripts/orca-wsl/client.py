"""Run a role client in Bubblewrap with only its private MCP and HTTPS endpoints."""
import ipaddress
import json
import select
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from offline import bubblewrap
from settings import ROLES, Settings

guest=r"""
import os, socket, socketserver, subprocess, sys
class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.socket(socket.AF_UNIX) as upstream:
                upstream.connect('/channel/provider.sock')
                import select
                while True:
                    ready,_,_=select.select([self.request,upstream],[],[],60)
                    if not ready: return
                    for src in ready:
                        data=src.recv(65536)
                        if not data: return
                        (upstream if src is self.request else self.request).sendall(data)
        except OSError:
            return
role=sys.argv[1]
import threading
with socketserver.ThreadingTCPServer(('127.0.0.1',0),Relay) as proxy:
    threading.Thread(target=proxy.serve_forever,daemon=True).start()
    url='http://127.0.0.1:'+str(proxy.server_address[1])
    os.environ.update(HTTPS_PROXY=url,HTTP_PROXY=url,https_proxy=url,http_proxy=url)
    from pathlib import Path
    assert {line.split(':',1)[0].strip() for line in open('/proc/net/dev').readlines()[2:]} == {'lo'}
    fixture=Path('/bridge-mcp.py')
    if role=='codex':
        import shutil
        home=Path('/work/codex')
        home.mkdir(mode=0o700)
        shutil.copyfile('/profile/auth.json',home/'auth.json')
        (home/'config.toml').write_text('''approval_policy = "never"
[features]
shell_tool = false
unified_exec = false
mcp_lazy_stdio_startup = false
mcp_connection_sharing = false
[projects."/work"]
trust_level = "trusted"
[mcp_servers.ocr_offline]
required = true
startup_timeout_sec = 10
command = "/usr/bin/python3"
args = ["-I", "/bridge-mcp.py", "/role-channel/role.sock", "/role-channel/token", "--binding", "/role-channel/binding.json"]
enabled_tools = ["brief", "contract", "read_base", "edit", "baseline", "diff_check", "focused", "smoke", "report", "deliver"]
default_tools_approval_mode = "approve"
''')
        os.environ['CODEX_HOME']=str(home)
        args=['/cli','--no-daemon','--sandbox','read-only']
    else:
        cfg={"permission":{"*":"deny","ocr_offline_*":"allow"},
             "mcp":{"servers":{"ocr_offline":{"type":"local","command":["/usr/bin/python3","-I",str(fixture),"/role-channel/role.sock","/role-channel/token","--binding","/role-channel/binding.json"]}}}}
        import json
        provider=json.loads(Path('/provider-config.json').read_text())
        if provider.get("providers"):
            cfg["providers"]=provider["providers"]
        if provider.get("api_key_env"):
            os.environ[provider["api_key_env"]]=Path('/provider-key').read_text().strip()
        Path('/work/opencode.json').write_text(json.dumps(cfg))
        args=['/cli','mini','--standalone','--model',provider["model"]]
    raise SystemExit(subprocess.run(args,cwd='/work').returncode)
"""
class UnixServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
def run_client(settings, job, role_channel):
    role=ROLES[job]
    config=settings.roles[job]["client"]
    allowed=frozenset(config["provider_hosts"])
    if not allowed or any(not isinstance(host,str) or not host or "/" in host for host in allowed):
        raise ValueError("provider hosts must be exact DNS names")
    class Connect(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(15)
            line=self.rfile.readline(1024).split()
            if len(line)!=3 or line[0]!=b'CONNECT': return
            host,_,port=line[1].decode('ascii','ignore').rpartition(':')
            for _ in range(32):
                if self.rfile.readline(4096)==b'\r\n': break
            else: return
            if host not in allowed or port!='443':
                self.wfile.write(b'HTTP/1.1 403 Forbidden\r\n\r\n')
                return
            try:
                addr=next(a[4][0] for a in socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM) if ipaddress.ip_address(a[4][0]).is_global)
                with socket.create_connection((addr,443),timeout=10) as remote:
                    self.wfile.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                    while True:
                        ready,_,_=select.select([self.connection,remote],[],[],70)
                        if not ready: return
                        for src in ready:
                            data=src.recv(65536)
                            if not data: return
                            (remote if src is self.connection else self.connection).sendall(data)
            except (OSError,StopIteration):
                return
    with tempfile.TemporaryDirectory(prefix='w08-live-') as name:
        work=Path(name)
        (work/'probe.py').write_text(guest)
        channel=work/'channel'; channel.mkdir()
        (work/'scratch').mkdir()
        if context := settings.data.get("execution_context"):
            (work/"scratch"/"AGENTS.md").write_bytes(settings.path(context).read_bytes())
        provider={key:config[key] for key in ("model","providers","api_key_env") if key in config}
        (work/"provider.json").write_text(json.dumps(provider))
        with UnixServer(str(channel/'provider.sock'),Connect) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            cmd=bubblewrap()+[
                "--ro-bind","/etc/ssl","/etc/ssl",
                "--ro-bind",str(settings.path(config["binary"])),"/cli",
                "--bind",str(settings.path(config["profile"])),"/profile",
                "--ro-bind",str(channel),"/channel",
                "--ro-bind",str(work/"probe.py"),"/probe.py",
                "--bind",str(work/"scratch"),"/work",
                "--ro-bind",str(ROOT/"mcp.py"),"/bridge-mcp.py",
                "--ro-bind",str(role_channel),"/role-channel",
                "--ro-bind",str(work/"provider.json"),"/provider-config.json",
                "--chdir","/work"]
            if role=="codex":
                cmd+=["--ro-bind",str(settings.path(config["code_mode_host"])),"/codex-code-mode-host"]
            elif config.get("api_key_env"):
                cmd+=["--ro-bind",str(settings.path(config["api_key_file"])),"/provider-key"]
            for key,value in dict(PATH='/usr/bin:/bin',HOME='/profile',CODEX_HOME='/profile',XDG_CONFIG_HOME='/profile/config',XDG_DATA_HOME='/profile/data',XDG_STATE_HOME='/profile/state',XDG_CACHE_HOME='/profile/cache',OPENCODE_DISABLE_AUTOUPDATE='true',OPENCODE_DISABLE_MODELS_FETCH='true').items():
                cmd+=['--setenv',key,value]
            p=subprocess.run(cmd+['/usr/bin/python3','-I','-S','/probe.py',role])
            return p.returncode
def main():
    settings=Settings()
    job=sys.argv[1]
    if len(sys.argv)>2 and sys.argv[2] in {"--version","-v","-V","--help","-h"}:
        binary=str(settings.path(settings.roles[job]["client"]["binary"]))
        return subprocess.call([binary,*sys.argv[2:]])
    if Path.cwd().resolve()!=settings.workspace(job):
        raise SystemExit("Orca workspace does not match the client role")
    state=settings.role_state(job)
    channel=Path((state/"active-channel").read_text().strip()).resolve(strict=True)
    if channel.parent!=state.resolve() or channel.stat().st_mode & 0o077:
        raise SystemExit("private role channel is required")
    if (channel/"role").read_text().strip()!=job:
        raise SystemExit("role channel does not match client")
    stop=threading.Event()

    def serve_role():
        binding,token=channel/"binding.json",channel/"token"
        while not stop.wait(.1):
            if not (binding.is_file() and token.is_file()):
                continue
            command=[sys.executable,"-I",str(ROOT/"channel.py"),job,
                     str(binding),str(channel/"role.sock"),str(token)]
            with subprocess.Popen(command) as child:
                while child.poll() is None and not stop.wait(.1):
                    pass
                if child.poll() is None:
                    child.terminate()
            return

    worker=threading.Thread(target=serve_role,daemon=True)
    worker.start()
    try:
        return run_client(settings,job,channel)
    finally:
        stop.set()
        worker.join(3)

if __name__=="__main__":
    raise SystemExit(main())
