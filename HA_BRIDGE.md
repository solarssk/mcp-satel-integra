# Experimental Home Assistant shared-owner read bridge

Use a single integration-channel owner. When the native Home Assistant
`satel_integra` integration owns the ETHM session, this optional companion
can reuse its existing controller for individual typed reads. It neither
creates a second TCP connection nor changes the native integration.
The standalone STDIO and Streamable HTTP server is unchanged.

This is an experimental Home Assistant WebSocket adapter, not an additional
MCP transport. An existing authorized HA MCP server or WebSocket client
can invoke it if that client supports custom commands. No new HTTP endpoint,
token, integration key or installer code is needed.

## Isolated bench setup

Only install on a test Home Assistant instance whose native integration uses
`satel-integra==1.7.1` or `satel-integra==1.8.0` and exposes the compatible config entry runtime client.
Other library versions fail closed during setup. Native integration internals
can change independently of the library, so a loaded entry without a compatible
controller also fails closed. The integration is not certified and has not
yet been validated against a running Home Assistant instance.

1. Copy the `custom_components/satel_mcp_bridge` directory into the test
   Home Assistant configuration directory under `custom_components`.
2. Add `satel_mcp_bridge:` to the test instance's YAML configuration.
3. Validate the configuration and restart **the test instance**. Keep the
   native SATEL integration enabled. Do not change ETHM or encryption settings.
4. Send an authenticated administrator WebSocket command using the actual
   native SATEL config entry ID, substituting it for the synthetic value:

   ```json
   {
     "id": 42,
     "type": "satel_mcp_bridge/read",
     "entry_id": "test-entry",
     "operation": "panel_info"
   }
   ```

Allowed operations:

| Operation | Device number |
| --- | --- |
| `panel_info` | Omit |
| `clock` (1.8.0 only) | Omit |
| `zone_info` | 1–256 |
| `partition_info` | 1–32 |
| `output_info` | 1–256 |
| `temperature` | 1–256 |

Individual responses contain `status: ok` and a small explicit `data` object.
The clock operation explicitly returns `unsupported` on 1.7.1, which has no typed clock read. Unavailable readings, unloaded entries and unsupported hardware are never
treated as empty successful responses. A second request while the first is
pending returns `busy`. A timed-out client receives `timeout`; the bridge
retains its occupied slot until the native queued read completes. No retries,
background polls, raw frames, event history, arm/disarm, output control or
configuration writes are implemented. The clock response is local panel time,
not UTC. Zone and partition extended metadata support depends on the panel.

Only administrators can invoke the command. Do not publish returned names,
firmware, readings, entry IDs or panel details to public issues or logs.
The existing HA entities remain the source for monitored status. Do not
expose the command through a shared MCP portal to unauthorized users.

## Acceptance and removal

Verify denied non-admin access, concurrent calls, a native integration reload,
a disconnected controller, unsupported commands, and native entity availability
during reads on an isolated bench. Compare each successful response to the
panel and confirm there is only one ETHM connection. The offline unit tests
stub Home Assistant registration and the native controller; they are not a
substitute for this acceptance test. Track coexistence in issue #6.

Remove the YAML entry and custom component from the test configuration,
then validate and restart the test instance. No native SATEL configuration
or panel settings need to be restored.
