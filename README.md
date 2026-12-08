# Hawks's C7 LSW

Adds the Colt C7 LSW light machine gun to SPT 4.1.6. Peacekeeper sells the complete weapon and its nine detachable C7 parts at loyalty level 3. The factory preset pairs a heavy 20-inch barrel with a folding bipod, a hydraulic buffer tube and a 100-round drum. The original M4 front sight gas block accepts the C7 tactical rail clamp.

Extract the release ZIP into the SPT game directory. The package includes the AR Receiver Visuals client plugin. WTT Content Backport is optional. Its M16A1 Type 7 stock is used when available, with the Magpul PRS GEN3 as the fallback.

## Credits

Created by Hawks and viniHNS. viniHNS produced the C7 automatic gunfire audio.

## Source

The server project targets .NET 10. Set the MSBuild property `SptRuntime` to the SPT_Runtime directory. The client project in `Build/ReceiverVisual` targets .NET Framework 4.7.2 and takes the game directory through `SptRoot`. The asset tools use Blender, Unity, UnityPy and a local game installation. Original game assets and the artist's source model retain their respective rights.
