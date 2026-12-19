#pragma once
#include <juce_core/juce_core.h>

// MPK249/MPK261 firmware 1.02 patch (the same as tools/firmware/mpk249_fw_patch.py).
// Reads the official Akai .upd (or its .syx), checks it is exactly 1.02, writes the patched file.
// The Akai firmware is not part of the plugin: only the bytes the patch writes are (FirmwarePatchData.h).
namespace FirmwarePatch
{
    // Levels: 0 basic (display, LEDs and data knob back to the keyboard, knob to the script),
    // 1 advanced (+ custom characters, MPK261 split), 2 full (+ LED levels and pad colours 17-127).
    juce::StringArray levelNames();
    // Returns an empty string when `out` was written, else what went wrong.
    juce::String patchFile (const juce::File& in, const juce::File& out, int level = 2);
}
