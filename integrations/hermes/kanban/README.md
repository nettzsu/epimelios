# Kanban reviews

After [setup](../../../docs/setup.md), start the worker as the Hermes user
in the project directory. **Skip this on NixOS** if `kanban.enable` is on.

```sh
epimelios kanban --watch
```

The worker creates the `herdr` board on first run. Ask Hermes:

> Create a scratch task on herdr. Assign it to antigravity and ask it to
> review the README for outdated examples.

Or create the same card from the terminal:

```sh
hermes kanban --board herdr create "Review the README for outdated examples" --assignee antigravity --workspace scratch
```

Open `result.md` on the card when it reaches `review`. Use `antigravity`
(not `agy`), `codex` or `opencode`. The worker asks agents not to edit files;
this is not a sandbox. Use trusted projects and cards only.

[Card stuck or worker not starting?](../../../docs/kanban.md)
