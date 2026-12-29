"""Run both image entry points offline with synthetic credentials."""

import json
from pathlib import Path
import secrets
import signal
import subprocess
import tempfile
import time

IMAGE = "mcp-satel-integra:ci"
BASE = ["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop=ALL"]
INIT = {"protocolVersion": "2025-11-25", "capabilities": {},
        "clientInfo": {"name": "offline", "version": "1"}}


def run(*args, data=None):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, check=True,
                          text=True, timeout=30).stdout.strip()


def rpc(method, params, number):
    return json.dumps(dict(jsonrpc="2.0", id=number, method=method, params=params))


def check(call):
    assert "serverInfo" in call(rpc("initialize", INIT, 1))["result"]
    discovered = call(rpc("tools/list", {}, 2))["result"]["tools"]
    tools = {t["name"]: t for t in discovered}
    assert len(discovered) == len(tools)
    assert set(tools) == {
        "capabilities", "explain_code", "panel_info", "get_status", "get_device", "get_event",
        "get_troubles", "get_system_status", "get_temperature", "get_output_power",
        "list_profiles", "run_profile",
        "get_inventory", "get_partition_settings", "get_event_history",
        "get_status_report", "get_diagnostics", "get_changed_reports", "search_catalog",
        "get_resource_report", "get_active_devices", "get_measurements", "get_status_delta",
        "get_resource_history", "get_zone_map", "get_alarm_report", "get_fault_report", "preview_partition_control",
    }
    assert all(t["annotations"]["readOnlyHint"] for t in tools.values())
    status = tools["get_status"]["inputSchema"]["properties"]["group"]["enum"]
    trouble = tools["get_troubles"]["inputSchema"]["properties"]
    assert trouble["part"]["enum"] == list(range(1, 9))
    assert trouble["memory"]["type"] == "boolean"
    assert trouble["memory"]["default"] is False
    assert {"masked_zones", "partition_fire_alarm_memory", "zone_no_violation_trouble"} <= set(status)
    reply = call(rpc("tools/call", {"name": "capabilities", "arguments": {}}, 3))
    result = reply["result"]
    assert not result.get("isError")
    payload = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    assert payload["panel_writes"] is False
    assert payload["configured"] is False
    assert payload["profile_edit"] is False
    assert len(payload["groups"]) == len(status) == 32
    assert set(payload["groups"]) == set(status)


def stdio():
    with subprocess.Popen([*BASE, "-i", IMAGE], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as proc:
        def call(line):
            print(line, file=proc.stdin, flush=True)
            result = json.loads(proc.stdout.readline())
            if result["id"] == 1:
                print('{"jsonrpc":"2.0","method":"notifications/initialized"}',
                      file=proc.stdin, flush=True)
            return result
        try:
            check(call)
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
        assert proc.returncode == 0


CLIENT = """
import httpx
import sys
from pathlib import Path
headers = {"Accept":"application/json, text/event-stream", "Content-Type":"application/json"}
url = "http://127.0.0.1:8000/mcp"
body = sys.stdin.read()
assert httpx.post(url, content=body, headers=headers).status_code == 401
assert httpx.post(url, content=body, headers={**headers, "Authorization": "Bearer invalid"}).status_code == 401
old = Path("/run/previous-token")
if old.exists():
    headers["Authorization"] = "Bearer " + old.read_text()
    assert httpx.post(url, content=body, headers=headers).status_code == 401
headers["Authorization"] = "Bearer " + Path("/run/secrets/token").read_text()
assert httpx.post(url, content=body, headers={**headers, "Origin": "https://portal.invalid"}).status_code == 403
assert httpx.post(url, content=body, headers={**headers, "Host": "unexpected.invalid"}).status_code == 421
response = httpx.post(url, content=body, headers=headers)
response.raise_for_status()
print(response.text)
"""


def terminate(signum, _frame):
    raise SystemExit(128 + signum)


def http(token, previous=None):
    token.write_text(secrets.token_hex(32))
    token.chmod(0o444)
    mounts = ["-v", f"{token}:/run/secrets/token:ro"]
    if previous:
        mounts += ["-v", f"{previous}:/run/previous-token:ro"]
    cid = run(*BASE, "-d", *mounts,
              "-e", "MCP_TRANSPORT=streamable-http", "-e", "MCP_TOKEN_FILE=/run/secrets/token",
              "-e", "MCP_HOSTS=127.0.0.1:8000,satel:8000", IMAGE)
    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        for _ in range(30):
            try:
                run("docker", "exec", cid, "python", "-c",
                    "import socket, sys; sys.exit(bool(socket.socket().connect_ex(('127.0.0.1',8000))))")
                break
            except subprocess.CalledProcessError:
                time.sleep(0.5)
        check(lambda data: json.loads(run("docker", "exec", "-i", cid,
                                          "python", "-c", CLIENT, data=data)))
        root = Path(__file__).resolve().parents[1]
        example = (root / "examples/check_http.py").read_text(encoding="utf-8")
        output = run("docker", "exec", "-i", cid, "python", "-", data=example)
        assert "unauthenticated=401" in output and "tools=28" in output
        for guide in ("docs/http.md", "docs/http.pl.md"):
            assert output in (root / guide).read_text(encoding="utf-8")
    finally:
        signal.signal(signal.SIGTERM, previous)
        run("docker", "rm", "-f", cid)


if __name__ == "__main__":
    assert run(*BASE, "--entrypoint", "id", IMAGE, "-u") == "10001"
    stdio()
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        key = directory / "ethm-key"
        key.write_text("synthetic\n")
        key.chmod(0o444)
        run(*BASE, "-v", f"{key}:/run/ethm-key:ro",
            "-e", "SATEL_MODE=encrypted", "-e", "SATEL_KEY_FILE=/run/ethm-key",
            "--entrypoint", "python", IMAGE, "-c",
            "import panel; assert panel.session() is not None")
        fixture = Path(__file__).with_name("encrypted_smoke.py").resolve()
        for mode, keys in (("isolated-plaintext", []),
                           ("encrypted", ["-v", f"{key}:/run/ethm-key:ro"])):
            print(run(*BASE, "--security-opt=no-new-privileges:true",
                      "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
                      *keys, "-v", f"{fixture}:/run/ethm-smoke.py:ro",
                      "-e", "PYTHONPATH=/app", "--entrypoint", "python",
                      IMAGE, "/run/ethm-smoke.py", "--mode", mode))
        token = directory / "token"
        http(token)
        http(directory / "rotated-token", previous=token)
