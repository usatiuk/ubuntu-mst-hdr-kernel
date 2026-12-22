# Ubuntu Intel MST HDR kernel

Experimental Ubuntu 26.04 **amd64** kernel adding Intel HDR over
DisplayPort MST, including 10-bit color where hardware and bandwidth allow.
Installs alongside the stock Ubuntu kernel.

**MST VRR:** `7.0.0-999.56+msthdr5` drops the experimental VRR patch after
fullscreen flicker and failed page flips on dual MST displays. On `msthdr4`,
use fixed refresh on both MST outputs. HDR can stay enabled.

**Before installing:** this kernel is unsigned. Secure Boot must be disabled.
Keep a stock kernel for rollback. Builds from `7.0.0-999.48+msthdr4` include
matching unsigned ZFS and v4l2loopback modules. Older PPA builds may lack
them; check the package dependencies before upgrading. Booting from ZFS
has not been tested.

## Install

Packages are available from the [Launchpad PPA](https://launchpad.net/~usatiuk/+archive/ubuntu/linux-mst-hdr).

```bash
sudo add-apt-repository ppa:usatiuk/linux-mst-hdr
sudo apt update
sudo apt install linux-mst-hdr
sudo reboot
```

The meta-package keeps the custom kernel updated through APT.

## Remove

Boot a stock kernel, then run this from a clone of this repository:

```bash
./mst-hdr-kernel remove
sudo add-apt-repository --remove ppa:usatiuk/linux-mst-hdr
```

[Build and upload instructions](docs/building.md) · [Patch details](patches/README.md)
