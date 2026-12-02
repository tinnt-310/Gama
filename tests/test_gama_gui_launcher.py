"""Verify that the GUI starts with native operators and the matched Collect clock."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
from ranr.paths import ROOT
from ranr.gama.headless import RunConfig


def test_gui_uses_private_kernel_and_preserves_existing_workspace(tmp_path):
    spec = importlib.util.spec_from_file_location("gama_gui", ROOT / "scripts/gama_gui.py")
    gui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gui)
    install = tmp_path / "GAMA install"
    bundles = install / "configuration/org.eclipse.equinox.simpleconfigurator"
    bundles.mkdir(parents=True)
    (bundles / "bundles.info").write_text("plugin,1.0,plugins/example.jar,4,false\n")
    (install / "configuration/config.ini").write_text("osgi.bundles=file\\:plugins/start.jar\n")
    (install / "plugins").mkdir()
    (install / "plugins/org.eclipse.equinox.launcher_1.jar").touch()
    project = tmp_path / "workspace/Project with spaces"
    project.mkdir(parents=True)
    metadata = project.parent / ".metadata"
    metadata.mkdir()
    sentinel = metadata / "existing-state"
    sentinel.write_text("preserve")
    kernel = tmp_path / "private-kernel.jar"
    with patch.object(gui, "ROOT", project), patch.dict(gui.os.environ, GAMA_HOME=str(install)), \
            patch("ranr.gama.native_kernel.registration", return_value={"jar": str(kernel)}):
        command = gui.prepare()
    assert "-data" not in command
    assert "pref_workspace_path="+str(project.parent) in (project/".gama_gui/configuration/.settings/gama.prefs").read_text()
    assert "-Djava.awt.headless=true" not in command
    assert "msi.gama.application.GamaApplication" in command
    assert sentinel.read_text() == "preserve"
    info = (project / ".gama_gui/configuration/org.eclipse.equinox.simpleconfigurator/bundles.info").read_text()
    assert "file:" + str(kernel) in info
    assert ",plugins/" not in info
    assert (bundles / "bundles.info").read_text() == "plugin,1.0,plugins/example.jar,4,false\n"


def test_collect_profile_uses_registered_physical_clock_and_duration():
    config = RunConfig.load(ROOT / "configs/gama/calibration.json")
    assert config.coupled_physics is True
    assert config.physical_substep_seconds == 1
    assert config.prediction_physical_clock is True
    assert (config.warmup_minutes, config.measure_minutes, config.deadline_minutes) == (360, 3600, 360)
    assert config.collection_policy == "shortest_path"
    assert config.road_direction_policy == "osm_oneway"
    assert config.calibrating and config.development and config.trace
