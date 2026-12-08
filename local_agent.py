"""Run read commands against the signed-in shell over a local Unix socket."""

from contextlib import contextmanager
import fcntl
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import socket
from socketserver import StreamRequestHandler, ThreadingUnixStreamServer
import stat
import threading

from company_shell import CompanyShell
from game_reads import APIError


COMMANDS = (
    "overview", "financials", "sectors", "tax", "market", "portfolio",
    "shares", "bonds", "history", "ads", "election", "personal", "raw", "bloomberg", "refresh",
)
WORKSPACE = Path(__file__).resolve().parent
WORKSPACE_ID = sha256(os.fsencode(WORKSPACE)).hexdigest()[:16]
DIRECTORY = Path("/tmp") / f"ahd-shell-{os.getuid()}-{WORKSPACE_ID}"
SOCKET = DIRECTORY / "control.sock"
REQUEST_LIMIT = 4096


class AgentRequest(StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        try:
            raw = self.rfile.readline(REQUEST_LIMIT + 1)
            if len(raw) > REQUEST_LIMIT or not raw.endswith(b"\n"):
                raise APIError("Invalid request size.")
            request = json.loads(raw)
            if not isinstance(request, dict):
                raise APIError("Expected a command object.")
            command, args, company = (request.get("command"), request.get("args", ""), request.get("company"))
            if (command not in COMMANDS or not isinstance(args, str) or "\n" in args
                    or (company is not None and not isinstance(company, str))):
                raise APIError("Invalid or unavailable agent command.")
            parent = self.server.shell
            output = StringIO()
            report = CompanyShell(parent.cookie, company or parent.company_id, stdout=output,
                                  cache=parent.cache, cache_lock=parent.cache_lock)
            report.onecmd(f"{command} {args}")
            payload = {"ok": not report.failed, "output": output.getvalue()}
        except (APIError, KeyError, TypeError, ValueError, OSError) as error:
            payload = {"ok": False, "output": f"Agent request failed · {error}\n"}
        try:
            self.wfile.write(json.dumps(payload, ensure_ascii=False).encode() + b"\n")
        except OSError:
            pass


class AgentServer(ThreadingUnixStreamServer):
    daemon_threads = True


@contextmanager
def serve_agent(shell):
    DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    directory = DIRECTORY.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid() or directory.st_mode & 0o077:
        raise APIError("The agent socket needs a private directory owned by your user.")
    with (DIRECTORY / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise APIError("An AHD shell is already open for this workspace.") from None
        if SOCKET.is_socket():
            SOCKET.unlink()
        with AgentServer(str(SOCKET), AgentRequest) as server:
            server.shell = shell
            try:
                SOCKET.chmod(0o600)
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    yield
                finally:
                    server.shutdown()
                    worker.join()
            finally:
                SOCKET.unlink(missing_ok=True)


def run_agent(command, args, company):
    request = json.dumps({"command": command, "args": " ".join(args), "company": company})
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(180)
        try:
            connection.connect(str(SOCKET))
        except (FileNotFoundError, ConnectionRefusedError):
            raise APIError("Open the signed-in shell in another terminal first.") from None
        connection.sendall(request.encode() + b"\n")
        with connection.makefile("rb") as response:
            reply = json.loads(response.readline())
    print(reply["output"], end="")
    return 0 if reply["ok"] else 1
