# Intel MST HDR and VRR backport

Target: Ubuntu 26.04 (Resolute) amd64 `generic`. On December 20, 2026 both
[linux](https://launchpad.net/ubuntu/+source/linux/7.0.0-48.48) and
[linux-main-modules](https://launchpad.net/ubuntu/+source/linux-main-modules/7.0.0-48.48)
were at `7.0.0-48.48` in `resolute-updates`. Fresh APT indexes and Launchpad
agreed. This is the stable Ubuntu kernel, not a mainline release candidate.

## Applied series

All five patches are included in every build. The ordering matters: do not
stack the original mboxes on top of these adaptations.

| Patch | Origin | Ubuntu adaptation |
| --- | --- | --- |
| [01: Colorimetry](01-mst-colorimetry.patch) | Gil v3 1/2 | Probe each downstream port's virtual AUX with `drm_dp_vsc_sdp_supported()`. Keep the stock SST/eDP DPRX probe. Use the same sink capability for VSC packets and the MSA colorimetry flag. |
| [02: HDR](02-mst-hdr.patch) | Gil v3 2/2 | Share VSC and HDR metadata computation with SST. Write packets using the **physical** encoder on stream enable and fastset. Update MSA on fastset too. Only relax the color-packet comparisons for MST fastsets without PSR. |
| [03: Colorspace](03-mst-colorspace.patch) | Xiao v6 | Attach the existing SST property, not a new property after device registration. Ubuntu already reuses `max bpc`. |
| [04: Deep color](04-mst-bpc.patch) | Xiao v6 | Remove the fixed 24-bpp ceiling. Use the computed pipe depth rather than forcing 10 bpc or overriding a lower user limit. |
| [05: VRR](05-mst-vrr.patch) | Xiao v6 | Detect timing-MSA-ignore and Adaptive-Sync packet support per sink, independently of DSC. Reuse `vrr_capable` and update it after reading EDID. Program the downstream sink on enable, disable and VRR fastset transitions. |

Ubuntu's `drm_atomic_connector_check()` limits `max_bpc` by EDID (8 when
unknown) and the user's request. `compute_baseline_pipe_bpp()` then limits
`pipe_bpp` by the platform and supported pipe depths. DSC constraints,
`max_link_bpp_x16`, timeslot allocation and shared-link retries still apply.
HDR or VRR transitions that also change depth, link settings or compression
may require a full modeset.

VRR uses the public `drm_dp_dpcd_readb()` and `drm_dp_dpcd_writeb()` helpers
on the port's remote AUX. Both transfers must return exactly one byte. The
read-modify-write preserves unrelated bits in `DP_DOWNSPREAD_CTRL`; no DRM
core exports are added. Shared-link training does not copy the first stream's
VRR state onto the branch. Enabling VRR still requires platform support, a
valid monitor refresh range and a compatible mode. This Ubuntu kernel disables
VRR for joined pipes. Mode validation may reject high clocks on a limited
link before trying DSC. A successful build does not prove that the Dell hub
can sustain 4K120, 10 bpc, HDR, DSC and VRR together.

## Provenance and integrity

Patchwork still reported these revisions on December 20, 2026. The archived
messages match the upstream mboxes, including the two parts of Gil's series
when joined with one blank line.

- [Gil Dekel v3](https://patchwork.freedesktop.org/series/169209/), June 26:
  [1/2](upstream/gil-v3-colorimetry.mbox), [2/2](upstream/gil-v3-hdr.mbox),
  [original mbox](https://patchwork.freedesktop.org/api/1.0/series/169209/revisions/3/mbox/).
- [Xiao Lu v6](https://patchwork.freedesktop.org/series/173155/), September 2:
  [archived message](upstream/xiao-v6.mbox),
  [original mbox](https://patchwork.freedesktop.org/api/1.0/series/173155/revisions/6/mbox/).

`mst-hdr-kernel` pins the SHA-256 of the concatenated series in order and
checks both sides of the diffs against a seven-file Intel display allowlist.
It applies the series in one `git apply` operation without fuzz and checks
that it can be reversed. The build manifest records the series digest and
all three upstream message IDs. To reproduce the digest from the repo root:

```bash
cat patches/0*.patch | sha256sum
# 61603158ad3caaf61bb5ca19f71e7400a347b7e77333df8ff86342cb7ff44ea4
```

See [building and hardware validation](../docs/building.md) for the Docker
workflow, companion packages and on-device checks.

## Validation: `7.0.0-999.48+msthdr4`

On December 20, 2026 the full Ubuntu amd64 binary build and all three
unsigned source builds completed in rootless Docker. All five patches passed
`checkpatch.pl --no-tree --no-signoff`. Reversing the series in the unpacked
kernel source reproduced the original hashes for all seven files.

The packaged i915, Xe, ZFS, SPL and v4l2loopback modules matched the kernel
release and their extended symbol CRCs matched the build symbol tables.
`depmod -e -E` warned about ten long Rust symbols in the unrelated `qt2025`
Ethernet PHY driver; a direct comparison of all 15 extended symbol entries
in that module against `Module.symvers` found no mismatches. An APT simulation
resolved the seven custom packages alongside `linux-generic` with no removals.
No boot, display, camera or ZFS pool tests were performed.
