# MPK Synth Scanner

Makes the MPKReborn knob pages for every synth installed on your computer, in one run.

For each instrument plug-in that Ableton Live knows, the scanner:

1. reads all of its parameters (`plugin_dump.exe` loads the plug-in without opening its window);
2. looks for NKS presets of that synth on the computer (Native Instruments folders, Komplete
   Kontrol's database, `--nks-dir`). If it finds them, the first pages are the ones the maker chose
   for NKS keyboards; the other parameters follow, grouped by section;
3. without NKS, builds the pages from the parameter names: page 1 = filter cutoff, resonance,
   filter envelope amount, drive/key track, amp envelope ADSR; then one page per section
   (Osc, Filter, Env, LFO, FX...);
4. writes a Live configuration (`Default.appc`, so Live shows those parameters without Configure,
   128 at most) and a knob map for the script (`maps/<synth>.json`).

## Use

1. Install the synth and open Live once, so Live scans it.
2. Run `MPK Synth Scanner.exe`. Nothing is installed: the results go to `scan-output` next to the exe,
   with `report.txt` listing what was made for each synth.
3. Check them, then run `install_results.bat` (same as `MPK Synth Scanner.exe --install`).
   Files already in the User Library are kept; add `--force` to replace them (the old file becomes
   `.bak`).
4. In Live, load a new instance of the synth: its knob pages are on knobs A/B.

Options: `--only "Diva,Serum 2"`, `--nks-dir <folder>`, `--no-nks`, `--plugin <file>` (scan a plug-in
Live has not seen), `--user-library <folder>`, `--timeout <seconds>`.

A plug-in that asks for activation or crashes only stops its own scan (each one runs in its own
process, with a time limit).

## Licences

`plugin_dump` uses the Steinberg VST3 SDK (MIT licence). NKS presets are third-party content: maps
made from them stay on your computer and are for your own use; do not publish them.
