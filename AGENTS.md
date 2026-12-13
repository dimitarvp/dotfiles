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
- Edit source files here, never the rendered copies in `$HOME`. Apply with `chezmoi apply …`.
  The config template `.chezmoi.toml.tmpl` pins the file mask, so the calling shell's umask
  does not matter. After a change of that template, run `chezmoi init` on each machine.
- Shell files: `shfmt` before the first run and before committing; skip `.tmpl` files.
- Commits: subject up to 50 characters, lowercase, the what only, body wrapped at 72, no
  trailers or attribution of any kind.

## Tools in this workdir

- An archive (zip, tar, 7z and their compressed forms) is listed, unpacked and packed with
  `ouch`: `ouch list FILE`, `ouch decompress FILE --dir DIR --yes`, `ouch compress FILE… OUT`.
  `tar` stays for a pipe between two machines and for a script that runs as root.
