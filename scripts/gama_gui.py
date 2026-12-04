"""Open this project in GAMA with its own native RANR operator bundle."""
from pathlib import Path
import argparse
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["RANR_WORKSPACE"] = str(ROOT)


def prepare(workspace=None):
    from ranr.gama.launcher import _uri_for_bundles, _uri_for_config_ini
    from ranr.gama.native_kernel import bind_private_bundle, registration
    default_home = "C:/Program Files/Gama" if os.name == "nt" else "/opt/gama-platform"
    installation = Path(os.environ.get("GAMA_HOME", default_home)).resolve()
    kernel = Path(registration()["jar"]).resolve(strict=True)
    configuration = ROOT / ".gama_gui/configuration"
    bundles = configuration / "org.eclipse.equinox.simpleconfigurator"
    bundles.mkdir(parents=True, exist_ok=True)
    original = installation / "configuration"
    info = (original / "org.eclipse.equinox.simpleconfigurator/bundles.info").read_text(encoding="utf-8")
    plugins_uri = _uri_for_bundles(installation / "plugins", trailing_slash=True)
    info = bind_private_bundle(info.replace(",plugins/", f",{plugins_uri}"), kernel)
    (bundles / "bundles.info").write_text(info, encoding="utf-8")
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
    workspace = Path(workspace).resolve() if workspace else (
        ROOT.parent if (ROOT.parent / ".metadata").is_dir() else ROOT / ".gama_gui/workspace")
    workspace.mkdir(parents=True, exist_ok=True)
    launcher = next((installation / "plugins").glob("org.eclipse.equinox.launcher_*.jar"))
    java_bin = installation / ("jdk/bin/java.exe" if os.name == "nt" else "jdk/bin/java")
    jvm_opens = [
        "--add-exports=java.base/java.lang=ALL-UNNAMED",
        "--add-exports=java.desktop/sun.awt=ALL-UNNAMED",
        "--add-exports=java.desktop/sun.java2d=ALL-UNNAMED",
        "--add-exports=java.desktop/sun.awt.image=ALL-UNNAMED",
        "--add-exports=java.base/java.math=ALL-UNNAMED",
        "--add-exports=java.base/sun.nio.ch=ALL-UNNAMED",
        "--add-opens=java.base/java.lang=ALL-UNNAMED",
        "--add-opens=java.base/jdk.internal.loader=ALL-UNNAMED",
        "--add-opens=java.base/java.math=ALL-UNNAMED",
        "--add-opens=java.base/java.util=ALL-UNNAMED",
        "--add-opens=java.base/java.util.concurrent=ALL-UNNAMED",
        "--add-opens=java.base/java.util.concurrent.atomic=ALL-UNNAMED",
        "--add-opens=java.base/java.net=ALL-UNNAMED",
        "--add-opens=java.base/java.security=ALL-UNNAMED",
        "--add-opens=java.desktop/java.awt=ALL-UNNAMED",
        "--add-opens=java.base/java.io=ALL-UNNAMED",
        "--add-opens=java.base/java.time=ALL-UNNAMED",
        "--add-opens=java.base/java.util.concurrent.locks=ALL-UNNAMED",
        "--add-opens=java.base/java.text=ALL-UNNAMED",
        "--add-opens=java.base/java.lang.ref=ALL-UNNAMED",
        "--add-opens=java.sql/java.sql=ALL-UNNAMED",
    ]
    data_arg = str(workspace) if (workspace is not None and os.name != "nt") else ("@noDefault" if os.name == "nt" else str(workspace))
    return [str(java_bin), "-Xms256m", "-Xmx4096m", "-Xss8m",
            "-XX:+UseG1GC", "-Dfile.encoding=UTF-8",
            "-Dorg.eclipse.swt.graphics.Resource.reportNonDisposed=false",
            *jvm_opens,
            "-cp", str(launcher), "org.eclipse.core.launcher.Main", "-install", str(installation),
            "-configuration", str(configuration), "-application", "msi.gama.application.GamaApplication",
            "-product", "msi.gama.application.product", "-data", data_arg]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    command = prepare(args.workspace)
    if args.prepare_only:
        print("GUI configuration and native bundle verified; GAMA was not opened.")
        return 0
    env = {**os.environ, "RANR_WORKSPACE": str(ROOT), "PYTHONPATH": str(ROOT / "src"),
           "PYTHONDONTWRITEBYTECODE": "1", "MPLCONFIGDIR": str(ROOT / ".gama_gui/mpl")}
    with (ROOT / ".gama_gui/launch.log").open("a") as log:
        return subprocess.call(command, env=env, stdout=log, stderr=subprocess.STDOUT)


if __name__ == "__main__":
    raise SystemExit(main())
