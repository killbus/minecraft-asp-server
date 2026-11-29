# Backend Development Guidelines

> Best practices for backend development in this project.

---

## Overview

This directory contains guidelines for backend development. Fill in each file with your project's specific conventions.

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
| [Single-world Startup](./single-world-start.md) | Native primary-save selection and complete offline snapshots | Active |
| [Instance Lifecycle](./instance-lifecycle.md) | Isolated instances, ownership, switch transactions and snapshot namespaces | Active; optional native acceptance evidence |
| [Deployment Backup](./deployment-backup.md) | Catalog2 policy, layout5 recovery, admission observations, tooling identity and standalone history | Active; native gameplay acceptance separate |
| [Admission Observation](./admission-observation.md) | Safe archival status without granting runtime admission | Active |
| [Admission Publication](./admission-publication.md) | Optional reviewed evidence bundle and offline publication transaction | Active |
| [Python Entry Environment](./python-entry-environment.md) | Explicit interpreter propagation and actual detached-owner identity | Active |
| [Resource Pack Assets](./resource-pack-assets.md) | Deployment publication, immutable ZIPs and selected-instance protection | Active |
| [Runtime Inventory](./runtime-inventory.md) | `runtime.lock.json`, read-only verification, installer contract | Active |
| [Configuration Bundle](./config-bundle.md) | Tracking `server/` config as source, rendering secrets, apply contract | Active |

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
