#include "FirmwarePatch.h"

int main (int argc, char* argv[])
{
    int level = 2, first = 1;
    if (argc == 4) { level = FirmwarePatch::levelNames().indexOf (juce::String (argv[1]).trimCharactersAtStart ("-")); first = 2; }
    if ((argc != 3 && argc != 4) || level < 0)
    {
        std::fprintf (stderr, "usage: fw_patch [--basic|--advanced|--full] <Akai .upd or .syx> <patched file>\n");
        return 1;
    }
    const auto error = FirmwarePatch::patchFile (juce::File::getCurrentWorkingDirectory().getChildFile (argv[first]),
                                                 juce::File::getCurrentWorkingDirectory().getChildFile (argv[first + 1]), level);
    if (error.isNotEmpty()) { std::fprintf (stderr, "%s\n", error.toRawUTF8()); return 1; }
    std::printf ("written\n");
    return 0;
}
