# Building and maintaining the kernel

Run commands from the repository root. See the [README](../README.md) for
PPA installation and [patch notes](../patches/README.md) for upstream sources
and limitations.

## Versioning

The target is Ubuntu 26.04 (Resolute), amd64 `generic`. As of December 22,
2026, `--latest` resolves to Ubuntu `7.0.0-56.56`. With packaging revision 5:

| Item | Version |
| --- | --- |
| Kernel and companion packages | `7.0.0-999.56+msthdr5` |
| Kernel release (`uname -r`) | `7.0.0-999-generic` |
| `linux-mst-hdr` meta-package | `7.0.0.999.56+msthdr5` |

`999` is the custom ABI. `.56` tracks the Ubuntu upload and `+msthdr5`
identifies this backport revision. Using a different ABI, rather than a new
flavour such as `intelmsthdr`, preserves Ubuntu's generic configuration,
annotations, build rules and module packaging. It also keeps the custom
image, headers and module directory separate from stock Ubuntu. **Updates
within the same kernel base replace the previous custom kernel.** Keep a
stock kernel for rollback.

## Prepare and build

```bash
./mst-hdr-kernel image
./mst-hdr-kernel prepare --latest
./mst-hdr-kernel build-source  # optional, unsigned; do this before binary builds
./mst-hdr-kernel build-local
```

The builder image is reusable. The commands mount this checkout at
`/workspace`; APT metadata, build dependencies and temporary header installs
stay in Docker. With rootless Docker, container root maps to the invoking
user. With a rootful daemon, build steps use the host UID/GID. No host APT
configuration, signing, installation or upload is part of these commands.
Refresh the image with `./mst-hdr-kernel image --refresh` if Ubuntu changes
build dependencies.

`prepare` without options targets the running kernel. To select a version,
change the packaging revision or invalidate one cache entry:

```bash
./mst-hdr-kernel prepare --running
./mst-hdr-kernel prepare --source-version 7.0.0-56.56
./mst-hdr-kernel prepare --latest --revision 6
./mst-hdr-kernel prepare --latest --refresh-source
```

Set `DEBFULLNAME` and `DEBEMAIL` before `prepare` for a source upload.
`--latest` refreshes the container's APT indexes and selects the stable
`linux-source` candidate. The same Ubuntu version of `linux-main-modules`
must be published, and the versions of `zfs-dkms` and `v4l2loopback-dkms`
named by its `debian/dkms-versions` must be available. The tool does not
substitute modules from another ABI or silently drop dependencies.

The signed APT indexes authenticate the downloads. Checksums protect the
versioned cache under `.work/source-cache/` on reuse. Preparation recreates
`.work/current/` with `source/` (kernel), `modules/` (Ubuntu companion rules)
and `meta/`. It verifies and applies **four HDR patches**. The archived
MST VRR patch is excluded. Re-run `prepare` after changing the patch series;
both build commands reject a stale manifest. A failed or already-applied
series requires review, not a fuzzy apply.

### Companion modules

The kernel's `linux-modules-7.0.0-999-generic` requires matching versions of:

- `linux-main-modules-zfs-unsigned-7.0.0-999-generic` (`zfs` and `spl`)
- `linux-main-modules-v4l2loopback-unsigned-7.0.0-999-generic`

These are Ubuntu's unsigned binary targets, not the stock signed modules
renamed or copied into another module directory. The companion source is
named `linux-mst-hdr-main-modules` to avoid replacing Ubuntu's build interlock
package. Only `generic amd64` and these two modules are selected. No stock
HWE or generic module meta-packages are produced. The exact DKMS inputs are
included in the companion source so Ubuntu's own `debian/rules` can build
without downloading code. Its build dependency pins the **exact** custom
headers, since the ABI is reused across uploads.

`build-local` runs `debian/rules clean` and `debian/rules binary`, then builds
the meta-package. In a separate offline Docker container it installs the
just-built headers, runs the companion packaging and checks module vermagic.
Allow at least 30 GiB free for the full build. Logs are in `.work/current/`;
binary packages, checksums and manifest are in `dist/<version>/local/`.
Use the installer below instead of installing every `.deb` in that directory;
Ubuntu's build produces tools and build-only packages too.

## Validation and optional installation

Run the repository tests in the cached builder image:

```bash
docker run --rm -v "$PWD:/workspace:ro" -w /workspace \
  mst-hdr-kernel-builder:ubuntu-26.04-modules tests/test-static.sh
```

Installation is a separate **host action**. After checking Secure Boot,
keeping a stock kernel and making a recovery plan, run
`./mst-hdr-kernel install` and reboot manually. The installer requires all seven packages.
ZFS root boot and pool use have not been validated. On systems with ZFS root,
verify the target initramfs and recovery path before attempting a boot.

After boot, `./mst-hdr-kernel verify` checks the custom ABI, i915, Dell EDID
and obvious DRM failures. For hardware acceptance:

1. Check the Dell connector's `Colorspace`, `HDR_OUTPUT_METADATA` and `max bpc`
   properties. Neither MST display should advertise VRR on this baseline.
2. Test 4K120 with both displays connected. Check actual pipe depth, DSC and
   link allocation, then request 8 bpc and verify the lower limit is honored.
3. Toggle HDR at fixed refresh. Enter and exit fullscreen in Firefox and a
   video player. Watch both outputs for blinking and check the journal for
   `adding CRTC not allowed without modesets` and `Page flip failed`.
4. Exercise hotplug and suspend/resume. Verify each sink retains its own
   capabilities and the other display keeps its mode.
5. Check `modinfo -F vermagic` for `zfs`, `spl` and `v4l2loopback` against
   `uname -r`. Test virtual-camera operation and any ZFS use separately.

## Source packages and updates

`build-source` creates **three** source packages, unpacks them again and
checks their contents. It collects them under `dist/<version>/source/`.
The kernel references Ubuntu's existing `linux_7.0.0.orig.tar.gz`, which
is not uploaded. The other two sources are native packages. Launchpad
must build the kernel headers before the companion module build can run.

Signing is optional and uses an existing **host** GPG key, never mounted into
Docker. For a PPA upload, replace the unsigned `build-source` command with:

```bash
./mst-hdr-kernel build-source --sign-key YOUR_GPG_KEY_ID
```

After reviewing the signed files, upload all three source changes explicitly:

```bash
cd dist/7.0.0-999.56+msthdr5/source
dput ppa:YOUR_LAUNCHPAD_NAME/YOUR_PPA linux_*_source.changes
dput ppa:YOUR_LAUNCHPAD_NAME/YOUR_PPA linux-mst-hdr-main-modules_*_source.changes
dput ppa:YOUR_LAUNCHPAD_NAME/YOUR_PPA linux-mst-hdr-meta_*_source.changes
```

For subsequent updates use `prepare --latest`, then rebuild and review all
three sources. Use an unused `--revision N` when changing packaging or
patches without changing the Ubuntu source. Never upload two builds with
the same Debian version. The [public PPA](https://launchpad.net/~usatiuk/+archive/ubuntu/linux-mst-hdr)
description is maintained in [meta/ppa-description.txt](../meta/ppa-description.txt).
