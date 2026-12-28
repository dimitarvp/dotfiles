# Rules for this repository

This repository is PUBLIC on GitHub and, at the same time, the owner's private dotfiles
workbench. Everything committed here is world-readable, forever, git history included.

## Before every commit and every push

- Read the whole staged diff (`git diff --cached`) and check every line for private content:
  credentials in any form (passwords, password hashes, tokens, keys, cookies), home-network
  facts (LAN and WAN addresses, MAC addresses, interface names, router models and addresses,
  ISP resolvers, VPN layouts), server layouts (backup paths, dataset names, runbooks), employer
  and work references (paths, hostnames, key names), personal data.
- Private content goes in encrypted. `chezmoi add --encrypt <target>` produces an
  `encrypted_….age` source file (age via rage, identity `~/.ssh/dotfiles`). Edit such a file
  with `chezmoi decrypt` and `chezmoi encrypt`, never with `chezmoi edit` in a headless shell.
- Files that chezmoi ignores on a machine (for example `adguard/` off the server role) are
  still public content; the ignore list controls deployment, not visibility.
- Fleet host names never appear in plaintext, file names included. A file that must name one
  is encrypted whole.
- A file that must stay a readable template keeps its private values in an encrypted file it
  reads at apply time.
- When in doubt, do not commit. Ask the owner.

## Repository mechanics

- `.chezmoiignore` lists what chezmoi must not deploy into `$HOME`. `AGENTS.md`, `CLAUDE.md`
  and `README.md` are in it; a new top-level file goes there too.
- `.server-files/` holds encrypted payloads that a template reads at apply time with `include`
  and `decrypt`. chezmoi skips a source name that starts with a dot, so they are no targets and
  need no line in `.chezmoiignore`. Each server's `~/scripts/update.taskfile.yml` is one of
  them, one per distro, written by `scripts/update.taskfile.yml.tmpl` on the server role only.
  Change a payload here, never on the server (its update run applies with `--force`):
  `chezmoi decrypt` it to a file outside this repository, edit that file, `chezmoi encrypt
  --output .server-files/<payload>` it back, delete the plaintext.
- `.workstation-files/` holds encrypted values that a template of the workstations reads at
  apply time, the same way (`include` and `decrypt`): the names of the Claude accounts for
  `run_after_claude-accounts.sh.tmpl`.
- `.hub-files/` holds encrypted secrets that no machine deploys. A job that needs one reads
  it through a pipe (`chezmoi decrypt .hub-files/<file>`), never into a file.
- Edit source files here, never the rendered copies in `$HOME`. Apply with `chezmoi apply …`.
  The config template `.chezmoi.toml.tmpl` pins the file mask, so the calling shell's umask
  does not matter. After a change of that template, run `chezmoi init` on each machine.
- Shell files: `shfmt` before the first run and before committing; skip `.tmpl` files.
- Our own code has two languages. Rust for programs (what runs unattended, holds or deletes
  data, decides on safety, or is a tool with a name of its own); each lives in a repository of
  its own. TypeScript run by Deno only for scripts that read and report (a probe, a look, a check); it
  lives here under `scripts/`, runs with an allow-list of programs, hosts and folders (never
  `-A`), imports libraries at exact versions, and passes `deno fmt`, `deno lint` and
  `deno check` before a commit. Shell is for a single command.
- Commits: subject up to 50 characters, lowercase, the what only, body wrapped at 72, no
  trailers or attribution of any kind.

## One set of tools

- Every script and settings file here is written for one set of tools: the GNU tools (awk,
  sed, grep, find, xargs, tar, make, coreutils, diff, patch), first on PATH in every shell of
  every machine, and the tools of this repository's own lists (the base package lists, the
  cargo, Go and mise lists).
- No branch, wrapper or fallback for a BSD, older or lesser variant of a tool. A machine that
  lacks a tool, or has an old one, gets it through its list; a tool that cannot be upgraded
  is raised to the owner, never worked around.
- A modern tool that does a job better replaces the legacy one for that job, on every machine
  at once. The entry in the list carries a comment that says what the tool is for and why it
  is there: the lists are the record of these choices.
- A bash script's first line is `#!/usr/bin/env bash`, never `#!/bin/bash`: on the Mac that
  file is Apple's bash 3.2, and nothing here is written for it or runs on it. `env bash` finds
  bash 5 on every machine: the system's own on Linux, `~/.local/bin/bash` on the Mac, first on
  PATH in every shell (`~/.zshenv`) and for launchd's jobs
  (`run_onchange_after_launch-daemons.sh.tmpl`).
- A branch on the operating system stays where the difference is not a tool's variant: a
  path, the Mac's Keychain, the sandbox program.
- Compatibility with an older version is kept only for a mission-critical service that must
  move smoothly between versions (the DNS filter, the photo server, ZFS), never for a
  command-line tool.

## Tools in this workdir

- An archive (zip, tar, 7z and their compressed forms) is listed, unpacked and packed with
  `ouch`: `ouch list FILE`, `ouch decompress FILE --dir DIR --yes`, `ouch compress FILE… OUT`.
  `tar` stays for a pipe between two machines and for a script that runs as root.
