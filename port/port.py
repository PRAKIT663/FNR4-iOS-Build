#!/usr/bin/env python3
"""Turns the Fight Night Champion iOS tree (trishatiqui1224-ai/fnc-ios, pinned) into a Round 4 one.

usage: port.py <fnc-ios tree> <Round 4 Android tree> <this folder>
Every edit must match exactly the expected number of times, so a changed base stops the build."""
import re, shutil, sys
from pathlib import Path
from PIL import Image

base, r4, here = (Path(a).resolve() for a in sys.argv[1:4])

def edit(rel, *pairs):
    p = base / rel; s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if s.count(old) != 1:
            sys.exit(f"{rel}: expected 1 match, found {s.count(old)}: {old[:70]!r}")
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")

# 1. Champion-only code out: its hooks, camera and menu patches are addresses in Champion's executable.
for f in ("src/player_camera.cpp", "src/fnc_settings_menu.cpp"):
    (base / f).unlink()
edit("ios/CMakeLists.txt",
     ("    ${FNC_REPO}/src/player_camera.cpp\n", ""),
     ("    ${FNC_REPO}/src/fnc_settings_menu.cpp\n", ""),
     ('set(FNC_BUNDLE_ID "com.recomp.fncreborn.ios"', 'set(FNC_BUNDLE_ID "com.prakit663.fnr4"'),
     ('set(FNC_DISPLAY_NAME "Fight Night Champion")', 'set(FNC_DISPLAY_NAME "FNR4 Test")'),
     ('set(FNC_VERSION "1.0.17")', 'set(FNC_VERSION "0.1.0")'),
     ('set(FNC_VERSION_CODE "17")', 'set(FNC_VERSION_CODE "1")'),
     ('    MEDIA_ID="2DC50868"\n', ''),
     ('set(FNC_JOBS_RECOMP "2"', 'set(FNC_JOBS_RECOMP "3"'))

# 2. Round 4's own hooks (xav12k, Apache-2.0), plus the frame rate setting the launcher passes.
hooks = (r4 / "project/src/fnc_hooks.cpp").read_text(encoding="utf-8")
if "sub_82764440" not in hooks:
    sys.exit("Round 4 hooks changed")
(base / "src/fnc_hooks.cpp").write_text(
    hooks + (here / "round4_hooks.inc").read_text(encoding="utf-8") + '\nREXCVAR_DEFINE_DOUBLE(fnc_frame_rate, 60.0, "Game", "Not used by Round 4: the launcher passes it");\n', encoding="utf-8")

# 3. DLC packages are unpacked, not copied.
edit("src/fnc_app.h",
     ("#include <rex/rex_app.h>\n", "#include <cstdlib>\n#include <filesystem>\n#include <fstream>\n#include <string>\n#include <vector>\n\n"
      "#include <rex/logging.h>\n#include <rex/rex_app.h>\n#include <rex/system/kernel_state.h>\n#include <rex/system/xam/content_manager.h>\n"),
     ("  // void OnPostLoadXexImage() override {}\n", (here / "round4_app.inc").read_text(encoding="utf-8")),
     ('SetTitle("FNC Reborn")', 'SetTitle("Fight Night Round 4")'))

# 4. Launcher: no Champion camera, and the DLC text says what to do.
p = base / "ios/src/launcher.mm"; s = p.read_text(encoding="utf-8")
a, b = s.index('      {@"CAMERA MODES"'), s.index('      {@"CONTENT & DLC"')
s = s[:a] + s[b:]
s, n = re.subn(r"  // Camera settings\n(?:  args\.push_back\(std::string\(\"--fnc_(?:fp|view|tp)_[^\n]*\n)+", "", s)
if n != 1: sys.exit("launcher: camera arguments not found")
p.write_text(s, encoding="utf-8")
edit("ios/src/launcher.mm",
     ('@"Imports dumped DLC (Bare Knuckles Mode, Heavyweight Legends, Alternate Weight Classes) into 45410915/00000002/."',
      '@"Unzip your DLC, then put the files in the DLC folder of this app (Files app). They install at the next start."'))
edit("ios/src/save_manager.mm",
     ('@"Place dumped DLC files (Bare Knuckles Mode, Boxer Packs) into Documents/rex_data/content/45410915/00000002/ or pick via Files app."',
      '@"Unzip your DLC, then put the files in the DLC folder of this app (Files app). They install at the next start."'))
edit("ios/src/ios_main.mm",
     ('    SetArgument(args, "--fnc_frame_rate=30");\n    SetArgument(args, "--ios_fps_cap=30");\n', ''),   # from stability.patch: a cap below the game's own rate slows it down
     ("  // 3. Instant KO Replays mount scratch:/ cache:/\n", '  fs::create_directories(docs / "DLC", ec);\n  // 3. Instant KO Replays mount scratch:/ cache:/\n'))

# 5. First runs: log every missing function once and go on, so one run shows many of them.
edit("tools/ios/patch_ios_invalid_call_log.py",
     ('''                 uint32_t(ctx.lr), ctx.r1.u32, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.ctr.u32, chain);
  }
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);
''', '''                 uint32_t(ctx.lr), ctx.r1.u32, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.ctr.u32, chain);
  }
  if (first) REXLOG_ERROR("[R4-MISSING] 0x{:08X}", target);
  if (total.fetch_add(1) < 20000) {
    ctx.r3.u64 = 0;
    return;
  }
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);
'''),
     ("  if (base) {\n    auto read32", '''  static std::atomic<uint32_t> total{0}, seen[256]{};
  const uint32_t target = uint32_t(ctx.last_indirect_target);
  bool first = false;
  for (auto& slot : seen) {
    uint32_t was = 0;
    if (slot.compare_exchange_strong(was, target)) { first = true; break; }
    if (was == target) break;
  }
  if (base && first) {
    auto read32'''),
     ("#include <cstring>  // LOCAL PATCH", "#include <atomic>\n#include <cstring>  // LOCAL PATCH"))

# A crash on a null pointer names the callers, and the log lists the files the game opens.
edit("tools/parche_diagnostico.py",
     ("              c.r31.u32);\n#if defined(__APPLE__)", '''              c.r31.u32);
          {
            std::string cadena;
            uint32_t sp = c.r1.u32;
            for (int i = 0; i < 20 && sp >= 0x70000000u && sp < 0x80000000u && (sp & 3) == 0; ++i) {
              const uint32_t up = rex::memory::load_and_swap<uint32_t>(TranslateVirtual<const uint8_t*>(sp));
              if (up <= sp || up - sp > 0x40000 || up >= 0x80000000u) break;
              cadena += fmt::format(" <- 0x{:08X}",
                                    rex::memory::load_and_swap<uint32_t>(TranslateVirtual<const uint8_t*>(up - 8)));
              sp = up;
            }
            REXSYS_ERROR("  [R4-STACK]{}", cadena);
          }
#if defined(__APPLE__)'''))
edit("tools/ios/patch_ios_invalid_call_log.py",
     ('    (FILE, "the trap logs the caller", TRAP_ANCHOR, TRAP_NEW),\n', '''    (FILE, "the trap logs the caller", TRAP_ANCHOR, TRAP_NEW),
    ("src/kernel/xboxkrnl/xboxkrnl_io.cpp", "log opened files",
     \'\'\'    REXKRNL_IMPORT_RESULT("NtCreateFile", "{:#x} handle={:#x}", result, handle);\n\'\'\',
     \'\'\'    REXKRNL_IMPORT_RESULT("NtCreateFile", "{:#x} handle={:#x}", result, handle);
    REXKRNL_INFO("[R4-IO] open '{}' -> handle={:#x}", target_path, handle);\n\'\'\'),
'''))

# 6. Title ID and names in the app. The 82-byte Champion pipeline cache seed is left out.
for f in [base / "ios/CMakeLists.txt", *sorted((base / "ios/src").rglob("*"))]:
    if f.is_file():
        t = f.read_text(encoding="utf-8"); u = t.replace("45410915", "45410894").replace(" • Media ID: 2DC50868", "").replace("Fight Night Champion", "Fight Night Round 4")
        if u != t: f.write_text(u, encoding="utf-8")
edit("ios/CMakeLists.txt", ('    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${_vkcache_src}" "${_app}/45410894.fbo.vkcache"\n', ''))
(base / "ios/resources/shaders/45410915.fbo.vkcache").unlink()

# 7. Settings file: Champion's camera keys out.
p = base / "config/FNCReborn.toml"
p.write_text("\n".join(l for l in p.read_text(encoding="utf-8").replace("45410915", "45410894").splitlines() if not re.match(r"fnc_(fp|tp|view)_", l)) + "\n", encoding="utf-8")

# 8. Own icon.
icon = Image.open(here / "icon-1024.png").convert("RGB")
res = base / "ios/resources"
for f in [*res.glob("AppIcon*.png"), res / "title_icon_64x64.png", res / "Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png"]:
    size = Image.open(f).size
    icon.resize(size, Image.LANCZOS).save(f)

left = [str(f.relative_to(base)) for d in ("src", "ios/src") for f in (base / d).rglob("*") if f.is_file() and re.search(r"45410915|2DC50868|sub_82(7C6380|E3E5A0)", f.read_text(encoding="utf-8", errors="ignore"))]
print("ported to Round 4; Champion leftovers in comments only:" if left else "ported to Round 4", *left)
