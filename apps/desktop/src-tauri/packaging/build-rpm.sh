#!/usr/bin/env bash
# Builds the real Fedora RPM for the mYagent desktop shell inside a
# fedora:42 container (host needs only docker + pnpm; no root, no -devel on
# the host). Output goes OUTSIDE the repository (default /tmp/myagent-rpm-out)
# so no build artifacts are left in the worktree.
#
#   ./packaging/build-rpm.sh                 # frontend build + cargo release + rpmbuild
#   SKIP_FRONTEND_BUILD=1 ./packaging/build-rpm.sh
#   RUN_TESTS=1 ./packaging/build-rpm.sh     # also runs `cargo test --locked`
#   OUT_DIR=/tmp/out MYAGENT_RPM_IMAGE=fedora:42 ./packaging/build-rpm.sh
#
# The container is always removed (trap). Cargo caches live under /tmp inside
# the container and never touch the repository (target/ is not created there).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
SRC_TAURI="$REPO_ROOT/apps/desktop/src-tauri"
OUT_DIR="${OUT_DIR:-/tmp/myagent-rpm-out}"
CONTAINER="${MYAGENT_RPM_CONTAINER:-myagent-rpm-build-$$}"
IMAGE="${MYAGENT_RPM_IMAGE:-fedora:42}"
SKIP_FRONTEND_BUILD="${SKIP_FRONTEND_BUILD:-0}"
RUN_TESTS="${RUN_TESTS:-0}"

VERSION="$(sed -n 's/^version *= *"\([0-9][^"]*\)"/\1/p' "$SRC_TAURI/Cargo.toml" | head -1)"
if [ -z "$VERSION" ]; then
    echo "build-rpm: impossibile leggere la versione da $SRC_TAURI/Cargo.toml" >&2
    exit 1
fi
echo "== mYagent RPM: versione $VERSION, immagine $IMAGE"

command -v docker >/dev/null 2>&1 || {
    echo "build-rpm: docker non trovato (serve Docker o Podman con alias docker)." >&2
    exit 1
}

if [ "$SKIP_FRONTEND_BUILD" != "1" ]; then
    command -v pnpm >/dev/null 2>&1 || {
        echo "build-rpm: pnpm non trovato; installa le dipendenze JS o usa SKIP_FRONTEND_BUILD=1 con apps/desktop/dist già pronto." >&2
        exit 1
    }
    echo "== build frontend (apps/desktop/dist)"
    (cd "$REPO_ROOT" && pnpm --filter @myagent/desktop build >/dev/null)
fi
if [ ! -f "$REPO_ROOT/apps/desktop/dist/index.html" ]; then
    echo "build-rpm: apps/desktop/dist mancante: esegui 'pnpm --filter @myagent/desktop build'." >&2
    exit 1
fi

mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"
cleanup() {
    docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "== avvio container $CONTAINER"
docker run -d --name "$CONTAINER" \
    -v "$REPO_ROOT":/workspace:rw \
    -v "$OUT_DIR":/out:rw \
    -w /workspace "$IMAGE" sleep infinity >/dev/null

echo "== dipendenze di build (dnf)"
docker exec "$CONTAINER" bash -lc '
set -euo pipefail
dnf -y install \
  webkit2gtk4.1-devel libsoup3-devel gtk3-devel libappindicator-gtk3-devel \
  librsvg2-devel libxdo-devel openssl-devel rpm-build rpmdevtools \
  desktop-file-utils libappstream-glib appstream pkgconf-pkg-config \
  gcc gcc-c++ make cargo rust rustfmt clippy >/tmp/dnf-build.log 2>&1
echo "dnf ok: $(rpm -q webkit2gtk4.1-devel rust cargo rpm-build | tr "\n" " ")"
'

echo "== build Rust + staging + rpmbuild (dentro il container)"
docker exec -i \
    -e VERSION="$VERSION" \
    -e RUN_TESTS="$RUN_TESTS" \
    "$CONTAINER" bash -s <<'EOS'
set -euo pipefail
export CARGO_HOME=/tmp/cargo-home
export CARGO_TARGET_DIR=/tmp/target
cd /workspace/apps/desktop/src-tauri

if [ "$RUN_TESTS" = "1" ]; then
    echo "-- cargo test --locked"
    cargo test --locked 2>&1 | tail -6
fi

echo "-- cargo build --release --locked"
cargo build --release --locked 2>&1 | tail -4
BIN=/tmp/target/release/myagent-desktop
ls -l "$BIN"
sha256sum "$BIN"

TOP=/tmp/rpmbuild
S="$TOP/SOURCES"
rm -rf "$TOP"
mkdir -p "$S"

cp "$BIN" "$S/myagent-desktop"
cp packaging/dev.myagent.desktop.desktop "$S/"
cp packaging/dev.myagent.desktop.metainfo.xml "$S/"
cp packaging/myagentd.service "$S/"
cp packaging/myagentd "$S/"
cp packaging/myagentd-install-daemon "$S/"
cp icons/32x32.png "$S/dev.myagent.desktop-32.png"
cp icons/128x128.png "$S/dev.myagent.desktop-128.png"
cp icons/128x128@2x.png "$S/dev.myagent.desktop-256.png"
cp icons/icon.png "$S/dev.myagent.desktop-512.png"
cp /workspace/LICENSE "$S/LICENSE"

# Daemon sources (pure Python package + pyproject/README), without tests,
# caches or virtualenvs. No PyInstaller sidecar: the RPM ships the sources and
# the per-user venv installer (ADR-0023/ADR-0024).
rm -rf /tmp/daemon-src
mkdir -p /tmp/daemon-src/myagentd
cp /workspace/services/myagentd/pyproject.toml /workspace/services/myagentd/README.md /tmp/daemon-src/
cp -a /workspace/services/myagentd/myagentd/. /tmp/daemon-src/myagentd/
find /tmp/daemon-src -name '__pycache__' -type d -prune -exec rm -rf {} +
find /tmp/daemon-src -name '*.pyc' -delete
tar -C /tmp/daemon-src -czf "$S/myagent-daemon-${VERSION}.tar.gz" myagentd pyproject.toml README.md

echo "-- rpmbuild -bb"
rpmbuild -bb --define "_topdir $TOP" packaging/myagent-desktop.spec 2>&1 | tail -8
RPM=$(find "$TOP/RPMS" -name 'myagent-desktop-*.rpm' | head -1)
[ -n "$RPM" ] || { echo "RPM non prodotto" >&2; exit 1; }
cp "$RPM" /out/
echo "-- artefatti in /out"
ls -l /out/*.rpm
( cd /out && sha256sum "$(basename "$RPM")" > "$(basename "$RPM").sha256" && cat "$(basename "$RPM").sha256" )
EOS

echo "== FATTO: RPM e sha256 in $OUT_DIR (container rimosso)"
ls -l "$OUT_DIR"/*.rpm "$OUT_DIR"/*.sha256 2>/dev/null || true
