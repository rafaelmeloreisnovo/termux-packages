#!/usr/bin/env bash
# Seal only the intended ABI pair; receipts are portable, not runtime proof.
set -euo pipefail
[[ $# == 2 ]] || exit 64
case "$2" in arm|aarch64) ;; *) exit 64 ;; esac
arch=$2
cd -- "$1"
shopt -s nullglob
base=(./rafcodephi-rmr-vector-field_*.deb)
static=(./rafcodephi-rmr-vector-field-static_*.deb)
all=(./*.deb)
[[ ${#base[@]} == 1 && ${#static[@]} == 1 && ${#all[@]} == 2 ]] || exit 68
for f in "${base[0]}" "${static[0]}"; do
  [[ -f "$f" && ! -L "$f" ]] || exit 68
  [[ "$(dpkg-deb -f "$f" Architecture)" == "$arch" ]] || exit 69
done
[[ "$(dpkg-deb -f "${base[0]}" Package)" == rafcodephi-rmr-vector-field ]] || exit 69
[[ "$(dpkg-deb -f "${static[0]}" Package)" == rafcodephi-rmr-vector-field-static ]] || exit 69
[[ "$(dpkg-deb -f "${base[0]}" Version)" == "$(dpkg-deb -f "${static[0]}" Version)" ]] || exit 69
sha256sum -- "${base[0]}" "${static[0]}" > DEB_SHA256SUMS.txt
sha256sum -c DEB_SHA256SUMS.txt
tar -cf debs.tar -- "${base[0]}" "${static[0]}"
tar -df debs.tar
sha256sum debs.tar > debs.tar.portable.sha256
sha256sum -c debs.tar.portable.sha256
