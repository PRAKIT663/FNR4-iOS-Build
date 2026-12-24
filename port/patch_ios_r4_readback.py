#!/usr/bin/env python3
"""Round 4: the renderer does not stand waiting for pictures it reads back every time anyway. Copied into tools/ios by port.py and applied last.

A picture the GPU has copied out is also written into the game's memory. In the "smart" mode the one before it is written when the same copy came
in the last pictures too, the same number of times; otherwise everything waits until the GPU is done. In ring walks and round breaks that never
settles (the number of 256x256 copies changes, 320x184 ones go to changing addresses): one wait of 30 to 45 ms in every picture, 18 to 26
pictures a second, at any size of the scene (fnc.log of 0.11.2 and 0.11.3).
Now a copy to a place that was read back within the last 8 pictures takes the one from then, whatever the count. A place that is new is still
waited for, and so are the big ones (2 MB and up: the ring floor and the boxers' skin, which the game puts together in its memory).
Every 5 s: how many waits there still were, how long and for which sizes ([R4-WAIT])."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from patch_engine import run  # noqa: E402

VK = "src/graphics/vulkan/command_processor.cpp"

BLOCKS = [
    (VK, "read back recently: no wait",
     '''    resolve_key ^= uint64_t(occurrence < 7 ? occurrence : 7) << 61;
  }
#endif
  ReadbackBuffer& readback = readback_buffers_[resolve_key];
''',
     '''    resolve_key ^= uint64_t(occurrence < 7 ? occurrence : 7) << 61;
    // LOCAL PATCH - Round 4 (patch_ios_r4_readback.py): the one from a few pictures ago will do.
    if (!ios_smart_delayed && !ios_fnc_texture_resolve && written_length < 2048u * 1024u && occurrence < 7 &&
        REXCVAR_GET(r4_quick_readback)) {
      const auto r4_before = readback_buffers_.find(resolve_key);
      if (r4_before != readback_buffers_.end()) {
        const ReadbackBuffer& r4_last = r4_before->second;
        const uint32_t r4_index = 1 - r4_last.current_index;
        ios_smart_delayed = r4_last.last_used_frame + 8 >= frame_current_ && r4_last.mapped_data[r4_index] != nullptr &&
                            r4_last.sizes[r4_index] >= written_length;
      }
    }
  }
#endif
  ReadbackBuffer& readback = readback_buffers_[resolve_key];
'''),
    (VK, "the waits that are left: which",
     '''    read_index = 1 - write_index;
  } else if (!AwaitAllQueueOperationsCompletion()) {
    return true;
  }
''',
     '''    read_index = 1 - write_index;
  } else {
    const auto r4_from = std::chrono::steady_clock::now();
    const bool r4_done = AwaitAllQueueOperationsCompletion();
    R4CountReadbackWait(written_length, std::chrono::steady_clock::now() - r4_from);
    if (!r4_done) return true;
  }
'''),
    (VK, "the switch and the count",
     '''extern std::atomic<uint64_t> r4_gpu_wait_ns;
''',
     '''extern std::atomic<uint64_t> r4_gpu_wait_ns;
REXCVAR_DEFINE_BOOL(r4_quick_readback, true, "GPU",
                    "Round 4: do not wait for a picture that is read back again and again; the one before it is used");
// Command processor only.
static void R4CountReadbackWait(uint32_t length, std::chrono::steady_clock::duration time) {
  struct Size { uint32_t kilobytes, count; double ms; };
  static Size sizes[8] = {};
  static auto next = std::chrono::steady_clock::now() + std::chrono::seconds(5);
  for (Size& s : sizes) {
    if (s.count && s.kilobytes != length >> 10 && &s != &sizes[7]) continue;
    if (!s.count) s.kilobytes = length >> 10;
    ++s.count;
    s.ms += std::chrono::duration<double, std::milli>(time).count();
    break;
  }
  const auto now = std::chrono::steady_clock::now();
  if (now < next) return;
  next = now + std::chrono::seconds(5);
  std::string list;
  for (Size& s : sizes) {
    if (s.count) list += " " + std::to_string(s.kilobytes) + " KB: " + std::to_string(s.count) + " times " + std::to_string(int(s.ms)) + " ms,";
    s = {};
  }
  REXGPU_INFO("[R4-WAIT] waited for the GPU to read back{}", list);
}
'''),
]

if __name__ == "__main__":
    sys.exit(run("patch_ios_r4_readback", BLOCKS))
