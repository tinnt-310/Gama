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


def _uri_for_bundles(path: Path, trailing_slash: bool = False) -> str:
    if os.name == "nt":
        # Equinox launcher treats URL.getFile() literally; use unencoded forward slashes
        posix = path.resolve().as_posix()
        uri = f"file:/{posix}"
        return uri.rstrip("/") + ("/" if trailing_slash else "")
    text = f"file:{path}"
    return text.rstrip("/") + ("/" if trailing_slash else "")


def _uri_for_config_ini(path: Path, trailing_slash: bool = False) -> str:
    uri = _uri_for_bundles(path, trailing_slash=trailing_slash)
    # Java .properties files require ':' to be escaped as '\:'
    return uri.replace(":", "\\:")


def run(args):
    os.environ["RANR_EXECUTION_FRONTEND"] = "HEADLESS"
    default_home = "C:/Program Files/Gama" if os.name == "nt" else "/opt/gama-platform"
    installation = Path(os.environ.get("GAMA_HOME", default_home)).resolve()
    flags = jvm_flags(os.environ)
    with tempfile.TemporaryDirectory(prefix="evstation-gama-", ignore_cleanup_errors=True) as tmp:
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
        # Only this temporary Eclipse configuration is changed, never the stock install.
        kernel = Path(kernel_registration()['jar']).resolve(strict=True)
        plugins_uri = _uri_for_bundles(installation / "plugins", trailing_slash=True)
        (bundle_dir / "bundles.info").write_text(bind_private_bundle(
            info.replace(",plugins/", f",{plugins_uri}"), kernel), encoding="utf-8")
        config = (original / "config.ini").read_text(encoding="utf-8")
        plugins_ini = _uri_for_config_ini(installation / "plugins", trailing_slash=True)
        config = config.replace("file\\:plugins/", plugins_ini)
        config = config.replace(
            "reference\\:file\\:org.eclipse.equinox.simpleconfigurator_",
            f"reference\\:{plugins_ini}org.eclipse.equinox.simpleconfigurator_",
        )
        config = config.replace(
            "reference\\:file\\:org.eclipse.osgi.compatibility.state_",
            f"reference\\:{plugins_ini}org.eclipse.osgi.compatibility.state_",
        )
        config += "\nosgi.configuration.cascaded=false\nosgi.sharedConfiguration.area=\n"
        (configuration / "config.ini").write_text(config, encoding="utf-8")
        launcher = next(
            (installation / "plugins").glob("org.eclipse.equinox.launcher_*.jar")
        )
        application = "msi.gama.headless.product"
        javac_bin = installation / ("jdk/bin/javac.exe" if os.name == "nt" else "jdk/bin/javac")
        jar_bin = installation / ("jdk/bin/jar.exe" if os.name == "nt" else "jdk/bin/jar")
        java_bin = installation / ("jdk/bin/java.exe" if os.name == "nt" else "jdk/bin/java")
        if args and args[0] == "-check":
            args = args[1:]
            classes = base / "classes"
            classes.mkdir()
            source = ROOT / "scripts/java/CheckModel.java"
            subprocess.run(
                [
                    str(javac_bin),
                    "-encoding",
                    "UTF-8",
                    "-proc:none",
                    "-cp",
                    str(installation / "plugins/*"),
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
                    str(jar_bin),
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
                handle.write(f"\nevstation.tools,1.0.0,{_uri_for_bundles(bundle)},4,false\n")
            application = "evstation.tools.check"
        cmd = [
            str(java_bin),
            *flags,
            "-Dfile.encoding=UTF-8",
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
            print(log.read_text(encoding="utf-8", errors="replace"), file=sys.stderr)
        for diagnostic in configuration.glob("*.log"):
            print(diagnostic.read_text(encoding="utf-8", errors="replace"), file=sys.stderr)
        return result


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
