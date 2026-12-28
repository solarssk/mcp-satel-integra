"""Run inside the stock Compose service. Only reads server capabilities."""

import json
from pathlib import Path

import httpx


def main():
    headers = {"Host": "satel:8000", "Accept": "application/json, text/event-stream"}
    url = "http://127.0.0.1:8000/mcp"
    with httpx.Client(headers=headers, trust_env=False, timeout=10) as client:
        if client.post(url, json={}).status_code != 401:
            raise RuntimeError("Expected HTTP 401 without a credential")
        print("unauthenticated=401")
        token = Path("/run/secrets/token").read_text().strip()
        client.headers["Authorization"] = "Bearer " + token

        def request(method, params, number):
            body = {"jsonrpc": "2.0", "method": method, "params": params}
            if number is not None:
                body["id"] = number
            response = client.post(url, json=body)
            response.raise_for_status()
            if number is not None:
                return response.json()["result"]

        init = request("initialize", {
            "protocolVersion": "2025-11-25",
            "clientInfo": {"name": "local-check", "version": "1"},
            "capabilities": {},
        }, 1)
        client.headers["MCP-Protocol-Version"] = init["protocolVersion"]
        request("notifications/initialized", {}, None)
        tools = request("tools/list", {}, 2)["tools"]
        print(f"tools={len(tools)}")
        result = request("tools/call", {"name": "capabilities", "arguments": {}}, 3)
        if result.get("isError"):
            raise RuntimeError("capabilities failed")
        data = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        print(f"groups={len(data['groups'])}")
        for key in ("configured", "panel_writes", "profile_edit"):
            print(f"{key}={json.dumps(data[key])}")


if __name__ == "__main__":
    main()
