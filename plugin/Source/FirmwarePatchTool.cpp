#include "FirmwarePatch.h"

int main (int argc, char* argv[])
{
    if (argc != 3) { std::fprintf (stderr, "usage: fw_patch <Akai .upd or .syx> <patched file>\n"); return 1; }
    const auto error = FirmwarePatch::patchFile (juce::File::getCurrentWorkingDirectory().getChildFile (argv[1]),
                                                 juce::File::getCurrentWorkingDirectory().getChildFile (argv[2]));
    if (error.isNotEmpty()) { std::fprintf (stderr, "%s\n", error.toRawUTF8()); return 1; }
    std::printf ("written\n");
    return 0;
}
