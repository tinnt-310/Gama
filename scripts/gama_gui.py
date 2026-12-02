"""Open this project in GAMA with its own native RANR operator bundle."""
from pathlib import Path
import argparse
import os
import subprocess
import shutil
import time
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["RANR_WORKSPACE"] = str(ROOT)


def prepare(workspace=None):
    from ranr.gama.native_kernel import registration
    installation = Path(os.environ.get("GAMA_HOME", "/opt/gama-platform")).resolve()
    kernel = Path(registration()["jar"])
    configuration = ROOT / ".gama_gui/configuration"
    bundles = configuration / "org.eclipse.equinox.simpleconfigurator"
    bundles.mkdir(parents=True, exist_ok=True)
    original = installation / "configuration"
    info = (original / "org.eclipse.equinox.simpleconfigurator/bundles.info").read_text()
    info = info.replace(",plugins/", ",file:" + str(installation) + "/plugins/")
    info += "\nevstation.ranrkernel,1.0.0,file:" + str(kernel) + ",4,false\n"
    (bundles / "bundles.info").write_text(info)
    config = (original / "config.ini").read_text()
    config = config.replace("file\\:plugins/", "file\\:" + str(installation) + "/plugins/")
    config = config.replace("reference\\:file\\:org.eclipse.equinox.simpleconfigurator_",
                            "reference\\:file\\:" + str(installation) + "/plugins/org.eclipse.equinox.simpleconfigurator_")
    (configuration / "config.ini").write_text(config)
    workspace = Path(workspace).resolve() if workspace else (
        ROOT.parent if (ROOT.parent / ".metadata").is_dir() else ROOT / ".gama_gui/workspace")
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / ".gama_application_workspace").touch(exist_ok=True)
    settings = configuration / ".settings"
    settings.mkdir(exist_ok=True)
    prefs = settings / "gama.prefs"
    existing = prefs.read_text().splitlines() if prefs.exists() else ["eclipse.preferences.version=1"]
    existing = [line for line in existing if not line.startswith(("pref_workspace_path=", "pref_workspace_remember="))]
    existing += ["pref_workspace_path=" + str(workspace), "pref_workspace_remember=true"]
    prefs.write_text("\n".join(existing) + "\n")
    launcher = next((installation / "plugins").glob("org.eclipse.equinox.launcher_*.jar"))
    return [str(installation / "jdk/bin/java"), "-Xms256m", "-Xmx4096m", "-Xss8m",
            "-XX:+UseG1GC", "-Duse_global_preference_store=false", "-Dorg.eclipse.swt.graphics.Resource.reportNonDisposed=false",
            "-cp", str(launcher), "org.eclipse.core.launcher.Main", "-install", str(installation),
            "-configuration", str(configuration), "-application", "msi.gama.application.GamaApplication",
            "-product", "msi.gama.application.product"]


def gui_environment():
    env = {**os.environ, "RANR_WORKSPACE": str(ROOT), "PYTHONPATH": str(ROOT / "src"),
           "PYTHONDONTWRITEBYTECODE": "1", "RANR_EXECUTION_FRONTEND": "GUI", "MPLCONFIGDIR": str(ROOT / ".gama_gui/mpl")}
    # VS Code's Snap GTK/GIO overrides are incompatible with the host GAMA JVM.
    # Preserve system overrides and authentication; only remove Snap toolkit paths.
    for name in ("GTK_PATH", "GTK_EXE_PREFIX", "GIO_MODULE_DIR", "GIO_EXTRA_MODULES"):
        if any("snap" in Path(part).parts for part in env.get(name, "").split(os.pathsep)):
            env.pop(name, None)
    return env



def install_desktop_entries(applications=None, desktop=None):
    """Override this user's GAMA icons, leaving the shared installation intact."""
    applications = Path(applications) if applications else Path.home() / ".local/share/applications"
    desktop = Path(desktop) if desktop else Path.home() / "Desktop"
    backups = ROOT / ".gama_gui/desktop_backups" / str(time.time_ns())
    backups.mkdir(parents=True)
    launcher = str(ROOT / "MO_GAMA_RANR.sh")
    if any(c in launcher for c in ('"', '\n', '\r', '%', '`', '$', '\\')):
        raise ValueError("Unsupported desktop launcher path")
    common = ('[Desktop Entry]\nVersion=1.0\nType=Application\n'
        'Exec="' + launcher + '" %u\nPath=' + str(ROOT) + '\n'
        'Icon=/opt/gama-platform/icon.xpm\nTerminal=false\nStartupWMClass=Gama\n')
    entries = {
        applications / "gama-platform.desktop": common + 'Name=Gama Platform\nCategories=Education;Science;\n',
        applications / "gama-ranr.desktop": common + 'Name=GAMA RANR\nCategories=Education;Science;\n',
        applications / "_opt_gama-platform_.desktop": common + 'Name=Gama\nNoDisplay=true\nMimeType=x-scheme-handler/eclipse+command;\n',
        desktop / "GAMA_RANR.desktop": common + 'Name=GAMA RANR\nCategories=Education;Science;\n',
    }
    for number, (path, content) in enumerate(entries.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            shutil.copy2(path, backups / (str(number) + "_" + path.name))
        path.write_text(content)
        path.chmod(0o755)
    return [str(path) for path in entries]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--install-desktop-entries", action="store_true")
    parser.add_argument("resources", nargs="*", help="Forward GAMA file/URI arguments unchanged")
    args = parser.parse_args()
    if args.install_desktop_entries:
        for path in install_desktop_entries():
            print("Updated GAMA desktop entry: " + path)
    command = prepare(args.workspace)
    command.extend(args.resources)
    if args.prepare_only:
        print("GUI configuration and native bundle verified; GAMA was not opened.")
        return 0
    env = gui_environment()
    with (ROOT / ".gama_gui/launch.log").open("a") as log:
        return subprocess.call(command, env=env, stdout=log, stderr=subprocess.STDOUT)


if __name__ == "__main__":
    raise SystemExit(main())
