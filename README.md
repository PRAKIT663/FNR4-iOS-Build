# FNR4-iOS-Build

Build recipe for an unofficial, personal iOS port of Fight Night Round 4 (Xbox 360, 2009). Bring your own disc.

This repository holds no game files, no `default.xex` and no code generated from the game. Never commit them here.

Built on: [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk), [FNC Reborn by Whompay](https://github.com/whompay/FNCReborn),
[FNC Reborn iOS](https://github.com/trishatiqui1224-ai/fnc-ios) and the Round 4 manifest and scan of
[FightNightRound4-Android-Port](https://github.com/xav12k/FightNightRound4-Android-Port). Not affiliated with EA or Microsoft.

Frame generation, DXT textures kept as ASTC, and the smaller picture in the heat: after the [PES 2018 iOS port](https://github.com/jamesmith97/pes2018-ios)
by JPCPhone, from PES 2017 Android Recompiled by PaulCombal and GuruMachanica. Those files (`port/shaders`, `port/r4_shaders.h`, `port/R4Framegen.h`,
`port/patch_ios_r4_framegen.py`, `port/patch_ios_r4_textures.py`, `port/patch_ios_r4_scene_scale.py`) are under the
[GNU GPL version 3](port/COPYING-GPL-3.0.txt): whoever is given an IPA made here may have this source.

Sharpening: AMD FidelityFX CAS and FSR 1 (MIT licence), from the shaders shipped in ReXGlue SDK.
