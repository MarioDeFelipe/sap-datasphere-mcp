# v2.0.4 — tool labels

Every tool now tells the client whether it only reads or can change something.
No tool behaves differently.

---

## What changed

All 49 tools (39 advertised by default) carry a title and MCP tool annotations:
`readOnlyHint` and `destructiveHint`. Before this release none did, so a client
had to guess from the description.

**44 tools only read.** The other five change the tenant:

| Tool | Destructive | Safe to repeat | Why |
|---|---|---|---|
| `run_task_chain` | Yes | No | The chain can overwrite or delete data in its targets |
| `create_database_user` | No | No | Adds a user and changes no existing one |
| `update_database_user` | Yes | Yes | Replaces the current definition |
| `reset_database_user_password` | Yes | No | The old password stops working |
| `delete_database_user` | Yes | Yes | Removes the user |

A tool added without a label is reported as destructive, so the client asks
instead of running it silently.

## What this does not do

Annotations are hints for the client. The server does not enforce them, so keep
your client's permission prompts on for the five tools above.

## How the labels are checked

`tests/test_tool_annotations.py` works out from the code which handlers send
something other than a GET or run a changing `datasphere dbusers` command, and
fails if one of them is labelled read-only.
