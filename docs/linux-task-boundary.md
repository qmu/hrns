# Linux task boundary and restricted user namespaces

Full's `exec` runs each command inside a task boundary built from an
unprivileged user namespace (mount, PID, network and IPC namespaces, a
read-only root, seccomp). It refuses to run as root.

Ubuntu 24.04 and later set `kernel.apparmor_restrict_unprivileged_userns=1`.
An unconfined process may still create a user namespace there, but without
the capabilities needed to mount, so the boundary fails with
`Permission denied` and every `exec` is refused. hrns reports this cause in
the error.

Observed on 2026-11-03: hrns `exec` failed directly on an Ubuntu 26.04 host
and inside rootful podman on it. Rootless podman on another Ubuntu 26.04 host
worked.

Fix (administrator, once per host): install `packaging/apparmor/hrns` with
the path of the installed binary, then load it:

    sudo install -m 644 packaging/apparmor/hrns /etc/apparmor.d/hrns
    sudo apparmor_parser -r /etc/apparmor.d/hrns

The profile only grants `userns`; hrns keeps its own boundary. Do not turn the
sysctl off host-wide for hrns. Raspberry Pi OS and Debian do not set this
restriction.
