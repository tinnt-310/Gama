NativeRoadDriving.java adapts the fixed-path lifecycle of DrivingSkill.java from
the official GAMA1.9.3 tag (GPLv3):
https://github.com/gama-platform/gama.old/blob/1.9.3/simtools.gaml.extensions.traffic/src/simtools/gaml/extensions/traffic/driving/DrivingSkill.java

The original geometry, road registry, MOBIL/IDM selection, intersection rules and
GAML lifecycle callbacks remain GAMA native. The local road-admission condition
uses positive ballistic displacement over at most the next one-second integration
interval, replacing the native end-speed test over the entire world timestep.
The existing RanrKernel.PhysicalDriving segment integration handles road time and
IDM reevaluation. No installed GAMA bundle or world clock is modified. Random
DrivingSkill.drive_random is outside this fixed-path model's execution path.

NativeMobil.java adapts the official GAMA1.9.3 MOBIL algorithm from
https://github.com/gama-platform/gama.old/blob/1.9.3/simtools.gaml.extensions.traffic/src/simtools/gaml/extensions/traffic/driving/carfollowing/MOBIL.java
(GPLv3; upstream header retained). Incentive/safety/IDM/helper/RNG operations are
preserved. Physical-time lane-change timestamps replace world-step increments.
Installed public IDM/Utils helpers are invoked through their registered bundle
loader, as for the existing NativeRoadDriving bridge; installed bundles are not
modified. Triple values are read unchanged and the result uses Map.Entry to avoid
adding an embedded Apache Commons dependency. Default legacy drive still calls
the original native MOBIL. Explicit driveFor requires a physical start timestamp.
