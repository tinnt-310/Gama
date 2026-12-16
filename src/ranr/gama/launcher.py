#!/usr/bin/env python3
"""Portable GAMA 1.9.3 launcher; all Eclipse state is in a writable temp dir."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from ranr.paths import ROOT

def jvm_flags(environment):
    heap = int(environment.get("RANR_JAVA_HEAP_MIB", "2048"))
    initial = int(environment.get("RANR_JAVA_INITIAL_HEAP_MIB", "128"))
    if not 512 <= heap <= 24576 or not 128 <= initial <= heap:
        raise ValueError("Invalid JVM initial/maximum heap")
    collectors = {"default": [], "serial": ["-XX:+UseSerialGC"], "g1": ["-XX:+UseG1GC"], "parallel": ["-XX:+UseParallelGC"]}
    collector = environment.get("RANR_JAVA_GC", "default")
    if collector not in collectors:
        raise ValueError("Unsupported RANR_JAVA_GC")
    return [f"-Xms{initial}m", f"-Xmx{heap}m", *collectors[collector]]


def _jdk_tool(installation: Path, name: str) -> str:
    suffix = ".exe" if os.name == "nt" else ""
    candidate = installation / "jdk" / "bin" / f"{name}{suffix}"
    if candidate.exists():
        return str(candidate)
    return str(installation / "jdk" / "bin" / name)


def _file_uri_prefix(path: Path) -> str:
    uri = path.resolve().as_uri()
    return uri if uri.endswith("/") else uri + "/"


def run(args):
    os.environ["RANR_EXECUTION_FRONTEND"] = "HEADLESS"
    installation = Path(os.environ.get("GAMA_HOME", "/opt/gama-platform")).resolve()
    flags = jvm_flags(os.environ)
    with tempfile.TemporaryDirectory(prefix="evstation-gama-") as tmp:
        base = Path(tmp)
        configuration = base / "configuration"
        bundle_dir = configuration / "org.eclipse.equinox.simpleconfigurator"
        bundle_dir.mkdir(parents=True)
        original = installation / "headless/configuration"
        info = (
            original / "org.eclipse.equinox.simpleconfigurator/bundles.info"
        ).read_text(encoding="utf-8")
        from .native_kernel import registration as kernel_registration, bind_private_bundle
        # Bundle identity is included in native provenance and checked per launch.
        # Only this temporary Eclipse configuration is changed, never /opt.
        kernel = Path(kernel_registration()['jar']).resolve(strict=True)
        plugins_uri = _file_uri_prefix(installation / "plugins")
        (bundle_dir / "bundles.info").write_text(bind_private_bundle(
            info.replace(",plugins/", f",{plugins_uri}"), kernel), encoding="utf-8")
        config = (original / "config.ini").read_text(encoding="utf-8")
        escaped_plugins_uri = plugins_uri.replace(":", "\\:")
        config = config.replace("file\\:plugins/", escaped_plugins_uri)
        config = config.replace(
            "reference\\:file\\:org.eclipse.equinox.simpleconfigurator_",
            f"reference\\:{escaped_plugins_uri}org.eclipse.equinox.simpleconfigurator_",
        )
        config += "\nosgi.configuration.cascaded=false\nosgi.sharedConfiguration.area=\n"
        (configuration / "config.ini").write_text(config, encoding="utf-8")
        launcher = next(
            (installation / "plugins").glob("org.eclipse.equinox.launcher_*.jar")
        )
        application = "msi.gama.headless.product"
        if args and args[0] == "-check":
            args = args[1:]
            classes = base / "classes"
            classes.mkdir()
            source = ROOT / "scripts/java/CheckModel.java"
            subprocess.run(
                [
                    _jdk_tool(installation, "javac"),
                    "-proc:none",
                    "-cp",
                    str(installation / "plugins" / "*"),
                    "-d",
                    str(classes),
                    str(source),
                ],
                check=True,
            )
            (classes / "plugin.xml").write_text(
                '<plugin><extension point="org.eclipse.core.runtime.applications" id="check"><application><run class="evstation.CheckModel"/></application></extension></plugin>',
                encoding="utf-8",
            )
            manifest = base / "MANIFEST.MF"
            manifest.write_text(
                "Manifest-Version: 1.0\nBundle-ManifestVersion: 2\nBundle-SymbolicName: evstation.tools;singleton:=true\nBundle-Version: 1.0.0\nDynamicImport-Package: *\n\n",
                encoding="utf-8",
            )
            bundle = base / "check.jar"
            subprocess.run(
                [
                    _jdk_tool(installation, "jar"),
                    "cfm",
                    str(bundle),
                    str(manifest),
                    "-C",
                    str(classes),
                    ".",
                ],
                check=True,
            )
            with (bundle_dir / "bundles.info").open("a", encoding="utf-8") as handle:
                handle.write(f"\nevstation.tools,1.0.0,{bundle.resolve().as_uri()},4,false\n")
            application = "evstation.tools.check"
        cmd = [
            _jdk_tool(installation, "java"),
            *flags,
            "-Djava.awt.headless=true",
            f"-Djava.util.prefs.userRoot={base}/prefs",
            f"-Djava.util.prefs.systemRoot={base}/systemprefs",
            "-cp",
            str(launcher),
            "org.eclipse.core.launcher.Main",
            "-install",
            str(installation),
            "-configuration",
            str(configuration),
            "-application",
            application,
            "-data",
            str(base / "workspace"),
            *args,
        ]
        result = subprocess.call(cmd)
        log = base / "workspace/.metadata/.log"
        if log.exists():
            print(log.read_text(), file=sys.stderr)
        for diagnostic in configuration.glob("*.log"):
            print(diagnostic.read_text(), file=sys.stderr)
        return result


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
