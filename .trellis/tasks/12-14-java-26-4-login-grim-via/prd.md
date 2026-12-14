# Isolate Java 26.4 login disconnects with Grim and ViaVersion

## Goal

Determine whether Grim and its bundled PacketEvents contribute to the Java
26.4 disconnect reported as `Received unknown packet id 1149`. Identify a
tested combination for Paper 26.3 with Grim enabled, or report what remains
unresolved. Evaluate Paper 26.2 separately.

## Background

The user reported the failure on production `mc263` and reproduced it on
local `trials` with both ViaVersion 5.13.0 and 5.13.1-SNAPSHOT build 1159.
The earlier direct-connect timeout was resolved before those login tests.
See [observations and upstream evidence](research/login.md).

## Requirements

- R1. Compare like-for-like local runs with the original Grim build, without
  Grim as a diagnostic control, and with a verified candidate where available.
  Preserve the same Java client, Via versions and compression within each pair.
- R2. Record actual client and server outcomes by Paper version, including
  unsuccessful reproductions and differences from the reported environment.
- R3. Use disposable Windows loopback fixtures only. Protect existing saves,
  plugin data, profile locks and host settings. Do not change production.

## Acceptance Criteria

- [ ] AC1 (R1, R2): For each server line, record exact builds, bundled
  PacketEvents, compression, client build/mods and each comparison's outcome.
  Identify blocked or untested cases explicitly.
- [ ] AC2 (R2): A passing candidate requires Grim enabled, the 26.4 client
  entering the world and reconnecting successfully, matching server join logs,
  and a successful native-version login. Boot or status ping alone is insufficient.
- [ ] AC3 (R2, R3): Report separate recommendations for 26.2 and 26.3, with
  evidence and limits. Record clean shutdown and unchanged original inputs.

## Out of scope

Production access or rollout, permanent removal of Grim, shared baseline
changes, standalone PacketEvents installation, world migration, FRP and
Bedrock validation are excluded.
