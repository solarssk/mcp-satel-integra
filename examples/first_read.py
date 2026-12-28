"""Run from the checkout root or /app. No ETHM connection or model needed."""

import asyncio
import json
import sys

from mcp import Client, StdioServerParameters


async def main():
    server = StdioServerParameters(
        command=sys.executable,
        args=["server.py"],
        env={
            "MCP_TRANSPORT": "stdio",
            "SATEL_EDIT_PROFILES": "0",
            "SATEL_HOST": "",
            "SATEL_PORT": "",
            "SATEL_MODE": "",
            "SATEL_KEY_FILE": "",
        },
    )
    async with Client(server, read_timeout_seconds=15) as client:
        tools = (await client.list_tools()).tools
        print(f"tools={len(tools)}")
        for name, args in [
            ("capabilities", {}),
            ("explain_code", {"domain": "event", "code": 401}),
        ]:
            reply = await client.call_tool(name, args)
            if reply.is_error:
                raise RuntimeError(f"{name} failed")
            data = reply.structured_content or json.loads(reply.content[0].text)
            if name == "capabilities":
                print(f"groups={len(data['groups'])}")
                for key in ("configured", "panel_writes", "profile_edit"):
                    print(f"{key}={json.dumps(data[key])}")
            else:
                for variant in data["variants"]:
                    flag = json.dumps(variant["restore"])
                    print(f"401 restore={flag}  {variant['label']}")


if __name__ == "__main__":
    asyncio.run(main())
