#!/usr/bin/env python3
"""Round 4: the crowd and part of the music were missing on the iPhone.

Copied into tools/ios by port.py and applied after the other patches.

The game mixes six channels (front, centre, low, rear). SDL's iOS device answers with the number of channels it was asked for, not with what the
phone has, so the driver took the two-speaker phone for a 5.1 set and never ran its own fold to stereo: what the system does with the rear
channels is then out of our hands. The driver now always folds to stereo here. The level of each channel is logged every 5 s."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from patch_engine import run  # noqa: E402

DRV = "src/audio/sdl/sdl_audio_driver.cpp"

BLOCKS = [
    (DRV, "always fold to stereo",
     '''  // A 1-channel device gets the stereo fold too, then SDL collapses to mono.
  // Handing it a 6ch stream instead would use SDL's own downmix.
''',
     '''#if REX_PLATFORM_IOS
  // LOCAL PATCH - Round 4: SDL reports the six channels asked for on a phone with two speakers.
  obtained_spec.channels = 2;
  {
    StereoFold fold;
    fold.scale = 0.75f;
    SetStereoFold(fold);
  }
#endif
  // A 1-channel device gets the stereo fold too, then SDL collapses to mono.
  // Handing it a 6ch stream instead would use SDL's own downmix.
'''),
    (DRV, "level of each channel",
     '''  std::memcpy(output_frame, input_frame, frame_samples_ * sizeof(float));
  {
''',
     '''  std::memcpy(output_frame, input_frame, frame_samples_ * sizeof(float));
  {
    // LOCAL PATCH - Round 4: which of the game's channels carry sound (front left, front right, centre, low, rear left, rear right).
    static double r4_energy[6] = {};
    static uint64_t r4_samples = 0;
    static auto r4_level_since = std::chrono::steady_clock::now();
    for (uint32_t c = 0; c < 6; ++c) {
      for (uint32_t i = 0; i < channel_samples_; ++i) {
        const double v = rex::byte_swap(output_frame[c * channel_samples_ + i]);
        r4_energy[c] += v * v;
      }
    }
    r4_samples += channel_samples_;
    const auto r4_now = std::chrono::steady_clock::now();
    if (r4_now - r4_level_since >= std::chrono::seconds(5)) {
      int db[6];
      for (uint32_t c = 0; c < 6; ++c) {
        db[c] = int(std::lround(10.0 * std::log10(r4_energy[c] / double(r4_samples) + 1e-10)));
        r4_energy[c] = 0;
      }
      REXAPU_INFO("[R4-AUDIO] level in dB: front {} {}, centre {}, low {}, rear {} {}", db[0], db[1], db[2], db[3], db[4], db[5]);
      r4_samples = 0;
      r4_level_since = r4_now;
    }
  }
  {
'''),
    (DRV, "headers", "#include <chrono>\n", "#include <chrono>\n#include <cmath>\n"),
]

if __name__ == "__main__":
    sys.exit(run("r4_stereo", BLOCKS))
