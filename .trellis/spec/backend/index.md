# Backend Development Guidelines

> Best practices for backend development in this project.

---

## Overview

This repository deploys Paper instances using Python lifecycle tools and
declarative profile bundles. Active contracts below describe the implemented
system. Rows marked `To fill` are scaffolding, not established project rules.

## Pre-Development Checklist

- Adding or upgrading a plugin: start with [Plugin Integration](./plugin-integration.md),
  then read its linked runtime/configuration contracts. It identifies the file
  owners, bounded upstream questions and existing validation entry points.
- Deployment commands and local profile layout: use
  [INSTANCE-SOP.md](../../../docs/INSTANCE-SOP.md). Public `baselines/` are
  reference bundles; ignored `profiles/` are the actual selected inputs.
- Save selection and resource packs: use
  [SINGLE-WORLD-SOP.md](../../../docs/SINGLE-WORLD-SOP.md) and the relevant
  active specs. `ASP-SOP.md` is historical; it does not define current plugin
  inventory or current command signatures.
- Read only the active contracts affected by the change. Put release-specific
  research in task notes; keep reusable contracts in this directory.

---

## Guidelines Index

| Guide | Description | Status |
|-------|-------------|--------|
| [Directory Structure](./directory-structure.md) | Module organization and file layout | To fill |
| [Database Guidelines](./database-guidelines.md) | ORM patterns, queries, migrations | To fill |
| [Error Handling](./error-handling.md) | Error types, handling strategies | To fill |
| [Quality Guidelines](./quality-guidelines.md) | Code standards, forbidden patterns | To fill |
| [Logging Guidelines](./logging-guidelines.md) | Structured logging, log levels | To fill |
| [frpc Scenes](./frpc-scenes.md) | Declarative optional frpc process composition | Active |
| [Single-world Startup](./single-world-start.md) | Native primary-save selection and single-world enforcement | Active |
| [World Tick Migration](./world-tick-migration.md) | Offline legacy scheduled-tick normalization, safety bounds, and artifact ownership | Active |
| [Instance Lifecycle](./instance-lifecycle.md) | Isolated instances, OS leases, direct JVM launch and per-instance snapshots | Active |
| [Deployment Backup](./deployment-backup.md) | Duplicacy-native catalog v2 policy, offline state-only snapshots, mirrors and verification | Active |
| [Historical Admission Observation](./admission-observation.md) | Frozen layout5 archive semantics, standalone verification only | Historical |
| [Python Entry Environment](./python-entry-environment.md) | Explicit interpreter propagation across wrappers and tmux panes | Active |
| [Resource Pack Assets](./resource-pack-assets.md) | Deployment publication, immutable ZIPs and selected-instance protection | Active |
| [Runtime Inventory](./runtime-inventory.md) | `runtime.lock.json`, read-only verification, installer contract | Active |
| [Configuration Bundle](./config-bundle.md) | Tracking `server/` config as source, rendering secrets, apply contract | Active |
| [Plugin Integration](./plugin-integration.md) | Baseline file owners, upstream research scope, permissions/commands and validation | Active |

---

## How to Fill These Guidelines

For each guideline file:

1. Document your project's **actual conventions** (not ideals)
2. Include **code examples** from your codebase
3. List **forbidden patterns** and why
4. Add **common mistakes** your team has made

The goal is to help AI assistants and new team members understand how YOUR project works.

---

**Language**: All documentation should be written in **English**.
