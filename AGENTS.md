# Agent Instructions

`CLAUDE.md` holds this project's instructions for AI coding agents: issue
tracking with **bd** (beads), the build and test commands, the architecture
overview, and the session-completion protocol. Read it first. Everything
below is additional and applies to any agent, whatever tool it runs under.

## Non-interactive shell commands

**Always use non-interactive flags** with file operations. `cp`, `mv` and
`rm` may be aliased to `-i` on some systems, which hangs an agent
indefinitely waiting for a `y/n` that never comes.

```bash
cp -f source dest           # NOT: cp source dest
mv -f source dest           # NOT: mv source dest
rm -f file                  # NOT: rm file
rm -rf directory            # NOT: rm -r directory
cp -rf source dest          # NOT: cp -r source dest
```

Other commands that may prompt:

| Command | Flag |
|---|---|
| `scp` | `-o BatchMode=yes` |
| `ssh` | `-o BatchMode=yes` (fails instead of prompting) |
| `apt-get` | `-y` |
| `brew` | `HOMEBREW_NO_AUTO_UPDATE=1` |
