# Installation

On macOS or Linux, install Rust 1.89 or later and a C compiler. The executable includes Lua 5.4. Running hrns does not require a separate Lua or Python installation.

## Install Full

```sh
git clone https://github.com/qmu/hrns.git
cd hrns
sh scripts/install_full.sh
export PATH="$HOME/.local/bin:$PATH"
hrns --help
```

The script builds Full from a clean checkout and installs it at `~/.local/bin/hrns`. When it replaces a different executable, it keeps the previous one alongside it as `hrns.prev`. Look for `interactive interface` in the help text to confirm you have Full. See [Editions](./editions) for other builds.

## Try file operations offline

Run these commands from the repository root. The bundled fixture supplies fixed model replies that create and read a file in a fresh directory.

```sh
demo=$(mktemp -d)
hrns --root "$demo" --fixture examples/offline.json -p "smoke test"
cat "$demo/hello.txt"
```

The file should contain `Hello from hrns.`. This checks the installation and tool calls.

## Open your own project

```sh
hrns --root /path/to/project
```

Enter `/login` to [connect a model](./models), then type your first instruction. Conversations and run records are stored in `.hrns/` under the working directory. Use the same working directory to reopen a conversation from another terminal.

## Prepare a bundle for another machine

To package the executable, Lua reference files and a manifest of hashes for a machine with the same OS and CPU, run the following from the repository. The packaging script uses Python. Choose a new directory name for its output.

```sh
mkdir -p dist
python3 scripts/package.py --profile minimum --transport broker --output dist/minimum
```

This builds a Minimum worker that sends inference requests through a parent broker. Run `bin/hrns` on the destination machine.

## Release binaries

Once releases include build provenance, run `sh install.sh` from a reviewed, fixed revision. The installer requires GitHub CLI with attestation support. Until a release has provenance, build Full from source.
