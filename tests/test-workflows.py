#!/usr/bin/env python3
"""Exercise package workflows with fake APT, dpkg and build commands."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[1] / "mst-hdr-kernel"


class Workflows(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mst-hdr-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.library = self.root / "mst-hdr-kernel"
        self.library.write_text(TOOL.read_text().removesuffix('main "$@"\n'))

    def run_shell(self, script):
        return subprocess.run(
            ["bash", "-c", 'source "$1"\n' + script, "test", str(self.library)],
            text=True, capture_output=True,
        )

    def test_patch_series_rejects_missing_or_modified_bpc(self):
        patches = self.root / "patches"
        shutil.copytree(TOOL.parent / "patches", patches)
        result = self.run_shell("verify_patch")
        self.assertEqual(result.returncode, 0, result.stderr)
        bpc = patches / "04-mst-bpc.patch"
        bpc.write_text(bpc.read_text().replace("pipe_bpp", "bad_bpp"))
        result = self.run_shell("verify_patch")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum mismatch", result.stderr)
        bpc.unlink()
        result = self.run_shell("verify_patch")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing backport", result.stderr)

    def test_hdr_only_series_and_manifest(self):
        shutil.copytree(TOOL.parent / "patches", self.root / "patches")
        result = self.run_shell('''
            mkdir -p "$CURRENT_DIR"
            UBUNTU_SOURCE_VERSION=7.0.0-56.56
            PACKAGING_REVISION=5
            derive_versions "$UBUNTU_SOURCE_VERSION" "$PACKAGING_REVISION"
            write_manifest
            load_build_manifest
            [[ "$MST_VRR_BACKPORT" == disabled ]]
            [[ "$CUSTOM_VERSION" == 7.0.0-999.56+msthdr5 ]]
            printf '%s\\n' "${PATCH_FILES[@]##*/}"
        ''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "01-mst-colorimetry.patch", "02-mst-hdr.patch",
            "03-mst-colorspace.patch", "04-mst-bpc.patch",
        ])

    def test_stale_vrr_tree_requires_prepare(self):
        shutil.copytree(TOOL.parent / "patches", self.root / "patches")
        self.prepare_install()
        with (self.root / ".work/current/manifest.env").open("a") as manifest:
            manifest.write("PATCH_SHA256=61603158ad3caaf61bb5ca19f71e7400a347b7e77333df8ff86342cb7ff44ea4\n")
        for build in ("build_source", "build_local"):
            result = self.run_shell("require_image() { exit 99; }\n" + build)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("run prepare again", result.stderr)

    def remove(self, packages, apt_exit=0):
        (self.root / "packages").write_text(packages)
        return self.run_shell('''
            dpkg-query() { cat "$ROOT_DIR/packages"; }
            sudo() {
                printf '%s\\n' "$@" >"$ROOT_DIR/apt-args"
                return ''' + str(apt_exit) + '''
            }
            remove_packages
        ''')

    def test_remove_after_partial_purge_without_manifest(self):
        packages = """linux-image-unsigned-7.0.0-999-generic\t7.0.0-999.38+msthdr2\tinstalled
linux-modules-7.0.0-999-generic\t7.0.0-999.38+msthdr2\thalf-installed
linux-headers-6.19.0-999\t6.19.0-999.28+msthdr1\tconfig-files
linux-image-unsigned-7.0.0-38-generic\t7.0.0-38.38\tinstalled
linux-image-unsigned-7.0.0-999-generic\t7.0.0-999.38+other1\tinstalled
linux-tools-common\t7.0.0-999.38+msthdr2\tinstalled
"""
        result = self.remove(packages)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "apt-args").read_text().splitlines(), [
            "apt-get", "purge", "--",
            "linux-image-unsigned-7.0.0-999-generic",
            "linux-modules-7.0.0-999-generic", "linux-headers-6.19.0-999",
        ])

    def test_remove_meta_and_headers(self):
        packages = """linux-mst-hdr\t7.0.0.999.38+msthdr2\tinstalled
linux-headers-7.0.0-999-generic\t7.0.0-999.38+msthdr2\tunpacked
linux-main-modules-zfs-unsigned-7.0.0-999-generic\t7.0.0-999.48+msthdr4\tinstalled
linux-main-modules-v4l2loopback-unsigned-7.0.0-999-generic\t7.0.0-999.48+msthdr4\tinstalled
linux-main-modules-zfs-7.0.0-48-generic\t7.0.0-48.48\tinstalled
v4l2loopback-dkms\t0.15.3-1ubuntu2\tinstalled
"""
        result = self.remove(packages, apt_exit=42)
        self.assertEqual(result.returncode, 42)
        self.assertEqual((self.root / "apt-args").read_text().splitlines()[3:], [
            "linux-mst-hdr", "linux-headers-7.0.0-999-generic",
            "linux-main-modules-zfs-unsigned-7.0.0-999-generic",
            "linux-main-modules-v4l2loopback-unsigned-7.0.0-999-generic",
        ])

    def test_remove_nothing_is_a_noop(self):
        result = self.remove("")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "apt-args").exists())

    def test_dpkg_failure_stops_removal(self):
        result = self.run_shell('''
            dpkg-query() { return 17; }
            sudo() { touch "$ROOT_DIR/apt-args"; }
            remove_packages
        ''')
        self.assertEqual(result.returncode, 17)
        self.assertFalse((self.root / "apt-args").exists())

    def prepare_install(self):
        current = self.root / ".work/current"
        current.mkdir(parents=True, exist_ok=True)
        (current / "manifest.env").write_text(
            "CUSTOM_VERSION=7.0.0-999.48+msthdr4\nKERNEL_RELEASE=7.0.0-999-generic\n"
        )
        directory = self.root / "dist/7.0.0-999.48+msthdr4/local"
        directory.mkdir(parents=True, exist_ok=True)
        for package in ["linux-headers-7.0.0-999", "linux-headers-7.0.0-999-generic",
                        "linux-image-unsigned-7.0.0-999-generic",
                        "linux-main-modules-zfs-unsigned-7.0.0-999-generic",
                        "linux-main-modules-v4l2loopback-unsigned-7.0.0-999-generic",
                        "linux-modules-7.0.0-999-generic", "linux-mst-hdr"]:
            (directory / f"{package}_test.deb").touch()
        return directory

    def install(self, overrides=""):
        return self.run_shell('''
            mokutil() { printf 'SecureBoot disabled\\n'; }
            sudo() { printf '%s\\n' "$@" >"$ROOT_DIR/apt-args"; }
        ''' + overrides + "\ninstall_packages\n")

    def test_install_without_stock_meta_requirement(self):
        self.prepare_install()
        result = self.install('dpkg-query() { return 17; }')
        self.assertEqual(result.returncode, 0, result.stderr)
        args = (self.root / "apt-args").read_text().splitlines()
        self.assertEqual(args[:3], ["apt-get", "install", "--"])
        self.assertEqual(len(args[3:]), 7)
        for module in ("zfs", "v4l2loopback"):
            self.assertTrue(any(f"-{module}-unsigned-" in arg for arg in args))

    def test_missing_package_stops_before_apt(self):
        for pattern in ("linux-headers-7.0.0-999_test.deb", "*-zfs-*.deb",
                        "*-v4l2loopback-*.deb"):
            with self.subTest(pattern=pattern):
                next(self.prepare_install().glob(pattern)).unlink()
                result = self.install()
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.root / "apt-args").exists())

    def test_secure_boot_and_unknown_state_still_block_installation(self):
        self.prepare_install()
        for override in [
            "mokutil() { printf 'SecureBoot enabled\\n'; }",
            "mokutil() { return 1; }",
        ]:
            with self.subTest(override=override):
                result = self.install(override)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.root / "apt-args").exists())

    def test_unknown_module_dependency_is_not_dropped(self):
        variables = self.root / ".work/current/source/debian.master/control.d/vars.generic"
        variables.parent.mkdir(parents=True)
        unexpected = 'depends="linux-main-modules-other-PKGVER-ABINUM-generic [amd64]"\n'
        variables.write_text(unexpected)
        result = self.run_shell("use_unsigned_module_dependencies")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("module dependencies changed", result.stderr)
        self.assertEqual(variables.read_text(), unexpected)

    def test_module_build_failure_stops_collection(self):
        self.prepare_install()
        result = self.run_shell('''
            load_build_manifest() { load_manifest; }
            require_image() { :; }
            docker_is_rootless() { return 0; }
            docker_run() { :; }
            docker() { printf '%s\\n' "$@" >"$ROOT_DIR/docker-args"; return 1; }
            collect_local_artifacts() { touch "$ROOT_DIR/collected"; }
            touch "$CURRENT_DIR/build-modules.log"
            build_local
        ''')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("companion module build", result.stderr)
        args = (self.root / "docker-args").read_text().splitlines()
        self.assertEqual(args[:4], ["run", "--rm", "--network", "none"])
        self.assertFalse((self.root / "collected").exists())

    def test_build_failures_stop_before_meta_and_collection(self):
        self.prepare_install()
        current = self.root / ".work/current"
        (current / "source/debian").mkdir(parents=True)
        (current / "meta").mkdir()
        mock_bin = self.root / "bin"
        mock_bin.mkdir()
        rules = current / "source/debian/rules"
        rules.write_text('''#!/bin/sh
if [ "$1" = "$FAIL_STEP" ]; then
    printf 'step failed\\n' >&2
    exit 17
fi
''')
        dpkg = mock_bin / "dpkg-buildpackage"
        dpkg.write_text('''#!/bin/sh
case "$PWD" in
    */source) printf 'step failed\\n' >&2; exit 17;;
esac
touch "$TEST_ROOT/meta-built"
''')
        for command in [rules, dpkg]:
            command.chmod(0o755)
        for workflow, step in [("build_local", "clean"), ("build_local", "binary"),
                               ("build_source", "source")]:
            with self.subTest(workflow=workflow, step=step):
                result = self.run_shell('''
                    export PATH="$ROOT_DIR/bin:$PATH"
                    export TEST_ROOT="$ROOT_DIR"
                    export FAIL_STEP=''' + step + '''
                    load_build_manifest() { load_manifest; }
                    require_image() { :; }
                    docker_is_rootless() { return 0; }
                    build_main_modules() { touch "$ROOT_DIR/modules-built"; }
                    docker_run() {
                        local -a args=("$@")
                        args[-1]="${args[-1]//\\/workspace/$ROOT_DIR}"
                        "${args[@]}"
                    }
                    collect_local_artifacts() { touch "$ROOT_DIR/collected"; }
                    collect_source_artifacts() { touch "$ROOT_DIR/collected"; }
                    verify_source_roundtrip() { touch "$ROOT_DIR/roundtrip-ran"; }
                ''' + workflow)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("step failed", result.stderr)
                self.assertFalse((self.root / "collected").exists())
                self.assertFalse((self.root / "roundtrip-ran").exists())
                self.assertFalse((self.root / "meta-built").exists())
                self.assertFalse((self.root / "modules-built").exists())


if __name__ == "__main__":
    unittest.main()
