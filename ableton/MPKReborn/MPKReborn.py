# Custom script for the Akai MPK249 in AbletonLive
# HYBRID v7 (Live 11) + LOOP functionality + Navigation - REFACTORED
# Based on the MPK261MX script by maxcloutier13
# (https://github.com/maxcloutier13/AbletonLive10_MPK261_MIDIRemoteScript), much modified
# for the MPK249 by dobemad.
# + Layout follow: selecting a track that holds the "MPK249 Layouts" plugin puts its layout on the keyboard
# + Parameter display: the name and value of the parameter you turn are shown in Live's status bar
#   and sent to the "MPK249 Layouts" plugin, which writes them on the keyboard's screen
# + Clip grid: pad bank D (pads 49-64, notes C4..D6 on USB A5) launches the clips of the
#   4 tracks x 4 scenes starting at the selected track and scene; the pads take the clip
#   colours (sent to the plugin, which writes them in the pads' RAM on port 4)
# + Preset - / + (switches 23 and 24, bank C): macro variations of a rack, otherwise the previous /
#   next Live preset of the same browser folder (hot-swap, as on Push); the name goes on the screen
# + Simple recording (Session view): Loop = Capture MIDI; REC / Enter = record 1/2/4/8 bars
#   (switch 22) in the first free slot, quantized to 1/16, metronome only while recording
# + Track-centred map (TRACK_MAP): knobs B = rack macros 9-16, knobs C = selected track, faders B / C =
#   sends, switches A = select track 1-8 (the selected MIDI track is armed), switches B = mute, switches
#   17-21 = Undo, Quantize, Duplicate loop, New scene, Scale on the keys

from __future__ import with_statement
import Live
import socket
import traceback
import colorsys
import math
import random
import time
import unicodedata
import binascii
import json
import os
import re
from _Framework.ControlSurface import ControlSurface


class _DefaultEntry(object):
    """First entry inside an instrument or effect in the browser: loads it with no preset."""
    is_loadable, is_folder, is_device, children = True, False, True, ()
    name = u'Default'

    def __init__(self, item):
        self.item = item
from _Framework.Layer import Layer
from _Framework.InputControlElement import MIDI_CC_TYPE, MIDI_NOTE_TYPE
from _Framework.SliderElement import SliderElement
from _Framework.EncoderElement import EncoderElement
from _Framework.ButtonElement import ButtonElement
from _Framework.ButtonMatrixElement import ButtonMatrixElement
from _Framework.MixerComponent import MixerComponent
from _Framework.DeviceComponent import DeviceComponent
from _Framework.TransportComponent import TransportComponent
from _Framework.DrumRackComponent import DrumRackComponent
from _Framework.MidiMap import MidiMap as MidiMapBase
from _Framework.MidiMap import make_button, make_encoder

# Preset - / + buttons: switches 23 and 24 (bank C) of the Ableton preset (plugin/templates/Ableton_MPKReborn.syx), USB A4, CC 112 / 113.
PRESET_CHANNEL = 3
PRESET_PREV_CC = 112
PRESET_NEXT_CC = 113
# Recording length button: switch 22 (bank C, USB A4, CC 37). It no longer arms track 22.
# Program pads: a synth preset (e.g. Sylenth1 on memory 1) can set pad bank D to notes on
# USB A6; pad n then picks program n of the selected track's instrument. Live does not pass
# Program Change from the keyboard to plugins, so the pads send notes and the script does it.
PROGRAM_PAD_CHANNEL = 5
# Enter of the DAW keypad (Ableton preset, Common channel): records like REC, or loads the
# selected item while browsing (knob C8 or an empty track).
ENTER_CC = 90
# Full keyboard display (4 lines x 20, SysEx 01 found in firmware 1.02, sent through MPKReborn_Port4):
#   1 track | instrument   2 knob turned (value, bar) or last message   3 scale | pad banks
#   4 preset of the instrument (while browsing: the selected item). False = the keyboard's own screen.
# Once written the keyboard keeps showing what the script draws until it is switched off.
DISPLAY_FULL = True
DISPLAY_BRIDGE_PORT = 47250
# True only with the patched firmware (firmware-patch): SysEx 02 00 00 gives display and LEDs back
# to the keyboard. With the original firmware 02 locks the display instead, so keep it False.
SCRIPT_VERSION = u'0.21.2'   # MPK Reborn script version: shown on the welcome screen and in Live's log
FIRMWARE_UNLOCK = True   # patched firmware installed on dobemad's keyboard (6 Dec 2026)
_FIRE = {}              # heat field of the pad fire (shared by both starts)
_SPLASH_START = None    # when the welcome screen started in this Live session (shared by both starts)
CUSTOM_CHARS = True      # True with firmware patch "sblocco06_manopola_caratteri": SysEx 02 with data loads
                         # the display's own characters; curves are drawn as filled bars (24 levels).
                         # With an older patch keep it False: there 02 with data gives the display back.
LED_LEVELS = True        # True with firmware patch "sblocco08_tutto_luci": SysEx 03 with 86 bytes = a level 0-8
                         # for every LED (729 colours per pad, fades). False: 03 on / off only (22 nibbles).
PAD_PALETTE = True       # True with firmware patch "sblocco09_tutto_tavolozza": clips light their pad with
                         # their own Live colour (palette colours 17-86 = Live colours 0-69, sent with
                         # SysEx 03 70). False: the nearest of the 16 factory colours.
PAD_CLIP_SATURATION = 1.0   # clip colours on the pads: 1.0 = full colour, lower = softer (toward white)
PAD_CLIP_BRIGHTNESS = 6     # level (0-8) of a full channel
PAD_CLIP_GAMMA = (1.4, 2.4, 2.2)    # r, g, b curves (higher = a weak channel weaker)
PAD_CLIP_WEIGHT = (1.0, 1.0, 0.85)  # r, g, b strength
LED_FINE = True          # True with firmware patch "sblocco11_tutto_fine": 17 levels per LED (0-16) instead of 9
LED_FINE32 = False       # True with the next full firmware patch (32 frames): levels 0-32 per LED
LED_MAX = 32 if LED_FINE32 else (16 if LED_FINE else 8)
KNOB_RELATIVE = False    # True with firmware patch "sblocco04_manopola_relativa" (the data knob sends +1 / -1)
LENGTH_CHANNEL = 3
LENGTH_CC = 37
RECORD_LENGTHS = (1, 2, 4, 8, 16, 0)   # bars (0 = free length: REC again closes the loop)
SIMPLE_RECORD = True            # False: REC works as before (fire the highlighted slot, then overdub)

# Track-centred map (setup phase 1). False = the old map: faders = volume of tracks 1-24,
# knobs B/C = pan of tracks 1-16, switches = arm tracks 1-24.
#   Knobs A   (USB A1): parameters of the selected device (a rack: macros 1-8)
#   Knobs B   (USB A2): macros 9-16 of the rack (other devices: parameters 9-16)
#   Knobs C   (USB A3): selected track: 1 pan, 2 send A, 3 send B, 4 groove amount; Live's scale: 5 root, 6 scale; 7 pads: drum page on a Drum Rack track, else clip grid by 4 scenes; 8 preset
#   Faders A / B / C: volume / send A / send B of tracks 1-8
#   Switches A (USB A2): select track 1-8 (the selected MIDI track is armed: ARM_FOLLOWS_SELECTION);
#                        press again on the selected track = arm on / off
#   Switches B (USB A3): mute tracks 1-8
#   Switches C (USB A4): 17 Undo, 18 Quantize, 19 Duplicate loop, 20 New scene, 21 Live's Scale mode (and the keys),
#                        22 recording length, 23 / 24 preset - / +
TRACK_MAP = True
ARM_FOLLOWS_SELECTION = True
SELECT_CHANNEL, MUTE_CHANNEL, FUNCTION_CHANNEL = 1, 2, 3
FUNCTION_CCS = {32: 'undo', 33: 'quantize', 34: 'duplicate', 35: 'new', 36: 'scale'}
# Loop workflow (dobemad, 19 Dec): REC on a looping clip of the selected track = overdub on / off;
# Session view: Play launches the selected scene, Stop stops the selected track (twice quickly = everything);
# S4C = New (a new scene with the clips that are playing, the selected track's slot left empty).
LOOP_TRANSPORT = True           # False: Play / Stop are Live's play / stop everywhere, as before 0.20
STOP_ALL_WINDOW = 0.5           # seconds: a second Stop within this time stops everything
REC_FOOTSWITCH = None           # e.g. (0, 64): a footswitch sending CC 64 on channel 1 works as REC

# Global variable to track overdub state
_overdub_flag = 0

# Custom make_encoder function to use RELATIVE knobs
def make_encoder(name, channel, number, midi_message_type):
    return EncoderElement(midi_message_type, channel, number, Live.MidiMap.MapMode.relative_two_compliment, name=name)

class MidiMap(MidiMapBase):
    def __init__(self, *a, **k):
        super(MidiMap, self).__init__(*a, **k)
        self.add_button('Play', 0, 118, MIDI_CC_TYPE)
        self.add_button('Record', 0, 119, MIDI_CC_TYPE)
        self.add_button('Stop', 0, 117, MIDI_CC_TYPE)
        self.add_button('Loop', 0, 114, MIDI_CC_TYPE)
        self.add_matrix('Encoders', make_encoder, 0, [[22, 23, 24, 25, 26, 27, 28, 29]], MIDI_CC_TYPE)

class MPKReborn(ControlSurface):
    def __init__(self, *a, **k):
        super(MPKReborn, self).__init__(*a, **k)
        self.show_message("MPK Reborn %s" % SCRIPT_VERSION)
        self.log_message('MPKReborn: MPK Reborn script v%s' % SCRIPT_VERSION)
        self._mx_migrate_old_folder()
        
        self._is_arrangement_view_active = False

        with self.component_guard():
            midimap = MidiMap()
            mixer_size = 24   # TRACK_MAP: 8
            
            # --- Pulsanti di navigazione ---
            self._UpButton = ButtonElement(False, MIDI_CC_TYPE, 0, 88, name='UpButton')
            self._DownButton = ButtonElement(False, MIDI_CC_TYPE, 0, 89, name='DownButton')
            self._LeftButton = ButtonElement(False, MIDI_CC_TYPE, 0, 20, name='LeftButton')
            self._RightButton = ButtonElement(False, MIDI_CC_TYPE, 0, 21, name='RightButton')
            
            # Listeners per la navigazione
            self._UpButton.add_value_listener(self._move_up)
            self._DownButton.add_value_listener(self._move_down)
            self._LeftButton.add_value_listener(self._move_left)
            self._RightButton.add_value_listener(self._move_right)

            # --- Preset - / + (switches 23 and 24, bank C: USB A4, CC 112 and 113) ---
            self._mx_preset_buttons = [ButtonElement(False, MIDI_CC_TYPE, PRESET_CHANNEL, cc, name='Preset_' + label)
                                       for cc, label in ((PRESET_PREV_CC, 'Prev'), (PRESET_NEXT_CC, 'Next'))]
            self._mx_preset_buttons[0].add_value_listener(self._mx_preset_prev)
            self._mx_preset_buttons[1].add_value_listener(self._mx_preset_next)
            self._mx_preset_folder = None   # items of the folder being browsed
            self._mx_preset_key = None      # device type (or rack name) that folder belongs to
            self._mx_preset_missing = set()   # names already searched in vain: never search again
            self._mx_preset_pending = 0       # knob C8: one step per display tick, never a queue

            # --- DEFINIZIONE CONTROLLI HARDWARE (Refactored) ---
            encoders = [EncoderElement(MIDI_CC_TYPE, bank + 1, 22 + i, Live.MidiMap.MapMode.relative_two_compliment, name='Encoder_' + str(bank * 8 + i)) for bank in range(3) for i in range(8)]
            volume_sliders = [SliderElement(MIDI_CC_TYPE, bank, 12 + i, name='Volume_Slider_' + str(bank * 8 + i)) for bank in range(3) for i in range(8)]
            if TRACK_MAP:
                arm_buttons = [None] * 24
                mixer_size = 8
            else:
                arm_buttons = [ButtonElement(False, MIDI_CC_TYPE, bank + 1, 32 + i, name='Arm_Button_' + str(bank * 8 + i)) for bank in range(3) for i in range(8)]
                arm_buttons[21] = None   # switch 22 = recording length (see LENGTH_CC)

            # --- INIZIALIZZAZIONE COMPONENTI ---
            # The Drum Rack's pad translation goes to whichever bank has the Drums role (see PAD BANKS).
            self._mx_drum_component = DrumRackComponent(name='Drum_Rack', is_enabled=False)
            self._mx_drum_component.set_enabled(True)
            
            if LOOP_TRANSPORT:
                # Play / Stop by the script: Live's own behaviour in Arrangement view, loop behaviour in Session view.
                self._mx_play_button = midimap['Play']
                self._mx_stop_button = midimap['Stop']
                self._mx_play_button.add_value_listener(self._mx_on_play)
                self._mx_stop_button.add_value_listener(self._mx_on_stop)
                self._mx_last_stop = 0.0
            else:
                transport = TransportComponent(name='Transport', is_enabled=False, layer=Layer(play_button=midimap['Play'], stop_button=midimap['Stop']))
                transport.set_enabled(True)
            
            self._BackButton = ButtonElement(False, MIDI_CC_TYPE, 0, 116, name='BackButton')
            self._FwdButton = ButtonElement(False, MIDI_CC_TYPE, 0, 115, name='FwdButton')
            self._BackButton.add_value_listener(self._on_arrangement_view_button_pressed)
            self._FwdButton.add_value_listener(self._on_session_view_button_pressed)
            
            self._device = DeviceComponent(name='Device', is_enabled=False, layer=Layer(parameter_controls=midimap['Encoders']), device_selection_follows_track_selection=True)
            self.set_device_component(self._device)
            self._device.set_enabled(True)
            
            self._mixer = MixerComponent(mixer_size, name='Mixer', is_enabled=False)
            
            self._record_button = midimap['Record']
            self._record_button.add_value_listener(self._on_record_button_pressed)
            self._mx_enter_button = ButtonElement(False, MIDI_CC_TYPE, 0, ENTER_CC, name='Enter')
            self._mx_enter_button.add_value_listener(self._mx_on_enter)

            # --- Simple recording (Session view) ---
            # Loop = Capture MIDI (Arrangement: loop on/off as before); REC / Enter = record a
            # clip of fixed length in the first free slot; switch 22 = length 1/2/4/8 bars.
            self._loop_button = midimap['Loop']
            self._loop_button.add_value_listener(self._mx_on_loop)
            self._length_button = ButtonElement(False, MIDI_CC_TYPE, LENGTH_CHANNEL, LENGTH_CC, name='Record_Length')
            self._length_button.add_value_listener(self._mx_on_length)
            self._mx_record_bars = 2          # 0 = free length (REC again to stop)
            self._mx_rec_quant = 'rec_q_sixtenth'   # input quantize while recording ('rec_q_no_q' = off)
            self._mx_rec_click = True         # metronome on while recording
            self._mx_clip_quant = ('rec_q_sixtenth', 1.0)   # S2C / menu: grid and amount for an existing clip
            self._mx_recording_slot = None
            self._mx_record_ticks = 0
            self._mx_metronome_was = None
            self._mx_overdubbing = None       # the clip slot of the selected track while REC overdubs into it
            if REC_FOOTSWITCH:
                self._mx_rec_footswitch = ButtonElement(True, MIDI_CC_TYPE, REC_FOOTSWITCH[0], REC_FOOTSWITCH[1], name='Rec_Footswitch')
                self._mx_rec_footswitch.add_value_listener(self._mx_on_rec_footswitch)
                self._mx_rec_foot_down = False

            self._mx_faders = volume_sliders        # faders A/B/C 1-8 (Faders: Mixer / Synth, dobemad 13 Dec)
            if self.FADERS_FOOTSWITCH:
                self._mx_footswitch = ButtonElement(True, MIDI_CC_TYPE, self.FADERS_FOOTSWITCH[0], self.FADERS_FOOTSWITCH[1], name='Faders_Footswitch')
                self._mx_footswitch.add_value_listener(self._mx_on_footswitch)
            # --- ASSEGNAZIONE LAYER AL MIXER (Refactored with a loop) ---
            if TRACK_MAP:
                # Faders A = volume, faders B = send A, faders C = send B of tracks 1-8.
                for i in range(mixer_size):
                    strip = self._mixer.channel_strip(i)
                    strip.set_volume_control(volume_sliders[i])
                    strip.set_send_controls((volume_sliders[8 + i], volume_sliders[16 + i]))
                # Knobs C 1-3 = pan, send A, send B of the selected track.
                self._mixer.selected_strip().set_pan_control(encoders[8])
                self._mixer.selected_strip().set_send_controls((encoders[9], encoders[10]))
                self._mx_setup_track_map(encoders)
            else:
                for i in range(mixer_size):
                    controls = dict(volume_control=volume_sliders[i], pan_control=encoders[i])
                    if arm_buttons[i] is not None:
                        controls['arm_button'] = arm_buttons[i]
                    self._mixer.channel_strip(i).layer = Layer(**controls)
            
            self._mixer.set_enabled(True)

        # --- LAYOUT FOLLOW (MPK249 Layouts plugin) ---
        self.song().view.add_selected_track_listener(self._mx_on_selected_track_changed)

        # --- PARAMETER DISPLAY ---
        # The knobs and faders are mapped by Live itself, so the script never sees their
        # MIDI: it watches the mapped parameters instead (update_display runs every 100 ms).
        self._mx_knobs_a = [midimap['Encoders'].get_button(i, 0) for i in range(8)]
        self._mx_watched = list(self._mx_knobs_a) + encoders + volume_sliders
        self._mx_seen = {}
        self._mx_socket = None
        self._mx_error_logged = False
        self._mx_watch_error_logged = False
        self._mx_grid_error_logged = False

        # --- PROGRAM PADS (USB A6): pad n = program n of the instrument ---
        self._mx_program_pending = None
        self._mx_nav_pending = []      # arrows / Enter while browsing, run at the display tick
        self._mx_menu = []             # data knob menu (patched firmware): stack of frames
        self._mx_menu_time = 0
        self._mx_menu_track = None
        self._mx_dev_levels = []       # device browser on an empty track: [[items], index] per column
        self._mx_nav = None            # None, 'chain', 'swap' or 'add' (see _mx_run_pending_preset)
        self._mx_nav_track = None
        self._mx_nav_time = 0
        self._mx_nav_prehear = False
        self._mx_chain, self._mx_chain_index = [], 0
        self._mx_swap_target = None
        self._mx_dev_time = 0
        with self.component_guard():
            self._mx_program_pads = [ButtonElement(True, MIDI_NOTE_TYPE, PROGRAM_PAD_CHANNEL, note, name='Program_Pad_%d' % (i + 1))
                                     for i, note in enumerate(self.GRID_NOTES)]
            for i, pad in enumerate(self._mx_program_pads):
                pad.add_value_listener(lambda value, i=i: self._mx_on_program_pad(i, value))

        # --- PAD BANKS: a role for each bank (see _mx_update_banks) ---
        self._mx_bank_pads, self._mx_bank_matrix = [], []
        with self.component_guard():
            for b, channel in enumerate(self.BANK_CHANNELS):
                pads = [ButtonElement(True, MIDI_NOTE_TYPE, channel, note, name='Pad_%s%d' % ('ABCD'[b], i + 1))
                        for i, note in enumerate(self.GRID_NOTES)]
                self._mx_bank_pads.append(pads)
                # For the Drum Rack translation: 4 x 4, top row first (pad 13 top left).
                self._mx_bank_matrix.append(ButtonMatrixElement(rows=[pads[12:16], pads[8:12], pads[4:8], pads[0:4]]))
        self._mx_roles = list(self.DEFAULT_ROLES)
        self._mx_colours = dict(self.DEFAULT_COLOURS)   # the plugin's Colours tab replaces them
        self._mx_octaves = list(self.DEFAULT_OCTAVES)
        self._mx_bank_state = [None] * 4      # (role, identifiers) applied to each bank
        self._mx_bank_colours = [None] * 4    # colours sent for each bank
        self._mx_palette = {}                 # palette index (17+) -> (r, g, b) levels 0-8 wanted
        self._mx_palette_sent = {}            # ... and as last sent to the keyboard
        self._mx_palette_time = 0.0
        self._mx_bank_listening = [False] * 4
        self._mx_drum_bank = None
        self._mx_roles_socket = None
        self._mx_grid_tick = 0
        self._mx_drum_error_logged = False

    # --- Pad banks ---
    # Each bank (A-D) has a role, chosen in the MPK249 Layouts plugin (Pads tab) and sent here:
    #   Drums   the Drum Rack of the selected track, pads coloured by sound (no Drum Rack: Live's scale)
    #   Scale   Live's scale from the bank's octave, root red
    #   Chords  chords of Live's scale for the "MPK249 Scala e Accordi" rack
    #   Clips   a 4x4 clip grid (the first Clips bank = tracks 1-4 from the selected one, the next 5-8...)
    #   Plugin  the plugin writes its own scale into the keyboard's notes: the script leaves the bank alone
    #   Preset  the preset's own notes, untouched
    # The keyboard keeps the Ableton preset notes (60-86 on USB A2-A5); the script translates every pad to the
    # note it plays, as Push does: a new scale or role is instant and nothing is written into the notes.
    ROLE_DRUMS, ROLE_SCALE, ROLE_CHORDS, ROLE_CLIPS, ROLE_PLUGIN, ROLE_PRESET = range(6)
    ROLE_NAMES = ('drums', 'scale', 'chords', 'clips', 'plugin', 'preset')
    DEFAULT_ROLES = (ROLE_DRUMS, ROLE_SCALE, ROLE_CHORDS, ROLE_CLIPS)
    DEFAULT_OCTAVES = (2, 1, 1, 1)      # first pad of a scale bank: octave 1 = C1 (note 36), 2 = C2...
    BANK_CHANNELS = (1, 2, 3, 4)        # USB A2-A5 in the Ableton preset (0-based MIDI channels)
    ROLES_PORT = 47253                  # older plugins send "MPK249ROLES\t<roles>\t<octaves>" here (now: settings file)
    GRID_NOTES = (60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77, 79, 81, 83, 84, 86)   # pads 1-16 of a bank
    PAD_OFF, PAD_GREY = 0, 16
    TRIAD_ZONE, SEVENTH_ZONE = 96, 108  # the "MPK249 Scala e Accordi" rack's chord zones
    # Pad colours by role (codes as in _mx_pad_colour; -1 = the clip's own colour). The plugin's
    # Colours tab writes its own into MPKReborn_settings.txt: "MPK249COLOURS\tkey=value,...".
    CLIP_COLOUR = -1
    DEFAULT_COLOURS = {
        'scale_root': 1, 'scale_note': 9, 'scale_hit': 16,
        'chord_root': 1, 'chord_triad': 9, 'chord_seventh': 10, 'chord_hit': 16,
        'drum_kick': 1, 'drum_snare': 2, 'drum_clap': 3, 'drum_hat_closed': 4, 'drum_hat_open': 7,
        'drum_cymbal': 9, 'drum_tom': 5, 'drum_perc': 8, 'drum_bell': 11, 'drum_shaker': 14,
        'drum_hand': 6, 'drum_tamb': 12, 'drum_wood': 13, 'drum_other': 10, 'drum_empty': 0, 'drum_hit': 16,
        'clip_stopped': -1, 'clip_playing': 5, 'clip_recording': 1, 'clip_empty': 0, 'clip_hit': -1,
    }

    def _mx_col(self, key, clip_colour=16):
        """Colour code for `key`; the clip's own colour where the setting says so."""
        value = self._mx_colours.get(key, self.DEFAULT_COLOURS.get(key, 0))
        return clip_colour if value == self.CLIP_COLOUR else value

    def _mx_read_colours(self, text):
        colours = dict(self.DEFAULT_COLOURS)
        for item in text.split(','):
            key, _, value = item.partition('=')
            if key in colours:
                try:
                    colours[key] = max(-1 if key.startswith('clip_') else 0, min(16, int(value)))
                except ValueError:
                    pass
        if colours != self._mx_colours:
            self._mx_colours = colours
            self._mx_bank_colours = [None] * 4   # repaint every bank
            self.log_message('MPKReborn pad colours from the plugin: %s' % text)

    def _mx_live_scale(self):
        song = self.song()
        steps = sorted(set(int(i) % 12 for i in list(song.scale_intervals))) or [0]
        return song.root_note % 12, steps

    SETTINGS_FILE = u'MPKReborn_settings.txt'   # written by the plugin next to this script
    PREFS_FILE = u'MPKReborn_prefs.txt'         # written by this script: choices made in the knob menu
    KNOB_VIEWS = ((u'graph', u'Graph'), (u'bar', u'Bars'))   # what a turned knob shows (menu > Settings)

    def _mx_prefs_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), self.PREFS_FILE)

    def _mx_prefs(self):
        prefs = getattr(self, '_mx_prefs_cache', None)
        if prefs is None:
            prefs = {}
            try:
                with open(self._mx_prefs_path(), 'rb') as f:
                    for line in f.read().decode('utf-8', 'ignore').splitlines():
                        parts = line.strip().split('\t')
                        if len(parts) == 2:
                            prefs[parts[0]] = parts[1]
            except Exception:
                pass                                # no file yet: defaults
            self._mx_prefs_cache = prefs
        return prefs

    def _mx_set_pad_style(self, value):
        self._mx_set_pref('pad_colours', value)
        self._mx_bank_colours = [None] * 4    # repaint the scale and chord banks

    def _mx_set_pref(self, key, value):
        prefs = self._mx_prefs()
        prefs[key] = value
        try:
            with open(self._mx_prefs_path(), 'wb') as f:
                f.write(u''.join(u'%s\t%s\n' % kv for kv in sorted(prefs.items())).encode('utf-8'))
        except Exception as e:
            self.log_message('MPKReborn prefs not saved: %s' % e)

    def _mx_knob_view(self):
        view = self._mx_prefs().get('knob_view', u'graph')
        return view if view in dict(self.KNOB_VIEWS) else u'graph'
    SETTINGS_CHECK = 1.0                        # seconds between two looks at the file's date

    def _mx_poll_roles(self):
        """Pad bank roles and colours. The plugin writes them into MPKReborn_settings.txt in this
        script's folder when you change them (Pads and Colours tabs): the script reads the file
        when Live starts and again whenever its date changes, so they stay even without the plugin.
        Older plugins send the same lines by UDP every 2 s: still accepted."""
        now = time.time()
        if now - getattr(self, '_mx_settings_check', 0) >= self.SETTINGS_CHECK:
            self._mx_settings_check = now
            self._mx_read_settings_file()
        if self._mx_roles_socket is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.bind(('127.0.0.1', self.ROLES_PORT))
            except Exception:
                sock.close()
                return
            sock.setblocking(False)
            self._mx_roles_socket = sock
        for _ in range(8):
            try:
                data = self._mx_roles_socket.recv(4096)
            except Exception:
                return
            self._mx_settings_line(data.decode('utf-8', 'ignore'))

    def _mx_read_settings_file(self):
        try:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), self.SETTINGS_FILE)
            stamp = os.path.getmtime(path)
        except Exception:
            return                                  # no file yet: the script's own defaults
        if stamp == getattr(self, '_mx_settings_stamp', None):
            return
        self._mx_settings_stamp = stamp
        try:
            with open(path, 'rb') as f:
                text = f.read().decode('utf-8', 'ignore')
        except Exception:
            return
        self.log_message('MPKReborn settings file read (%s)' % self.SETTINGS_FILE)
        for line in text.splitlines():
            self._mx_settings_line(line)

    def _mx_settings_line(self, line):
        parts = line.strip().split('\t')
        if len(parts) == 2 and parts[0] == 'MPK249COLOURS':
            self._mx_read_colours(parts[1])
            return
        if len(parts) < 3 or parts[0] != 'MPK249ROLES':
            return
        try:
            roles = [max(0, min(5, int(x))) for x in parts[1].split(',')][:4]
            octaves = [max(-1, min(8, int(x))) for x in parts[2].split(',')][:4]
        except ValueError:
            return
        if len(roles) == 4 and len(octaves) == 4 and (roles, octaves) != (self._mx_roles, self._mx_octaves):
            self._mx_roles, self._mx_octaves = roles, octaves
            text = ', '.join('%s %s' % ('ABCD'[b], self.ROLE_NAMES[r]) for b, r in enumerate(roles))
            self.log_message('MPKReborn pad banks: %s' % text)
            self.show_message('MPKReborn pad banks: ' + text)

    def _mx_bank_roles(self, rack):
        """The role each bank plays now: Drums without a Drum Rack becomes Scale."""
        roles = list(self._mx_roles)
        drum_seen = False
        for b, role in enumerate(roles):
            if role == self.ROLE_DRUMS:
                if rack is None or drum_seen:
                    roles[b] = self.ROLE_SCALE   # one Drum Rack translation at a time
                drum_seen = True
        return roles

    def _mx_update_banks(self):
        """Every 100 ms: apply each bank's role (pad notes, clip launching) and send its colours."""
        track = self.song().view.selected_track
        rack = self._mx_drum_rack(track) if track is not None else None
        root, steps = self._mx_live_scale()
        n = len(steps)
        roles = self._mx_bank_roles(rack)
        self._mx_grid_tick += 1
        rebuild = False
        drum_bank = roles.index(self.ROLE_DRUMS) if self.ROLE_DRUMS in roles else None
        clip_index = 0
        quiet = self._mx_splash_busy()              # no palette while the welcome screen plays
        if PAD_PALETTE and not quiet and not getattr(self, '_mx_palette_full', False):
            # the whole tuned palette from the start, not only the colours of the clips on the pads:
            # the keyboard's Edit menu then offers colours 17+ (its limit goes up with the first palette)
            self._mx_palette_full = True
            for index, levels in self._mx_pad_table().items():
                if 0 <= index <= 110:
                    self._mx_palette.setdefault(self.PALETTE_FIRST + index, tuple(levels))
        if PAD_PALETTE and not quiet and self._mx_palette and time.time() - self._mx_palette_time > 5.0:
            # the keyboard forgets the palette when switched off: every 5 s send the palette again.
            # Only the palette: writing the pad colours again fought with the keyboard's Edit menu
            # (the colour being edited jumped back, dobemad 13 Dec)
            self._mx_palette_sent = {}
        for b, role in enumerate(roles):
            pads = self._mx_bank_pads[b]
            if role == self.ROLE_SCALE:
                low = 12 * (self._mx_octaves[b] + 2)
                ids = tuple(min(127, low + root + 12 * (i // n) + steps[i % n]) for i in range(16))
            elif role == self.ROLE_CHORDS:
                ids = ()
                for zone in (self.TRIAD_ZONE, self.SEVENTH_ZONE):
                    row = tuple(zone + (root + steps[i % n]) % 12 for i in range(7))
                    ids += row + (row[0],)          # pad 8 / pad 16 = the root chord again
            else:
                ids = None                           # the pad's own note (Drum Rack translation, preset, plugin)
            if (role, ids) != self._mx_bank_state[b]:
                self._mx_bank_state[b] = (role, ids)
                for i, pad in enumerate(pads):
                    if ids is None:
                        pad.use_default_message()
                    else:
                        pad.set_identifier(ids[i])
                listen = role == self.ROLE_CLIPS
                if listen != self._mx_bank_listening[b]:
                    self._mx_bank_listening[b] = listen
                    for pad in pads:
                        if listen:
                            pad.suppress_script_forwarding = False
                            pad.add_value_listener(self._mx_on_grid_pad, identify_sender=True)
                        else:
                            pad.remove_value_listener(self._mx_on_grid_pad)
                if b != drum_bank:
                    for pad in pads:
                        pad.suppress_script_forwarding = False
                rebuild = True
            # Colours
            if role == self.ROLE_DRUMS:
                colours = self._mx_drum_colours(track, rack)
            elif role == self.ROLE_SCALE:
                tc = self._mx_track_pad_colours(track)
                if tc:
                    colours = (tuple(tc[1] if (i % n) == 0 else tc[0] for i in range(16)), (self._mx_col('scale_hit'),) * 16)
                else:
                    colours = (tuple(self._mx_col('scale_root') if (i % n) == 0 else self._mx_col('scale_note') for i in range(16)),
                               (self._mx_col('scale_hit'),) * 16)
            elif role == self.ROLE_CHORDS:
                tc = self._mx_track_pad_colours(track)
                if tc:
                    colours = (tuple(tc[1] if i % 8 in (0, 7) else tc[0] for i in range(16)), (self._mx_col('chord_hit'),) * 16)
                else:
                    colours = (tuple(self._mx_col('chord_root') if i % 8 in (0, 7) else
                                     self._mx_col('chord_triad' if i < 8 else 'chord_seventh') for i in range(16)),
                               (self._mx_col('chord_hit'),) * 16)
            elif role == self.ROLE_CLIPS:
                colours = self._mx_grid_colours(clip_index)
                clip_index += 1
            else:
                colours = 'x'                        # the plugin's or the preset's own colours
            if colours != self._mx_bank_colours[b]:
                self._mx_bank_colours[b] = colours
                if colours == 'x':
                    self._mx_send_udp(u'MPK249PADS\t%d\t%s\t%s' % (16 * b, ','.join(['x'] * 16), ','.join(['x'] * 16)))
                else:
                    # written straight into the keyboard's RAM through the port 4 bridge (off 0x57C, on 0x5BC)
                    self._mx_flush_palette()        # colours 17+ need their palette entry first
                    self._mx_ram_write(0x57C + 16 * b, colours[0])
                    self._mx_ram_write(0x5BC + 16 * b, colours[1])
        if not quiet:
            self._mx_flush_palette()                # entries not sent yet (also with no Clips bank)
        if drum_bank != self._mx_drum_bank:
            # After the pads got their own notes back: the translation reads them.
            self._mx_drum_bank = drum_bank
            self._mx_drum_component.set_pads(None if drum_bank is None else self._mx_bank_matrix[drum_bank])
            rebuild = True
        if rebuild:
            self.request_rebuild_midi_map()

    def _mx_grid_origin(self):
        """(tracks, first track index, scenes, first scene index) of the 4x4 box: the page of 4 tracks
        and 4 scenes holding the selection, so selecting or arming a track inside it does not move
        the grid (dobemad, 13 Dec)."""
        song = self.song()
        tracks = list(song.visible_tracks)
        scenes = list(song.scenes)
        selected = song.view.selected_track
        first_track = (tracks.index(selected) // 4) * 4 if selected in tracks else 0
        scene = song.view.selected_scene
        first_scene = (scenes.index(scene) // 4) * 4 if scene in scenes else 0
        return tracks, first_track, scenes, first_scene

    def _mx_grid_slot(self, pad, grid=0):
        """Clip slot under pad 0-15 (0 = bottom left) of the grid-th Clips bank, or None."""
        tracks, first_track, scenes, first_scene = self._mx_grid_origin()
        column, row_from_bottom = pad % 4, pad // 4
        t, sc = first_track + 4 * grid + column, first_scene + (3 - row_from_bottom)   # top row = selected scene
        if t >= len(tracks) or sc >= len(scenes):
            return None
        slots = tracks[t].clip_slots
        return slots[sc] if sc < len(slots) else None

    def _mx_on_grid_pad(self, value, sender):
        if not value:
            return
        try:
            grid = 0
            for b, pads in enumerate(self._mx_bank_pads):
                if sender in pads:
                    slot = self._mx_grid_slot(pads.index(sender), grid)
                    if slot is not None:
                        slot.fire()
                    return
                if self._mx_bank_listening[b]:
                    grid += 1
        except Exception as e:
            self.log_message('MPKReborn clip grid: %s' % e)

    @staticmethod
    def _mx_pad_colour(rgb):
        """Live colour (0xRRGGBB) -> MPK2 pad colour code 1-16, by hue.
        Codes: 1 Red, 2 Orange, 3 Amber, 4 Yellow, 5 Green, 6 Green-Blue, 7 Aqua, 8 Light Blue,
        9 Blue, 10 Purple, 11 Pink, 12 Hot Pink, 13 Light Purple, 14 Light Green, 15 Light Pink, 16 Grey."""
        r, g, b = ((rgb >> 16) & 0xFF) / 255.0, ((rgb >> 8) & 0xFF) / 255.0, (rgb & 0xFF) / 255.0
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        hue = h * 360
        nearest = lambda table: min(table, key=lambda t: abs(t[0] - hue))[1]
        if s < 0.15 or v < 0.2:
            return 16
        if s < 0.45:
            return nearest(((0, 15), (90, 14), (200, 13), (270, 13), (330, 15), (360, 15)))
        return nearest(((0, 1), (20, 2), (38, 3), (58, 4), (120, 5), (150, 6), (180, 7), (205, 8),
                        (235, 9), (275, 10), (320, 11), (340, 12), (360, 1)))

    PALETTE_FIRST = 17                  # first palette colour (0-16 = the factory colours)

    @staticmethod
    def _mx_rgb_levels(rgb):
        """Live colour (0xRRGGBB) -> pad LED levels (r, g, b) 0-8: always bright (dobemad: 'non devono
        sembrare spenti'), softened toward white like Live's clips, with LED gamma."""
        channels = [((rgb >> 16) & 0xFF) / 255.0, ((rgb >> 8) & 0xFF) / 255.0, (rgb & 0xFF) / 255.0]
        top = max(channels)
        if top <= 0.02:
            return (0, 0, 0)
        # every colour as bright as the pad allows (only its hue matters), then softened toward white
        channels = [c / top for c in channels]
        channels = [1.0 - PAD_CLIP_SATURATION * (1.0 - c) for c in channels]
        # per channel: the pads' blue LED looks much stronger than the red one (a violet came out blue,
        # dobemad 13 Dec), green tints everything grey: red gets a softer curve, blue a bit less light
        return tuple(int(round(PAD_CLIP_BRIGHTNESS * LED_MAX / 8.0 * w * c ** g))
                     for c, g, w in zip(channels, PAD_CLIP_GAMMA, PAD_CLIP_WEIGHT))

    def _mx_clip_colour(self, clip):
        """Pad colour code of a clip: its own Live colour through the palette, or the nearest factory colour."""
        if PAD_PALETTE:
            try:
                index = clip.color_index
                if 0 <= index <= 110:
                    code = self.PALETTE_FIRST + index
                    table = self._mx_pad_table()
                    self._mx_palette[code] = tuple(table[index]) if index in table else self._mx_rgb_levels(clip.color)
                    return code
            except Exception:
                pass
        return self._mx_pad_colour(clip.color)

    TRACK_NOTE_CODE = 127               # palette entry: the other scale pads, the track's colour dimmed (18 Dec:
                                        # last slot, so 87-126 stay free for the firmware's own colours)
    TRACK_NOTE_DIM = 0.15               # their brightness against the root (dobemad 17 Dec: accent too weak)

    def _mx_track_pad_colours(self, track):
        """Settings > Pad colours: Track colour (dobemad, 17 Dec): scale and chord banks take the selected track's
        colour: the root pads exactly as tuned, the other pads the same colour dimmed, like Push.
        (note code, root code), or None."""
        if not PAD_PALETTE or track is None or self._mx_prefs().get('pad_colours', u'roles') != u'track':
            return None
        try:
            index = track.color_index
            if not 0 <= index < 70:
                return None
            table = self._mx_pad_table()
            levels = tuple(table[index]) if index in table else self._mx_rgb_levels(track.color)
        except Exception:
            return None
        code = self.PALETTE_FIRST + index
        self._mx_palette[code] = levels
        # dimmed in proportion; a channel that is on stays at least 1 so the hue holds
        self._mx_palette[self.TRACK_NOTE_CODE] = tuple(
            max(1, int(round(v * self.TRACK_NOTE_DIM))) if v else 0 for v in levels)
        return self.TRACK_NOTE_CODE, code

    def _mx_pad_table(self):
        """Live colour index -> (r, g, b) levels tuned by eye with taratura_colori.py (pad_colours.json
        next to this script, read once at start); empty when there is none."""
        table = getattr(self, '_mx_pad_table_cache', None)
        if table is None:
            table = {}
            try:
                path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pad_colours.json')
                if os.path.exists(path):
                    with open(path) as f:
                        data = json.load(f)
                        scale = float(data.pop('_scale', 8))     # levels of the tool: 8 or 16 (--fine)
                        for k, v in data.items():
                            table[int(k)] = tuple(max(0, min(LED_MAX, int(round(int(x) * LED_MAX / scale))))
                                                  for x in v)[:3]
                    self.log_message('MPKReborn: pad colours from pad_colours.json (%d)' % len(table))
            except Exception as e:
                self.log_message('MPKReborn: pad_colours.json: %s' % e)
            self._mx_pad_table_cache = table
        return table

    def _mx_flush_palette(self):
        """Send the palette entries the keyboard does not have yet (F0 47 00 24 03 len 70 ii r g b ... F7)."""
        if not PAD_PALETTE or self._mx_splash_busy():
            return
        todo = sorted(k for k, v in self._mx_palette.items() if self._mx_palette_sent.get(k) != v)
        if not todo:
            return
        if not self._mx_palette_sent:
            self._mx_palette_time = time.time()
        while todo:
            first = todo[0]
            run = [first]
            while len(run) < 20 and first + len(run) in self._mx_palette:
                run.append(first + len(run))
            data = [0x70, first]
            for k in run:
                data += list(self._mx_palette[k])
                self._mx_palette_sent[k] = self._mx_palette[k]
            n = len(data)
            self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x03, (n >> 7) & 0x7F, n & 0x7F] + data + [0xF7])
            todo = [k for k in todo if k not in run]

    GRID_BLINK_TICKS = 4                # a starting clip blinks every 0.4 s

    def _mx_grid_colours(self, grid):
        """(off, on) colours of a Clips bank, steady so the keyboard gets few messages:
        a stopped clip shows its colour, a playing one green, a recording one red; only a clip
        about to start or stop blinks (each blink is a colour write through port 4)."""
        blink_on = (self._mx_grid_tick // self.GRID_BLINK_TICKS) % 2 == 0
        off, on = [], []
        for pad in range(16):
            slot = self._mx_grid_slot(pad, grid)
            if slot is None or not slot.has_clip:
                off.append(self._mx_col('clip_empty', 0)); on.append(self._mx_col('clip_hit', 16))
                continue
            clip = slot.clip
            own = self._mx_clip_colour(clip)
            stopped = self._mx_col('clip_stopped', own)
            playing = self._mx_col('clip_playing', own)
            if clip.is_recording:
                shown = self._mx_col('clip_recording', own)
            elif clip.is_triggered:
                shown = (playing if not clip.is_playing else stopped) if blink_on else self.PAD_OFF
            elif clip.is_playing:
                shown = playing
            else:
                shown = stopped
            off.append(shown)
            on.append(self._mx_col('clip_hit', own))
        return (tuple(off), tuple(on))

    def _mx_resend_grid(self):
        self._mx_bank_colours = [None] * 4   # a layout was sent: put the script's colours back on top

    # --- Drum pad colours (the Drums bank) ---
    # On a track with a Drum Rack the 16 pads of the Drums bank take the colour of their sound, read
    # from the names of the rack's 16 visible pads (the ones the bank plays).
    # (colour key, words): the first group with a word in the pad's name wins (colours: DEFAULT_COLOURS).
    DRUM_GROUPS = (
        ('drum_hat_closed', ('closed hat', 'closedhat', 'closed hi hat', 'closedhihat', 'closed hi-hat', 'closed hh', 'chh', 'ch', 'hhc', 'hh closed', 'hat closed', 'pedal hat', 'phh')),
        ('drum_hat_open', ('open hat', 'openhat', 'open hi hat', 'openhihat', 'open hi-hat', 'open hh', 'ohh', 'oh', 'hho', 'hh open', 'hat open')),
        ('drum_cymbal', ('crash', 'ride', 'china', 'splash', 'cymbal', 'cym', 'bell ride')),
        ('drum_hat_closed', ('hat', 'hats', 'hihat', 'hi-hat', 'hi hat', 'hh')),
        ('drum_kick', ('kick', 'kik', 'kck', 'bd', 'bass drum', 'bassdrum', '808 kick')),
        ('drum_clap', ('clap', 'clp', 'cp', 'snap', 'clapper')),
        ('drum_snare', ('snare', 'snr', 'sd', 'rim', 'rims', 'rimshot', 'rim shot', 'rs', 'sidestick', 'side stick', 'cross stick', 'crossstick', 'xstick')),
        ('drum_tom', ('tom', 'toms', 'floor tom', 'lt', 'mt', 'ht')),
        # The odd sounds: one colour each, none shared with the families above.
        ('drum_bell', ('cowbell', 'cow bell', 'bell', 'agogo')),
        ('drum_shaker', ('shaker', 'shake', 'maraca', 'cabasa', 'guiro')),
        ('drum_hand', ('conga', 'bongo', 'timbale', 'timbal', 'djembe', 'tabla', 'cuica')),
        ('drum_tamb', ('tamb', 'tambourine', 'triangle', 'jingle')),
        ('drum_wood', ('clave', 'block', 'woodblock', 'stick', 'whistle')),
        ('drum_perc', ('perc', 'percussion')),
    )

    def _mx_note_name(self, note):
        return '%s%d' % (self.NOTE_NAMES[note % 12], note // 12 - 2)

    def _mx_watch_drum_pad(self):
        """Pad hit on a Drum Rack: Live selects the pad you play (Auto Select in the Drum Rack),
        so the script shows its note and name on the display."""
        track = self.song().view.selected_track
        rack = self._mx_drum_rack(track) if track is not None else None
        pad = rack.view.selected_drum_pad if rack is not None else None
        note = pad.note if pad is not None else None
        old_rack, old_note = getattr(self, '_mx_drum_sel', (None, None))
        self._mx_drum_sel = (rack, note)
        if pad is None or old_rack is None or old_rack != rack or old_note == note:
            return
        self._mx_disp_event = (u'%s %s' % (self._mx_note_name(pad.note), pad.name), time.time())

    def _mx_drum_rack(self, track):
        """The Drum Rack on the track (also one level inside an Instrument Rack), or None."""
        devices = list(getattr(track, 'devices', ()) or ())
        for device in devices:
            if getattr(device, 'can_have_drum_pads', False):
                return device
        for device in devices:
            if getattr(device, 'can_have_chains', False):
                for chain in device.chains:
                    for inner in chain.devices:
                        if getattr(inner, 'can_have_drum_pads', False):
                            return inner
        return None

    @staticmethod
    def _mx_drum_words(name):
        """Pad name as space-separated lower-case words: '-', '_' and other signs split words, and so
        does a change between letters and digits ('Rim707' -> 'rim 707', 'Rim-707' -> 'rim 707')."""
        out, last = [], u''
        for c in (name or u'').lower():
            if not c.isalnum():
                c = u' '
            elif last.isalpha() and c.isdigit() or last.isdigit() and c.isalpha():
                out.append(u' ')
            out.append(c)
            last = c
        return u' '.join(u''.join(out).split())

    def _mx_drum_colour(self, name):
        text = u' %s ' % self._mx_drum_words(name)
        squashed = text.replace(u' ', u'')
        for key, words in self.DRUM_GROUPS:
            for word in words:
                word = self._mx_drum_words(word)
                if (u' %s ' % word) in text or (len(word) >= 4 and word.replace(u' ', u'') in squashed):
                    if key == 'drum_hat_closed' and u' open ' in text:
                        key = 'drum_hat_open'          # 'Hihat-707-Open': "open" anywhere in a hat's name
                    return self._mx_col(key)
        return self._mx_col('drum_other')

    def _mx_drum_colours(self, track, rack):
        pads = list(rack.visible_drum_pads)[:16]
        empty = self._mx_col('drum_empty')
        off = [self._mx_drum_colour(pad.name) if len(pad.chains) else empty for pad in pads]
        off += [empty] * (16 - len(off))
        colours = (tuple(off), (self._mx_col('drum_hit'),) * 16)
        if colours != getattr(self, '_mx_drum_logged', None):
            self._mx_drum_logged = colours
            self.log_message('MPKReborn drum colours on %s: %s' % (track.name, ', '.join(
                u'%s=%d' % (p.name, c) for p, c in zip(pads, off) if len(p.chains))))
        return colours

    # --- Parameter display ---
    DISPLAY_PORT = 47249   # UDP port on this computer where the MPK249 Layouts plugin listens
    SECOND_PORT = 47252    # the other plugin file (Layouts and Layouts FX in the same set): it keeps the state

    def update_display(self):
        super(MPKReborn, self).update_display()
        if not getattr(self, '_mx_browser_api_logged', False):
            # once: what Live's browser offers a script (tags / filters for the sample browser?)
            self._mx_browser_api_logged = True
            try:
                browser = self.application().browser
                self.log_message('MPKReborn browser API: %s' % ', '.join(n for n in dir(browser) if not n.startswith('_')))
                item = browser.samples
                self.log_message('MPKReborn browser item API: %s' % ', '.join(n for n in dir(item) if not n.startswith('_')))
            except Exception as e:
                self.log_message('MPKReborn browser API: %s' % e)
            try:   # can a script build a rack from Live's own devices? (insert_device / insert_chain / key zones)
                track = self.song().view.selected_track
                self.log_message('MPKReborn track API: %s' % ', '.join(n for n in dir(track) if not n.startswith('_')))
                for device in [d for t in self.song().tracks for d in t.devices]:
                    if getattr(device, 'can_have_chains', False):
                        self.log_message('MPKReborn rack API: %s' % ', '.join(n for n in dir(device) if not n.startswith('_')))
                        if len(device.chains):
                            self.log_message('MPKReborn chain API: %s' % ', '.join(n for n in dir(device.chains[0]) if not n.startswith('_')))
                        break
            except Exception as e:
                self.log_message('MPKReborn track API: %s' % e)
        try:
            self._mx_watch_parameters()
        except Exception as e:
            if not self._mx_error_logged:
                self._mx_error_logged = True
                self.log_message('MPKReborn parameter display: %s' % traceback.format_exc())
        try:
            self._mx_send_knobs()
        except Exception:
            if not getattr(self, '_mx_knobs_udp_logged', False):
                self._mx_knobs_udp_logged = True
                self.log_message('MPKReborn knobs view: %s' % traceback.format_exc())
        try:
            self._mx_watch_recording()
            self._mx_watch_overdub()
        except Exception:
            pass
        try:
            self._mx_draw_display()
        except Exception:
            if not getattr(self, '_mx_disp_error_logged', False):
                self._mx_disp_error_logged = True
                self.log_message('MPKReborn display: %s' % traceback.format_exc())
        try:
            self._mx_run_pending_program()
        except Exception:
            self.log_message('MPKReborn program pad: %s' % traceback.format_exc())
        try:
            self._mx_run_pending_preset()
        except Exception:
            self.log_message('MPKReborn preset: %s' % traceback.format_exc())
        try:
            self._mx_watch_drum_pad()
        except Exception:
            pass
        try:
            self._mx_watch_keyboard()
        except Exception:
            if not getattr(self, '_mx_kbd_error_logged', False):
                self._mx_kbd_error_logged = True
                self.log_message('MPKReborn keyboard state: %s' % traceback.format_exc())
        try:
            self._mx_poll_test_file()
        except Exception:
            self.log_message('MPKReborn test: %s' % traceback.format_exc())
        try:
            self._mx_watch_scale()
        except Exception as e:
            if not getattr(self, '_mx_scale_error_logged', False):
                self._mx_scale_error_logged = True
                self.log_message('MPKReborn scale: %s' % traceback.format_exc())
        try:
            self._mx_watch_track_list()
        except Exception:
            if not getattr(self, '_mx_list_error_logged', False):
                self._mx_list_error_logged = True
                self.log_message('MPKReborn track list: %s' % traceback.format_exc())
        try:
            self._mx_poll_roles()
            self._mx_update_banks()
        except Exception as e:
            if not self._mx_grid_error_logged:
                self._mx_grid_error_logged = True
                self.log_message('MPKReborn pad banks: %s' % traceback.format_exc())

    def _mx_knob_target(self, slot):
        """The parameter knob 'slot' (0-7 = K1A-K8A, 8-15 = K1B-K8B) drives right now, or None."""
        knobs = list(self._mx_knobs_a) + list(getattr(self, '_mx_macro_knobs', []) or [])
        if slot >= len(knobs):
            return None
        element = knobs[slot]
        try:
            getter = getattr(element, 'mapped_parameter', None)
            return getter() if getter is not None else getattr(element, '_parameter_to_map_to', None)
        except Exception:
            return None

    KNOB_C_NAMES = (u'Pan', u'Send A', u'Send B', u'Groove', u'Root', u'Scale', u'Drm page', u'Preset')

    SHORT_WORDS = {'attack': u'Atk', 'decay': u'Dec', 'sustain': u'Sus', 'release': u'Rel', 'resonance': u'Res',
                   'frequency': u'Freq', 'cutoff': u'Cut', 'level': u'Lvl', 'shape': u'Shp', 'amount': u'Amt',
                   'detune': u'Det', 'volume': u'Vol', 'octave': u'Oct', 'semitone': u'Semi', 'transpose': u'Trn',
                   'position': u'Pos', 'filter': u'Flt', 'envelope': u'Env', 'oscillator': u'Osc', 'drive': u'Drv',
                   'feedback': u'Fb', 'time': u'Tm', 'rate': u'Rt', 'speed': u'Spd', 'depth': u'Dpt'}

    @classmethod
    def _mx_short_name(cls, name, width):
        """'FEG1 Attack' -> 'FEG1 Atk' in 'width' characters: common words shortened first, then the
        spaces, then the inner lower-case vowels."""
        name = (name or u'-').strip()
        if len(name) <= width:
            return name
        words = [w for w in name.replace(u'<', u' ').replace(u'>', u' ').split() if w]
        words = [cls.SHORT_WORDS.get(w.lower(), w) for w in words]
        text = u' '.join(words)
        if len(text) > width:
            text = u''.join(w[:1].upper() + w[1:] for w in words)
        if len(text) > width:
            out = []
            for k, c in enumerate(text):
                inner = k > 0 and text[k - 1].isalpha() and c in u'aeiou'
                if not inner or len(text) - (k - len(out)) <= width:
                    out.append(c)
            text = u''.join(out)
        return text[:width]

    # Horizontal bar pieces for the knob map (custom characters 8-11): the left 1-4 of 5 pixel columns lit.
    MAP_GLYPHS = [tuple([sum(1 << (4 - j) for j in range(k))] * 8) for k in range(1, 5)]

    MAP_MODULE_WORDS = ('osc', 'oscillator', 'filter', 'filt', 'flt', 'amp', 'lfo', 'env', 'envelope', 'fe', 'ae',
                        'pe', 'le', 'noise', 'sub', 'unison', 'glide', 'vib', 'mod', 'fx', 'delay', 'reverb', 'chorus')

    @classmethod
    def _mx_map_split(cls, name):
        """('O1', 'Pos') for 'Osc 1 Pos', ('F1', 'Freq') for 'F1 Freq', ('F', 'Drive') for 'Filter Drive':
        a short tag for the module and the part that tells the knobs apart."""
        text = name.replace(u'<', u' ').replace(u'>', u' ').strip()
        m = MPKReborn.PARAM_PREFIX.match(text)
        if m:
            word, number = m.group(1), m.group(2)
            rest = text[m.end():].strip(u' -:')
            if rest and (number or word.lower() in cls.MAP_MODULE_WORDS):
                return (word[:1].upper() + (number or u'')), rest
        return u'', text

    def _mx_map_name(self, p, params, width=4):
        """'width' characters for a knob's parameter: the part that differs ('Pos', 'Transp', 'Atk').
        When two knobs would read the same, the module tag goes in front ('O1Pos' / 'O2Pos', 'FAtk' /
        'AAtk'). 12 Dec: 'Osc1 Osc1 Osc1' could not be told apart."""
        if p is None:
            return u'-'
        tag, rest = self._mx_map_split(p.name)
        short = self._mx_short_name(rest, width)
        same = [q for q in params if q is not None and q is not p and
                self._mx_short_name(self._mx_map_split(q.name)[1], width) == short]
        if tag and same:
            short = tag + self._mx_short_name(rest, max(1, width - len(tag)))
        return short[:width]

    def _mx_map_bar(self, p, width=4):
        """'width' cells: a bar of 5 x width pixels (custom characters) or, for a choice, its value as text."""
        if p is None:
            return [32] * width
        try:
            if p.is_quantized:
                return self._mx_lcd(self._mx_short_name(p.str_for_value(p.value), width), width)
            span = p.max - p.min
            fill = int(round(5 * width * (p.value - p.min) / span)) if span > 0 else 0
        except Exception:
            return [32] * width
        fill = max(0, min(5 * width, fill))
        if not CUSTOM_CHARS:
            full = int(round(fill / 5.0))
            return [0x10] * full + [ord('_')] * (width - full)
        cells = []
        for k in range(width):
            part = max(0, min(5, fill - 5 * k))
            cells.append(0x10 if part == 5 else (8 + part - 1 if part else ord('_')))
        return cells

    def _mx_knob_map_lines(self, bank):
        """80 cells, the knobs as they sit, 1-4 on top and 5-8 below: a row of names, a row of bars
        that move with the values (dobemad, 12 Dec: 'rappresentarla visivamente')."""
        if bank >= 2:
            cells = []
            for row in range(4):                       # knobs C: the script's own jobs, by name
                for col in (row, row + 4):
                    cells += self._mx_lcd(u'%d%s' % (col + 1, self.KNOB_C_NAMES[col]), 10)
            return cells
        params = [self._mx_knob_target(bank * 8 + i) for i in range(8)]
        if self._mx_prefs().get('map_style', u'grid') == u'pages':
            return self._mx_knob_map_pages(bank, params)
        if CUSTOM_CHARS:
            self._mx_glyphs_wanted = self.MAP_GLYPHS
        # 19 Dec (dobemad): no bars any more (the knob you turn shows its value on its own page):
        # each knob's name on two rows, module on top, parameter below ('FltA' / 'Cut').
        names = [self._mx_map_name2(p) for p in params]
        cells = []
        for half in (0, 4):
            tops = set(names[i][0] for i in range(half, half + 4))
            if len(tops) == 1 and params[half] is not None and names[half][1]:
                # the 4 knobs of a row share their module (LFO 1 Gain / Offset / Rate / Wave): its whole
                # name once on the top row, the parameters below
                words = params[half].name.split()
                cells += self._mx_lcd(u' '.join(words[:-1]) if len(words) > 1 else names[half][0], 20)
            else:
                for i in range(half, half + 4):
                    cells += self._mx_lcd(names[i][0], 4) + [32]
            for i in range(half, half + 4):
                cells += self._mx_lcd(names[i][1], 4) + [32]
        return cells

    CAMEL = re.compile(r'[A-Z]+[a-z]*|[a-z]+|\d+|[^\sA-Za-z\d]+')

    def _mx_map_name2(self, p):
        """Two rows of 4 characters for a knob: ('FltA', 'Cut') for 'Filter A Cutoff', ('LFO1', 'Rate'),
        ('Freq', '') for a single word."""
        if p is None:
            return (u'-', u'')
        text = p.name.replace(u'<', u' ').replace(u'>', u' ').replace(u'Dry/Wet', u'Mix').replace(u'DryWet', u'Mix').strip()
        words = text.split()
        if len(words) == 1 and len(words[0]) > 4:
            parts = []
            for x in self.CAMEL.findall(words[0]):    # 'FreqModSrc' -> Freq Mod Src, 'Tune1ModDepth' -> Tune1 Mod Depth
                if x.isdigit() and parts:
                    parts[-1] += x
                else:
                    parts.append(x)
            if len(parts) > 1 and all(len(x) > 1 for x in parts):
                words = parts
        if len(words) == 1:
            return (self._mx_short_name(words[0], 4), u'')
        top = self._mx_short_name(u' '.join(words[:-1]), 4)
        digits = u''.join(c for c in u''.join(words[:-1]) if c.isdigit())
        if digits and digits not in top:
            # 'Osc A1' -> 'OA1': initials + the module's number, which must not get lost
            top = (u''.join(x[0] for w in words[:-1] for x in self.CAMEL.findall(w) if x[0].isalpha()) + digits)[:4]
        return (top, self._mx_short_name(words[-1], 4))

    def _mx_knob_map_pages(self, bank, params):
        """Two pages, knobs 1-4 then 5-8, one knob per row: number, longer name, 8-cell bar (or the value
        of a choice). The page of the knob you touch shows; otherwise the two take turns every 2 s."""
        names = [p.name for p in params if p is not None]
        touched = getattr(self, '_mx_disp_param', None)
        current = None
        if touched is not None and time.time() - touched[3] < 4.0 and touched[0] in [p.name if p else None for p in params]:
            current = [p.name if p else None for p in params].index(touched[0])
            page = current // 4
        else:
            page = int(time.time() / 2.0) % 2
        if CUSTOM_CHARS:
            self._mx_glyphs_wanted = self.MAP_GLYPHS
        cells = []
        for i in range(page * 4, page * 4 + 4):
            p = params[i]
            if i == current:
                # the knob you are turning: arrow, its whole name and the value as text (dobemad, 12 Dec)
                text = touched[1].strip()[:9]
                cells += [126] + self._mx_lcd(p.name, 18 - len(text)) + [32] + self._mx_lcd(text, len(text))
                continue
            bar = self._mx_map_bar(p, 8)
            cells += self._mx_lcd(u'%d%s' % (i + 1, self._mx_map_name(p, params, 10)), 11) + [32] + bar
        return cells

    def _mx_control_bank(self):
        """The knob bank selected on the keyboard (global 0x19: 0 A, 1 B, 2 C); A when not known yet."""
        body = getattr(self, '_mx_kbd_global', None)
        if body is not None and len(body) > 0x19 and body[0x19] < 3:
            return body[0x19]
        return 0

    def _mx_param_page(self, p, name, text):
        """80 cells: row 1 device, row 2 the parameter's whole name, row 3 its value, row 4 a bar of
        100 pixels, or for a choice the ones before and after it."""
        owner = u''
        try:
            parent = p.canonical_parent
            owner = parent.name if parent is not None else u''
        except Exception:
            pass
        line1 = self._mx_lcd(owner, 20)
        line2 = self._mx_lcd(name, 20)
        line3 = self._mx_lcd(u'  ' + text, 20)
        line4 = [32] * 20
        if p is not None:
            try:
                items = list(p.value_items) if p.is_quantized else []
            except Exception:
                items = []
            if items:
                k = max(0, min(len(items) - 1, int(round(p.value - p.min))))
                left = (u'%s' % items[k - 1])[:8] if k > 0 else u''
                right = (u'%s' % items[k + 1])[:8] if k + 1 < len(items) else u''
                line4 = ([127] + self._mx_lcd(left, 8) if left else [32] * 9) + [32, 32] + \
                        (self._mx_lcd(right.rjust(8), 8) + [126] if right else [32] * 9)
            elif not p.is_quantized:
                line4 = self._mx_map_bar(p, 20)
                if CUSTOM_CHARS:
                    self._mx_glyphs_wanted = self.MAP_GLYPHS
        return line1 + line2 + line3 + line4

    KNOB_VALUE_SHOW = 1.5    # seconds a turned knob's value stays on the display before the knob map comes back

    def _mx_show_knob_map(self, bank, seconds=4.0):
        self._mx_disp_map = (bank, time.time() + seconds)

    def _mx_watch_parameters(self):
        moved = None
        for i, element in enumerate(self._mx_watched):
            try:
                getter = getattr(element, 'mapped_parameter', None)
                parameter = getter() if getter is not None else getattr(element, '_parameter_to_map_to', None)
                if parameter is None:
                    self._mx_seen.pop(i, None)
                    continue
                key = getattr(parameter, '_live_ptr', id(parameter))
                value = parameter.value
            except Exception as e:
                # One odd control must not stop the others (nor the clip grid colours).
                self._mx_seen.pop(i, None)
                if not self._mx_watch_error_logged:
                    self._mx_watch_error_logged = True
                    self.log_message('MPKReborn parameter display, control %d: %s' % (i, e))
                continue
            old = self._mx_seen.get(i)
            self._mx_seen[i] = (key, value)
            if old is None or old[0] != key or old[1] == value:
                continue          # new mapping (bank or device changed) or no change
            try:
                automated = getattr(parameter, 'automation_state', 0) == 1
            except Exception:
                automated = False
            if automated:
                continue          # moved by its automation, not by you
            moved = parameter
        if moved is not None:
            self._mx_show_parameter(moved)

    def _mx_show_parameter(self, parameter):
        owner = parameter.canonical_parent
        if not isinstance(owner, Live.Device.Device):
            owner = getattr(owner, 'canonical_parent', owner)    # mixer: the track
        value_text = parameter.str_for_value(parameter.value)
        self.show_message('%s  |  %s: %s' % (owner.name, parameter.name, value_text))
        span = parameter.max - parameter.min
        value127 = int(round(127.0 * (parameter.value - parameter.min) / span)) if span > 0 else 0
        self._mx_send_display(parameter.name, value_text, value127)
        self._mx_disp_graph = parameter
        knob_map = getattr(self, '_mx_disp_map', None)
        if knob_map is not None and time.time() < knob_map[1]:
            self._mx_disp_map = (knob_map[0], time.time() + self.KNOB_VALUE_SHOW + 3.0)   # back to the map once you let go

    def _mx_send_display(self, name, value_text, value127):
        self._mx_disp_param = (name, value_text, value127, time.time())
        # One small UDP packet to the plugin: "MPK249PARAM\t<name>\t<value text>\t<0-127>".
        self._mx_send_screen(u'MPK249PARAM\t%s\t%s\t%d' % (name, value_text, value127))

    # --- Knobs view for the plugin (dobemad, 13 Dec): the 16 knobs A/B of the focused device, with the page
    # of its map, for the plugin's Knobs tab and its overlay. Sent only when something changes (at most
    # 10 times a second), and every 2 s so a plugin opened later gets it.
    #   "MPK249KNOBS\t<seq>\t<device>\t<page 1-n or 0>\t<pages>\t<page A name>\t<page B name>\t<touched slot or -1>
    #    \t<16 x name\x1fvalue text\x1f0-127>"   seq goes up when the page or the device changes or a knob
    #    is turned: the overlay shows then.
    #   "MPK249PAGES\t<device>\t<name 1>\x1f<name 2>..."   the map's pages (when the device changes, every 2 s)
    # The plugin asks for a page with "MPK249GOTOPAGE\t<page 1-n>" on UDP 47251.
    KNOBS_EVERY = 0.1
    KNOBS_REPEAT = 2.0

    def _mx_send_knobs(self):
        now = time.time()
        if now - getattr(self, '_mx_knobs_time', 0) < self.KNOBS_EVERY:
            return
        self._mx_knobs_time = now
        self._mx_learn_tick()
        if getattr(self, '_mx_maps_changed', False):
            # 17 Dec: a saved map reached the knobs only after selecting another device
            self._mx_maps_changed = False
            self._mx_apply_knob_map()
        device = self._mx_focus_device()
        name = device.name if device is not None else u''
        pages = self._mx_device_map(device) if device is not None else None
        page = self._mx_map_page(device, pages) if pages else -1
        cells, names = [], []
        for slot in range(16):
            p = self._mx_knob_target(slot)
            if p is None:
                cells.append(u'\x1f\x1f0')
                names.append(None)
                continue
            try:
                text = p.str_for_value(p.value)
            except Exception:
                text = u'%.2f' % p.value
            span = (p.max - p.min) or 1.0
            cells.append(u'%s\x1f%s\x1f%d' % (p.name.replace(u'\t', u' '), text.replace(u'\t', u' ').strip(),
                                               int(round((p.value - p.min) / span * 127))))
            names.append(p.name)
        touched = -1
        param = getattr(self, '_mx_disp_param', None)
        if param is not None and now - param[3] < 2.0 and param[0] in names:
            touched = names.index(param[0])
        state = (name, page, touched, param[3] if param is not None and touched >= 0 else 0)
        seq = getattr(self, '_mx_knobs_seq', 0)
        last = getattr(self, '_mx_knobs_state', None)
        if last is None or state[:2] != last[:2] or (touched >= 0 and state[3] != last[3]):
            seq += 1
            self._mx_knobs_seq = seq
        self._mx_knobs_state = state
        page_a = pages[page].get('name', u'') if pages else u''
        page_b = pages[page + 1].get('name', u'') if pages and page + 1 < len(pages) else u''
        packet = u'MPK249KNOBS\t%d\t%s\t%d\t%d\t%s\t%s\t%d\t%s' % (
            seq, name, page + 1, len(pages) if pages else 0, page_a, page_b, touched, u'\t'.join(cells))
        repeat = now - getattr(self, '_mx_knobs_sent', 0) >= self.KNOBS_REPEAT
        if packet != getattr(self, '_mx_knobs_packet', None) or repeat:
            self._mx_knobs_packet = packet
            self._mx_knobs_sent = now
            self._mx_send_udp(packet)
            if pages and (repeat or name != getattr(self, '_mx_pages_device', None)):
                self._mx_pages_device = name
                self._mx_send_udp(u'MPK249PAGES\t%s\t%s' % (name, u'\x1f'.join(pg.get('name', u'') for pg in pages)))

    def _mx_goto_page(self, page):
        device = self._mx_focus_device()
        if device is not None and self._mx_device_map(device):
            self._mx_map_set_page(device, page - 1)

    def _mx_send_screen(self, text):
        """Text for the plugin to write as the preset name (8 characters). With DISPLAY_FULL the script
        draws the whole display itself: nothing is sent, so the port 4 bridge stays free for the
        script's own display and LED messages (dobemad, 17 Dec)."""
        if not DISPLAY_FULL:
            self._mx_send_udp(text)

    def _mx_send_udp(self, text):
        # Nobody listening = nothing happens.
        try:
            if self._mx_socket is None:
                self._mx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            data = text.encode('utf-8')
            for port in (self.DISPLAY_PORT, self.SECOND_PORT):
                try:
                    self._mx_socket.sendto(data, ('127.0.0.1', port))
                except socket.error:
                    pass   # Windows may report the other port as unreachable: ignore
        except Exception as e:
            if not self._mx_error_logged:
                self._mx_error_logged = True
                self.log_message('MPKReborn parameter display: %s' % e)

    # Funzioni per cambiare vista
    def _on_arrangement_view_button_pressed(self, value):
        if value != 0:
            self._is_arrangement_view_active = True
            self.application().view.show_view('Arranger')

    def _on_session_view_button_pressed(self, value):
        if value != 0:
            self._is_arrangement_view_active = False
            self.application().view.show_view('Session')

    # Funzione IBRIDA per il tasto Record
    def _on_record_button_pressed(self, value):
        global _overdub_flag
        if value != 0:
            if not self._mx_session_visible():
                self.song().record_mode = not self.song().record_mode
            elif SIMPLE_RECORD:
                self._mx_fixed_record()
            else:
                _current_slot = self.song().view.highlighted_clip_slot
                if _current_slot:
                    if not _current_slot.is_playing and not _current_slot.is_recording:
                        _current_slot.fire()
                    elif _current_slot.is_playing and not _current_slot.is_recording:
                        self.song().overdub = True
                        _overdub_flag = 1
                    elif _current_slot.is_playing and _current_slot.is_recording and _overdub_flag == 1:
                        self.song().overdub = False
                        _overdub_flag = 0
                    else:
                         _current_slot.fire()
    
    # --- METODI PER LA NAVIGAZIONE (Aggiunti) ---
    def _move_clipslot(self, up):
        scene = self.song().view.selected_scene
        scenes = self.song().scenes
        max_scenes = len(scenes)
        for i in range(max_scenes):
            if scene == scenes[i]:
                if up and i > 0: # Aggiunto controllo per non andare "fuori" dalla lista
                    self.song().view.selected_scene = scenes[i-1]
                elif not up and i < max_scenes - 1: # Aggiunto controllo
                    self.song().view.selected_scene = scenes[i+1]
                break # Trovato, usciamo dal ciclo

    def _move_track(self, left):
        track = self.song().view.selected_track
        tracks = self.get_all_tracks(only_visible=True)
        max_tracks = len(tracks)
        for i in range(max_tracks):
            if track == tracks[i]:
                if left and i > 0: # Aggiunto controllo
                    self.song().view.selected_track = tracks[i-1]
                elif not left and i < max_tracks - 1: # Aggiunto controllo
                    self.song().view.selected_track = tracks[i+1]
                break

    def get_all_tracks(self, only_visible=False):
        tracks = []
        for track in self.song().tracks:
            if not only_visible or track.is_visible:
                tracks.append(track)
        return tracks
        
    # Arrows and Enter are contextual: while browsing (knob C8, or a device on an empty track)
    # they move in the browser, like on Push 2; otherwise tracks / scenes and REC as before.
    def _mx_on_enter(self, value):
        if not value:
            return
        if self._mx_browsing() and not self._mx_menu:
            self._mx_nav_pending.append('enter')   # in the browser (Swap / Add): Enter loads
        else:
            self._on_record_button_pressed(value)

    def _move_up(self, value):
        if value > 0:
            if self._mx_browsing() and not self._mx_menu:   # a browser opened from the data knob menu leaves the DAW arrows to the clips
                self._mx_nav_pending.append('up')
            else:
                self._move_clipslot(True)

    def _move_down(self, value):
        if value > 0:
            if self._mx_browsing() and not self._mx_menu:
                self._mx_nav_pending.append('down')
            else:
                self._move_clipslot(False)

    def _move_left(self, value):
        if value > 0:
            if self._mx_browsing() and not self._mx_menu:
                self._mx_nav_pending.append('left')
            else:
                self._move_track(True)

    def _move_right(self, value):
        if value > 0:
            if self._mx_browsing() and not self._mx_menu:
                self._mx_nav_pending.append('right')
            else:
                self._move_track(False)

    # --- LAYOUT FOLLOW ---------------------------------------------------------
    # When a track is selected, look for the MPK249 Layouts plugin on it and press its
    # "Send now" parameter: the plugin sends that track's layout to the keyboard (port 4).
    # Tracks without the plugin leave the keyboard as it is.
    def _all_devices(self, devices):
        # Also look inside Instrument/MIDI racks.
        for device in devices:
            yield device
            if getattr(device, 'can_have_chains', False):
                for chain in device.chains:
                    for inner in self._all_devices(chain.devices):
                        yield inner

    # --- Track -> layout link (master plugin) ---
    # Every track gets a hidden id saved in the Live Set (Track.set_data): it stays the same when
    # the track is renamed or moved. On selection the script sends "MPK249TRACK\t<id>\t<name>\t<own>\t<copy of>"
    # and an MPK249 Layouts set as master sends the layout assigned to that id (own = 1: the track
    # has its own MPK249 Layouts, which wins). A duplicated track carries the same id: it gets a
    # new one, and "copy of" lets the master copy the assignment.
    TRACK_ID_KEY = 'mpk249_track_id'

    def _mx_track_id(self, track):
        """(id, id it was copied from or '')."""
        try:
            current = track.get_data(self.TRACK_ID_KEY, '') or ''
        except Exception as e:
            if not getattr(self, '_mx_track_data_logged', False):
                self._mx_track_data_logged = True
                self.log_message('MPKReborn track link: Track.get_data not available (%s), using names' % e)
            return '', ''
        copy_of = ''
        if current:
            for other in self.song().tracks:
                if other != track and other.get_data(self.TRACK_ID_KEY, '') == current:   # Live objects: compare with ==, not is
                    copy_of, current = current, ''   # a duplicate: this track gets its own id
                    break
        if not current:
            current = 'T%08x%04x' % (int(time.time()) & 0xFFFFFFFF, random.getrandbits(16))
            track.set_data(self.TRACK_ID_KEY, current)
            self.log_message('MPKReborn track link: new id %s for %s%s' % (current, track.name, (' (copy of %s)' % copy_of) if copy_of else ''))
        return current, copy_of

    def _mx_send_track(self, track, own):
        track_id, copy_of = self._mx_track_id(track)
        name = track.name.replace('\t', ' ')
        self._mx_send_udp(u'MPK249TRACK\t%s\t%s\t%d\t%s' % (track_id, name, 1 if own else 0, copy_of))

    # Every track of the set, for the master plugin's table (one packet per track, so a long name
    # never makes a packet too big): "MPK249TRACKLIST\t<index>\t<count>\t<id>\t<name>\t<own>".
    # Sent when the list changes, and again every 5 s for a plugin opened later.
    def _mx_watch_track_list(self):
        self._mx_list_ticks = getattr(self, '_mx_list_ticks', 0) + 1
        if self._mx_list_ticks % 10:
            return                                   # look once a second
        rows = []
        for track in self.song().tracks:
            track_id, _ = self._mx_track_id(track)
            rows.append((track_id, track.name.replace('\t', ' '), 1 if self._layouts_send_parameter(track) else 0))
        if rows == getattr(self, '_mx_list_sent', None) and self._mx_list_ticks % 50:
            return
        self._mx_list_sent = rows
        for index, (track_id, name, own) in enumerate(rows):
            self._mx_send_udp(u'MPK249TRACKLIST\t%d\t%d\t%s\t%s\t%d' % (index, len(rows), track_id, name, own))

    def _layouts_send_parameter(self, track):
        for device in self._all_devices(track.devices):
            label = (device.class_name + ' ' + device.class_display_name + ' ' + device.name).upper()
            if 'MPK249' not in label or 'LAYOUT' not in label:
                continue
            for parameter in device.parameters:
                if parameter.name.strip().upper() == 'SEND NOW':
                    return parameter
            message = 'MPKReborn: plugin found on %s but no "Send now" parameter (%s)' % (track.name, ', '.join(p.name for p in device.parameters))
            self.show_message(message)
            self.log_message(message)
            return False
        return None

    def _mx_on_selected_track_changed(self):
        track = self.song().view.selected_track
        if track is None:
            return
        if self._mx_chords_bank_active():
            self.schedule_message(3, self._mx_chords_ensure)
        if TRACK_MAP:
            self.schedule_message(2, self._mx_apply_knob_map)
        if TRACK_MAP:
            self.schedule_message(1, self._mx_arm_selected, track)
        try:
            self.schedule_message(1, self._mx_drum_auto_page, track)   # no changes inside a listener
        except Exception:
            self.log_message('MPKReborn drums: %s' % traceback.format_exc())
        try:
            self._mx_update_banks()   # before the layout: the plugin must know the colours first
        except Exception:
            pass
        parameter = self._layouts_send_parameter(track)
        try:
            self._mx_send_track(track, own=bool(parameter))
        except Exception as e:
            self.log_message('MPKReborn track link: %s' % traceback.format_exc())
        if parameter is False:
            return
        if parameter is None:
            self._mx_send_scale()   # a master plugin may send this track's layout, in Live's scale
            names = ', '.join('%s/%s/%s' % (d.class_name, d.class_display_name, d.name) for d in track.devices)
            self.show_message('MPKReborn: track %s, no MPK249 Layouts [%s]' % (track.name, names))
            self.log_message('MPKReborn layout follow: no MPK249 Layouts on %s [%s]' % (track.name, names))
            return
        self._mx_send_scale()   # the plugin puts the pads in Live's scale with this layout
        self.show_message('MPKReborn: sending layout of track %s' % track.name)
        self.log_message('MPKReborn layout follow: Send now on %s' % track.name)
        # Live does not allow changes from inside a listener: do it on the next tick.
        self.schedule_message(1, self._press_send, parameter)
        # The layout overwrites the pad colours: send the clip colours again once it is on.
        self.schedule_message(8, self._mx_resend_grid)
        self.schedule_message(20, self._mx_resend_grid)

    def _press_send(self, parameter):
        try:
            # Off then on: the plugin reacts to the change to "on".
            parameter.value = parameter.min
            parameter.value = parameter.max
            self.schedule_message(2, self._release_send, parameter)
        except Exception as e:
            self.log_message('MPKReborn layout follow: %s' % e)

    def _release_send(self, parameter):
        try:
            parameter.value = parameter.min
        except Exception:
            pass

    # --- TRACK MAP (setup phase 1) ----------------------------------------------
    def _mx_setup_track_map(self, encoders):
        self._mx_macro_knobs = encoders[0:8]          # knobs B: macros 9-16
        self._mx_groove_knob = encoders[11]            # knob C4: groove amount
        self._mx_groove_knob.add_value_listener(self._mx_on_groove)
        self._mx_root_knob, self._mx_scale_knob = encoders[12], encoders[13]   # knobs C5 / C6
        self._mx_root_knob.add_value_listener(self._mx_on_root)
        self._mx_scale_knob.add_value_listener(self._mx_on_scale_name)
        # Knob C7: Drum Rack pages (bank A), like Push's touch strip. Knob C8: previous / next preset
        # of the instrument, like switches 23 / 24. The clip grid (bank D) moves with the arrows.
        self._mx_drum_page_knob, self._mx_grid_page_knob = encoders[14], encoders[15]
        self._mx_drum_page_knob.add_value_listener(self._mx_on_drum_page)
        self._mx_grid_page_knob.add_value_listener(self._mx_on_preset_knob)
        self._mx_knob_sum = {}
        self._mx_select_buttons = [ButtonElement(False, MIDI_CC_TYPE, SELECT_CHANNEL, 32 + i, name='Select_%d' % (i + 1)) for i in range(8)]
        self._mx_mute_buttons = [ButtonElement(True, MIDI_CC_TYPE, MUTE_CHANNEL, 32 + i, name='Mute_%d' % (i + 1)) for i in range(8)]
        for button in self._mx_select_buttons:
            button.add_value_listener(self._mx_on_select, identify_sender=True)
        for button in self._mx_mute_buttons:
            button.add_value_listener(self._mx_on_mute, identify_sender=True)
        self._mx_function_buttons = {}
        for cc, action in FUNCTION_CCS.items():
            button = ButtonElement(True, MIDI_CC_TYPE, FUNCTION_CHANNEL, cc, name='Function_' + action)
            button.add_value_listener(getattr(self, '_mx_fn_' + action))
            self._mx_function_buttons[action] = button
        self._mx_auto_armed = set()
        self.song().add_appointed_device_listener(self._mx_on_device_changed)
        self.schedule_message(2, self._mx_on_device_changed)

    def _mx_on_device_changed(self):
        # Knobs B follow the selected device: macros 9-16 of a rack (parameter 0 is "Device On").
        try:
            device = self.song().appointed_device
            if device is not None and self._mx_is_ours(device):
                # The MPK249 Layouts plugin has nothing for the knobs: point them at the instrument.
                self.schedule_message(1, self._mx_appoint_instrument)
            parameters = self._mx_knobs_b_defaults(device)
            for i, knob in enumerate(self._mx_macro_knobs):
                knob.release_parameter()
                if i < len(parameters) and parameters[i] is not None:
                    knob.connect_to(parameters[i])
        except Exception:
            self.log_message('MPKReborn knobs B: %s' % traceback.format_exc())
        self._mx_apply_knob_map()

    # --- Virtual macros (dobemad, 6 Dec): the menu puts any parameter on a knob of banks A / B.
    # Saved in the track (Track.set_data), so it stays in the Set; works on any device, no rack.
    def _mx_knobs_b_defaults(self, device):
        """Knobs B by default: macros 9-16 of a rack; for any other device the SECOND bank of 8 that
        Live itself uses for it (the first one is on knobs A: Live's device bank). For a plugin that is
        parameters 9-16, as before; for a Live device it is its next bank by function (12 Dec: before,
        Analog's knobs B got 'Slide Dest A' and such)."""
        if device is None:
            return []
        pages = self._mx_device_map(device)
        if pages:
            return self._mx_map_page_params(device, self._mx_map_page(device, pages) + 1)
        if getattr(device, 'can_have_chains', False):
            return list(device.parameters)[9:17]
        try:
            from _Generic.Devices import parameter_banks
            banks = parameter_banks(device)
            if len(banks) > 1:
                return [p for p in banks[1]]
        except Exception:
            if not getattr(self, '_mx_banks_error_logged', False):
                self._mx_banks_error_logged = True
                self.log_message('MPKReborn knobs B banks: %s' % traceback.format_exc())
        return list(device.parameters)[9:17]

    # --- Device maps (dobemad, 12 Dec): pages of 8 parameters for a plugin, taken from its NKS mapping
    # and saved as maps/<synth>.json next to this script. With a map, knobs A = the current page and
    # knobs B = the next one; panel up/down at rest (or menu Edit > a page) change page.
    # File: {"devices": ["Sylenth1"], "pages": [{"name": "Filter A", "params": [{"name": "Cutoff",
    #        "param": "<Live parameter name>", "id": <NKS id>}, ... up to 8, null = empty knob]}]}
    def _mx_migrate_old_folder(self):
        """The script was called MPK249MX until 0.18: copy the user's files from that folder
        (settings, menu choices, pad colours, synth maps) when this folder has none yet."""
        try:
            import os, shutil
            here = os.path.dirname(os.path.abspath(__file__))
            old = os.path.join(os.path.dirname(here), 'MPK249MX')
            if not os.path.isdir(old):
                return
            pairs = [('MPK249MX_settings.txt', 'MPKReborn_settings.txt'),
                     ('MPK249MX_prefs.txt', 'MPKReborn_prefs.txt'),
                     ('pad_colours.json', 'pad_colours.json')]
            old_maps = os.path.join(old, 'maps')
            if os.path.isdir(old_maps):
                for name in os.listdir(old_maps):
                    if name.lower().endswith('.json'):
                        pairs.append((os.path.join('maps', name), os.path.join('maps', name)))
            copied = []
            for src, dst in pairs:
                a = os.path.join(old, src)
                b = os.path.join(here, dst)
                if os.path.isfile(a) and not os.path.exists(b):
                    if not os.path.isdir(os.path.dirname(b)):
                        os.makedirs(os.path.dirname(b))
                    shutil.copy2(a, b)
                    copied.append(dst)
            if copied:
                self.log_message('MPKReborn: copied from the old MPK249MX folder: %s' % ', '.join(copied))
        except Exception as e:
            self.log_message('MPKReborn: migration from MPK249MX: %s' % e)

    MAPS_DIR = u'maps'
    MAPS_CHECK = 1.0                            # seconds between two looks at the folder (the plugin's editor saves often)

    def _mx_device_maps(self):
        now = time.time()
        cache = getattr(self, '_mx_maps_cache', None)
        if cache is not None and now - cache[0] < self.MAPS_CHECK:
            return cache[1]
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), self.MAPS_DIR)
        stamp = []
        try:
            names = sorted(n for n in os.listdir(folder) if n.lower().endswith('.json'))
            stamp = [(n, os.path.getmtime(os.path.join(folder, n))) for n in names]
        except Exception:
            names = []
        if cache is not None and cache[2] == stamp:
            self._mx_maps_cache = (now, cache[1], stamp)
            return cache[1]
        maps, faders, presets, programs = {}, {}, {}, {}
        for n in names:
            try:
                with open(os.path.join(folder, n), 'rb') as f:
                    data = json.loads(f.read().decode('utf-8'))
                pages = [pg for pg in data.get('pages', []) if pg.get('params')]
                for dev in data.get('devices', []) or [os.path.splitext(n)[0]]:
                    maps[dev.lower()] = pages
                    if data.get('faders'):
                        faders[dev.lower()] = data['faders']
                    if data.get('programs'):
                        programs[dev.lower()] = data['programs']   # the synth's "MIDI Programs" folder
                devs = data.get('devices', []) or [os.path.splitext(n)[0]]
                for number in data.get('presets', []) or []:
                    if isinstance(number, int) and 1 <= number <= 30 and devs:
                        presets[number] = devs[0].lower()   # keyboard preset -> this map (wins over the name)
            except Exception as e:
                self.log_message('MPKReborn map %s not read: %s' % (n, e))
        self.log_message('MPKReborn device maps: %s' % (u', '.join(sorted(maps)) or u'none'))
        if cache is not None:
            self._mx_maps_changed = True        # a map was saved (e.g. by the plugin's editor): knobs again
        self._mx_maps_cache = (now, maps, stamp)
        self._mx_map_faders = faders
        self._mx_map_presets = presets
        self._mx_map_programs = programs
        return maps

    # --- Program Change names (dobemad, 19 Dec, Diva): a synth that takes its presets by Bank Select +
    # Program Change from a folder ("programs" in its map, e.g. Diva's "MIDI Programs": bank 0 = the
    # folder, bank n = its n-th sub-folder, program = n-th preset file, alphabetical). The script cannot
    # see the Program Change (it goes from the keyboard to the track), so it reads the values from the
    # keyboard's Prog Change page in its memory and shows the preset's name.
    KBD_PC_PROGRAM = 0x26       # keyboard global memory, Prog Change page (from the 19 Dec log, to verify)
    KBD_PC_MSB = 0x27
    KBD_PC_PAGES = (5, 6)       # keyboard page (global 0x1E) of Prog Change and Prog Change with bank

    def _mx_program_name(self, msb, program):
        self._mx_device_maps()
        programs = getattr(self, '_mx_map_programs', {})
        device = self._mx_focus_device()
        folder = None
        for dev in (getattr(device, 'class_display_name', None), getattr(device, 'name', None)):
            if dev and dev.lower() in programs:
                folder = programs[dev.lower()]
                break
        if folder is None and len(programs) == 1 and getattr(device, 'class_name', '') in ('PluginDevice', 'AuPluginDevice'):
            dev, folder = list(programs.items())[0]   # a plugin whose name differs from the map's (only one map has programs)
        if not folder or not os.path.isdir(folder):
            return None
        try:
            if msb > 0:
                subs = sorted((d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d))), key=lambda d: d.lower())
                if msb > len(subs):
                    return None
                bank_name = subs[msb - 1]
                folder = os.path.join(folder, bank_name)
            else:
                bank_name = os.path.basename(folder)
            files = sorted((f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))
                            and not f.startswith(u'_') and f.lower() != u'midi.bank.cache.txt'), key=lambda f: f.lower())
            if program >= len(files):
                return None
            return bank_name, os.path.splitext(files[program])[0]
        except Exception as e:
            self.log_message('MPKReborn programs: %s' % e)
            return None

    def _mx_on_program_values(self, body):
        if len(body) <= self.KBD_PC_MSB:
            return
        msb, program = body[self.KBD_PC_MSB], body[self.KBD_PC_PROGRAM]
        found = self._mx_program_name(msb, program)
        self.log_message('MPKReborn program change values: bank %d program %d -> %s' % (msb, program, found))
        if found:
            bank_name, name = found
            self._mx_pc_name = name                           # the Sound line of the menu shows it too,
            self._mx_pc_device = self._mx_focus_device()      # only while this device is the one in focus
            self.show_message(u'%s: %s  (%s, %d:%d)' % (u'Preset', name, bank_name, msb, program))
            self._mx_kbd_event(name)

    # --- Keyboard preset -> synth map (dobemad, 17 Dec): choosing a preset on the keyboard focuses the
    # synth of its map, so the knobs get its pages. The map whose "presets" list has the preset's number
    # wins; otherwise the preset's name (8 characters) is matched against the maps' device names.
    @staticmethod
    def _mx_alnum(text):
        return u''.join(c for c in (text or u'').lower() if c.isalnum())

    def _mx_map_for_preset(self, number, name):
        maps = self._mx_device_maps()
        if not maps:
            return None
        chosen = getattr(self, '_mx_map_presets', {}).get(number)
        if chosen in maps:
            return chosen
        short = self._mx_alnum(name)
        if len(short) < 3:
            return None
        for dev in sorted(maps):
            full = self._mx_alnum(dev)
            if full.startswith(short) or short.startswith(full):
                return dev
        return None

    def _mx_walk_devices(self, devices):
        for d in devices:
            yield d
            for chain in getattr(d, 'chains', ()) or ():
                for inner in self._mx_walk_devices(chain.devices):
                    yield inner

    def _mx_focus_map_device(self, number, name):
        dev = self._mx_map_for_preset(number, name)
        if dev is None:
            return
        song = self.song()
        tracks = [song.view.selected_track] + [t for t in song.tracks if t != song.view.selected_track]
        for track in tracks:
            if track is None:
                continue
            for device in self._mx_walk_devices(track.devices):
                names = [getattr(device, 'class_display_name', u''), device.name]
                if any(n and n.lower() == dev for n in names):
                    try:
                        if song.view.selected_track != track:
                            song.view.selected_track = track
                        song.view.select_device(device)
                    except Exception as e:
                        self.log_message('MPKReborn preset map: %s' % e)
                        return
                    self.log_message('MPKReborn preset %d %s -> map %s on %s' % (number, name, dev, track.name))
                    self._mx_kbd_event('Map %s' % device.name)
                    return
        self.log_message('MPKReborn preset %d %s: map %s, but no such device in the set' % (number, name, dev))

    # --- Learn for the plugin's map editor (dobemad, 17 Dec): while the editor is open the plugin sends
    # "MPK249LEARN\t1" every 2 s; the script then reports the parameter of the focused device that you
    # move with the mouse: "MPK249TOUCHED\t<device>\t<parameter name>".
    def _mx_learn_tick(self):
        if time.time() > getattr(self, '_mx_learn_until', 0.0):
            return
        device = self._mx_focus_device()
        if device is None:
            return
        params = list(device.parameters)[1:]
        values = [p.value for p in params]
        seen = getattr(self, '_mx_learn_seen', None)
        self._mx_learn_seen = (device, values)
        if seen is None or seen[0] != device or len(seen[1]) != len(values):
            return
        key = lambda q: getattr(q, '_live_ptr', id(q))
        now = time.time()
        noisy = getattr(self, '_mx_learn_noisy', set())
        moved = [p for p, old, new in zip(params, seen[1], values) if old != new]
        if now < getattr(self, '_mx_learn_settle', 0.0):
            noisy.update(key(p) for p in moved)      # moving by itself (LFO, automation, the plugin's own updates)
            return
        disp = getattr(self, '_mx_disp_param', None)
        if disp is not None and now - disp[3] < 1.0:
            return                                    # a knob or fader of the keyboard is moving: never learned
        on_knobs = set(key(t) for t in (self._mx_knob_target(slot) for slot in range(16)) if t is not None)
        for p in moved:
            if key(p) in on_knobs or key(p) in noisy:
                continue
            self._mx_learn_until = 0.0                # one parameter per press of Learn
            self._mx_send_udp(u'MPK249TOUCHED\t%s\t%s\t%d' % (device.name.replace(u'\t', u' '), p.name.replace(u'\t', u' '),
                                                               params.index(p) + 1))
            return

    # --- Parameter list for the plugin's map editor (dobemad, 17 Dec): the plugin asks with
    # "MPK249PARAMLIST" on UDP 47251; the answer goes in chunks of 40 names:
    # "MPK249PARAMLIST\t<device name>\t<class name>\t<first>\t<total>\t<name>\x1f<name>..."
    PARAMLIST_CHUNK = 40

    def _mx_send_param_list(self):
        device = self._mx_focus_device()
        if device is None:
            self._mx_send_udp(u'MPK249PARAMLIST\t\t\t0\t0\t')
            return
        names = [p.name.replace(u'\t', u' ').replace(u'\x1f', u' ') for p in list(device.parameters)[1:]]   # 0 = Device On
        dev = device.name.replace(u'\t', u' ')
        cls = (getattr(device, 'class_display_name', u'') or u'').replace(u'\t', u' ')
        for first in range(0, max(1, len(names)), self.PARAMLIST_CHUNK):
            chunk = names[first:first + self.PARAMLIST_CHUNK]
            self._mx_send_udp(u'MPK249PARAMLIST\t%s\t%s\t%d\t%d\t%s' % (dev, cls, first, len(names), u'\x1f'.join(chunk)))

    def _mx_device_map(self, device):
        if device is None:
            return None
        maps = self._mx_device_maps()
        if not maps:
            return None
        for name in (getattr(device, 'class_display_name', None), device.name):
            if name and name.lower() in maps:
                return maps[name.lower()]
        return None

    def _mx_map_page_key(self, device):
        track = self.song().view.selected_track
        return (track.name if track is not None else u'', device.name)

    def _mx_map_page(self, device, pages):
        page = getattr(self, '_mx_map_pages', {}).get(self._mx_map_page_key(device), 0)
        return max(0, min(len(pages) - 1, page))

    def _mx_map_page_params(self, device, page):
        """The 8 Live parameters of one page of the device's map (None for an empty or unknown knob)."""
        pages = self._mx_device_map(device)
        if not pages or page < 0 or page >= len(pages):
            return [None] * 8
        by_name = {}
        params = list(device.parameters)
        for p in params:
            by_name.setdefault(p.name, p)
        out = []
        for entry in (pages[page].get('params') or [])[:8]:
            target = None
            if entry:
                want = entry.get('param') or entry.get('name')
                k = entry.get('index')
                if isinstance(k, int) and 0 < k < len(params) and (not want or params[k].name == want):
                    target = params[k]                  # 17 Dec: by number, names can repeat (Diva: two "Attack")
                if target is None:
                    target = by_name.get(want)
                if target is None and entry.get('param') is None and isinstance(entry.get('id'), int):
                    k = entry['id'] + 1                 # Live's parameter 0 is "Device On"
                    target = params[k] if k < len(params) else None
            out.append(target)
        return out + [None] * (8 - len(out))

    def _mx_map_set_page(self, device, page):
        pages = self._mx_device_map(device)
        if not pages:
            return
        page = max(0, min(len(pages) - 1, page))
        if not hasattr(self, '_mx_map_pages'):
            self._mx_map_pages = {}
        self._mx_map_pages[self._mx_map_page_key(device)] = page
        self._mx_disp_event = (u'%d/%d %s' % (page + 1, len(pages), pages[page].get('name', u'')), time.time())
        self._mx_apply_knob_map()
        self.schedule_message(12, lambda: self._mx_show_knob_map(self._mx_control_bank()))

    KNOB_MAP_KEY = 'mpk249_knobs'
    KNOB_SLOTS = ['K%d%s' % (i + 1, bank) for bank in 'AB' for i in range(8)]

    def _mx_knob_map_get(self, track):
        try:
            data = json.loads(track.get_data(self.KNOB_MAP_KEY, '') or '[]')
        except Exception:
            data = []
        data = list(data)[:16]
        return data + [None] * (16 - len(data))

    def _mx_knob_map_set(self, track, slot, entry):
        data = self._mx_knob_map_get(track)
        data[slot] = entry
        track.set_data(self.KNOB_MAP_KEY, json.dumps(data) if any(data) else '')
        self.log_message('MPKReborn knobs: %s on %s = %r' % (self.KNOB_SLOTS[slot], track.name, entry))
        self._mx_apply_knob_map()

    def _mx_knob_devices(self, track):
        return [d for d in track.devices if not self._mx_is_ours(d)]

    def _mx_knob_resolve(self, track, entry):
        if not entry:
            return None
        try:
            name, index, param = entry
            devices = self._mx_knob_devices(track)
            candidates = ([devices[index]] if index < len(devices) and devices[index].name == name else []) + \
                         [d for d in devices if d.name == name]
            for device in candidates:
                for p in device.parameters:
                    if p.name == param:
                        return p
        except Exception:
            pass
        return None

    # --- Faders: Mixer / Synth (dobemad, 13 Dec): in Synth mode the 24 faders A/B/C drive the focused
    # synth's "faders" of its map (maps/<synth>.json: "faders": [24 entries, A1-A8, B1-B8, C1-C8, null = none]);
    # Mixer = volumes / send A / send B of tracks 1-8, as always. Menu > Faders, or the footswitch below.
    # A fader takes the parameter over when it reaches its value (Live's Takeover Mode).
    FADERS_FOOTSWITCH = None   # e.g. (0, 64): a footswitch sending CC 64 on channel 1 = held -> Mixer

    def _mx_fader_params(self, device):
        """The 24 parameters of the device's map for the faders, or None when it has none."""
        if device is None or not TRACK_MAP:
            return None
        maps = self._mx_device_maps()
        data = None
        for name in (getattr(device, 'class_display_name', None), device.name):
            if name and name.lower() in getattr(self, '_mx_map_faders', {}):
                data = self._mx_map_faders[name.lower()]
                break
        if not data:
            return None
        by_name = {}
        for p in device.parameters:
            by_name.setdefault(p.name, p)
        out = [by_name.get((e or {}).get('param') or (e or {}).get('name')) if e else None for e in data[:24]]
        return out + [None] * (24 - len(out))

    def _mx_faders_synth(self):
        held = getattr(self, '_mx_footswitch_held', False)
        return (self._mx_prefs().get('faders', u'mixer') == u'synth') != held

    def _mx_apply_faders(self):
        faders = getattr(self, '_mx_faders', None)
        if not faders:
            return
        device = self._mx_focus_device() if hasattr(self, '_mx_focus_device') else None
        params = self._mx_fader_params(device) if self._mx_faders_synth() else None
        key = (tuple(id(p) if p is not None else 0 for p in params) if params else None)
        if key == getattr(self, '_mx_faders_key', 'none'):
            return
        self._mx_faders_key = key
        for i in range(8):
            strip = self._mixer.channel_strip(i)
            if params:
                strip.set_volume_control(None)
                strip.set_send_controls((None, None))
            else:
                for fader in (faders[i], faders[8 + i], faders[16 + i]):
                    fader.release_parameter()
                strip.set_volume_control(faders[i])
                strip.set_send_controls((faders[8 + i], faders[16 + i]))
        if params:
            for fader, p in zip(faders, params):
                fader.release_parameter()
                if p is not None:
                    fader.connect_to(p)
        self.log_message('MPKReborn faders: %s' % ('synth (%s)' % device.name if params else 'mixer'))

    def _mx_toggle_faders(self):
        synth = self._mx_prefs().get('faders', u'mixer') != u'synth'
        self._mx_set_pref('faders', u'synth' if synth else u'mixer')
        device = self._mx_focus_device()
        if synth and self._mx_fader_params(device) is None:
            self._mx_disp_event = (u'Faders: Synth (none)', time.time())
        else:
            self._mx_disp_event = (u'Faders: %s' % (u'Synth' if synth else u'Mixer'), time.time())
        self._mx_apply_faders()

    def _mx_on_footswitch(self, value):
        self._mx_footswitch_held = value >= 64
        self._mx_apply_faders()

    def _mx_apply_knob_map(self):
        try:
            self._mx_apply_faders()
        except Exception:
            self.log_message('MPKReborn faders: %s' % traceback.format_exc())
        try:
            track = self.song().view.selected_track
            params = [self._mx_knob_resolve(track, e) for e in self._mx_knob_map_get(track)] if track is not None else [None] * 16
            device = self.song().appointed_device
            pages = self._mx_device_map(device) if device is not None and not self._mx_is_ours(device) else None
            if not any(params) and not pages:
                if getattr(self, '_mx_knobs_custom', False):
                    self._mx_knobs_custom = False
                    for knob in self._mx_knobs_a:
                        knob.release_parameter()
                    self._device.set_enabled(True)          # knobs A back to Live's device bank
                return
            self._mx_knobs_custom = True
            self._device.set_enabled(False)
            if pages:
                defaults = [None] + self._mx_map_page_params(device, self._mx_map_page(device, pages))
            else:
                defaults = list(device.parameters) if device is not None else []
            defaults_b = self._mx_knobs_b_defaults(device)
            knobs = list(self._mx_knobs_a) + list(self._mx_macro_knobs)
            for i, knob in enumerate(knobs):
                target = params[i]
                if target is None:
                    if i < 8:
                        target = defaults[1 + i] if 1 + i < len(defaults) else None
                    else:
                        target = defaults_b[i - 8] if i - 8 < len(defaults_b) else None
                knob.release_parameter()
                if target is not None:
                    knob.connect_to(target)
        except Exception:
            self.log_message('MPKReborn knobs map: %s' % traceback.format_exc())

    def _mx_appoint_instrument(self):
        try:
            device = self.song().appointed_device
            if device is None or not self._mx_is_ours(device):
                return
            target = self._mx_preset_target()
            if target is not None:
                self.song().view.select_device(target)
                self.log_message('MPKReborn knobs: %s instead of %s' % (target.name, device.name))
        except Exception:
            self.log_message('MPKReborn knobs: %s' % traceback.format_exc())

    def _mx_on_groove(self, value):
        # Relative knob (two's complement): 1-63 up, 65-127 down.
        step = value if value < 64 else value - 128
        song = self.song()
        song.groove_amount = max(0.0, min(1.3, song.groove_amount + step * 0.01))
        percent = int(round(song.groove_amount * 100))
        self._mx_say('Groove amount %d%%' % percent, 'Groov%3d' % percent)

    NOTE_NAMES = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')
    SCALES = ('Major', 'Minor', 'Dorian', 'Mixolydian', 'Lydian', 'Phrygian', 'Locrian',
              'Harmonic Minor', 'Melodic Minor', 'Major Pentatonic', 'Minor Pentatonic', 'Minor Blues')
    KNOB_STEP = 6   # relative ticks for one step of root / scale

    def _mx_knob_steps(self, key, value):
        # Relative knob -> whole steps, so one click of the knob does not jump a whole scale.
        total = self._mx_knob_sum.get(key, 0) + (value if value < 64 else value - 128)
        steps = int(total / self.KNOB_STEP)
        self._mx_knob_sum[key] = total - steps * self.KNOB_STEP
        return steps

    def _mx_show_scale(self):
        song = self.song()
        root = self.NOTE_NAMES[song.root_note % 12]
        self._mx_say('Scale: %s %s' % (root, song.scale_name), '%s %s' % (root, song.scale_name))
        self._mx_scale_to_devices()

    def _mx_scale_to_devices(self):
        # Live's Scale MIDI effects on the selected track: with "Use Current Scale" on they follow
        # Live's scale by themselves; their own Base (root) is set too, for the ones without it.
        track = self.song().view.selected_track
        if track is None:
            return
        for device in self._all_devices(track.devices):
            if device.class_name != 'MidiScale':
                continue
            names = [p.name for p in device.parameters]
            if not getattr(self, '_mx_scale_params_logged', False):
                self._mx_scale_params_logged = True
                self.log_message('MPKReborn scale device parameters: %s' % ', '.join(names))
            for parameter in device.parameters:
                lname = parameter.name.strip().lower()
                if 'current scale' in lname or lname in ('scale mode', 'use scale'):
                    try:
                        if parameter.value != parameter.max:
                            parameter.value = parameter.max   # "Use Current Scale" on: follows Live's scale
                    except Exception:
                        self.log_message('MPKReborn scale device: %s' % traceback.format_exc())
                if lname in ('base', 'root', 'root note'):
                    try:
                        if parameter.is_quantized and len(parameter.value_items) >= 12:
                            parameter.value = self.song().root_note % 12
                    except Exception:
                        self.log_message('MPKReborn scale device: %s' % traceback.format_exc())

    def _mx_on_root(self, value):
        steps = self._mx_knob_steps('root', value)
        if steps:
            song = self.song()
            song.root_note = (song.root_note + steps) % 12
            song.scale_mode = True
            self._mx_show_scale()

    def _mx_on_scale_name(self, value):
        steps = self._mx_knob_steps('scale', value)
        if not steps:
            return
        song = self.song()
        names = list(self.SCALES)
        index = names.index(song.scale_name) if song.scale_name in names else -1
        for _ in range(len(names)):
            index = (index + (1 if steps > 0 else -1)) % len(names)
            try:
                song.scale_name = names[index]
                break
            except Exception:
                self.log_message('MPKReborn scale: Live does not know the scale %r' % names[index])
        song.scale_mode = True
        self._mx_show_scale()

    # --- Pages: knob C7 = Drum Rack pads (knob C8 = presets; the clip grid moves with the arrows) ---
    DRUM_ROWS = 32          # a Drum Rack has 128 pads = 32 rows of 4; 4 rows are visible

    def _mx_drum_page_name(self, rack):
        row = rack.view.drum_pads_scroll_position
        low = row * 4
        return '%s%d-%s%d' % (self.NOTE_NAMES[low % 12], low // 12 - 2, self.NOTE_NAMES[(low + 15) % 12], (low + 15) // 12 - 2)

    def _mx_on_drum_page(self, value):
        steps = self._mx_knob_steps('drum page', value)
        if not steps:
            return
        track = self.song().view.selected_track
        rack = self._mx_drum_rack(track) if track is not None else None
        if rack is None:
            # No drums here: the knob moves the clip grid, if a pad bank shows it.
            if self.ROLE_CLIPS in self._mx_roles:
                self._mx_grid_page_step(steps)
            return
        view = rack.view
        view.drum_pads_scroll_position = self._mx_drum_page_step(view.drum_pads_scroll_position, steps)
        name = self._mx_drum_page_name(rack)
        self._mx_say('Drum pads %s' % name, name)

    # Pages of 16 pads aligned to C1 (note 36, Live's default), plus the two ends of the rack:
    # turning past an end and back always lands on the same blocks again.
    DRUM_PAGES = sorted(set([0, DRUM_ROWS - 4] + list(range(1, DRUM_ROWS - 4, 4))))

    def _mx_drum_page_step(self, row, steps):
        pages = self.DRUM_PAGES
        for _ in range(abs(steps)):
            if steps > 0:
                row = next((p for p in pages if p > row), row)
            else:
                row = next((p for p in reversed(pages) if p < row), row)
        return row

    def _mx_drum_auto_page(self, track):
        """On a drum track whose 16 visible pads are all empty: show the first page with sounds."""
        try:
            self._mx_drum_auto_page_now(track)
        except Exception:
            self.log_message('MPKReborn drums: %s' % traceback.format_exc())

    def _mx_drum_auto_page_now(self, track):
        rack = self._mx_drum_rack(track)
        if rack is None or any(len(p.chains) for p in rack.visible_drum_pads):
            return
        pads = list(rack.drum_pads)
        for index, pad in enumerate(pads):
            if len(pad.chains):
                row = max(p for p in self.DRUM_PAGES if p <= index // 4)   # the page that shows this pad
                rack.view.drum_pads_scroll_position = row
                self.log_message('MPKReborn drums: %s shows pads from note %d' % (track.name, row * 4))
                return

    def _mx_on_preset_knob(self, value):
        # Only remember the direction: the step runs at the next display tick. A browser lookup
        # can take a while, and running one per knob message queued minutes of work (Live froze).
        # Turning only moves through the names (on the screen and in Live's status bar); the
        # Like Push 2: turning selects and pre-listens (browser.preview_item), nothing loads
        # until you confirm with switch 24 (switch 23 cancels). Plugin programs are cheap to
        # switch, so those still load once the knob rests.
        steps = self._mx_knob_steps('preset', value)
        if steps:
            self._mx_preset_browse = getattr(self, '_mx_preset_browse', 0) + (1 if steps > 0 else -1)
            self._mx_preset_browse_time = time.time()
            self._mx_preset_preview_due = True

    PRESET_REST = 1.0      # plugin programs: seconds without turning before the program changes
    PREHEAR_REST = 0.3     # seconds without turning before the selected preset is pre-listened
    BROWSE_TIMEOUT = 20.0  # an unconfirmed browse is dropped after this long

    def _mx_on_program_pad(self, index, value):
        if value:
            self._mx_program_pending = index   # done in update_display, never in the MIDI callback

    def _mx_run_pending_program(self):
        index, self._mx_program_pending = self._mx_program_pending, None
        if index is None:
            return
        device = self._mx_preset_target()
        if device is None:
            self._mx_say('no instrument on this track', True)
            return
        presets = list(getattr(device, 'presets', None) or [])
        if index >= len(presets):
            self._mx_say('%s: no program %d' % (device.name, index + 1), True)
            return
        device.selected_preset_index = index
        self.log_message('MPKReborn program pad %d on %s' % (index + 1, device.name))
        self._mx_preset_show('%s  %d/%d: %s' % (device.name, index + 1, len(presets), presets[index]), presets[index])

    # --- NAVIGATION IN LEVELS, LIKE PUSH ---
    # Knob C8 is the jog wheel. Turned in normal play it walks the device chain of the track
    # (instrument, effects, devices inside racks; "+ ..." at the ends adds a device); knobs A
    # follow the device it points to. Switch S8 on a device = Swap: the browser opens
    # where that device comes from, C8 / up-down move with preview, right opens a folder, left
    # goes back up (from the top: back to the chain), Enter loads in place of the device and
    # stays in Swap. Switch S7 = Add (S8 on a "+" in the chain does the same). Enter is REC
    # except inside the browser (12 Dec: Enter on the chain no longer swaps).
    DEVICE_CATEGORIES = (('Sounds', 'sounds'), ('Drums', 'drums'), ('Instruments', 'instruments'),
                         ('Audio Effects', 'audio_effects'), ('MIDI Effects', 'midi_effects'),
                         ('Plug-ins', 'plugins'), ('Samples', 'samples'), ('User Library', 'user_library'))
    SAMPLE_DEVICES = ('OriginalSimpler', 'MultiSampler')   # Swap on these = choose a sample (as on Push)
    CHAIN_TIMEOUT = 15.0          # seconds without turning C8 before the chain cursor goes away
    DEVICE_BROWSE_TIMEOUT = 30.0  # Swap / Add left alone this long closes

    def _mx_run_pending_preset(self):
        nav, self._mx_nav_pending = self._mx_nav_pending, []
        moves = getattr(self, '_mx_preset_browse', 0)
        self._mx_preset_browse = 0
        self._mx_preset_preview_due = False
        self._mx_preset_pending = 0
        if not (moves or nav or self._mx_nav):
            return
        track = self.song().view.selected_track
        if track is None:
            return
        now = time.time()
        if self._mx_nav and track != self._mx_nav_track:
            self._mx_nav_end(None)
        if moves or nav:
            self._mx_nav_time = now
        for action in nav:
            if action == 'swap' and self._mx_nav == 'chain' and self._mx_chain:
                self._mx_chain_enter()                 # S8 on the chain: OK (swap the device, or add on "+ Effect")
            elif action in ('swap', 'add') and self._mx_nav in ('swap', 'add'):
                self._mx_nav_end('Browser closed')   # S7 / S8 again: close, like Push's Add / Swap
            elif action == 'swap':
                self._mx_swap_open(self._mx_chain_device() or self._mx_preset_target())
            elif action == 'add':
                self._mx_add_open(None)
        if moves:
            if self._mx_nav in ('swap', 'add'):
                self._mx_nav_move(moves, False)
            else:
                self._mx_chain_move(moves)
        for action in nav:
            if action == 'chain':
                if not self._mx_nav:
                    self._mx_chain_move(0)
                continue
            if action in ('swap', 'add'):
                continue
            if self._mx_nav == 'chain':
                # Enter no longer swaps from the chain (dobemad, 12 Dec: one Enter too many on stage
                # must not open the browser): Swap / Add are S8 / S7 and the menu.
                if action == 'left':
                    self._mx_nav_end(None)
            elif self._mx_nav in ('swap', 'add'):
                self._mx_nav_action(action)
        if self._mx_nav in ('swap', 'add') and self._mx_nav_prehear and now - self._mx_nav_time >= self.PREHEAR_REST:
            self._mx_nav_prehear = False
            item = self._mx_nav_item()
            browser = self.application().browser
            try:
                browser.stop_preview()
                if item is not None and not isinstance(item, tuple) and item.is_loadable and not getattr(item, 'is_device', False):
                    browser.preview_item(item)
            except Exception:
                pass
        timeout = self.CHAIN_TIMEOUT if self._mx_nav == 'chain' else self.DEVICE_BROWSE_TIMEOUT
        if self._mx_nav and now - self._mx_nav_time >= timeout:
            self._mx_nav_end(None if self._mx_nav == 'chain' else 'Browser closed')

    def _mx_browsing(self):
        return self._mx_nav in ('swap', 'add')

    # chain level
    def _mx_chain_items(self, track):
        items = []   # no "+" before the instrument: too easy to land on it (S7 / Add puts MIDI effects first anyway)

        def walk(devices, depth):
            for device in devices:
                if self._mx_is_ours(device):
                    continue
                items.append(('device', device, depth))
                if (getattr(device, 'can_have_chains', False) and not getattr(device, 'can_have_drum_pads', False)
                        and depth < 2):
                    for chain in device.chains:
                        walk(chain.devices, depth + 1)
        walk(track.devices, 0)
        items.append(('add', 'audio_effects'))
        return items

    def _mx_chain_device(self):
        if self._mx_nav == 'chain' and self._mx_chain:
            entry = self._mx_chain[self._mx_chain_index]
            if entry[0] == 'device':
                return entry[1]
        return None

    def _mx_chain_move(self, moves):
        track = self.song().view.selected_track
        if self._mx_track_is_empty():
            self._mx_add_open(None)   # nothing to choose: straight to Add, like Push on an empty track
            return
        if self._mx_nav != 'chain':
            self._mx_chain = self._mx_chain_items(track)
            appointed = self.song().appointed_device
            self._mx_chain_index = 0
            for i, entry in enumerate(self._mx_chain):
                if entry[0] == 'device' and appointed is not None and entry[1] == appointed:
                    self._mx_chain_index = i
            self._mx_nav, self._mx_nav_track = 'chain', track
            moves = 0                 # the first click only shows where you are
        self._mx_chain_index = max(0, min(len(self._mx_chain) - 1, self._mx_chain_index + moves))
        entry = self._mx_chain[self._mx_chain_index]
        if entry[0] == 'device':
            try:
                self.song().view.select_device(entry[1])
            except Exception:
                pass
            name = u'  ' * entry[2] + entry[1].name
        else:
            name = u'+ MIDI effect' if entry[1] == 'midi_effects' else u'+ Effect'
        devices = sum(1 for e in self._mx_chain if e[0] == 'device')
        ordinal = sum(1 for e in self._mx_chain[:self._mx_chain_index + 1] if e[0] == 'device')
        self._mx_disp_browse = name
        self._mx_disp_event = (u'Device %d/%d S8=swap' % (ordinal, devices) if entry[0] == 'device'
                               else u'Enter = add here', time.time() + 3600)
        self.show_message(u'MPKReborn device: %s   (Enter or S8 = swap, S7 = add)' % name.strip())

    def _mx_focus_step(self, delta):
        """Panel left / right at rest: the previous / next device of the track gets the focus (knobs,
        menu Edit, faders in Synth mode). Only a short note on the display, no chain view."""
        track = self.song().view.selected_track
        if track is None or self._mx_track_is_empty():
            self._mx_disp_event = (u'No devices', time.time())
            return
        if self._mx_nav == 'chain':
            self._mx_nav_end(None)
        devices = [e[1] for e in self._mx_chain_items(track) if e[0] == 'device']
        if not devices:
            return
        current = self._mx_focus_device()
        index = devices.index(current) if current in devices else 0
        index = max(0, min(len(devices) - 1, index + delta))
        try:
            self.song().view.select_device(devices[index])
        except Exception:
            pass
        self._mx_disp_event = (u'%d/%d %s' % (index + 1, len(devices), devices[index].name), time.time())

    def _mx_chain_enter(self):
        entry = self._mx_chain[self._mx_chain_index]
        if entry[0] == 'device':
            self._mx_swap_open(entry[1])
        else:
            self._mx_add_open(entry[1])

    # swap / add levels: [[items, index], ...], first column = categories
    def _mx_track_is_empty(self):
        track = self.song().view.selected_track
        return (track is not None and track != self.song().master_track
                and not [d for d in track.devices if not self._mx_is_ours(d)])

    def _mx_dev_categories(self):
        browser = self.application().browser
        items = []
        for label, attr in self.DEVICE_CATEGORIES:
            item = getattr(browser, attr, None)
            if item is not None:
                items.append(item)
        return items

    @staticmethod
    def _mx_children(item, limit=2000):
        out = []
        for child in item.children:
            out.append(child)
            if len(out) >= limit:
                break
        return out

    AUDIO_EXTENSIONS = ('.wav', '.aif', '.aiff', '.flac', '.mp3', '.ogg', '.m4a', '.wave')

    def _mx_is_sample(self, item):
        return not item.is_folder and item.name.lower().endswith(self.AUDIO_EXTENSIONS)

    def _mx_has_samples(self, folder, budget=1500):
        """Is there an audio file somewhere inside? (cached; a very big folder counts as yes)"""
        cache = getattr(self, '_mx_samples_cache', None)
        if cache is None:
            cache = self._mx_samples_cache = {}
        key = folder.uri
        if key in cache:
            return cache[key]
        found, queue, seen = False, [folder], 0
        while queue and not found:
            for child in queue.pop(0).children:
                seen += 1
                if self._mx_is_sample(child):
                    found = True
                    break
                if child.is_folder:
                    queue.append(child)
                if seen >= budget:
                    found = True
                    break
        cache[key] = found
        return found

    def _mx_category_index(self, attr):
        names = [a for label, a in self.DEVICE_CATEGORIES if getattr(self.application().browser, a, None) is not None]
        return names.index(attr) if attr in names else 0

    def _mx_add_open(self, category):
        track = self.song().view.selected_track
        if category is None:
            category = 'sounds' if self._mx_track_is_empty() and track.has_midi_input else 'audio_effects'
        self._mx_nav_samples = category == 'samples'
        if category == 'samples':
            self._mx_dev_levels = [[self._mx_sample_places(), 0]]   # where samples live: choose, then folders
        else:
            self._mx_dev_levels = [[self._mx_dev_categories(), self._mx_category_index(category)]]
            if category != 'sounds' or not self._mx_track_is_empty():
                self._mx_nav_open_folder()
        self._mx_nav, self._mx_nav_track, self._mx_swap_target = 'add', track, None
        self.log_message('MPKReborn browser: add on %s' % track.name)
        self._mx_nav_changed()

    def _mx_sample_places(self):
        """Live's Samples, the User Library and the folders added to Live's browser (Places)."""
        browser = self.application().browser
        places = [getattr(browser, 'samples', None), getattr(browser, 'user_library', None)]
        try:
            places += list(browser.user_folders)
        except Exception:
            pass
        try:
            # Live's Collections (the coloured labels in the browser sidebar): the only kind of
            # tag a script can read. Only the ones that hold something.
            places += [c for c in browser.colors if len(c.children)]
        except Exception:
            pass
        return [p for p in places if p is not None]

    def _mx_swap_open(self, device):
        track = self.song().view.selected_track
        if device is None:
            self._mx_add_open(None)
            return
        self._mx_swap_target = device
        self._mx_nav, self._mx_nav_track = 'swap', track
        self._mx_nav_samples = getattr(device, 'class_name', '') in self.SAMPLE_DEVICES
        presets = list(getattr(device, 'presets', None) or [])
        if getattr(device, 'class_name', '') in self.SAMPLE_DEVICES and getattr(self.application().browser, 'samples', None) is not None:
            # Simpler / Sampler: the samples; Enter puts the sample in the device (left arrow up to the categories)
            self._mx_dev_levels = [[self._mx_sample_places(), 0]]
        elif len(presets) >= 2 and not getattr(device, 'can_have_chains', False):
            # a plugin with its own programs: one column of program names
            self._mx_dev_levels = [[[(i, p) for i, p in enumerate(presets)], max(0, device.selected_preset_index)]]
        else:
            self._mx_dev_levels = self._mx_swap_path(device)
        # 19 Dec (dobemad): PRESET only while the cursor is inside this device's own presets; up in the
        # folders the title says INSTRUMENT / EFFECT, because loading there changes the device.
        self._mx_swap_home = None
        levels = self._mx_dev_levels
        own = getattr(device, 'can_have_chains', False) or (
            levels and levels[-1][0] and isinstance(levels[-1][0][0], _DefaultEntry))
        if own and len(levels) >= 2 and not isinstance(levels[0][0][0] if levels[0][0] else None, tuple):
            k = len(levels) - 2   # the column holding this device (or its rack folder); below it = its presets
            items, index = levels[k]
            if items:
                self._mx_swap_home = (k, self._mx_item_key(items[index]))
        self.log_message('MPKReborn browser: swap %s on %s (%d levels)' % (device.name, track.name, len(self._mx_dev_levels)))
        self._mx_nav_changed()

    def _mx_swap_path(self, device):
        """Columns from the categories down to where the device comes from, cursor on it."""
        started = time.time()
        cats = self._mx_dev_categories()
        is_rack = getattr(device, 'can_have_chains', False)
        kind = getattr(device, 'class_display_name', '') or device.name
        order = ('user_library', 'sounds', 'drums') if is_rack else ('instruments', 'audio_effects', 'midi_effects', 'plugins')
        attrs = [a for label, a in self.DEVICE_CATEGORIES if getattr(self.application().browser, a, None) is not None]
        budget = 4000
        for attr in order:
            if attr not in attrs:
                continue
            root = cats[attrs.index(attr)]
            queue = [(root, [[cats, attrs.index(attr)]])]
            while queue and budget > 0:
                folder, path = queue.pop(0)
                children = self._mx_children(folder)
                budget -= len(children)
                for i, child in enumerate(children):
                    device_entry = getattr(child, 'is_device', False)
                    if is_rack and child.is_loadable and not device_entry and self._mx_base_name(child.name) == device.name:
                        self.log_message('MPKReborn browser: %s found in %.1f s' % (device.name, time.time() - started))
                        return path + [[children, i]]
                    if not is_rack and device_entry and child.name == kind:
                        levels = path + [[children, i]]
                        inner = self._mx_children(child)
                        if inner:
                            names = [self._mx_base_name(c.name) for c in inner]
                            levels.append([[_DefaultEntry(child)] + inner,
                                           names.index(device.name) + 1 if device.name in names else 0])
                        return levels
                    if (child.is_folder or (device_entry and is_rack)) and child.name not in self.SKIP_FOLDERS and len(path) < 5:
                        queue.append((child, path + [[children, i]]))
        self.log_message('MPKReborn browser: %s not found in the browser (%.1f s)' % (device.name, time.time() - started))
        return [[cats, self._mx_category_index('instruments' if device.type == Live.Device.DeviceType.instrument else 'audio_effects')]]

    def _mx_item_opens(self, item):
        if len(self._mx_dev_levels) == 1 or item.is_folder:
            return True
        if isinstance(item, _DefaultEntry):
            return False
        cache = getattr(self, '_mx_opens_cache', None)
        if cache is None or len(cache) > 500:
            cache = self._mx_opens_cache = {}
        key = getattr(item, 'uri', None) or item.name
        if key not in cache:
            try:
                cache[key] = len(item.children) > 0
            except Exception:
                cache[key] = False
        return cache[key]

    def _mx_nav_item_kind(self):
        """(can open with right arrow, can load with Enter) for the item under the cursor."""
        item = self._mx_nav_item()
        if item is None or isinstance(item, tuple):
            return False, item is not None
        key = (len(self._mx_dev_levels), self._mx_dev_levels[-1][1], item.name)
        cached = getattr(self, '_mx_kind_cache', None)
        if cached is not None and cached[0] == key:
            return cached[1]
        can_load = item.is_loadable and len(self._mx_dev_levels) > 1
        try:
            can_open = item.is_folder or len(self._mx_dev_levels) == 1 or len(item.children) > 0
        except Exception:
            can_open = False
        self._mx_kind_cache = (key, (can_open, can_load))
        return can_open, can_load

    def _mx_nav_item(self):
        if not self._mx_dev_levels:
            return None
        items, index = self._mx_dev_levels[-1]
        return items[index] if items else None

    def _mx_nav_open_folder(self):
        item = self._mx_nav_item()
        if item is None or isinstance(item, tuple):
            return False
        children = self._mx_children(item)
        if getattr(self, '_mx_nav_samples', False):
            # browsing for samples: only audio files and the folders that hold some
            children = [c for c in children if self._mx_is_sample(c) or (c.is_folder and self._mx_has_samples(c))]
        if not children:
            return False
        if item.is_loadable and not item.is_folder:
            children = [_DefaultEntry(item)] + children   # the instrument itself, no preset
        self._mx_dev_levels.append([children, 0])
        return True

    def _mx_nav_move(self, step, load):
        items, index = self._mx_dev_levels[-1]
        if not items:
            return
        self._mx_dev_levels[-1][1] = (index + step) % len(items)
        self._mx_nav_changed()
        if load and self._mx_nav == 'swap':
            item = self._mx_nav_item()
            if isinstance(item, tuple) or (item.is_loadable and len(self._mx_dev_levels) > 1):
                self._mx_nav_load(item)    # Load Previous / Load Next

    def _mx_nav_action(self, action):
        item = self._mx_nav_item()
        if action in ('up', 'down'):
            self._mx_nav_move(-1 if action == 'up' else 1, False)   # move only: Enter loads
        elif action == 'right':
            if self._mx_nav_open_folder():
                self._mx_nav_changed()
        elif action == 'left':
            if len(self._mx_dev_levels) > 1:
                self._mx_dev_levels.pop()
                self._mx_nav_changed()
            elif isinstance(item, tuple) and self._mx_swap_target is not None:
                # a plugin's own programs: back = the list the plugin comes from (change plugin)
                levels = self._mx_swap_path(self._mx_swap_target)
                if levels and levels[-1][0] and isinstance(levels[-1][0][0], tuple):
                    levels = levels[:-1]
                self._mx_dev_levels = levels or [[self._mx_dev_categories(), self._mx_category_index('plugins')]]
                self._mx_nav_changed()
            else:
                self._mx_nav_end('Browser closed')
        elif action == 'enter' and item is not None:
            # Enter opens whatever can be opened (a folder, an instrument's presets) and loads the rest
            can_open, can_load = self._mx_nav_item_kind()
            if can_open and self._mx_nav_open_folder():
                self._mx_nav_changed()
            elif can_load:
                self._mx_nav_load(item)

    def _mx_nav_load(self, item):
        track = self.song().view.selected_track
        browser = self.application().browser
        if isinstance(item, _DefaultEntry):
            item = item.item
        if isinstance(item, tuple):          # plugin program
            device = self._mx_swap_target
            device.selected_preset_index = item[0]
            self._mx_nav_end(None)           # a swap closes the browser (dobemad, 6 Dec)
            self._mx_preset_show(u'%s: %s' % (device.name, item[1]), item[1])
            return
        if self._mx_nav == 'swap':
            target = self._mx_swap_target
            try:
                target.name               # replaced by an earlier load: use what Live selected
            except Exception:
                target = self.song().appointed_device
            try:
                browser.hotswap_target = target
            except Exception:
                pass
            label = self._mx_nav_label().capitalize()   # before the target is cleared
            browser.load_item(item)
            self._mx_swap_target = None
            self._mx_nav_end(None)           # a swap closes the browser (dobemad, 6 Dec)
            self.schedule_message(2, self._mx_end_hotswap)   # and Live's browser leaves hot-swap mode
            self._mx_preset_show(u'%s: %s' % (label, self._mx_base_name(item.name)), self._mx_base_name(item.name))
        else:
            try:
                browser.hotswap_target = None
            except Exception:
                pass
            browser.load_item(item)
            self._mx_nav_end(None)
            self._mx_preset_show(u'Added %s on %s' % (self._mx_base_name(item.name), track.name), self._mx_base_name(item.name))
        self.log_message('MPKReborn browser: loaded %s on %s' % (item.name, track.name))
        self.schedule_message(5, self._mx_on_selected_track_changed)

    @staticmethod
    def _mx_item_key(item):
        if isinstance(item, tuple):
            return (u'program', item[1])
        if isinstance(item, _DefaultEntry):
            item = item.item
        return getattr(item, 'uri', None) or getattr(item, 'name', u'')

    def _mx_nav_label(self):
        """The browser's name on the display. 19 Dec (dobemad): not SWAP. PRESET while the cursor is
        among the device's own presets (a plugin's programs, the presets under its entry, the folder of
        a rack), INSTRUMENT / EFFECT once you go up to other devices, SAMPLE on Simpler / pads."""
        if self._mx_nav != 'swap':
            return u'ADD'
        if getattr(self, '_mx_nav_samples', False):
            return u'SAMPLE'
        levels = self._mx_dev_levels or []
        if levels and levels[0][0] and isinstance(levels[0][0][0], tuple):
            return u'PRESET'                      # a plugin's own programs
        home = getattr(self, '_mx_swap_home', None)
        if home is not None:
            k, key = home
            if len(levels) > k + 1 and levels[k][0] and self._mx_item_key(levels[k][0][levels[k][1]]) == key:
                return u'PRESET'
        target = getattr(self, '_mx_swap_target', None)
        try:
            effect = target is not None and target.type != Live.Device.DeviceType.instrument
        except Exception:
            effect = False
        return u'EFFECT' if effect else u'INSTRUMENT'

    def _mx_swap_retarget(self):
        if self._mx_nav == 'swap':
            self._mx_swap_target = self.song().appointed_device

    def _mx_nav_changed(self):
        self._mx_nav_time = time.time()   # also when opened from the menu (not through the pending queue)
        names = []
        for items, index in self._mx_dev_levels:
            item = items[index] if items else None
            names.append(item[1] if isinstance(item, tuple) else (self._mx_base_name(item.name) if item is not None else '(empty)'))
        if not names:
            return
        items, index = self._mx_dev_levels[-1]
        item = items[index] if items else None
        folder = item is not None and not isinstance(item, tuple) and (len(self._mx_dev_levels) == 1 or not item.is_loadable)
        label = self._mx_nav_label()
        self._mx_disp_browse = names[-1] + (u'/' if folder else u'')
        parent = names[-2] if len(names) > 1 else label
        self._mx_disp_event = (u'%s %d/%d %s' % (label, index + 1, len(items), parent), time.time() + 3600)
        self.show_message(u'MPKReborn %s: %s   (%d/%d)' % (label.lower(), u' > '.join(names), index + 1, len(items)))
        self._mx_nav_prehear = True

    def _mx_nav_end(self, message):
        if self._mx_nav:
            self.log_message('MPKReborn browser: leave %s (%s)' % (self._mx_nav, message))
        self._mx_nav = None
        self._mx_disp_browse = None
        self._mx_disp_event = None
        self._mx_dev_levels = []
        self._mx_nav_samples = False
        self._mx_chain = []
        self._mx_nav_prehear = False
        try:
            self.application().browser.stop_preview()
        except Exception:
            pass
        if message:
            self.show_message('MPKReborn: ' + message)

    def _mx_end_browse(self):
        self._mx_disp_browse = None
        self._mx_preset_browse = 0
        self._mx_prehear_item = None
        self._mx_browse_plugin = False
        try:
            self.application().browser.stop_preview()
        except Exception:
            pass

    def _mx_preset_preview(self, step):
        device = self._mx_preset_target()
        if device is None:
            return
        presets = list(getattr(device, 'presets', None) or [])
        if len(presets) >= 2:
            self._mx_browse_plugin = True
            name = presets[(device.selected_preset_index + step) % len(presets)]
            self.show_message('MPKReborn: > %s (stop turning to load)' % name)
        else:
            self._mx_browse_plugin = False
            found = self._mx_hotswap_folder(device)
            if not found:
                self._mx_preset_browse = 0
                return
            folder, names = found
            index = self._mx_hotswap_index(device.name, names, step)
            name = names[index]
            self._mx_prehear_item = folder[index]
            self.show_message('MPKReborn: > %s   (switch 24 = load, 23 = cancel)' % name)
        self._mx_disp_browse = name
        self._mx_send_screen(u'MPK249TEXT\t%s' % name)

    def _mx_on_grid_page(self, value):
        steps = self._mx_knob_steps('grid page', value)
        if steps:
            self._mx_grid_page_step(steps)

    def _mx_grid_page_step(self, steps):
        song = self.song()
        scenes = list(song.scenes)
        if not scenes:
            return
        current = scenes.index(song.view.selected_scene) if song.view.selected_scene in scenes else 0
        target = max(0, min(len(scenes) - 1, current + 4 * steps))
        song.view.selected_scene = scenes[target]
        self._mx_say('Clip grid: scenes %d-%d' % (target + 1, min(len(scenes), target + 4)), 'Scn%3d' % (target + 1))

    def _mx_on_select(self, value, sender):
        # The switches of bank A are Toggle in the Ableton preset: every message is a press.
        # Selecting the same track again does nothing, so Momentary works too.
        # Press again on the selected track: arm on / off.
        tracks = self.get_all_tracks(only_visible=True)
        index = self._mx_select_buttons.index(sender)
        if index >= len(tracks):
            return
        track = tracks[index]
        if self.song().view.selected_track != track:
            self.song().view.selected_track = track
        elif track.can_be_armed:
            track.arm = not track.arm
            self._mx_auto_armed.discard(track)    # your choice: not undone when you move away
            self._mx_say('%s %s' % (track.name, 'armed' if track.arm else 'not armed'), 'Arm %s' % ('on' if track.arm else 'off'))

    def _mx_on_mute(self, value, sender):
        if not value:
            return
        tracks = self.get_all_tracks(only_visible=True)
        index = self._mx_mute_buttons.index(sender)
        if index < len(tracks):
            track = tracks[index]
            track.mute = not track.mute
            self._mx_say('%s %s' % (track.name, 'muted' if track.mute else 'on'), ('Mute %d' if track.mute else 'On %d') % (index + 1))

    def _mx_arm_selected(self, track):
        # Like Push: the selected MIDI track is armed, the one armed before by the script is not.
        if not ARM_FOLLOWS_SELECTION or track is None:
            return
        try:
            for other in list(self._mx_auto_armed):
                if other != track and other.can_be_armed and other.arm:
                    other.arm = False
            self._mx_auto_armed = set()
            if track.can_be_armed and getattr(track, 'has_midi_input', False) and not track.arm:
                track.arm = True
                self._mx_auto_armed.add(track)
                self.log_message('MPKReborn arm follows selection: armed %s' % track.name)
        except Exception:
            self.log_message('MPKReborn arm: %s' % traceback.format_exc())

    def _mx_target_clip(self):
        clip = self.song().view.detail_clip
        if clip is None:
            slot = self.song().view.highlighted_clip_slot
            clip = slot.clip if slot is not None and slot.has_clip else None
        return clip

    def _mx_fn_undo(self, value):
        if value and self.song().can_undo:
            self.song().undo()
            self._mx_say('Undo', 'Undo')

    def _mx_fn_quantize(self, value):
        if not value:
            return
        clip = self._mx_target_clip()
        if clip is None or not clip.is_midi_clip:
            self._mx_say('Select a MIDI clip to quantize', 'No clip')
            return
        grid, amount = self._mx_clip_quant
        clip.quantize(getattr(Live.Song.RecordingQuantization, grid), amount)
        label = dict(self.QUANT_GRIDS).get(grid, grid)
        self._mx_say('Quantized %s to %s %d%%' % (clip.name, label, round(amount * 100)), 'Q %s' % label)

    def _mx_fn_duplicate(self, value):
        if not value:
            return
        clip = self._mx_target_clip()
        if clip is None or not clip.is_midi_clip:
            self._mx_say('Select a MIDI clip to duplicate its loop', 'No clip')
            return
        clip.duplicate_loop()
        bars = (clip.loop_end - clip.loop_start) * self.song().signature_denominator / (4.0 * self.song().signature_numerator)
        self._mx_say('Loop doubled: %g bars' % bars, 'Loop x2')

    def _mx_fn_metronome(self, value):
        if not value:
            return
        song = self.song()
        if self._mx_metronome_was is not None:
            # Recording now: change what comes back after the recording, not the click you hear.
            self._mx_metronome_was = not self._mx_metronome_was
            on = self._mx_metronome_was
        else:
            song.metronome = not song.metronome
            on = song.metronome
        self._mx_say('Metronome %s' % ('on' if on else 'off'), 'Click %s' % ('on' if on else 'off'))

    def _mx_fn_scale(self, value):
        # Live's Scale mode on / off (the Scale button at the top), and with it every "Scale" MIDI
        # effect of the selected track (also inside racks), so the keys follow the same switch.
        if not value:
            return
        song = self.song()
        on = not song.scale_mode
        song.scale_mode = on
        track = song.view.selected_track
        found = [d for d in self._all_devices(track.devices)
                 if d.class_name == 'MidiScale' or d.name.strip().lower() == 'scale'] if track is not None else []
        for device in found:
            device.parameters[0].value = 1 if on else 0
        root = self.NOTE_NAMES[song.root_note % 12]
        keys = ' (keys too)' if found else ''
        self._mx_say('Scale %s: %s %s%s' % ('on' if on else 'off', root, song.scale_name, keys),
                     'Scale %s' % ('on' if on else 'off'))

    def _mx_scale_packet(self):
        song = self.song()
        intervals = ','.join(str(int(i) % 12) for i in list(song.scale_intervals))
        return u'MPK249SCALE\t%d\t%s\t%s' % (song.root_note % 12, intervals or '0', song.scale_name)

    def _mx_send_scale(self):
        packet = self._mx_scale_packet()
        self._mx_scale_sent = packet
        self._mx_send_udp(packet)

    SCALE_SETTLE_TICKS = 5   # 0.5 s without changes before the layout goes to the keyboard

    def _mx_watch_scale(self):
        packet = self._mx_scale_packet()
        pending = getattr(self, '_mx_scale_pending', 0)
        if packet != getattr(self, '_mx_scale_sent', None):
            first = getattr(self, '_mx_scale_sent', None) is None
            self._mx_send_scale()
            self._mx_update_banks()   # the pads follow at once
            if not first:   # at start the first track selection sends the layout
                self._mx_scale_pending = self.SCALE_SETTLE_TICKS
            return
        if pending > 0:
            # Wait until the knob stops: one layout, then the scale's name on the screen
            # (the layout writes its own name there, so the name comes after it).
            self._mx_scale_pending = pending - 1
            if self._mx_scale_pending == 0:
                self._mx_show_scale()   # the pads already changed: no layout to send again
            elif self._mx_scale_pending == 0:
                track = self.song().view.selected_track
                parameter = self._layouts_send_parameter(track) if track is not None else None
                if not parameter and track is not None:
                    self._mx_send_track(track, own=False)   # the master plugin sends the layout again
                if parameter:
                    self.log_message('MPKReborn scale: %s, Send now on %s' % (packet.split('\t', 1)[1].replace('\t', ' '), track.name))
                    self._press_send(parameter)
                    self.schedule_message(8, self._mx_resend_grid)
                    self.schedule_message(6, self._mx_show_scale)
            return
        # Again every 2 s, so a plugin loaded later (or a new set) knows the scale too.
        self._mx_scale_ticks = getattr(self, '_mx_scale_ticks', 0) + 1
        if self._mx_scale_ticks >= 20:
            self._mx_scale_ticks = 0
            self._mx_send_udp(packet)

    # --- SIMPLE RECORDING ---
    def _mx_session_visible(self):
        try:
            return self.application().view.focused_document_view == 'Session'
        except Exception:
            return not self._is_arrangement_view_active

    def _mx_on_loop(self, value):
        if not value:
            return
        song = self.song()
        try:
            if not self._mx_session_visible():
                song.loop = not song.loop
            else:
                # Not from inside the MIDI callback: Live 13.0b26 crashed (access violation) once
                # when Capture ran there. Do it on the next tick, as Live's own button does.
                self.log_message('MPKReborn capture: Loop pressed, capture on the next tick')
                self.schedule_message(1, self._mx_do_capture)
        except Exception:
            self.log_message('MPKReborn capture: %s' % traceback.format_exc())

    def _mx_do_capture(self):
        song = self.song()
        try:
            if not song.can_capture_midi:
                self._mx_say('Nothing to capture: play something first', 'Play 1st')
                return
            self.log_message('MPKReborn capture: capture_midi on %s' % song.view.selected_track.name)
            song.capture_midi()
            self.log_message('MPKReborn capture: done')
            self._mx_say('Captured: the clip loops on its own', 'Captured')
        except Exception:
            self.log_message('MPKReborn capture: %s' % traceback.format_exc())

    def _mx_on_length(self, value):
        if not value:
            return
        bars = RECORD_LENGTHS[(RECORD_LENGTHS.index(self._mx_record_bars) + 1) % len(RECORD_LENGTHS)] \
            if self._mx_record_bars in RECORD_LENGTHS else 2
        self._mx_record_bars = bars
        self._mx_say('Recording length: %s' % self._mx_bars_label(bars), ('Rec %d bar' % bars) if bars else 'Rec free')

    def _mx_say(self, message, screen):
        self._mx_disp_event = (message, time.time())
        self.log_message('MPKReborn say: ' + message)
        self.show_message('MPKReborn: ' + message)
        self._mx_send_screen(u'MPK249TEXT\t%s' % screen)

    def _mx_fixed_record(self):
        song = self.song()
        track = song.view.selected_track
        try:
            slot = self._mx_recording_slot
            if slot is not None and (slot.is_recording or slot.is_triggered):
                slot.fire()   # stop early: the clip keeps what you played and loops
                song.session_record = False
                return
            if self._mx_overdubbing is not None:
                self._mx_overdub_off()
                return
            if track is None or not getattr(track, 'can_be_armed', False):
                self._mx_say('Select a MIDI or audio track to record', 'No track')
                return
            playing = self._mx_playing_slot(track)
            if playing is not None and getattr(track, 'has_midi_input', False):
                self._mx_overdub_on(track, playing)   # the loop keeps playing, what you play is added to it
                return
            if track.can_be_armed and not track.arm:
                track.arm = True
                if TRACK_MAP:
                    self._mx_auto_armed.add(track)   # disarmed when you move to another track
            scenes = list(song.scenes)
            start = list(scenes).index(song.view.selected_scene) if song.view.selected_scene in scenes else 0
            slots = list(track.clip_slots)
            free = None
            for i in list(range(start, len(slots))) + list(range(0, start)):
                if not slots[i].has_clip:
                    free = i
                    break
            if free is None:
                song.create_scene(-1)
                free = len(list(track.clip_slots)) - 1
            slot = track.clip_slots[free]
            song.midi_recording_quantization = getattr(Live.Song.RecordingQuantization, self._mx_rec_quant)
            if self._mx_rec_click:
                if self._mx_metronome_was is None:
                    self._mx_metronome_was = song.metronome
                song.metronome = True
            # Live's own Session Record (like its button and Push): it keeps the fixed length and plays
            # the count-in. ClipSlot.fire(record_length) from a script skipped the count-in and, started
            # with the transport stopped, ignored the length (dobemad's 19 Dec log: a 2-bar take of 5 bars).
            song.view.selected_scene = song.scenes[free]
            beats = self._mx_record_bars * song.signature_numerator * 4.0 / song.signature_denominator \
                if self._mx_record_bars else None
            trigger = getattr(song, 'trigger_session_record', None)
            if trigger is not None:
                if beats:
                    trigger(beats)
                else:
                    trigger()                # free length: REC again stops and loops
            elif beats:
                slot.fire(record_length=beats)
            else:
                slot.fire()
            self._mx_recording_slot = slot
            self._mx_record_beats = beats
            self._mx_record_ticks = 0
            self.log_message('MPKReborn record: %s on %s slot %d, transport %s, count-in %s' % (
                'session record' if trigger is not None else 'slot fire', track.name, free + 1,
                'playing' if song.is_playing else 'stopped', getattr(song, 'count_in_duration', '?')))
            if self._mx_record_bars:
                self._mx_say('Recording %d bar%s on %s' % (self._mx_record_bars, '' if self._mx_record_bars == 1 else 's', track.name),
                             'REC %d' % self._mx_record_bars)
            else:
                self._mx_say('Recording on %s (REC = stop)' % track.name, 'REC')
        except Exception:
            self.log_message('MPKReborn record: %s' % traceback.format_exc())

    def _mx_watch_recording(self):
        # Metronome only while recording: put it back when the clip starts looping.
        slot = self._mx_recording_slot
        if slot is None:
            return
        self._mx_record_ticks += 1
        if self._mx_record_ticks < 10:
            return   # give Live a second to start the recording
        try:
            busy = slot.is_recording or slot.is_triggered
        except Exception:
            busy = False
        try:
            clip = slot.clip if slot.has_clip else None
            beats = getattr(self, '_mx_record_beats', None)
            if busy and clip is not None and beats and slot.is_recording and clip.length > beats + 0.01:
                # Safety net: the take is longer than asked, close it once as REC would.
                self.log_message('MPKReborn record: %.2f beats instead of %.2f, closing' % (clip.length, beats))
                self._mx_record_beats = None
                slot.fire()
        except Exception:
            pass
        if not busy:
            self._mx_recording_slot = None
            try:
                if self._mx_overdubbing is None and self.song().session_record:
                    self.song().session_record = False   # the take loops: no overdub on top of it
            except Exception:
                pass
            if self._mx_metronome_was is not None:
                self.song().metronome = self._mx_metronome_was
                self._mx_metronome_was = None

    # --- LOOP WORKFLOW (dobemad, 19 Dec): overdub, Play / Stop in Session view, New ---
    @staticmethod
    def _mx_playing_slot(track):
        """The clip slot of the track whose clip is playing (not just triggered), or None."""
        try:
            index = track.playing_slot_index
            if index is not None and index >= 0:
                slot = track.clip_slots[index]
                if slot.has_clip and slot.clip.is_playing:
                    return slot
        except Exception:
            pass
        return None

    def _mx_overdub_on(self, track, slot):
        # Live's Session Record on an armed MIDI track whose clip plays = overdub into that clip, layer by layer.
        song = self.song()
        if track.can_be_armed and not track.arm:
            track.arm = True
            if TRACK_MAP:
                self._mx_auto_armed.add(track)
        song.midi_recording_quantization = getattr(Live.Song.RecordingQuantization, self._mx_rec_quant)
        if self._mx_rec_click:
            if self._mx_metronome_was is None:
                self._mx_metronome_was = song.metronome
            song.metronome = True
        song.session_record = True
        self._mx_overdubbing = slot
        self._mx_say('Overdub on %s: play to add, REC = stop' % track.name, 'OVERDUB')

    def _mx_overdub_off(self, quiet=False):
        song = self.song()
        self._mx_overdubbing = None
        try:
            song.session_record = False
        except Exception:
            pass
        if self._mx_metronome_was is not None and self._mx_recording_slot is None:
            song.metronome = self._mx_metronome_was
            self._mx_metronome_was = None
        if not quiet:
            self._mx_say('Overdub off: the loop plays', 'LOOP')

    def _mx_watch_overdub(self):
        # Overdub ends by itself when its clip stops, the track changes or Live's own button turns it off.
        slot = self._mx_overdubbing
        if slot is None:
            return
        try:
            song = self.song()
            still = song.session_record and slot.has_clip and (slot.clip.is_playing or slot.is_triggered) \
                and slot.canonical_parent == song.view.selected_track
        except Exception:
            still = False
        if not still:
            self._mx_overdub_off(quiet=True)

    def _mx_on_rec_footswitch(self, value):
        down = value >= 64
        if down and not self._mx_rec_foot_down:
            self._on_record_button_pressed(127)
        self._mx_rec_foot_down = down

    def _mx_on_play(self, value):
        if not value:
            return
        song = self.song()
        try:
            if not self._mx_session_visible():
                song.is_playing = not song.is_playing   # Arrangement: Live's Play as before
                return
            scene = song.view.selected_scene
            if scene is not None and any(slot.has_clip for slot in scene.clip_slots):
                scene.fire()      # Session: the selected scene (the whole loop) starts, at the next bar if playing
                self._mx_say('Scene %s' % (scene.name or (list(song.scenes).index(scene) + 1)), 'Play scn')
            elif not song.is_playing:
                song.start_playing()
        except Exception:
            self.log_message('MPKReborn play: %s' % traceback.format_exc())

    def _mx_on_stop(self, value):
        if not value:
            return
        song = self.song()
        now = time.time()
        twice = now - self._mx_last_stop < STOP_ALL_WINDOW
        self._mx_last_stop = now
        try:
            if self._mx_overdubbing is not None:
                self._mx_overdub_off(quiet=True)
            if not self._mx_session_visible():
                song.is_playing = False
                return
            track = song.view.selected_track
            busy = track is not None and getattr(track, 'clip_slots', None) and \
                any(s.is_playing or s.is_triggered or s.is_recording for s in track.clip_slots)
            if busy and not twice:
                track.stop_all_clips()    # at the next bar: the other tracks keep looping
                self._mx_say('Stop %s (Stop again = all)' % track.name, 'Stop trk')
            else:
                song.stop_all_clips(False)
                song.is_playing = False
                self._mx_say('Stop all', 'Stop all')
        except Exception:
            self.log_message('MPKReborn stop: %s' % traceback.format_exc())

    def _mx_fn_new(self, value):
        # Like Push's New (Scene workflow): a new scene below with the clips that are playing,
        # the selected track's slot empty, so REC records a variation while the rest goes on.
        if not value:
            return
        song = self.song()
        try:
            if self._mx_overdubbing is not None:
                self._mx_overdub_off(quiet=True)
            mode = getattr(getattr(Live.Song, 'CaptureMode', None), 'all_except_selected', None)
            if mode is not None:
                song.capture_and_insert_scene(mode)
            else:
                song.capture_and_insert_scene()
            self._mx_say('New scene: REC records a new take on %s' % song.view.selected_track.name, 'New scn')
        except Exception:
            self.log_message('MPKReborn new: %s' % traceback.format_exc())
            self._mx_say('New: nothing playing to copy', 'No clips')

    # --- PRESET - / + ---
    # Racks with macro variations: the buttons step through the variations.
    # Anything else: the preset is looked up in Live's browser (User Library first) and the
    # buttons load the previous / next preset of the same folder in its place (hot-swap, as on
    # Push). Works for any instrument saved as a Live preset (.adg/.adv), plugins included.
    def _mx_preset_prev(self, value):
        if value:
            self._mx_nav_pending.append('add')    # switch S7: Add (runs at the next display tick)

    def _mx_preset_next(self, value):
        if value:
            self._mx_nav_pending.append('swap')   # switch S8: Swap the selected device

    @staticmethod
    def _mx_is_ours(device):
        return 'MPK249 Layouts' in (getattr(device, 'class_display_name', '') or '') or 'MPK249 Layouts' in device.name

    def _mx_focus_device(self):
        """The device in focus: Live's selected device on this track (not our own plugin), else the
        instrument."""
        track = self.song().view.selected_track
        device = self.song().appointed_device
        try:
            owner = device
            while owner is not None and not isinstance(owner, Live.Track.Track):
                owner = owner.canonical_parent
            if device is not None and owner == track and not self._mx_is_ours(device):
                return device
        except Exception:
            pass
        return self._mx_preset_target()

    def _mx_preset_target(self):
        # The instrument of the selected track (the rack holding it, if any), as on Push.
        # Not simply the blue-hand device: that is often the MPK249 Layouts plugin whose window
        # is open, or an effect.
        track = self.song().view.selected_track
        if track is None:
            return None
        device = self.song().appointed_device
        while device is not None and isinstance(getattr(device, 'canonical_parent', None), Live.Chain.Chain):
            device = device.canonical_parent.canonical_parent
        instrument = Live.Device.DeviceType.instrument
        if device is not None and device in list(track.devices) and device.type == instrument and not self._mx_is_ours(device):
            return device
        for device in track.devices:
            if device.type == instrument and not self._mx_is_ours(device):
                return device
        return None

    def _mx_preset_step(self, step, variations=True):
        try:
            device = self._mx_preset_target()
            self.log_message('MPKReborn preset: step %+d on %s' % (step, device.name if device is not None else 'nothing'))
            if device is None:
                self.show_message('MPKReborn: no instrument on this track')
                return
            count = getattr(device, 'variation_count', 0) if variations and getattr(device, 'can_have_chains', False) else 0
            if count > 0:
                index = (device.selected_variation_index + step) % count
                device.selected_variation_index = index
                device.recall_selected_variation()
                self._mx_preset_show('%s  var %d/%d' % (device.name, index + 1, count), 'Var %d/%d' % (index + 1, count))
                return
            if self._mx_plugin_preset_step(device, step):
                return
            self._mx_hotswap_step(device, step)
        except Exception:
            self.log_message('MPKReborn preset: %s' % traceback.format_exc())

    @staticmethod
    def _mx_base_name(name):
        for ext in ('.adg', '.adv', '.fxp', '.vstpreset', '.aupreset'):
            if name.lower().endswith(ext):
                return name[:-len(ext)]
        return name

    def _mx_find_preset_folder(self, name):
        # Breadth-first search for a loadable item called `name`; returns the loadable items of
        # its folder. Limited, so a press never blocks Live for long.
        # Each root has its own budget (about 1 ms per item), so a big User Library does not
        # hide Sounds. Racks from Live's library are in Sounds and Drums.
        browser = self.application().browser
        started = time.time()
        for attr in ('user_library', 'current_project', 'sounds', 'drums', 'instruments'):
            root = getattr(browser, attr, None)
            if root is None:
                continue
            budget = 3000
            queue = [root]
            while queue and budget > 0:
                folder = queue.pop(0)
                children = list(folder.children)
                budget -= len(children)
                loadable = [c for c in children if c.is_loadable and not c.is_folder and not getattr(c, 'is_device', False)]
                for item in loadable:
                    if self._mx_base_name(item.name) == name:
                        self.log_message('MPKReborn preset: found %s in %s (%d items, %.1f s)' % (name, attr, len(loadable), time.time() - started))
                        return loadable
                queue.extend(c for c in children if (c.is_folder or getattr(c, 'is_device', False) or not c.is_loadable)
                             and c.name not in self.SKIP_FOLDERS)
        self.log_message('MPKReborn preset: %s not found (%.1f s)' % (name, time.time() - started))
        return None

    SKIP_FOLDERS = ('Samples', 'Clips', 'Grooves', 'Templates', 'Remote Scripts', 'Ableton Folder Info', 'Recorded', 'Processed')

    def _mx_end_hotswap(self):
        # Leave Live's browser out of hot-swap mode once the preset is in.
        try:
            self.application().browser.hotswap_target = None
        except Exception:
            pass

    def _mx_plugin_preset_step(self, device, step):
        # A plugin (VST/AU) on its own: step through the plugin's own program list, no browser.
        presets = list(getattr(device, 'presets', None) or [])
        if len(presets) < 2:
            return False
        index = (device.selected_preset_index + step) % len(presets)
        device.selected_preset_index = index
        self._mx_preset_show('%s  %d/%d: %s' % (device.name, index + 1, len(presets), presets[index]), presets[index])
        return True

    def _mx_device_presets(self, device):
        # The presets of the device's own entry in the browser (Instruments > Wavetable > ...,
        # Plug-ins > Sylenth1 > ...), subfolders included, in browser order. Like Push.
        kind = getattr(device, 'class_display_name', '') or device.name
        browser = self.application().browser
        roots = [getattr(browser, attr, None) for attr in ('instruments', 'audio_effects', 'midi_effects', 'plugins')]
        budget = 3000
        entry = None
        queue = [(r, 0) for r in roots if r is not None]
        while queue and budget > 0 and entry is None:   # find the device entry (top levels only)
            folder, depth = queue.pop(0)
            for child in folder.children:
                budget -= 1
                if getattr(child, 'is_device', False) and child.name == kind:
                    entry = child
                    break
                if child.is_folder and depth < 3:
                    queue.append((child, depth + 1))    # plug-ins sit in format/vendor folders
        if entry is None:
            return None
        presets, queue = [], [entry]
        while queue and budget > 0:
            folder = queue.pop(0)
            children = list(folder.children)
            budget -= len(children)
            for child in children:
                if child.is_folder:
                    queue.append(child)
                elif child.is_loadable and not getattr(child, 'is_device', False):
                    presets.append(child)
        return presets or None

    @staticmethod
    def _mx_hotswap_index(name, names, step):
        if name in names:
            return (names.index(name) + step) % len(names)
        return (step - 1) % len(names) if step > 0 else step % len(names)   # not one of them yet: start at an end

    def _mx_hotswap_folder(self, device):
        """(folder items, names) the device's presets are browsed in, or None."""
        name = device.name
        is_rack = getattr(device, 'can_have_chains', False)
        kind = getattr(device, 'class_display_name', '') or name
        key = name if is_rack else kind   # racks: the folder of the saved rack; others: the device's presets
        # Keep browsing the same folder only on the same track, with the device we loaded last
        # (or the same kind of device). Otherwise look it up again: a rack from Sounds must not
        # step through the folder of another track's instrument.
        track = self.song().view.selected_track
        same_track = track == getattr(self, '_mx_preset_track', None)
        folder = self._mx_preset_folder
        if not (same_track and (name == getattr(self, '_mx_preset_loaded', None) or
                                getattr(self, '_mx_preset_key', None) == key)):
            folder = None
        if folder is None and key in self._mx_preset_missing:
            self.show_message('MPKReborn: no presets found for "%s"' % key)
            return None
        if folder is None:
            self.show_message('MPKReborn: looking for the presets of "%s"...' % key)
            folder = self._mx_find_preset_folder(name) if is_rack else self._mx_device_presets(device)
            if not folder and not is_rack:
                folder = self._mx_find_preset_folder(name)   # a device saved in the User Library
            if not folder:
                self.show_message('MPKReborn: no presets found for "%s" (save it in the User Library to browse its folder)' % key)
                self.log_message('MPKReborn preset: no presets for %s' % key)
                self._mx_preset_missing.add(key)
                return None
            self._mx_preset_folder, self._mx_preset_key = folder, key
            self._mx_preset_track = track
        return folder, [self._mx_base_name(i.name) for i in folder]

    def _mx_hotswap_step(self, device, step):
        found = self._mx_hotswap_folder(device)
        if not found:
            return
        folder, names = found
        index = self._mx_hotswap_index(device.name, names, step)
        browser = self.application().browser
        try:
            browser.hotswap_target = device
        except RuntimeError:
            # Seen on a rack just loaded by the previous step: select it, then try again.
            try:
                browser.hotswap_target = None
            except RuntimeError:
                pass
            self.song().view.select_device(device)
            try:
                browser.hotswap_target = device
            except RuntimeError:
                self.log_message('MPKReborn preset: no hot-swap on %s, loading on the selected device' % device.name)
        browser.load_item(folder[index])
        self._mx_preset_loaded = names[index]
        self.schedule_message(2, self._mx_end_hotswap)
        self._mx_preset_show('Preset %d/%d: %s' % (index + 1, len(folder), names[index]), names[index])
        # The new preset may hold its own MPK249 Layouts: put its layout on the keyboard.
        self.schedule_message(5, self._mx_on_selected_track_changed)

    # --- Test commands (debugging without the keyboard) ---
    # If a file test_commands.txt appears next to this script, its lines are run once and the
    # file is deleted; the answers go to test_results.txt and to Live's Log.txt. Lines:
    #   midi b3 1d 01        -> as if the keyboard sent these bytes on port 1 (hex)
    #   wait 10              -> the next lines run 10 display ticks (about 1 s) later
    #   state                -> logs the selected track, its instrument and the pad bank roles
    def _mx_poll_test_file(self):
        self._mx_test_tick = getattr(self, '_mx_test_tick', 0) + 1
        queue = getattr(self, '_mx_test_queue', None)
        if queue:
            if getattr(self, '_mx_test_wait', 0) > 0:
                self._mx_test_wait -= 1
                return
            self._mx_run_test_lines()
            return
        if self._mx_test_tick % 10:
            return
        import os
        folder = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(folder, 'test_commands.txt')
        if not os.path.exists(path):
            return
        with open(path) as f:
            lines = [l.strip() for l in f.read().splitlines() if l.strip() and not l.strip().startswith('#')]
        os.remove(path)
        self._mx_test_queue = lines
        self._mx_test_wait = 0
        self._mx_test_results = os.path.join(folder, 'test_results.txt')
        with open(self._mx_test_results, 'w') as f:
            f.write('MPKReborn test %s\n' % time.strftime('%H:%M:%S'))
        self._mx_run_test_lines()

    def _mx_test_state(self):
        song = self.song()
        track = song.view.selected_track
        appointed = song.appointed_device
        target = self._mx_preset_target()
        self._mx_test_out('track: %s' % (track.name if track is not None else None))
        self._mx_test_out('devices: %s' % ', '.join('%s (%s)' % (d.name, d.class_name) for d in track.devices) if track is not None else 'devices: -')
        self._mx_test_out('blue hand: %s' % (appointed.name if appointed is not None else None))
        self._mx_test_out('preset target: %s' % (target.name if target is not None else None))
        self._mx_test_out('preset folder: %s, %d items' % (getattr(self, '_mx_preset_key', None), len(self._mx_preset_folder or [])))
        self._mx_test_out('scale: %d %s' % (song.root_note, song.scale_name))
        self._mx_test_out('bank roles: %r' % (getattr(self, '_mx_roles', None),))

    def _mx_test_out(self, text):
        self.log_message('MPKReborn test: %s' % text)
        try:
            with open(self._mx_test_results, 'a') as f:
                f.write(text + '\n')
        except Exception:
            pass

    def _mx_run_test_lines(self):
        queue = self._mx_test_queue
        while queue:
            line = queue.pop(0)
            command, _, rest = line.partition(' ')
            try:
                if command == 'wait':
                    self._mx_test_wait = int(rest)
                    self._mx_test_out('> ' + line)
                    return
                elif command == 'midi':
                    self._mx_test_out('> ' + line)
                    self.receive_midi(tuple(int(b, 16) for b in rest.split()))
                elif command == 'state':
                    self._mx_test_out('> state')
                    self._mx_test_state()
                else:
                    self._mx_test_out('? ' + line)
            except Exception:
                self._mx_test_out('! %s\n%s' % (line, traceback.format_exc()))
        self._mx_test_out('done')

    # --- Full display (4 x 20) ---
    ROLE_CODES = 'DSCGPN'   # drums, scale, chords, grid (clips), plugin, preset notes

    @staticmethod
    def _mx_lcd(text, width):
        # The display's font: ASCII 32-125 (no backslash: it shows a yen sign), nothing above 127.
        text = u'%s' % text
        text = text.replace(u'\u266f', u'#').replace(u'\u266d', u'b').replace(u'\u266e', u'')   # Live writes C\u266f, D\u266d
        text = unicodedata.normalize('NFKD', text)
        out = []
        for ch in text:
            if unicodedata.combining(ch):
                continue
            code = ord(ch)
            if ch == '\\':
                code = ord('/')
            elif code == 126 or code < 32 or code > 125:
                code = ord('-') if ch in u'~\u2013\u2014' else ord('?')
            out.append(code)
            if len(out) >= width:
                break
        return out + [32] * (width - len(out))

    def _mx_lcd_two(self, left, right, width=20, left_max=10):
        right = u'%s' % right
        left = u'%s' % left
        if not right:
            return self._mx_lcd(left, width)
        # The right part gets what is left once the left part has up to left_max cells.
        r = min(len(right), width - 1 - min(len(left), left_max))
        l = width - 1 - r
        return self._mx_lcd(left, l) + [32] + self._mx_lcd(right, r)

    def _mx_preset_name(self, device):
        if device is None:
            return ''
        presets = getattr(device, 'presets', None)
        if presets and len(presets) > 1:
            index = device.selected_preset_index
            if 0 <= index < len(presets):
                return presets[index]
        pc_device = getattr(self, '_mx_pc_device', None)
        if pc_device is not None and device == pc_device:
            return self._mx_pc_name                      # chosen by Program Change on the keyboard
        loaded = getattr(self, '_mx_preset_loaded', None)
        if loaded and self.song().view.selected_track == getattr(self, '_mx_preset_track', None):
            return loaded
        return device.name

    def _mx_nav_list_lines(self):
        """While navigating, the whole display is the list: title, previous, current, next."""
        if self._mx_nav == 'chain' and self._mx_chain:
            names = [(u'  ' * e[2] + e[1].name) if e[0] == 'device' else u'+ Effect' for e in self._mx_chain]
            index = self._mx_chain_index
            title = u'DEVICE %d/%d' % (index + 1, len(names))
            # keys: left = leave, Enter/S8 = swap the device or add an effect
            keys = [32, 32, 32] + self._mx_lcd(u'Prset' if self._mx_chain[index][0] == 'device' else u'Add', 5)
            back = False
        elif self._mx_nav in ('swap', 'add') and self._mx_dev_levels:
            items, index = self._mx_dev_levels[-1]
            names = []
            for i, item in enumerate(items):
                if isinstance(item, tuple):
                    names.append(item[1])
                else:
                    name = self._mx_base_name(item.name)
                    # "+" = opens (a folder, an instrument with presets); only the 3 rows shown are checked
                    opens = abs(i - index) <= 1 and self._mx_item_opens(item)
                    names.append(u'+' + name if opens else name)
            if not names:
                names = [u'(empty)']
            label = self._mx_nav_label()
            if len(self._mx_dev_levels) > 1:
                parent_items, parent_index = self._mx_dev_levels[-2]
                parent = parent_items[parent_index]
                title = parent[1] if isinstance(parent, tuple) else self._mx_base_name(parent.name)
                back = True      # left arrow = back to this parent folder
            else:
                title = u'%s %d/%d' % (label, index + 1, len(names))
                back = bool(self._mx_menu)   # top level: left arrow closes (back to the menu, if it opened it)
            # keys for the item under the cursor: left = back, right = open, Enter = load
            can_open, can_load = self._mx_nav_item_kind()
            keys = [32, 32] + ([126] if can_open else [32]) + self._mx_lcd(u' Open' if can_open else (u' Load' if can_load else u''), 5)
        else:
            return None
        # current name on two lines (39 characters, never cut short), the next one below
        # "<Parent" = there is a folder above, left arrow goes back to it
        line1 = ([127] + self._mx_lcd(title, 11) if back else self._mx_lcd(title, 12)) + keys[:8]
        name = names[index] if 0 <= index < len(names) else u''
        def other(i):
            return [32] + self._mx_lcd(names[i], 19) if 0 <= i < len(names) else [32] * 20
        if len(name) <= 19:      # fits on one line: previous, selected in the middle, next
            return line1[:20] + other(index - 1) + [126] + self._mx_lcd(name, 19) + other(index + 1)
        current = self._mx_lcd(name, 39)
        return line1[:20] + [126] + current[:19] + current[19:39] + other(index + 1)

    # --- Curves on the display (dobemad, 12 Dec): turning an envelope or filter parameter draws its
    # shape on rows 2-4, 20 columns x 9 levels (3 per row: '_' low, '-' middle, "'" high; '|' for steep
    # steps). The keyboard's font has no backslash (92 is the yen sign), so no '\' anywhere.
    GRAPH_ENV_WORDS = (('attack', 'atk'), ('decay', 'dec'), ('sustain', 'sus'), ('release', 'rel'))
    GRAPH_FILTER_WORDS = ('freq', 'cutoff', 'frequency')
    GRAPH_RES_WORDS = ('res', 'reso', 'resonance', 'q')

    @staticmethod
    def _mx_norm(p):
        span = p.max - p.min
        return max(0.0, min(1.0, (p.value - p.min) / span)) if span > 0 else 0.0

    def _mx_graph_siblings(self, parameter):
        """(prefix, {word: parameter}) of the parameter's module: 'Amp Decay' -> 'Amp', its Attack..."""
        device = parameter.canonical_parent
        if not isinstance(device, Live.Device.Device):
            return None, {}
        name = parameter.name.strip()
        prefix, _, last = name.rpartition(u' ')
        if not last:
            return None, {}
        found = {}
        params = list(device.parameters)
        key = lambda q: getattr(q, '_live_ptr', id(q))
        here = next((i for i, q in enumerate(params) if key(q) == key(parameter)), 0)
        for i, p in enumerate(params):
            pre, _, word = p.name.strip().rpartition(u' ')
            if pre == prefix:
                # 18 Dec: names can repeat (Diva: "Attack" of both envelopes): the nearest one is of the same module
                old = found.get(word.lower())
                if old is None or abs(i - here) < abs(old[0] - here):
                    found[word.lower()] = (i, p)
        return prefix, dict((w, ip[1]) for w, ip in found.items())

    def _mx_graph_rows(self, parameter):
        """60 cells (rows 2-4) with the shape the parameter belongs to, or None."""
        if self._mx_knob_view() != u'graph':
            return None                             # menu > Settings > Knob view: Bars
        try:
            prefix, found = self._mx_graph_siblings(parameter)
            if prefix is None:
                return None
            word = parameter.name.strip().rpartition(u' ')[2].lower()

            def pick(words):
                for w in words:
                    if w in found:
                        return found[w]
                return None
            if any(word in words for words in self.GRAPH_ENV_WORDS):
                a, d, s, r = [pick(words) for words in self.GRAPH_ENV_WORDS]
                if a is None or r is None:
                    return None
                if CUSTOM_CHARS:
                    return self._mx_draw_pixels(self._mx_env_pixels(self._mx_norm(a), self._mx_norm(d) if d else 0.3,
                                                                    self._mx_norm(s) if s else 1.0, self._mx_norm(r)))
                top = 8
                return self._mx_draw_curve(self._mx_env_levels(self._mx_norm(a), self._mx_norm(d) if d else 0.3,
                                                               self._mx_norm(s) if s else 1.0, self._mx_norm(r), top))
            if word in self.GRAPH_FILTER_WORDS or word in self.GRAPH_RES_WORDS:
                freq = pick(self.GRAPH_FILTER_WORDS)
                if freq is None:
                    return None
                res = pick(self.GRAPH_RES_WORDS)
                kind = pick(('type',))
                high = kind is not None and u'high' in kind.str_for_value(kind.value).lower()
                if CUSTOM_CHARS:
                    return self._mx_draw_pixels(self._mx_filter_pixels(self._mx_norm(freq), self._mx_norm(res) if res else 0.0, high))
                top = 8
                return self._mx_draw_curve(self._mx_filter_levels(self._mx_norm(freq), self._mx_norm(res) if res else 0.0, high, top))
        except Exception:
            return None
        return None

    @staticmethod
    def _mx_env_levels(a, d, s, r, top=8):
        """ADSR as 20 levels 0-top: rise over the attack, fall to the sustain, hold, fall over the release."""
        wa, wd, wr = 1 + int(round(a * 5)), 1 + int(round(d * 5)), 1 + int(round(r * 5))
        hold = max(2, 19 - wa - wd - wr)
        sus = int(round(s * top))
        levels = [0]
        levels += [int(round(top * (i + 1) / float(wa))) for i in range(wa)]
        levels += [int(round(top - (top - sus) * (i + 1) / float(wd))) for i in range(wd)]
        levels += [sus] * hold
        levels += [int(round(sus - sus * (i + 1) / float(wr))) for i in range(wr)]
        return (levels + [0] * 20)[:20]

    @staticmethod
    def _mx_filter_levels(freq, res, high, top=8):
        """Low-pass: flat, a bump at the cutoff (resonance), then down; high-pass is the mirror."""
        knee = int(round(freq * 17)) + 1
        flat = int(round(top * 0.75))
        levels = []
        for x in range(20):
            if x < knee:
                levels.append(flat)
            elif x == knee:
                levels.append(min(top, flat + int(round(res * (top - flat + 0.5)))))
            else:
                levels.append(max(0, flat - int(round(top / 4.0)) * (x - knee)))
        return levels[::-1] if high else levels

    def _mx_draw_curve(self, levels):
        return self._mx_draw_bars(levels) if CUSTOM_CHARS else self._mx_draw_levels(levels)

    # Custom characters (firmware patch "caratteri"): character k = the bottom k+1 of its 8 pixel rows
    # lit, k = 0..6. On the display they are codes 8-14 (same characters as 0-6, and 0 can't be sent);
    # a full cell is 0x10 (the firmware turns it into its full block).
    CGRAM_BARS = sum(([0x1F if row >= 7 - k else 0x00 for row in range(8)] for k in range(7)), [])

    @staticmethod
    def _mx_draw_bars(levels):
        """20 columns, levels 0-24 over 3 rows: a filled area under the curve (rows 2-4)."""
        rows = [[32] * 20 for _ in range(3)]          # rows[0] = top
        for x, level in enumerate(levels):
            for r in range(3):                         # r = 0: bottom row
                part = max(0, min(8, int(level) - 8 * r))
                rows[2 - r][x] = 32 if part == 0 else (0x10 if part == 8 else 7 + part)
        return rows[0] + rows[1] + rows[2]

    # --- Curves drawn pixel by pixel (CUSTOM_CHARS) ---
    # The 3 lower rows are 100 x 24 pixels (20 cells of 5 x 8). Full cells are the full block, empty ones
    # a space; each cell on the edge of the curve gets its own drawing, and the 7 free characters of the
    # display (codes 8-14) are redrawn for every new curve. More than 7 different edge cells: the closest
    # ones share a drawing (the one with the fewest wrong pixels).
    GRAPH_W, GRAPH_H = 100, 24

    @classmethod
    def _mx_env_pixels(cls, a, d, s, r):
        """ADSR, one height (0-24) per pixel column: times scaled to the 100 pixels."""
        W, H = cls.GRAPH_W, float(cls.GRAPH_H)
        wa, wd, wr = 2 + a * 28, 2 + d * 28, 2 + r * 28
        hold = max(6.0, W - 1 - wa - wd - wr)
        heights = []
        for x in range(W):
            t = x + 0.5
            if t < wa:
                h = H * t / wa
            elif t < wa + wd:
                h = H - (H - s * H) * (t - wa) / wd
            elif t < wa + wd + hold:
                h = s * H
            elif t < wa + wd + hold + wr:
                h = s * H * (1 - (t - wa - wd - hold) / wr)
            else:
                h = 0.0
            heights.append(h)
        return heights

    @classmethod
    def _mx_filter_pixels(cls, freq, res, high):
        """Low-pass: flat, a resonance bump at the cutoff, then down; high-pass is the mirror."""
        W, H = cls.GRAPH_W, float(cls.GRAPH_H)
        knee = 4 + freq * 88
        flat = H * 0.7
        heights = []
        for x in range(W):
            t = x + 0.5
            h = flat if t < knee else max(0.0, flat - (t - knee) * 1.2)
            bump = res * (H - flat) * max(0.0, 1 - abs(t - knee) / 5.0)
            heights.append(min(H, h + bump))
        return heights[::-1] if high else heights

    def _mx_draw_pixels(self, heights):
        """60 cells (rows 2-4) for the heights; the drawings for codes 8-14 go to self._mx_glyphs_wanted."""
        line_only = self._mx_prefs().get('curve_style', u'filled') == u'line'
        lit = None
        if line_only:
            # one pixel per column at the curve's height, joined to the next column's
            tops = [max(0, min(self.GRAPH_H - 1, int(round(h)) - 1)) if h > 0.5 else -1 for h in heights]
            lit = []
            for x, y in enumerate(tops):
                if y < 0:
                    lit.append(set())
                    continue
                nxt = tops[x + 1] if x + 1 < len(tops) and tops[x + 1] >= 0 else y
                prv = tops[x - 1] if x and tops[x - 1] >= 0 else y
                low, high = min(y, (y + nxt) // 2, (y + prv + 1) // 2), max(y, (y + nxt + 1) // 2, (y + prv) // 2)
                lit.append(set(range(low, high + 1)))
        cells, edges = [], {}
        for row in range(3):                          # 0 = top row of the three
            base = (2 - row) * 8                      # height of the bottom pixel row of this cell
            for col in range(20):
                glyph = []
                for line in range(8):                 # top line first, as the LCD wants it
                    y = base + 7 - line
                    bits = 0
                    for j in range(5):
                        on = (y in lit[col * 5 + j]) if lit is not None else heights[col * 5 + j] > y + 0.5
                        if on:
                            bits |= 1 << (4 - j)
                    glyph.append(bits)
                glyph = tuple(glyph)
                if glyph == (0x1F,) * 8:
                    cells.append(0x10)
                elif not any(glyph):
                    cells.append(32)
                else:
                    edges[glyph] = edges.get(glyph, 0) + 1
                    cells.append(glyph)
        chosen = self._mx_pick_glyphs(edges, 7)
        index = dict((g, i) for i, g in enumerate(chosen))

        def code(glyph):
            if glyph in index:
                return 8 + index[glyph]
            best = min(chosen, key=lambda c: self._mx_glyph_distance(c, glyph))
            return 8 + index[best]
        self._mx_glyphs_wanted = chosen
        return [c if isinstance(c, int) else code(c) for c in cells]

    @staticmethod
    def _mx_glyph_dilate(glyph):
        """The glyph grown by one pixel in every direction (5 x 8 bits)."""
        rows = [(b | (b << 1) | (b >> 1)) & 0x1F for b in glyph]
        return [rows[i] | (rows[i - 1] if i else 0) | (rows[i + 1] if i < 7 else 0) for i in range(8)]

    @staticmethod
    def _mx_glyph_distance(a, b):
        """Wrong pixels between two drawings, forgiving a shift of one pixel (a line drawn one pixel
        higher is a good stand-in; a different shape is not). 12 Dec, Line curves looked broken."""
        da, db = MPKReborn._mx_glyph_dilate(a), MPKReborn._mx_glyph_dilate(b)
        return sum(bin(a[i] & ~db[i] & 0x1F).count('1') + bin(b[i] & ~da[i] & 0x1F).count('1') for i in range(8))

    @staticmethod
    def _mx_pick_glyphs(edges, slots):
        """At most 'slots' drawings for the edge cells: while there are too many, the pair with the
        fewest wrong pixels (times how often the dropped one is used) becomes one."""
        groups = [(g, n) for g, n in sorted(edges.items(), key=lambda e: -e[1])]
        dist = MPKReborn._mx_glyph_distance
        while len(groups) > slots:
            best = None
            for i in range(len(groups)):
                for k in range(i + 1, len(groups)):
                    cost = dist(groups[i][0], groups[k][0]) * min(groups[i][1], groups[k][1])
                    if best is None or cost < best[0]:
                        best = (cost, i, k)
            _, i, k = best
            keep, drop = (i, k) if groups[i][1] >= groups[k][1] else (k, i)
            groups[keep] = (groups[keep][0], groups[keep][1] + groups[drop][1])
            del groups[drop]
        return [g for g, n in groups]

    def _mx_load_chars(self):
        """Send the drawings of codes 8-14 before the text that uses them: when they change, and again
        every 5 s (the keyboard may have been switched off and on, and its start clears them)."""
        if not CUSTOM_CHARS:
            return
        wanted = getattr(self, '_mx_glyphs_wanted', None)
        if not wanted:
            return
        now = time.time()
        if wanted == getattr(self, '_mx_glyphs_sent', None) and now - getattr(self, '_mx_chars_time', 0) < 5.0:
            return
        self._mx_chars_time = now
        self._mx_glyphs_sent = wanted
        data = [b for glyph in wanted for b in glyph]
        self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x02, 0x00, len(data)] + data + [0xF7])

    @staticmethod
    def _mx_draw_levels(levels):
        rows = [[32] * 20 for _ in range(3)]          # rows[0] = top
        marks = (95, 45, 39)                           # '_' '-' "'"
        for x, level in enumerate(levels):
            level = max(0, min(8, level))
            row, sub = 2 - level // 3, level % 3
            rows[row][x] = marks[sub]
            prev = levels[x - 1] if x else level
            if abs(prev - level) >= 3:                 # steep: a vertical line between the two rows
                low, high = sorted((prev, level))
                for between in range(low // 3 + 1, high // 3):
                    rows[2 - between][x] = 124
        return rows[0] + rows[1] + rows[2]

    def _mx_display_lines(self):
        now = time.time()
        song = self.song()
        state = (round(song.tempo, 1), song.is_playing)
        old = getattr(self, '_mx_disp_transport', None)
        self._mx_disp_transport = state
        if old is not None and old != state:   # tempo and Play/Stop only when they change
            text = u'%.1f BPM' % state[0] if old[0] != state[0] else (u'Play' if state[1] else u'Stop')
            self._mx_disp_event = (text, now)
        listing = self._mx_nav_list_lines()
        if listing is not None:
            if self._mx_menu:
                self._mx_menu_time = now                  # a browser opened from the menu: the menu waits for it
            return listing
        knob_map = getattr(self, '_mx_disp_map', None)
        turning = getattr(self, '_mx_disp_param', None)
        turning = turning is not None and now - turning[3] < self.KNOB_VALUE_SHOW
        if knob_map is not None and not turning:          # 19 Dec (dobemad): the knob you turn shows its value, then the map again
            if now < knob_map[1]:
                return self._mx_knob_map_lines(knob_map[0])
            self._mx_disp_map = None
        param = getattr(self, '_mx_disp_param', None)
        # a knob turned while a menu is open: show it for a moment, then the menu again (dobemad, 12 Dec);
        # not when the change comes from the menu itself (its value page shows it already)
        knob_first = (param is not None and now - param[3] < 2.0 and
                      param[3] - getattr(self, '_mx_menu_time', 0) > 0.4)
        menu = None if knob_first else self._mx_menu_lines()
        if menu is not None:
            return menu
        song = self.song()
        track = song.view.selected_track
        device = self._mx_preset_target()
        track_name = track.name if track is not None else u''
        same = lambda a, b: self._mx_plain(a) == self._mx_plain(b)
        line1 = self._mx_lcd(track_name, 20)
        if TRACK_MAP and self._mx_faders_synth():
            line1 = self._mx_lcd(track_name, 15) + self._mx_lcd(u' FSyn', 5)   # faders on the synth
        param = getattr(self, '_mx_disp_param', None)
        event = getattr(self, '_mx_disp_event', None)
        if event is not None and now - event[1] < 2.5 and (param is None or event[1] >= param[3]):
            line2 = self._mx_lcd(event[0], 20)
        elif param is not None and now - param[3] < 3.0:
            name, value_text, value127 = param[:3]
            graph = getattr(self, '_mx_disp_graph', None)
            rows = self._mx_graph_rows(graph) if graph is not None and graph.name == name else None
            if rows is not None:
                text = value_text.strip()[:9]
                return self._mx_lcd(name, 19 - len(text)) + [32] + self._mx_lcd(text, len(text)) + rows
            text = u'%s' % value_text.strip()
            shown = graph if graph is not None and graph.name == name else None
            # the whole display for the knob you turn (dobemad, 12 Dec): device, full name, value, bar
            return self._mx_param_page(shown, name, text)
        else:
            # idle: what the knobs drive, without repeating the track's name
            appointed = song.appointed_device
            if appointed is not None and device is not None and appointed != device:
                text = u'Knobs: %s' % appointed.name
            elif device is not None:
                kind = getattr(device, 'class_display_name', u'') or u''
                text = device.name if not same(device.name, track_name) else kind
                if kind and text != kind and len(text) + len(kind) < 19:
                    text = u'%s (%s)' % (text, kind)
            else:
                text = u'No instrument'
            line2 = self._mx_lcd(text, 20)
        root = self.NOTE_NAMES[song.root_note % 12]
        line3 = self._mx_lcd(u'Scale %s %s' % (root, song.scale_name), 20)   # the banks show on their own LEDs
        browse = getattr(self, '_mx_disp_browse', None)
        preset = self._mx_preset_name(device) if device is not None else u''
        if browse:
            line4 = [126] + self._mx_lcd(browse, 19)
        elif preset and not same(preset, track_name) and not (device is not None and same(preset, device.name)):
            line4 = self._mx_lcd(u'Preset: %s' % preset if len(preset) <= 12 else preset, 20)
        else:
            line4 = [32] * 20
        menu = self._mx_kbd_menu()
        if menu:
            # the keyboard's own menu is open but invisible: say so, loud
            line2 = self._mx_lcd(u'!! %s MENU !!' % menu, 20)
            line3 = self._mx_lcd(u'not shown: careful', 20)
            line4 = self._mx_lcd(u'Preset button = exit', 20)
        return line1[:20] + line2[:20] + line3[:20] + line4[:20]

    @staticmethod
    def _mx_plain(name):
        """'1-Vivid Synth Dreams' / 'Vivid Synth Dreams.adg' -> 'vividsynthdreams' (to spot repeated names)."""
        text = (name or u'').lower()
        for ext in (u'.adg', u'.adv', u'.fxp', u'.vstpreset'):
            if text.endswith(ext):
                text = text[:-len(ext)]
        text = text.lstrip(u'0123456789').lstrip(u' -_.')
        return u''.join(c for c in text if c.isalnum())

    # global RAM 0x1E = page shown by the keyboard (seen 6 Dec: 2 home, 23 Edit, 7 Global)
    KBD_PAGE_HOME = 2
    KBD_PAGE_NAMES = {23: 'EDIT', 7: 'GLOBAL', 1: 'FACTORY', 3: 'STORE', 4: 'PRESET'}   # 1/3 = panel arrows (6 Dec log)

    def _mx_kbd_menu(self):
        state = getattr(self, '_mx_kbd_global', None)
        if state is None or len(state) <= 0x1E:
            return None
        if state[0x1D]:
            return 'PREVIEW'                # Preview held (global 0x1D = 1, seen 6 Dec)
        if state[0x1E] in (self.KBD_PAGE_HOME, 0):
            return None
        return self.KBD_PAGE_NAMES.get(state[0x1E], 'KEYBOARD')

    # --- WELCOME SCREEN "MPK Reborn" (display + pad lights) ---
    # (loading) low flames on the display's bottom row, the bottom pads and the buttons
    # 0.0-1.0 s  the flames blaze up on the display (pads dark)
    # 1.0-1.6 s  a scanner sweeps the fire away and leaves the big MPK logo (custom characters)
    # 1.6-3.0 s  REBORN types itself with a cursor; one single blaze rises on the pads and dies out
    # 2.3-3.7 s  underline and version slide in; one flash of the display at 3.0 s
    #            fading to a blue glow in the middle (the logo then stays SPLASH_HOLD s to read it)
    # 3.7-4.5 s  the logo crumbles away cell by cell
    # Pad lights (SysEx 03) only with the patched firmware: at the end 02 00 00 gives display and
    # LEDs back to the keyboard (the pad colours of the preset come back by themselves).
    SPLASH_SECONDS = 4.5          # in the timeline below; it really lasts SPLASH_SECONDS + SPLASH_HOLD
    SPLASH_HOLD_AT = 3.6          # the finished logo stays still here for SPLASH_HOLD seconds, to read it
    SPLASH_HOLD = 2.0             # (dobemad, 13 Dec: fast animation, but a moment more to read it)
    SPLASH_LIGHTS = True          # False: welcome screen on the display only, pads untouched
    SPLASH_LOGO = (u'#   # ### # #       ',   # without custom characters: big MPK in full blocks (#)
                   u'## ## # # ##  REBORN',
                   u'# # # ### ##  ======',
                   u'#   # #   # #  v%s')   # %s = SCRIPT_VERSION
    BLOCK = 16   # SysEx 01 turns 0x10 into the LCD's full block

    # The 7 free characters of the display (codes 8-14), 5 x 8 pixels, bit 4 = left pixel.
    # flames: 1-7 pixel rows lit from the bottom
    SPLASH_FLAME_GLYPHS = [tuple(0x1F if y >= 7 - k else 0 for y in range(8)) for k in range(7)]
    # logo: four diagonal halves, top half, bottom half, a small star
    SPLASH_LOGO_GLYPHS = [
        tuple(sum(1 << (4 - x) for x in range(5) if x < round(5 * (8 - y) / 8.0)) for y in range(8)),    # 8 upper left
        tuple(sum(1 << (4 - x) for x in range(5) if 4 - x < round(5 * (8 - y) / 8.0)) for y in range(8)),  # 9 upper right
        tuple(sum(1 << (4 - x) for x in range(5) if x < round(5 * (y + 1) / 8.0)) for y in range(8)),    # 10 lower left
        tuple(sum(1 << (4 - x) for x in range(5) if 4 - x < round(5 * (y + 1) / 8.0)) for y in range(8)),  # 11 lower right
        (0x1F, 0x1F, 0x1F, 0x1F, 0, 0, 0, 0),                                                          # 12 top half
        (0, 0, 0, 0, 0x1F, 0x1F, 0x1F, 0x1F),                                                          # 13 bottom half
        (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00, 0x00),                                              # 14 star
    ]
    # Big MPK, 12 x 3 cells: # full block, ^ top half, _ bottom half,
    #   l = upper left half (8), r = upper right (9), L = lower left (10), R = lower right (11)
    SPLASH_ART = (u'#LR# #^L #Rl',
                  u'#rl# #_l ## ',
                  u'#  # #   #rL')
    SPLASH_ART_CODES = {u'#': 16, u'l': 8, u'r': 9, u'L': 10, u'R': 11, u'^': 12, u'_': 13, u' ': 32}

    def _mx_splash_busy(self):
        """True while the welcome screen may still play (each palette message redraws every LED and
        broke the animation, dobemad 13 Dec); at most 40 s after the script started."""
        s = _SPLASH_START
        if s is not None and s.get('done'):
            return False
        start = getattr(self, '_mx_busy_since', None)
        if start is None:
            start = self._mx_busy_since = time.time()
        return time.time() - start < 40

    def _mx_splash(self):
        """Welcome screen when the script starts (10 frames a second), one screen only.
        Returns the 80 cells to draw, or None when it is over.
        It waits until Live has finished loading (the display ticks come regularly again) and then
        moves one frame per tick: when Live is busy the animation pauses instead of jumping
        (dobemad, 13 Dec: 'tende a impallarsi')."""
        global _SPLASH_START
        now = time.time()
        s = _SPLASH_START
        if s is None or (not getattr(self, '_mx_splash_known', False) and now - s['last'] > 60):
            # Live starts the script, then may start it again a few seconds later when the Set is
            # loaded (log of 12 Dec). The module stays loaded: the second start goes on with the same
            # welcome screen instead of playing it again.
            s = _SPLASH_START = {'first': now, 'last': now, 'steady': 0, 'frame': -1}
        # Only a new start of the script can play it again: while the keyboard shows its own menu
        # (Edit, Global...) this is not called, and after a minute away it used to start over.
        self._mx_splash_known = True
        gap = now - s['last']
        s['last'] = now
        if s['frame'] < 0:
            s['steady'] = s['steady'] + 1 if gap < 0.16 else 0
            if s['steady'] < 20 and now - s['first'] < 20:
                # Live still loading: low flames on the bottom row (dobemad, 13 Dec), no lights yet
                self._mx_glyphs_wanted = self.SPLASH_FLAME_GLYPHS
                self._mx_load_chars()
                return self._mx_splash_embers(int(now * 5) / 5.0)   # 5 pictures a second: few messages
            s['frame'] = 0
        elif getattr(self, '_mx_splash_tick', None) != self._mx_disp_tick:
            s['frame'] += 1                 # one frame per display tick, shared by both starts
        self._mx_splash_tick = self._mx_disp_tick
        t = s['frame'] * 0.1
        if t >= self.SPLASH_HOLD_AT:
            t = max(self.SPLASH_HOLD_AT, t - self.SPLASH_HOLD)
        if t >= self.SPLASH_SECONDS:
            s['done'] = True
            if getattr(self, '_mx_splash_leds', False):
                # lights back to the keyboard (02 00 00 also gives the display back: the next frame
                # takes it again), twice in case one gets lost
                self._mx_splash_leds = False
                self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x02, 0x00, 0x00, 0xF7])
                self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x02, 0x00, 0x00, 0xF7])
                self._mx_chars_time = 0
                self._mx_glyphs_sent = None
            return None
        cells, glyphs = self._mx_splash_frame(t)
        if glyphs is not None:
            self._mx_glyphs_wanted = glyphs
            self._mx_load_chars()
        if FIRMWARE_UNLOCK and self.SPLASH_LIGHTS:
            levels = self._mx_splash_lights(t)
            if levels != getattr(self, '_mx_splash_bits', None):
                self._mx_splash_bits = levels
                self._mx_splash_leds = True
                if LED_LEVELS:
                    self._mx_send_sysex(self._mx_led_levels_message(levels))
                else:
                    self._mx_send_sysex(self._mx_led_message([i for i, v in enumerate(levels) if v >= 4]))
        return cells

    @classmethod
    def _mx_splash_flames(cls, heights):
        """80 cells from 20 heights in pixels (0-32), with the flame characters 8-14."""
        cells = []
        for r in range(4):
            floor = (3 - r) * 8
            for x in range(20):
                level = max(0, min(8, heights[x] - floor))
                cells.append(32 if level == 0 else cls.BLOCK if level == 8 else 8 + level - 1)
        return cells

    @classmethod
    def _mx_splash_embers(cls, now):
        """While Live loads: flames 1-6 pixels high on the bottom row, moving with the clock."""
        return cls._mx_splash_flames([max(1, int(3.5 + 2 * math.sin(x * 0.7 + now * 3) +
                                                 1.5 * math.sin(x * 1.9 - now * 2))) for x in range(20)])

    @staticmethod
    def _mx_led_levels_message(levels):
        """SysEx 03 of the patched firmware sblocco08: 86 bytes, a level 0-8 per LED (0-27 panel buttons,
        32-47 pads 1-16 red, 48-63 green, 64-79 blue)."""
        # levels are given 0-8; with sblocco11 (LED_FINE) the keyboard takes 0-16
        k = LED_MAX / 8.0
        data = [max(0, min(LED_MAX, int(round(v * k)))) for v in (list(levels) + [0] * 86)[:86]]
        return [0xF0, 0x47, 0x00, 0x24, 0x03, 0x00, 86] + data + [0xF7]

    @staticmethod
    def _mx_led_message(bits):
        """SysEx 03: 88 LEDs, one bit each, 11 bytes sent as 22 nibbles (low nibble first)."""
        data = [0] * 11
        for i in bits:
            if 0 <= i < 88:
                data[i // 8] |= 1 << (i % 8)
        nibbles = []
        for b in data:
            nibbles += [b & 0x0F, b >> 4]
        return [0xF0, 0x47, 0x00, 0x24, 0x03, 0x00, len(nibbles)] + nibbles + [0xF7]

    @classmethod
    def _mx_splash_frame(cls, t):
        """(80 cells, characters 8-14 to load or None) for the time t of the welcome screen."""
        if not CUSTOM_CHARS:
            return cls._mx_splash_frame_blocks(t), None
        b, sp = cls.BLOCK, 32
        version = u'v%s' % SCRIPT_VERSION
        # the finished picture: MPK on the left, REBORN on its right, a line for Live and the version
        logo = [[sp] * 20 for _ in range(4)]
        for r, row in enumerate(cls.SPLASH_ART):
            for c, ch in enumerate(row):
                logo[r][c] = cls.SPLASH_ART_CODES[ch]
        if t < 1.0:
            # flames: every column has its own height in pixels (0-32), rising in a smooth wave
            # (no random flicker: on the keyboard it looked like the animation was stuck)
            heights = []
            for x in range(20):
                base = 3.5 + 44.0 * t / 0.9            # from the height of the loading flames
                wave = 3 * math.sin(x * 0.7 + t * 6) + 2 * math.sin(x * 1.9 - t * 4)
                heights.append(max(1, int(base + wave)))
            return cls._mx_splash_flames(heights), cls.SPLASH_FLAME_GLYPHS
        glyphs = cls.SPLASH_LOGO_GLYPHS
        if t < 1.6:
            # the scanner: logo on its left, a bright bar, the fire still on its right
            x = int((t - 1.0) / 0.6 * 21)
            rows = []
            for r in range(4):
                row = logo[r][:x] + [sp] * (20 - x)
                row = [row[c] if c < x else (b if c > x else 124) for c in range(20)]
                rows += row
            return rows, glyphs
        art = [row[:] for row in logo]
        word = u'REBORN'
        typed = int((t - 1.6) / 0.11) if t >= 1.6 else 0
        typed = max(0, min(len(word), typed))
        for i in range(typed):
            art[1][13 + i] = ord(word[i])
        if typed < len(word) and int(t * 6) % 2 == 0:
            art[1][13 + typed] = b                     # the blinking cursor
        if t >= 2.3:
            n = min(6, int((t - 2.3) / 0.06) + 1)     # the underline draws itself
            for i in range(n):
                art[2][13 + i] = 12
            line = (u'for Live %s' % version)[:20].rjust(20)
            shift = max(0, 20 - int((t - 2.5) / 0.4 * 20)) if t >= 2.5 else 20
            row3 = [sp] * shift + cls._mx_lcd(line, 20)[:20 - shift]
            art[3] = row3
        if 2.6 <= t < 3.7:
            # twinkle: a star hops around the corners of REBORN
            spots = ((0, 13), (0, 18), (0, 15), (2, 19), (0, 16), (2, 12))
            r, c = spots[int(t * 8) % len(spots)]
            if art[r][c] == sp:
                art[r][c] = 14
        if 2.95 <= t < 3.1:
            # the flash: the big letters turn negative for a moment
            inverse = {b: sp, sp: b}
            for r in range(3):
                art[r][:12] = [inverse.get(c, c) for c in art[r][:12]]
        cells = sum(art, [])
        if t >= 3.7:
            # the logo crumbles: cells vanish in a fixed random order, from the bottom up
            order = list(range(80))
            random.Random(249).shuffle(order)
            order.sort(key=lambda i: -(i // 20) + random.Random(i).random() * 2.5)
            gone = int((t - 3.7) / 0.7 * 80)
            for i in order[:gone]:
                cells[i] = sp
        return cells, glyphs

    @classmethod
    def _mx_splash_frame_blocks(cls, t):
        """The welcome screen without custom characters (older firmware patch)."""
        b, space = cls.BLOCK, 32
        rows = [row % SCRIPT_VERSION if u'%s' in row else row for row in cls.SPLASH_LOGO]
        logo = [b if ch == u'#' else cls._mx_lcd(ch, 1)[0] for row in rows for ch in (row + u' ' * 20)[:20]]
        t = t * 3.2 / cls.SPLASH_SECONDS
        if t < 0.6:                                    # blocks sweep in from the left
            n = int(t / 0.6 * 20) + 1
            return ([b] * n + [space] * (20 - n)) * 4
        if t < 1.2:                                    # the big logo comes out of the blocks
            n = int((t - 0.6) / 0.6 * 20) + 1
            return sum((logo[r * 20:r * 20 + n] + [b] * (20 - n) for r in range(4)), [])
        if t < 2.6:                                    # hold, with two flashes (negative)
            if 1.6 <= t < 1.8 or 2.0 <= t < 2.2:
                return [space if c == b else b if c == space else c for c in logo]   # the text stays
            return logo
        n = min(20, int((t - 2.6) / 0.6 * 20) + 1)    # and away, to the right
        return sum(([space] * n + logo[r * 20 + n:r * 20 + 20] for r in range(4)), [])

    # Pads: pad 1 is bottom left, pad 16 top right. LED bits: pad n red 31+n, green 47+n, blue 63+n.
    SPLASH_COLOURS = {'red': (1, 0, 0), 'yellow': (1, 1, 0), 'green': (0, 1, 0), 'cyan': (0, 1, 1),
                      'blue': (0, 0, 1), 'magenta': (1, 0, 1), 'white': (1, 1, 1), None: (0, 0, 0)}
    SPLASH_RAINBOW = ('red', 'yellow', 'green', 'cyan', 'blue', 'magenta')
    SPLASH_RING = (0, 1, 2, 3, 7, 11, 15, 14, 13, 12, 8, 4)     # the 12 outer pads, clockwise from pad 1

    FIRE_ROWS = 12          # heat field: 4 columns x 12 rows (3 per pad row), row 0 = bottom
    FIRE_GRADIENT = ((0.00, (0, 0, 0)), (0.12, (1, 0, 0)), (0.25, (3, 0, 0)), (0.40, (6, 0, 0)),
                     (0.55, (8, 1, 0)), (0.70, (8, 3, 0)), (0.82, (8, 5, 0)), (0.92, (8, 7, 1)),
                     (1.00, (8, 8, 3)))     # black-body: dark red, red, orange, yellow, white-hot

    @classmethod
    def _mx_fire_colour(cls, heat):
        grad = cls.FIRE_GRADIENT
        heat = max(0.0, min(1.0, heat))
        for (h0, c0), (h1, c1) in zip(grad, grad[1:]):
            if heat <= h1:
                f = (heat - h0) / (h1 - h0)
                return tuple(int(round(a + (b - a) * f)) for a, b in zip(c0, c1))
        return grad[-1][1]

    @classmethod
    def _mx_fire_pads(cls, phase, height):
        """16 (r, g, b) levels 0-8 of a real fire 'height' pads high (0-5), one step every 0.08 s:
        a heat field fed at the bottom by random gusts; heat rises, drifts sideways, cools,
        and its colour goes white-yellow (hot) to orange, red and dark (dobemad: 'fuoco vero')."""
        st = _FIRE
        rows = cls.FIRE_ROWS
        if st.get('field') is None:
            st['field'] = [[0.0] * 4 for _ in range(rows)]
            st['time'] = 0.0
            st['gust'] = [0.8] * 4
            st['tall'] = [1.0] * 4
        field = st['field']
        if phase - st['time'] >= 0.08 or phase < st['time']:
            st['time'] = phase
            rnd = random.random
            # the source: every column has its own gust, slowly wandering, sometimes a burst
            for x in range(4):
                g = st['gust'][x] + (rnd() - 0.5) * 0.35
                if rnd() < 0.08:
                    g += 0.5                                     # a log crackles
                st['gust'][x] = max(0.35, min(1.25, g))
                # each column's tongue grows and shrinks on its own
                t = st['tall'][x] + (rnd() - 0.5) * 0.5
                st['tall'][x] = max(0.5, min(1.8, t))
            new = [[0.0] * 4 for _ in range(rows)]
            for x in range(4):
                new[0][x] = min(1.0, st['gust'][x] * (0.85 + 0.15 * rnd()))
            cool = 1.0 / max(1.5, 3.0 * height)                 # tips reach about 'height' pad rows
            for y in range(1, rows):
                for x in range(4):
                    drift = x + (1 if rnd() < 0.25 else -1 if rnd() < 0.33 else 0)
                    drift = max(0, min(3, drift))
                    below = 0.6 * field[y - 1][drift] + 0.4 * new[y - 1][x]
                    side = (field[y - 1][max(0, x - 1)] + field[y - 1][min(3, x + 1)]) * 0.5
                    h = 0.9 * below + 0.1 * side - cool / st['tall'][x] * (0.2 + 1.6 * rnd())
                    new[y][x] = max(0.0, h)
            st['field'] = field = new
        pads = []
        for p in range(16):
            row, col = p // 4, p % 4
            band = field[3 * row:3 * row + 3]
            heat = max(c[col] for c in band) * 0.55 + sum(c[col] for c in band) / 3.0 * 0.45
            pads.append(cls._mx_fire_colour(heat))
        return pads

    @staticmethod
    def _mx_fire_buttons(phase, strength):
        """28 button levels: S1-S8, pad banks and octave flicker like embers (strength 0-1)."""
        out = [0] * 28
        for i in list(range(16, 24)) + [8, 9, 10, 11, 14, 15, 24, 25, 26]:
            v = strength * (0.55 + 0.45 * math.sin(phase * (11 + i % 5) + i * 1.3))
            out[i] = max(0, min(8, int(round(8 * v))))
        return out

    @staticmethod
    def _mx_levels_from_pads(pads, buttons=0, button_levels=None):
        levels = [0] * 86
        for i in range(28):
            levels[i] = button_levels[i] if button_levels else buttons
        for p, (r, g, b) in enumerate(pads):
            levels[32 + p], levels[48 + p], levels[64 + p] = r, g, b
        return levels

    @classmethod
    def _mx_splash_lights(cls, t):
        """The LED levels (86 values, 0-8) at time t: darkness, then one single blaze on the pads while
        REBORN appears, dying out by itself (dobemad, 13 Dec: 'tieni semplice l'inizio, poi una fiammata
        singola, piu' sobria'). Five frames a second at most, so the keyboard gets few messages."""
        start, peak, end = 1.6, 2.0, 3.0
        if t < start or t >= end:
            return cls._mx_levels_from_pads([(0, 0, 0)] * 16)
        q = int(t / 0.2) * 0.2                       # one new picture every 0.2 s
        if q < peak:
            height = 1.0 + 4.5 * (q - start) / (peak - start)
        else:
            height = max(0.0, 5.5 * (1 - (q - peak) / (end - 0.2 - peak)))
        if _FIRE.get('splash_q') != q:
            # three steps of the fire per picture: the flames climb fast enough
            _FIRE['splash_q'] = q
            pads = [(0, 0, 0)] * 16
            for k in range(3):
                pads = cls._mx_fire_pads(100 * q + k, height)
            _FIRE['splash_pads'] = pads if height > 0.3 else [(0, 0, 0)] * 16
        pads = _FIRE['splash_pads']
        return cls._mx_levels_from_pads(pads)

    def _mx_draw_display(self):
        if not DISPLAY_FULL:
            return
        self._mx_send_goodbye()
        if FIRMWARE_UNLOCK:
            menu = self._mx_kbd_menu()
            if menu and not getattr(self, '_mx_disp_released', False):
                self._mx_disp_released = True       # Edit / Global: let the keyboard draw its menu
                self._mx_release_display(press_preset=False)
                return
            if menu or time.time() < getattr(self, '_mx_disp_hold_until', 0):
                return
            if getattr(self, '_mx_disp_released', False):
                self._mx_disp_released = False      # back home: take the display again
                self._mx_disp_sent = None
                self._mx_chars_time = 0             # and load the bar characters again at once
        self._mx_disp_tick = getattr(self, '_mx_disp_tick', 0) + 1
        cells = self._mx_splash()          # the welcome screen runs at every tick (10 frames a second)
        if cells is not None:
            if cells != getattr(self, '_mx_splash_sent', None):
                self._mx_splash_sent = cells
                self._mx_send_lcd(cells)
            self._mx_disp_sent = None
            return
        if self._mx_disp_tick % 2:
            return
        cells = self._mx_display_lines()
        self._mx_load_chars()     # the drawings of codes 8-14 first: the curve may change with the same codes
        if cells == getattr(self, '_mx_disp_sent', None) and self._mx_disp_tick % 50:
            return   # unchanged: only resent every 5 s (keyboard switched off and on)
        self._mx_disp_sent = cells
        self._mx_send_lcd(cells)

    def _mx_ram_write(self, address, data):
        data = [max(0, min(127 if PAD_PALETTE else 16, int(v))) for v in data]
        n = len(data)
        self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x31, ((n + 3) >> 7) & 0x7F, (n + 3) & 0x7F, n,
                             (address >> 7) & 0x7F, address & 0x7F] + data + [0xF7])

    def _mx_send_sysex(self, data):
        packet = u'MPK249SYSEX\t' + binascii.hexlify(bytes(bytearray(data))).decode('ascii')
        try:
            if self._mx_socket is None:
                self._mx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._mx_socket.sendto(packet.encode('ascii'), ('127.0.0.1', DISPLAY_BRIDGE_PORT))
        except Exception:
            pass

    def _mx_send_goodbye(self):
        """The port 4 bridge keeps this and sends it when Live closes (the script's own last
        message may come after the bridge has gone): display and LEDs back to the keyboard."""
        now = time.time()
        if now - getattr(self, '_mx_goodbye_time', 0) < 5.0:
            return
        self._mx_goodbye_time = now
        if FIRMWARE_UNLOCK:
            hexes = [u'f0470024020000f7']
            body = getattr(self, '_mx_kbd_global', None)
            if body is not None and len(body) > 1 and body[0x01] < 30:
                # select the active preset again: the keyboard reloads it from memory, so the pad
                # notes and colours the script wrote in RAM go back to the preset's own
                hexes.append(u'f04700243000040100%02x%02xf7' % (0x01, body[0x01]))
        else:
            cells = (self._mx_lcd('MPKReborn', 20) + self._mx_lcd('Live closed', 20) +
                     self._mx_lcd('Switch the keyboard', 20) + self._mx_lcd('off and on to reset', 20))
            message = bytearray([0xF0, 0x47, 0x00, 0x24, 0x01, 0, len(cells)] + cells + [0xF7])
            hexes = [binascii.hexlify(bytes(message)).decode('ascii')]
        try:
            if self._mx_socket is None:
                self._mx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._mx_socket.sendto((u'MPK249GOODBYE\t' + u'\t'.join(hexes)).encode('ascii'), ('127.0.0.1', DISPLAY_BRIDGE_PORT))
        except Exception:
            pass

    def _mx_release_display(self, press_preset=False):
        self._mx_panel_stale = True   # the keyboard may turn the knob now: our last count gets old
        """Patched firmware only: 02 00 00 gives display and LEDs back; a virtual press of the
        Preset button makes the keyboard redraw its page."""
        self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x02, 0x00, 0x00, 0xF7])
        if press_preset:
            self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x08, 0x00, 0x02, 0x00, 0x01, 0xF7])
            self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x08, 0x00, 0x02, 0x00, 0x00, 0xF7])

    def _mx_keyboard_press(self, ident):
        """Give the display back and press a panel button for real (SysEx 08): the keyboard
        then opens its own page (Store, Factory...). The script waits for that page to show."""
        self._mx_disp_released = True
        self._mx_disp_hold_until = time.time() + 1.5     # until the RAM read sees the new page
        self._mx_release_display(press_preset=False)
        self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x08, 0x00, 0x02, ident, 0x01, 0xF7])
        self._mx_send_sysex([0xF0, 0x47, 0x00, 0x24, 0x08, 0x00, 0x02, ident, 0x00, 0xF7])
        self.log_message('MPKReborn panel: arrow %d given to the keyboard' % ident)

    def _mx_send_lcd(self, cells):
        message = bytearray([0xF0, 0x47, 0x00, 0x24, 0x01, (len(cells) >> 7) & 0x7F, len(cells) & 0x7F] + cells + [0xF7])
        packet = u'MPK249SYSEX\t' + binascii.hexlify(bytes(message)).decode('ascii')
        try:
            if self._mx_socket is None:
                self._mx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._mx_socket.sendto(packet.encode('ascii'), ('127.0.0.1', DISPLAY_BRIDGE_PORT))
        except Exception:
            pass

    # --- KEYBOARD STATE ON THE DISPLAY ---
    # The panel buttons (preset, pad / control bank, arp, latch, note repeat, full level,
    # 16 level, time division, octave, transpose, tap tempo) send no MIDI, and once the script
    # writes text the keyboard no longer shows them. So the script reads the keyboard's RAM
    # every half second through the port 4 bridge (SysEx 0x20 global, 0x21 active preset;
    # answers come back as "MPK249SYSEXIN\t<hex>" on UDP 47251) and shows what changed.
    KBD_POLL = 0.5
    KBD_ANSWER_PORT = 47251
    TIME_DIVISIONS = ('1/4', '1/4T', '1/8', '1/8T', '1/16', '1/16T', '1/32', '1/32T')
    # global RAM: 0x01 current preset; live states 0x13-0x1A (hypercube MPK-261 map)
    KBD_GLOBAL_STATES = ((0x13, 'Arp Latch'), (0x14, 'Arp'), (0x15, 'Full Level'),
                         (0x16, '16 Level'), (0x17, 'Note Repeat'), (0x1A, 'Time Div'))

    def _mx_kbd_request(self, command, address, count):
        message = bytearray([0xF0, 0x47, 0x00, 0x24, command, 0x00, 0x03, count,
                             (address >> 7) & 0x7F, address & 0x7F, 0xF7])
        packet = u'MPK249SYSEX\t' + binascii.hexlify(bytes(message)).decode('ascii')
        if self._mx_socket is None:
            self._mx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._mx_socket.sendto(packet.encode('ascii'), ('127.0.0.1', DISPLAY_BRIDGE_PORT))

    def _mx_watch_keyboard(self):
        if not DISPLAY_FULL:
            return
        sock = getattr(self, '_mx_kbd_socket', None)
        if sock is None:
            if time.time() < getattr(self, '_mx_kbd_retry', 0):
                return
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.bind(('127.0.0.1', self.KBD_ANSWER_PORT))
                sock.setblocking(False)
            except Exception:
                # Live often starts the script twice: the old instance may still hold the port
                if not getattr(self, '_mx_kbd_busy_logged', False):
                    self._mx_kbd_busy_logged = True
                    self.log_message('MPKReborn keyboard state: UDP %d busy, retrying' % self.KBD_ANSWER_PORT)
                try:
                    sock.close()
                except Exception:
                    pass
                self._mx_kbd_retry = time.time() + 2.0
                return
            self.log_message('MPKReborn keyboard state: listening on UDP %d' % self.KBD_ANSWER_PORT)
            self._mx_kbd_socket = sock
            self._mx_kbd_global = None
            self._mx_kbd_program = None
            self._mx_kbd_time = 0
        for _ in range(8):
            try:
                data = sock.recv(4096)
            except Exception:
                break
            text = data.decode('ascii', 'replace')
            if text.startswith('MPK249LEARN'):
                on = text.strip().endswith('1')
                if on and time.time() > getattr(self, '_mx_learn_until', 0.0):
                    # 17 Dec: Learn armed. Parameters that move by themselves in the first moment are ignored.
                    self._mx_learn_settle = time.time() + 0.8
                    self._mx_learn_noisy = set()
                self._mx_learn_until = time.time() + 5.0 if on else 0.0   # Learn button of the map editor
                self._mx_learn_seen = None
                continue
            if text.startswith('MPK249PARAMLIST'):
                self._mx_send_param_list()              # the plugin's map editor
                continue
            if text.startswith('MPK249GOTOPAGE\t'):
                try:
                    self._mx_goto_page(int(text.split('\t')[1]))   # from the plugin's Knobs tab
                except Exception:
                    pass
                continue
            if not text.startswith('MPK249SYSEXIN\t'):
                continue
            try:
                msg = bytearray(binascii.unhexlify(text.split('\t', 1)[1].strip()))
            except Exception:
                continue
            if len(msg) == 10 and msg[4] in (0x40, 0x41) and msg[-1] == 0xF7:
                self._mx_panel_event(msg[4], msg[7], msg[8])   # patched firmware: data knob, click, arrows
                continue
            if len(msg) < 11 or msg[4] not in (0x30, 0x31) or msg[-1] != 0xF7:
                continue
            body = bytes(msg[10:-1])
            if len(body) != msg[7] or ((msg[8] << 7) | msg[9]) != 0:
                continue
            if msg[4] == 0x30:
                self._mx_kbd_on_global(body)
            else:
                self._mx_kbd_on_program(body)
        now = time.time()
        if now - self._mx_kbd_time >= self.KBD_POLL:
            self._mx_kbd_time = now
            self._mx_kbd_request(0x20, 0, 64)
            self._mx_kbd_request(0x21, 0, 32)

    # --- Data knob, its click and the panel arrows (firmware patch 2, "sblocco03_manopola") ---
    # While the display belongs to the script the patched keyboard sends them on port 4 instead of
    # using them itself: knob F0 47 00 24 41 00 02 14 pos F7 (7-bit position), buttons
    # F0 47 00 24 40 00 02 id 01/00 F7 (0 click, 4-7 left/right/up/down; 0x30 comes with the click).
    PANEL_LONG_PRESS = 0.6

    def _mx_panel_event(self, cmd, ident, value):
        """The data knob, its click and the panel arrows talk only to what the display shows:
        at rest a click opens the menu; inside the menu or a browser opened from it the knob
        moves the cursor, click / right arrow go in, left arrow goes back, a long click leaves."""
        if cmd == 0x41 and ident == 0x14:
            if KNOB_RELATIVE:
                delta = value - 128 if value >= 64 else value   # patch "sblocco04": 01 right, 7F left
            else:
                # patch 2: the firmware's own counter (from 0 at power on, it keeps counting while the
                # keyboard uses the knob). After a while with the display at the keyboard the last value
                # is stale: use the first message only if it is one or two clicks away from it.
                old, self._mx_panel_pos = getattr(self, '_mx_panel_pos', 0), value
                delta = ((value - old + 64) % 128) - 64
                if getattr(self, '_mx_panel_stale', False):
                    self._mx_panel_stale = False
                    if abs(delta) > 2:
                        delta = 0
            if delta:
                self._mx_panel_turn(delta)
            return
        if cmd != 0x40:
            return
        if ident == 0:
            if value:
                self._mx_panel_click = time.time()
                return
            pressed = getattr(self, '_mx_panel_click', None)
            self._mx_panel_click = None
            if pressed is None:
                return
            if time.time() - pressed >= self.PANEL_LONG_PRESS:
                self._mx_menu_close_all()                 # long click: back to rest from anywhere
            else:
                self._mx_panel_key('enter')
            return
        if value and ident in (4, 5, 6, 7):
            self._mx_panel_key(('left', 'right', 'up', 'down')[ident - 4])

    def _mx_panel_turn(self, delta):
        self._mx_menu_time = time.time()
        if self._mx_browsing():
            self._mx_preset_browse = getattr(self, '_mx_preset_browse', 0) + delta
            self._mx_preset_browse_time = time.time()
        elif self._mx_menu:
            self._mx_menu_turn(delta)
        else:
            self._mx_disp_event = (u'Click knob = menu', time.time())   # Preset gives the knob to the keyboard

    def _mx_panel_key(self, key):
        self._mx_menu_time = time.time()
        if self._mx_browsing():
            if key in ('up', 'down'):
                self._mx_preset_browse = getattr(self, '_mx_preset_browse', 0) + (-1 if key == 'up' else 1)
            else:
                self._mx_nav_pending.append(key)          # enter / left / right: the browser's own keys
            return
        if not self._mx_menu:
            if key == 'enter':
                if self._mx_nav:
                    self._mx_nav_end(None)                # the K8C chain cursor gives way to the menu
                self._mx_menu_open_main()
            elif key in ('left', 'right'):
                # at rest the panel arrows move the FOCUS (dobemad, 12 Dec): previous / next device of
                # the track, like turning K8C; the knobs and the menu's Edit follow it. They never
                # reach the keyboard's Factory / Store pages: knob and arrows go back to the keyboard
                # only with Preset (or Edit, Global, Program Change, Preview).
                # 13 Dec (dobemad): only the focus moves, no chain view with Swap / Add: those are S8 / S7.
                self._mx_focus_step(-1 if key == 'left' else 1)
            elif key in ('up', 'down'):
                # up / down at rest: the pages of the device in focus (dobemad, 19 Dec): a map's pages
                # (NKS, Diva...) or, on a Drum Rack track, the 16 pads shown (like knob C7).
                if self._mx_nav == 'chain':
                    self._mx_nav_end(None)                # K8C's chain view gives way to the pages
                if not self._mx_page_step(-1 if key == 'up' else 1):
                    self._mx_disp_event = (u'No pages here', time.time())
            # OPTIONAL, off by default: panel arrows at rest open the keyboard's own pages
            # (left = Factory settings, right = Store preset), as the script did until 12 Dec.
            # To turn it on: put these 3 lines in place of the 'elif key in ('left', 'right'):' block
            # above (remove the '# ' at the start, keep the indentation) and restart Live.
            # Careful: a click of the data knob on those pages confirms Factory / Store.
            # elif key in ('left', 'right') and FIRMWARE_UNLOCK and not self._mx_nav:
            #     # at rest the arrows keep their own job: left = Factory settings, right = Store preset
            #     self._mx_keyboard_press(4 if key == 'left' else 5)
            return
        if key in ('up', 'down'):
            self._mx_menu_turn(-1 if key == 'up' else 1)
        elif key == 'left':
            self._mx_menu_back()
        elif key == 'right':
            # right = forward (like a browser) after going back; otherwise it only goes IN: a '+'
            # submenu or a browser. It never runs an action (Metronome, Undo...), never picks a
            # choice and never confirms a value: that is the knob's click (dobemad, 12 Dec).
            if self._mx_menu_forward():
                return
            frame = self._mx_menu[-1]
            if 'value' not in frame and frame['items']:
                kind = frame['items'][frame['index']][1]
                if kind in ('sub', 'open'):
                    self._mx_menu_enter()
        else:
            self._mx_menu_enter()

    def _mx_page_step(self, step):
        """Up / down at rest: step = -1 (up) / +1 (down). A map: previous / next page of 8 parameters.
        A Drum Rack: up = the 16 pads above (higher notes, as in Live's pad view), down = below.
        False when the focus has no pages."""
        device = self._mx_focus_device()
        pages = self._mx_device_map(device)
        if pages:
            self._mx_map_set_page(device, self._mx_map_page(device, pages) + step)
            return True
        track = self.song().view.selected_track
        rack = self._mx_drum_rack(track) if track is not None else None
        if rack is None:
            return False
        view = rack.view
        view.drum_pads_scroll_position = self._mx_drum_page_step(view.drum_pads_scroll_position, -step)
        name = self._mx_drum_page_name(rack)
        self._mx_say('Drum pads %s' % name, name)
        return True

    # --- The menu (data knob) ---
    # A stack of frames. A list frame: {'title', 'items': [(label, kind, fn)], 'index'} where kind is
    # 'sub' (fn() returns a frame), 'do' (fn() runs, the menu stays), 'pick' (fn() runs, then back)
    # or 'open' (fn() opens a browser; the menu shows again when it closes). A value frame:
    # {'title', 'value': (get, step), 'format'}: the knob changes the value at once.
    MENU_TIMEOUT = 10.0    # seconds with no knob / arrow / click before the menu closes by itself (dobemad, 19 Dec)
    MENU_TIMEOUTS = (5, 10, 20, 30, 0)   # choices in Settings > Menu closes (0 = never)

    def _mx_menu_timeout(self):
        value = self._mx_prefs().get('menu_timeout', self.MENU_TIMEOUT)
        try:
            return float(value)
        except (TypeError, ValueError):
            return self.MENU_TIMEOUT

    def _mx_menu_open_main(self):
        track = self.song().view.selected_track
        if track is None:
            return
        fwd = getattr(self, '_mx_menu_fwd', [])
        if fwd and getattr(self, '_mx_menu_fwd_track', None) == track:
            fwd.pop()                                     # the old main page: a fresh one opens now
        self._mx_menu = [self._mx_menu_main()]
        self._mx_menu[0]['opened'] = time.time()
        self._mx_menu_track = track
        self._mx_menu_time = time.time()
        self.log_message('MPKReborn menu: open on %s' % track.name)

    def _mx_menu_close_all(self):
        if self._mx_nav:
            self._mx_nav_end(None)
        if self._mx_menu:
            self._mx_menu_stash()
            self._mx_disp_event = (u'Menu closed', time.time())

    # Back and forward like a web browser (dobemad, 12 Dec): left goes back one page, right goes forward
    # again along the same path, so you get back to the parameter you were turning. (At rest the arrows
    # move the focus instead; the forward path is kept for the next time the menu opens.) Opening another page forgets the
    # forward path; it belongs to one track.
    def _mx_menu_stash(self):
        """Close the menu but keep its pages for the right arrow."""
        if self._mx_menu:
            if getattr(self, '_mx_menu_fwd_track', None) != self._mx_menu_track:
                self._mx_menu_fwd = []
            self._mx_menu_fwd = getattr(self, '_mx_menu_fwd', []) + list(reversed(self._mx_menu))
            self._mx_menu_fwd_track = self._mx_menu_track
        self._mx_menu = []

    def _mx_menu_forward(self):
        """Right arrow: the next page of the forward path; False when there is none."""
        fwd = getattr(self, '_mx_menu_fwd', [])
        track = self.song().view.selected_track
        if not fwd or getattr(self, '_mx_menu_fwd_track', None) != track:
            return False
        frame = fwd.pop()
        if not self._mx_menu:
            self._mx_menu_track = track
        self._mx_menu.append(frame)
        self._mx_menu_time = time.time()
        try:
            if 'value' in frame:
                frame['value'][0]()               # the parameter may be gone (device deleted)
            else:
                self._mx_menu_refresh()
        except Exception:
            self._mx_menu.pop()
            self._mx_menu_fwd = []
            return False
        return True

    def _mx_menu_back(self):
        frame = self._mx_menu.pop()
        if getattr(self, '_mx_menu_fwd_track', None) != self._mx_menu_track:
            self._mx_menu_fwd = []
        self._mx_menu_fwd = getattr(self, '_mx_menu_fwd', []) + [frame]
        self._mx_menu_fwd_track = self._mx_menu_track
        self._mx_menu_time = time.time()
        if self._mx_menu:
            self._mx_menu_refresh()
        else:
            self._mx_disp_event = (u'Menu closed', time.time())

    def _mx_menu_turn(self, delta):
        frame = self._mx_menu[-1]
        self._mx_menu_time = time.time()
        if frame.get('page_of') is not None:
            device = frame['page_of']
            pages = self._mx_device_map(device)
            if pages:
                self._mx_map_set_page(device, self._mx_map_page(device, pages) + (1 if delta > 0 else -1))
                frame['shown'] = time.time()
                parent = self._mx_menu[-2] if len(self._mx_menu) > 1 else {}
                page = self._mx_map_page(device, pages)
                if page in parent.get('pages', ()):
                    parent['index'] = parent['pages'].index(page)   # back in Edit, the cursor is on this page
            return
        if 'value' in frame:
            get, step = frame['value']
            step(delta)
            return
        items = frame['items']
        if items:
            index = frame['index']
            for _ in range(abs(delta)):
                nxt = index + (1 if delta > 0 else -1)
                while 0 <= nxt < len(items) and items[nxt][1] in ('sep', 'off'):
                    nxt += 1 if delta > 0 else -1               # the cursor jumps over a separator line
                if 0 <= nxt < len(items):
                    index = nxt
            frame['index'] = index

    def _mx_menu_enter(self):
        frame = self._mx_menu[-1]
        self._mx_menu_time = time.time()
        if 'value' in frame or frame.get('page_of') is not None:
            self._mx_menu_back()                         # click on a value = OK
            return
        if not frame['items']:
            return
        label, kind, fn = frame['items'][frame['index']]
        if kind in ('sep', 'off'):
            return
        try:
            if kind == 'sub':
                sub = fn()
                if sub is not None:
                    self._mx_menu.append(sub)
                    self._mx_menu_fwd = []               # a new path: forget the old forward one
            elif kind == 'pick':
                fn()
                self._mx_menu_back()
            elif kind == 'open':
                fn()
            else:
                fn()
                self._mx_menu_refresh()
        except Exception as e:
            self.log_message('MPKReborn menu: %s' % traceback.format_exc())
            self._mx_disp_event = (u'Not possible here', time.time())

    def _mx_menu_refresh(self):
        """Labels show states (Arm: On...): rebuild the frame, keeping the cursor."""
        frame = self._mx_menu[-1]
        rebuild = frame.get('rebuild')
        if rebuild is not None:
            fresh = rebuild()
            fresh['index'] = min(frame['index'], max(0, len(fresh['items']) - 1))
            if fresh['items'] and fresh['items'][fresh['index']][1] in ('sep', 'off'):
                fresh['index'] = self._mx_frame(u'', fresh['items'], index=fresh['index'])['index']
            for key in ('main', 'opened'):
                if key in frame:
                    fresh[key] = frame[key]
            self._mx_menu[-1] = fresh

    MENU_SEPARATOR = (u'-' * 18, 'sep', None)   # a line between groups; the cursor never stops on it

    @staticmethod
    def _mx_frame(title, items, rebuild=None, index=0):
        # the cursor never starts on a separator or on a line that does nothing here ('-')
        free = [k for k, item in enumerate(items) if item[1] not in ('sep', 'off')]
        if free and index not in free:
            index = min(free, key=lambda k: (abs(k - index), k))
        return {'title': title, 'items': items, 'index': index, 'rebuild': rebuild}

    def _mx_on_off(self, flag):
        return u'On' if flag else u'Off'

    # --- Chords rack put on the track by itself (dobemad, 6 Dec) ---
    CHORDS_RACK = u'MPK249 Scale and Chords'  # .adg in the User Library: Scale + Chord chains
    CHORDS_RACK_OLD = u'MPK249 Scala e Accordi'  # its Italian name until 13 Dec: still found

    def _mx_chords_bank_active(self):
        body = getattr(self, '_mx_kbd_global', None)
        if body is None or len(body) <= 0x18 or body[0x18] >= 4:
            return False
        bank = body[0x18]
        return bank < len(self._mx_roles) and self._mx_roles[bank] == self.ROLE_CHORDS

    def _mx_has_chords(self, devices, depth=0):
        for device in devices:
            if getattr(device, 'class_name', '') == 'MidiChord' or self.CHORDS_RACK in device.name or self.CHORDS_RACK_OLD in device.name:
                return True
            if depth < 2 and getattr(device, 'can_have_chains', False):
                for chain in device.chains:
                    if self._mx_has_chords(chain.devices, depth + 1):
                        return True
        return False

    def _mx_find_chords_rack(self):
        item = getattr(self, '_mx_chords_item', None)
        if item is not None:
            return item
        library = getattr(self.application().browser, 'user_library', None)
        queue, seen, old = [library] if library is not None else [], 0, None
        while queue and seen < 4000:
            folder = queue.pop(0)
            seen += 1
            for child in folder.children:
                if child.is_loadable and child.name.startswith(self.CHORDS_RACK):
                    self._mx_chords_item = child
                    return child
                if child.is_loadable and old is None and child.name.startswith(self.CHORDS_RACK_OLD):
                    old = child
                if child.is_folder and child.name not in self.SKIP_FOLDERS:
                    queue.append(child)
        self._mx_chords_item = old
        return old

    def _mx_chords_ensure(self):
        """Pad bank with the Chords role on a track with an instrument and no chord device:
        put the chords rack on the track (once per track)."""
        track = self.song().view.selected_track
        if track is None or not getattr(track, 'has_midi_input', False) or self._mx_drum_rack(track) is not None:
            return
        devices = [d for d in track.devices if not self._mx_is_ours(d)]
        if not any(getattr(d, 'type', None) == Live.Device.DeviceType.instrument for d in devices):
            return
        if self._mx_has_chords(devices):
            return
        tried = getattr(self, '_mx_chords_tried', None)
        if tried is None:
            tried = self._mx_chords_tried = []
        if track in tried:
            return
        tried.append(track)
        item = self._mx_find_chords_rack()
        if item is None:
            self.log_message('MPKReborn chords: %s not found in the User Library' % self.CHORDS_RACK)
            self._mx_preset_show(u'Chords rack missing', u'NoChords')
            return
        browser = self.application().browser
        try:
            browser.hotswap_target = None
        except Exception:
            pass
        self.song().view.select_device(devices[0])   # MIDI effects go in front of the instrument
        browser.load_item(item)
        self.log_message('MPKReborn chords: %s loaded on %s' % (item.name, track.name))
        self._mx_preset_show(u'Chords rack added', u'Chords')

    # --- Drum Rack: a sample into the pad you hit (like Push) ---
    def _mx_drum_pad_selected(self, track):
        rack = self._mx_drum_rack(track)
        return rack.view.selected_drum_pad if rack is not None else None

    def _mx_pad_label(self, pad):
        name = pad.name if len(pad.chains) else u'empty'
        return u'%s %s' % (self._mx_note_name(pad.note), name)

    def _mx_pad_open(self, pad):
        track = self.song().view.selected_track
        if pad is None:
            return
        browser = self.application().browser
        places = self._mx_sample_places()
        drums = getattr(browser, 'drums', None)
        if drums is not None:
            places = [drums] + places        # Live's drum hits first
        self._mx_swap_target = pad
        self._mx_nav, self._mx_nav_track = 'swap', track
        self._mx_nav_samples = True       # Drums category: Drum Hits (samples); kits are left out
        self._mx_dev_levels = [[places, 0]]
        self.log_message('MPKReborn browser: pad %s on %s' % (self._mx_pad_label(pad), track.name))
        self._mx_nav_changed()

    def _mx_new_drum_track(self):
        """An empty Drum Rack on the selected (new) track."""
        browser = self.application().browser
        for item in browser.instruments.children:
            if item.name == u'Drum Rack' and item.is_loadable:
                try:
                    browser.hotswap_target = None
                except Exception:
                    pass
                browser.load_item(item)
                self.log_message('MPKReborn: empty Drum Rack on %s' % self.song().view.selected_track.name)
                return
        self.log_message('MPKReborn: Drum Rack not found in the browser')

    def _mx_menu_main(self):
        """19 Dec (dobemad, proposals A-I): every line keeps its place on every track, so the hand
        learns where things are. A line that does nothing here reads '-' and the cursor jumps it.
        Above the first line: this track; then Live; then settings."""
        song = self.song()
        track = song.view.selected_track
        instrument = self._mx_preset_target()
        midi = getattr(track, 'has_midi_input', False)
        audio = getattr(track, 'has_audio_input', False) and not midi and track != song.master_track
        devices = [d for d in track.devices if not self._mx_is_ours(d)]
        off = lambda label: (label, 'off', None)
        items = []
        if instrument is not None:
            name = self._mx_preset_name(instrument) or instrument.name
            items.append((u'Preset: %s' % name, 'open', lambda: self._mx_swap_open(self._mx_preset_target())))
        elif midi:
            items.append((u'Load instrument', 'open', lambda: self._mx_add_open(None)))
        else:
            items.append(off(u'Preset: -'))
        pad = self._mx_drum_pad_selected(track)
        if pad is not None:
            # hit a pad, then load a sample into it
            items.append((u'Pad %s' % self._mx_pad_label(pad), 'open', lambda: self._mx_pad_open(self._mx_drum_pad_selected(self.song().view.selected_track))))
        elif midi and instrument is None:
            items.append((u'Load sample (Simpler)', 'open', lambda: self._mx_add_open('samples')))
        elif audio:
            items.append((u'Load sample (clip)', 'open', lambda: self._mx_add_open('samples')))   # into the selected clip slot
        else:
            items.append(off(u'Sample: -'))
        focus = self._mx_focus_device()
        if focus is not None:
            # the device in focus, the one the knobs drive (K8C, the panel arrows, Devices or the mouse)
            items.append((u'+Edit %s' % focus.name, 'sub', lambda: self._mx_menu_params(self._mx_focus_device())))
        else:
            items.append(off(u'Edit: -'))
        items.append((u'+Devices (%d)' % len(devices), 'sub', self._mx_menu_devices) if devices else off(u'Devices: -'))
        items.append((u'Add effect', 'open', lambda: self._mx_add_open('audio_effects')))
        items.append((u'+Track', 'sub', self._mx_menu_track_items))
        items.append(self.MENU_SEPARATOR)
        items.append((u'+Record: %s' % self._mx_bars_label(self._mx_record_bars), 'sub', self._mx_menu_record))
        items.append((u'+Quantize: %s' % dict(self._mx_quant_grids()).get(self._mx_clip_quant[0], u'?'), 'sub', self._mx_menu_quantize))
        items.append((u'+Tempo: %.1f BPM' % song.tempo, 'sub', self._mx_menu_tempo))
        metronome = song.metronome if self._mx_metronome_was is None else self._mx_metronome_was
        items.append((u'Metronome: %s' % self._mx_on_off(metronome), 'do', lambda: self._mx_fn_metronome(127)))
        items.append((u'+Groove: %d%%' % round(song.groove_amount * 100), 'sub', self._mx_menu_groove))
        items.append((u'+Scale: %s %s' % (self.NOTE_NAMES[song.root_note % 12], song.scale_name), 'sub', self._mx_menu_scale))
        items.append((u'+New track', 'sub', self._mx_menu_new_track))
        items.append(self.MENU_SEPARATOR)
        items.append((u'+Settings', 'sub', self._mx_menu_display))
        items.append((u'+Assign knobs', 'sub', self._mx_menu_knobs) if devices and TRACK_MAP else off(u'Assign knobs: -'))
        frame = self._mx_frame(track.name, items, rebuild=self._mx_menu_main)
        frame['main'] = True
        return frame

    def _mx_menu_display(self):
        """Settings: how the display shows things, faders mode, when the menu closes."""
        views = self.KNOB_VIEWS

        def secs(t):
            return u'%d s' % t if t else u'Never'

        def build():
            names = dict(views)
            styles = ((u'filled', u'Filled'), (u'line', u'Line'))
            maps = ((u'grid', u'4+4 one page'), (u'pages', u'4+4 two pages'))
            pads = ((u'roles', u'By role'), (u'track', u'Track colour'))
            pad_style = self._mx_prefs().get('pad_colours', u'roles')
            map_style = self._mx_prefs().get('map_style', u'grid')
            style = self._mx_prefs().get('curve_style', u'filled')
            items = []
            if TRACK_MAP:
                items.append((u'Faders: %s' % (u'Synth' if self._mx_faders_synth() else u'Mixer'), 'do', self._mx_toggle_faders))
            items += [
                (u'+Knob view: %s' % names[self._mx_knob_view()], 'sub', lambda: self._mx_frame(
                    u'Knob view', [(label, 'pick', (lambda v=v: self._mx_set_pref('knob_view', v))) for v, label in views],
                    index=[v for v, l in views].index(self._mx_knob_view()))),
                (u'+Curve: %s' % dict(styles).get(style, u'Filled'), 'sub', lambda: self._mx_frame(
                    u'Curve', [(label, 'pick', (lambda v=v: self._mx_set_pref('curve_style', v))) for v, label in styles],
                    index=[v for v, l in styles].index(style) if style in dict(styles) else 0)),
                (u'+Knob map: %s' % dict(maps).get(map_style, u'4+4 one page'), 'sub', lambda: self._mx_frame(
                    u'Knob map', [(label, 'pick', (lambda v=v: self._mx_set_pref('map_style', v))) for v, label in maps],
                    index=[v for v, l in maps].index(map_style) if map_style in dict(maps) else 0)),
                (u'+Pad colours: %s' % dict(pads).get(pad_style, u'By role'), 'sub', lambda: self._mx_frame(
                    u'Pad colours', [(label, 'pick', (lambda v=v: self._mx_set_pad_style(v))) for v, label in pads],
                    index=[v for v, l in pads].index(pad_style) if pad_style in dict(pads) else 0)),
                (u'+Menu closes: %s' % secs(self._mx_menu_timeout()), 'sub', lambda: self._mx_frame(
                    u'Menu closes after', [(secs(t), 'pick', (lambda t=t: self._mx_set_pref('menu_timeout', t)))
                                           for t in self.MENU_TIMEOUTS],
                    index=list(self.MENU_TIMEOUTS).index(int(self._mx_menu_timeout()))
                    if int(self._mx_menu_timeout()) in self.MENU_TIMEOUTS else 1)),
            ]
            return self._mx_frame(u'Settings', items, rebuild=build)
        return build()

    QUANT_GRIDS = (('rec_q_no_q', 'Off'), ('rec_q_quarter', '1/4'), ('rec_q_eight', '1/8'),
                   ('rec_q_eight_triplet', '1/8T'), ('rec_q_sixtenth', '1/16'),
                   ('rec_q_sixtenth_triplet', '1/16T'), ('rec_q_thirtysecond', '1/32'))
    REC_BARS = (1, 2, 4, 8, 16, 0)

    @staticmethod
    def _mx_bars_label(bars):
        return u'%d bar%s' % (bars, u'' if bars == 1 else u's') if bars else u'Free'

    def _mx_quant_grids(self):
        return [g for g in self.QUANT_GRIDS if hasattr(Live.Song.RecordingQuantization, g[0])]

    def _mx_menu_record(self):
        """How REC / Enter records: length, input quantize, click (19 Dec: quantizing a clip is its own menu)."""
        grids = self._mx_quant_grids()
        names = dict(grids)

        def set_attr(name, value):
            return lambda: setattr(self, name, value)

        def build():
            return self._mx_frame(u'Record', [
                (u'+Length: %s' % self._mx_bars_label(self._mx_record_bars), 'sub', lambda: self._mx_frame(
                    u'Length', [(self._mx_bars_label(b), 'pick', set_attr('_mx_record_bars', b)) for b in self.REC_BARS],
                    index=self.REC_BARS.index(self._mx_record_bars) if self._mx_record_bars in self.REC_BARS else 1)),
                (u'+Rec quantize: %s' % names.get(self._mx_rec_quant, '?'), 'sub', lambda: self._mx_frame(
                    u'Rec quantize', [(label, 'pick', set_attr('_mx_rec_quant', g)) for g, label in grids],
                    index=[g for g, l in grids].index(self._mx_rec_quant) if self._mx_rec_quant in names else 0)),
                (u'Click when rec: %s' % self._mx_on_off(self._mx_rec_click), 'do',
                 lambda: setattr(self, '_mx_rec_click', not self._mx_rec_click)),
            ], rebuild=build)
        return build()

    def _mx_menu_quantize(self):
        """Quantize the selected clip: grid, amount, then do it."""
        grids = [g for g in self._mx_quant_grids() if g[0] != 'rec_q_no_q']
        names = dict(grids)

        def amount_step(delta):
            g, a = self._mx_clip_quant
            self._mx_clip_quant = (g, max(0.05, min(1.0, round(a * 100 + delta * 5) / 100.0)))

        def build():
            grid, amount = self._mx_clip_quant
            return self._mx_frame(u'Quantize', [
                (u'Quantize clip now', 'do', lambda: self._mx_fn_quantize(127)),
                (u'+Grid: %s' % names.get(grid, '?'), 'sub', lambda: self._mx_frame(
                    u'Quantize grid', [(label, 'pick', (lambda g=g: setattr(self, '_mx_clip_quant', (g, self._mx_clip_quant[1]))))
                                       for g, label in grids],
                    index=[g for g, l in grids].index(self._mx_clip_quant[0]) if self._mx_clip_quant[0] in names else 0)),
                (u'+Amount: %d%%' % round(amount * 100), 'sub', lambda: {
                    'title': u'Quantize amount', 'index': 0, 'rebuild': None,
                    'value': (lambda: u'%d%%' % round(self._mx_clip_quant[1] * 100), amount_step)}),
            ], rebuild=build)
        return build()

    def _mx_menu_groove(self):
        song = self.song()

        def step(delta):
            song.groove_amount = max(0.0, min(1.3, round(song.groove_amount * 100 + delta) / 100.0))
        return {'title': u'Groove amount', 'index': 0, 'rebuild': None,
                'value': (lambda: u'%d%%' % round(song.groove_amount * 100), step)}

    def _mx_menu_new_track(self):
        song = self.song()

        def create(midi, drums=False):
            tracks = list(song.tracks)
            current = song.view.selected_track
            index = tracks.index(current) + 1 if current in tracks else len(tracks)
            (song.create_midi_track if midi else song.create_audio_track)(index)
            new = song.tracks[index]
            song.view.selected_track = new
            self._mx_menu = [self._mx_menu_main()]       # the menu follows the new track
            self._mx_menu_track = new
            if drums:
                self._mx_new_drum_track()                # empty Drum Rack: then hit a pad and load into it
                self._mx_menu = [self._mx_menu_main()]
            elif midi:
                self._mx_add_open(None)                  # like Push: straight to choosing the instrument
        return self._mx_frame(u'New track', [
            (u'MIDI track', 'open', lambda: create(True)),
            (u'Drum track', 'open', lambda: create(True, True)),
            (u'Audio track', 'open', lambda: create(False))])

    def _mx_menu_devices(self):
        track = self.song().view.selected_track
        devices = [d for d in track.devices if not self._mx_is_ours(d)]

        def build():
            return self._mx_frame(u'Devices', [(u'+' + d.name, 'sub', (lambda d=d: self._mx_menu_device(d))) for d in devices])
        return build()

    def _mx_menu_device(self, device):
        try:
            self.song().view.select_device(device)       # the knobs follow it
        except Exception:
            pass
        on = device.parameters[0] if len(device.parameters) else None

        def build():
            items = [(u'+Parameters', 'sub', lambda: self._mx_menu_params(device)),
                     (u'Presets', 'open', lambda: self._mx_swap_open(device))]
            if on is not None and on.name == 'Device On':
                items.append((u'On: %s' % self._mx_on_off(on.value), 'do',
                              lambda: setattr(on, 'value', 0.0 if on.value else 1.0)))
            items.append((u'Add effect after', 'open', lambda: (self.song().view.select_device(device), self._mx_add_open('audio_effects'))))
            items.append((u'+Delete', 'sub', lambda: self._mx_frame(u'Delete %s?' % device.name, [
                (u'No', 'pick', lambda: None),
                (u'Yes, delete', 'pick', lambda: self._mx_delete_device(device))])))
            return self._mx_frame(device.name, items, rebuild=build)
        return build()

    def _mx_menu_knobs(self):
        """Knobs A / B of this track: click a knob, choose a device, then a parameter."""
        track = self.song().view.selected_track

        def label(slot, entry):
            # yours (marked *) or what the knob drives now by default (Live's device bank)
            p = self._mx_knob_resolve(track, entry)
            if p is not None:
                return u'%s*%s' % (self.KNOB_SLOTS[slot], p.name)
            p = self._mx_knob_target(slot)
            return u'%s %s' % (self.KNOB_SLOTS[slot], p.name if p is not None else u'-')

        def pick_param(slot, entry):
            def run():
                self._mx_knob_map_set(track, slot, entry)
                if len(self._mx_menu) >= 2:
                    del self._mx_menu[-2]              # back to the knob list, not the device list
            return run

        def params_frame(slot, index, device):
            params = [p for p in device.parameters if p.is_enabled and p.name != 'Device On']
            return self._mx_frame(device.name, [(p.name, 'pick', pick_param(slot, [device.name, index, p.name])) for p in params])

        def devices_frame(slot):
            devices = self._mx_knob_devices(track)
            items = [(u'Default', 'pick', lambda: self._mx_knob_map_set(track, slot, None))]
            items += [(u'+%s' % d.name, 'sub', (lambda i=i, d=d: params_frame(slot, i, d))) for i, d in enumerate(devices)]
            return self._mx_frame(self.KNOB_SLOTS[slot], items, index=1 if devices else 0)

        def bank_frame(bank):
            def build_bank():
                data = self._mx_knob_map_get(track)
                return self._mx_frame(u'Knobs %s (*=yours)' % 'AB'[bank],
                                      [(label(i, data[i]), 'sub', (lambda i=i: devices_frame(i))) for i in range(bank * 8, bank * 8 + 8)],
                                      rebuild=build_bank)
            return build_bank()

        def build():
            data = self._mx_knob_map_get(track)
            mine = [sum(1 for e in data[b * 8:b * 8 + 8] if self._mx_knob_resolve(track, e) is not None) for b in (0, 1)]
            # 19 Dec (proposal I): the bank first, then its 8 knobs (was one list of 18 lines)
            return self._mx_frame(u'Assign knobs', [
                (u'Show knob map', 'do', lambda: self._mx_show_knob_map(self._mx_control_bank())),
                (u'+Knobs A (%d yours)' % mine[0], 'sub', lambda: bank_frame(0)),
                (u'+Knobs B (%d yours)' % mine[1], 'sub', lambda: bank_frame(1)),
            ], rebuild=build, index=1)
        return build()

    # Parameter groups (dobemad, 12 Dec): a synth's parameters by job, Oscillators / Filters / Amp /
    # Envelopes / LFOs / Global. Names that share a prefix with a number ("Osc 1 ...", "Env 2 ...")
    # form a sub-group, so an envelope named after an oscillator stays inside that oscillator.
    PARAM_GROUPS = (
        (u'Oscillators', ('osc', 'oscillator', 'vco', 'sub', 'noise', 'wave', 'wt', 'unison', 'voice', 'voices')),
        (u'Filters', ('flt', 'filter', 'filt', 'vcf', 'cutoff', 'res', 'resonance', 'hpf', 'lpf')),
        (u'Amp', ('amp', 'vca', 'volume')),
        (u'Envelopes', ('env', 'envelope', 'eg', 'adsr')),
        (u'LFOs', ('lfo',)),
    )
    # Short names that belong to a module (Operator, checked on 12 Dec): "A Coarse" and "Ae Attack" (the
    # envelope of oscillator A) go inside Osc A, "Fe ..." (filter envelope) and "Filt < Key" inside the
    # filter, "Le ..." (LFO envelope) inside the LFO, "Pe ..." (pitch envelope) under Envelopes.
    PARAM_ALIASES = {
        'filt': (u'Filter', u'Filters'), 'fe': (u'Filter', u'Filters'),
        'le': (u'LFO', u'LFOs'), 'pe': (u'Pitch Env', u'Envelopes'),
    }
    # Numbered modules with short names (Analog, checked on 12 Dec): "OSC1"/"O1" and "PEG1" (its pitch
    # envelope) inside Osc 1, "F1" and "FEG1" (its envelope) inside Filter 1, "AMP1"/"A1" and "AEG1" inside
    # Amp 1, "LFO1" inside LFO 1. Only with a number after the word.
    PARAM_NUMBERED = {
        'o': (u'Osc', u'Oscillators'), 'osc': (u'Osc', u'Oscillators'), 'oscillator': (u'Osc', u'Oscillators'),
        'peg': (u'Osc', u'Oscillators'),
        'f': (u'Filter', u'Filters'), 'flt': (u'Filter', u'Filters'), 'filter': (u'Filter', u'Filters'),
        'feg': (u'Filter', u'Filters'),
        'a': (u'Amp', u'Amp'), 'amp': (u'Amp', u'Amp'), 'aeg': (u'Amp', u'Amp'),
        'lfo': (u'LFO', u'LFOs'),
    }
    PARAM_ENV_WORDS = {'ae': u'Env', 'be': u'Env', 'ce': u'Env', 'de': u'Env', 'fe': u'Env', 'le': u'Env',
                       'feg': u'Env', 'aeg': u'Env', 'peg': u'Pitch Env'}
    PARAM_OSC_LETTERS = {'a': u'A', 'b': u'B', 'c': u'C', 'd': u'D',
                         'ae': u'A', 'be': u'B', 'ce': u'C', 'de': u'D'}   # only on devices with Osc-A..D
    PARAM_GROUP_OTHER = u'Global'
    PARAM_GROUPS_MIN = 16      # fewer parameters than this: one flat list, as before
    PARAM_PREFIX = re.compile(r'^\s*([A-Za-z]+)(?:[ -]?(\d+|[A-D]\b))?')

    def _mx_param_key(self, name, osc_letters=False):
        """('Osc 1', 'Oscillators') for 'Osc 1 Transp'; (None, group) for names with no number."""
        m = self.PARAM_PREFIX.match(name)
        if not m:
            return None, self.PARAM_GROUP_OTHER
        word, number = m.group(1), m.group(2)
        low = word.lower()
        if number and number.isalpha() and low not in ('osc', 'oscillator', 'op', 'operator'):
            number = None                # "Amp A Slope" is the amp's attack slope, not an "Amp A"
        if osc_letters and low in self.PARAM_OSC_LETTERS and not number:
            return u'Osc %s' % self.PARAM_OSC_LETTERS[low], u'Oscillators'
        if low in self.PARAM_ALIASES and not number:
            return self.PARAM_ALIASES[low]
        if number and number.isdigit() and low in self.PARAM_NUMBERED:
            name, group = self.PARAM_NUMBERED[low]
            return u'%s %s' % (name, number), group
        group = self.PARAM_GROUP_OTHER
        for title, words in self.PARAM_GROUPS:
            if word.lower() in words:
                group = title
                break
        if group == self.PARAM_GROUP_OTHER:
            return None, group
        return (u'%s %s' % (word, number) if number else word), group

    def _mx_value_bar(self, p, width):
        """Cells for a value bar, or None when a bar makes no sense.
        - a choice (quantized: Saw / Sine / Square...): no bar, the name of the choice says it all;
        - few whole steps (e.g. 0..3): a SHORT bar, one cell per step, so one click = one cell;
        - anything else: a bar 'width' cells long.
        Filled cells = full block, the rest of the bar = '_' so you see how long it is."""
        if p is None or p.is_quantized:
            return None
        span = p.max - p.min
        if span <= 0:
            return None
        whole = all(float(x) == int(x) for x in (p.min, p.max, p.value))
        if whole and 2 <= span <= width:
            length = int(span)
            filled = int(round(p.value - p.min))
        else:
            length = width
            filled = int(round(width * (p.value - p.min) / span))
        filled = max(0, min(length, filled))
        return [0x10] * filled + [ord('_')] * (length - filled)

    def _mx_choice_rows(self, p):
        """A choice parameter (Saw / Sine / Square...) as a list like the menus: previous, > current, next."""
        try:
            items = list(p.value_items)
        except Exception:
            items = []
        if not p.is_quantized or not items:
            return None
        index = max(0, min(len(items) - 1, int(round(p.value - p.min))))

        def row(i, cursor):
            if 0 <= i < len(items):
                return ([126] if cursor else [32]) + self._mx_lcd(u'%s' % items[i], 19)
            return [32] * 20
        return row(index - 1, False) + row(index, True) + row(index + 1, False)

    def _mx_param_step(self, p, delta):
        """One click of the knob: quantized = next item, otherwise 1% of the range. Some parameters are
        not marked quantized but take whole numbers only (Wavetable 'Osc 1 Transp', -24..24 st):
        if 1% does not move them, go to the next whole number."""
        old = p.value
        if p.is_quantized:
            p.value = max(p.min, min(p.max, old + delta))
            return
        span = p.max - p.min
        p.value = max(p.min, min(p.max, old + delta * span / 100.0))
        if p.value == old and span > 1:
            if old == int(old):
                whole = int(old) + (1 if delta > 0 else -1)
            else:
                whole = int(old) + (1 if delta > 0 else 0)
            p.value = max(p.min, min(p.max, float(whole)))

    def _mx_menu_params(self, device):
        """The device's parameters (as Live lists them; a plugin shows the ones in its Configure list),
        grouped by job when there are many: click one, turn to change it."""
        params = [p for p in device.parameters if p.is_enabled and p.name != 'Device On']

        def value_frame(p):
            return {'title': p.name, 'index': 0, 'rebuild': None, 'param': p,
                    'value': (lambda: u'%s' % p, lambda delta: self._mx_param_step(p, delta))}

        osc_letters = any(re.match(r'Osc-[A-D]\b', p.name) for p in params)

        def short(p, key):
            """Inside "Osc 1": "Transp", not "Osc 1 Transp"; inside Operator's "Osc A": "Env Attack" for "Ae Attack"."""
            if not key:
                return p.name
            m = self.PARAM_PREFIX.match(p.name)
            if not m or self._mx_param_key(p.name, osc_letters)[0] != key:
                return p.name
            end = m.end() if m.group(2) and key.endswith(m.group(2)) else m.end(1)   # "Amp A Slope": keep "A Slope"
            rest = p.name[end:].strip(u' -:')
            env = self.PARAM_ENV_WORDS.get(m.group(1).lower())
            if env:
                rest = u'%s %s' % (env, rest)
            return rest or p.name

        def param_list(title, chosen, key=None):
            def build():
                return self._mx_frame(title, [(u'%s: %s' % (short(p, key), p), 'sub', (lambda p=p: value_frame(p)))
                                              for p in chosen], rebuild=build)
            return build()

        pages = self._mx_device_map(device)
        if pages:
            # 18 Dec (dobemad, Diva): a device with a map is edited by the map's pages (Main, VCF,
            # Env 1...), with the map's short names; parameters on no page go under "Other".
            used = set()
            page_items = []
            for i, page in enumerate(pages):
                chosen = []
                entries = (page.get('params') or [])[:8]
                for entry, target in zip(entries, self._mx_map_page_params(device, i)):
                    if target is None or not target.is_enabled:
                        continue
                    used.add(id(target))
                    label = (entry or {}).get('name') or target.name
                    chosen.append((label, target))
                if chosen:
                    page_items.append((page.get('name') or u'Page %d' % (i + 1), chosen, i))
            # 19 Dec (dobemad, Sylenth1: "LFO 1 Rate is in a lot of menus"): the favourite pages at the
            # start of a map (Sylenth1 Main, Mod / FX; Diva Main), made only of parameters that later
            # pages have too, are left out of Edit, so each parameter sits once, under its module. The
            # knob pages keep them. Only at the start: Diva's oscillator models share parameters.
            def later(k):
                return set(id(p) for _, chosen, _i in page_items[k + 1:] for _, p in chosen)
            while len(page_items) > 1 and set(id(p) for _, p in page_items[0][1]) <= later(0):
                page_items.pop(0)
            rest = [p for p in params if id(p) not in used]

            # 19 Dec (dobemad): a page of the map opened from Edit IS the knobs' page: the knobs go there,
            # the display shows the knob map; a turned knob shows its value, then the map again.
            # Data knob / up / down = previous / next page, click or left = back to the list.
            def knob_page(k):
                self._mx_map_set_page(device, k)
                return {'title': device.name, 'items': [], 'index': 0, 'rebuild': None,
                        'page_of': device, 'shown': time.time()}
            items = [(u'+%s' % t, 'sub', (lambda i=i: knob_page(i))) for t, c, i in page_items]
            if rest:
                items.append((u'+Other (%d)' % len(rest), 'sub', (lambda: param_list(u'Other', rest))))
            if page_items:
                current = self._mx_map_page(device, pages)
                start = [n for n, (t, c, i) in enumerate(page_items) if i == current]
                frame = self._mx_frame(device.name, items, index=start[0] if start else 0)
                frame['pages'] = [i for t, c, i in page_items]     # list line -> map page, to follow the knobs
                return frame
        if len(params) < self.PARAM_GROUPS_MIN:
            return param_list(device.name, params)
        groups = {}          # group title -> list of (key, [params]) in Live's order
        for p in params:
            key, group = self._mx_param_key(p.name, osc_letters)
            keys = groups.setdefault(group, [])
            for k, chosen in keys:
                if k == key:
                    chosen.append(p)
                    break
            else:
                keys.append((key, [p]))
        for title in [t for t, _ in self.PARAM_GROUPS if t in groups]:
            if sum(len(c) for k, c in groups[title]) == 1:     # one lonely parameter: it goes to Global
                (k, c), = groups.pop(title)
                groups.setdefault(self.PARAM_GROUP_OTHER, []).append((None, c))
        titles = [t for t, _ in self.PARAM_GROUPS if t in groups]
        if self.PARAM_GROUP_OTHER in groups:
            titles.append(self.PARAM_GROUP_OTHER)
        if len(titles) < 2:
            return param_list(device.name, params)           # names say nothing about jobs (many plugins)

        def group_frame(title):
            keys = groups[title]
            if len(keys) == 1:
                key, chosen = keys[0]
                return param_list(title if key is None else key, chosen, key)

            def build():
                items = []
                for key, chosen in keys:
                    if key is None:
                        items.extend((u'%s: %s' % (p.name, p), 'sub', (lambda p=p: value_frame(p))) for p in chosen)
                    elif len(chosen) == 1:
                        p = chosen[0]
                        items.append((u'%s: %s' % (p.name, p), 'sub', (lambda p=p: value_frame(p))))
                    else:
                        items.append((u'+%s' % key, 'sub', (lambda k=key, c=chosen: param_list(k, c, k))))
                return self._mx_frame(title, items, rebuild=build)
            return build()

        return self._mx_frame(device.name, [(u'+%s' % t, 'sub', (lambda t=t: group_frame(t))) for t in titles])

    def _mx_delete_device(self, device):
        parent = device.canonical_parent
        index = list(parent.devices).index(device)
        parent.delete_device(index)
        self._mx_menu = self._mx_menu[:1]               # the device list changed: back to the main menu
        self._mx_menu_refresh()
        self._mx_disp_event = (u'Deleted (Undo in Live)', time.time())

    def _mx_menu_scale(self):
        song = self.song()

        def set_root(n):
            song.root_note = n
            song.scale_mode = True

        def set_type(name):
            song.scale_name = name
            song.scale_mode = True

        def build():
            return self._mx_frame(u'Scale', [
                (u'+Root: %s' % self.NOTE_NAMES[song.root_note % 12], 'sub', lambda: self._mx_frame(
                    u'Root', [(n, 'pick', (lambda i=i: set_root(i))) for i, n in enumerate(self.NOTE_NAMES)],
                    index=song.root_note % 12)),
                (u'+Type: %s' % song.scale_name, 'sub', lambda: self._mx_frame(
                    u'Scale type', [(n, 'pick', (lambda n=n: set_type(n))) for n in self.SCALES],
                    index=list(self.SCALES).index(song.scale_name) if song.scale_name in self.SCALES else 0)),
                (u'Scale mode: %s' % self._mx_on_off(song.scale_mode), 'do',
                 lambda: setattr(song, 'scale_mode', not song.scale_mode)),
            ], rebuild=build)
        return build()

    def _mx_menu_track_items(self):
        song = self.song()
        track = song.view.selected_track

        def build():
            items = []
            if getattr(track, 'can_be_armed', False):
                items.append((u'Arm: %s' % self._mx_on_off(track.arm), 'do', lambda: setattr(track, 'arm', not track.arm)))
            if track != song.master_track:
                items.append((u'Mute: %s' % self._mx_on_off(track.mute), 'do', lambda: setattr(track, 'mute', not track.mute)))
                items.append((u'Solo: %s' % self._mx_on_off(track.solo), 'do', lambda: setattr(track, 'solo', not track.solo)))
                items.append((u'Duplicate track', 'pick', lambda: song.duplicate_track(list(song.tracks).index(track))))
            return self._mx_frame(u'Track', items, rebuild=build)
        return build()

    def _mx_menu_tempo(self):
        song = self.song()

        def step(delta):
            song.tempo = max(20.0, min(999.0, round(song.tempo) + delta))
        return {'title': u'Tempo', 'value': (lambda: u'%.1f BPM' % song.tempo, step), 'index': 0, 'rebuild': None}

    def _mx_menu_lines(self):
        """The menu on the display: title and keys, then previous / selected / next."""
        if not self._mx_menu:
            return None
        timeout = self._mx_menu_timeout()
        if timeout and time.time() - self._mx_menu_time > timeout:
            self._mx_menu_stash()                         # right arrow after Click goes back to the same page
            self._mx_disp_event = (u'Menu closed', time.time())
            return None
        track = self.song().view.selected_track
        if track != self._mx_menu_track:
            # another track (DAW arrows, mouse): the main menu follows it, a deeper page closes
            if len(self._mx_menu) == 1 and track is not None:
                self._mx_menu = [self._mx_menu_main()]
                self._mx_menu_track = track
            else:
                self._mx_menu_stash()                     # right on that track again goes back there
                return None
        if time.time() - getattr(self, '_mx_menu_drawn', 0) > 0.5:
            self._mx_menu_drawn = time.time()
            self._mx_menu_refresh()                       # states and names may have changed (a load, a click in Live)
        frame = self._mx_menu[-1]
        back = len(self._mx_menu) > 1
        title = ([127] + self._mx_lcd(frame['title'], 19)) if back else self._mx_lcd(frame['title'], 20)
        if 'value' not in frame and frame.get('items'):
            # 19 Dec (proposal H): where you are in the list, n/N on the right of the title
            free = [k for k, item in enumerate(frame['items']) if item[1] not in ('sep', 'off')]
            pos = u'%d/%d' % (free.index(frame['index']) + 1 if frame['index'] in free else 0, len(free))
            text = frame['title']
            if frame.get('main') and time.time() - frame.get('opened', 0) < 2.0:
                text = u'Hold knob=exit'           # the first moment: how to leave from anywhere
            width = 19 - len(pos) - (1 if back else 0)
            title = ([127] if back else []) + self._mx_lcd(text, width) + [32] + self._mx_lcd(pos, len(pos))
        if frame.get('page_of') is not None:
            device = frame['page_of']
            pages = self._mx_device_map(device) or [{}]
            k = self._mx_map_page(device, pages)
            if time.time() - frame.get('shown', 0) < 1.2:
                # the page's name first, then the knob map
                return title + self._mx_lcd(u'  %d/%d %s' % (k + 1, len(pages), pages[k].get('name', u'')), 20) + \
                    [32] * 20 + self._mx_lcd(u'Turn=page Knobs=edit', 20)
            bank = self._mx_control_bank()
            return self._mx_knob_map_lines(bank if bank < 2 else 0)
        if 'value' in frame:
            get, step = frame['value']
            rows = self._mx_graph_rows(frame['param']) if frame.get('param') is not None else None
            if rows is not None:
                text = get().strip()[:9]                  # the curve moves while you turn
                return ([127] + self._mx_lcd(frame['title'], 18 - len(text)) + [32] + self._mx_lcd(text, len(text)))[:20] + rows
            param = frame.get('param')
            choices = self._mx_choice_rows(param) if param is not None else None
            if choices is not None:
                return title + choices                    # Saw / Sine / Square: a list, turn to move
            bar = self._mx_value_bar(param, 18)
            bar = [32] + bar + [32] * (19 - len(bar)) if bar is not None else self._mx_lcd(u'', 20)
            return title + self._mx_lcd(u'  ' + get(), 20) + bar + self._mx_lcd(u'Turn  Click/Left=OK', 20)
        items = frame['items']
        index = frame['index']
        names = [label for label, kind, fn in items] or [u'(empty)']

        def row(i, cursor):
            if 0 <= i < len(names):
                return ([126] if cursor else [32]) + self._mx_lcd(names[i], 19)
            return [32] * 20
        return title + row(index - 1, False) + row(index, True) + row(index + 1, False)

    def _mx_kbd_event(self, text):
        self._mx_disp_event = (text, time.time())
        self.log_message('MPKReborn keyboard: ' + text)

    def _mx_kbd_on_global(self, body):
        old, self._mx_kbd_global = self._mx_kbd_global, body
        if old is None or len(old) != len(body):
            self.log_message('MPKReborn keyboard global: %s' % binascii.hexlify(body).decode('ascii'))
            return
        changed = [i for i in range(len(body)) if old[i] != body[i]]
        if not changed:
            return
        self.log_message('MPKReborn keyboard global changed: %s' % ', '.join(
            '0x%02X %d->%d' % (i, old[i], body[i]) for i in changed))
        if (self.KBD_PC_PROGRAM in changed or self.KBD_PC_MSB in changed) and body[0x1E] in self.KBD_PC_PAGES:
            self._mx_on_program_values(body)
        if 0x01 in changed:
            self._mx_kbd_program = None   # the name comes with the next preset read
            self._mx_kbd_preset_due = True
        if 0x18 in changed and body[0x18] < 4:
            bank = body[0x18]
            role = self._mx_roles[bank] if bank < len(self._mx_roles) else -1
            name = self.ROLE_NAMES[role] if 0 <= role < len(self.ROLE_NAMES) else ''
            self._mx_kbd_event('Pad bank %s %s' % ('ABCD'[bank], name.capitalize()))
            if role == self.ROLE_CHORDS:
                self._mx_chords_ensure()
        if 0x19 in changed and body[0x19] < 3:
            self._mx_kbd_event('Knob bank %s' % 'ABC'[body[0x19]])
            self._mx_show_knob_map(body[0x19])     # what the 8 knobs of that bank do (dobemad, 12 Dec)
        for address, label in self.KBD_GLOBAL_STATES:
            if address in changed:
                self._mx_kbd_event('%s %s' % (label, 'On' if body[address] else 'Off'))

    def _mx_kbd_on_program(self, body):
        old, self._mx_kbd_program = self._mx_kbd_program, body
        name = body[0:8].decode('ascii', 'replace').strip()
        if getattr(self, '_mx_kbd_preset_due', False) or old is None:
            self._mx_kbd_preset_due = False
            preset = self._mx_kbd_global[0x01] + 1 if self._mx_kbd_global is not None else 0
            if old is not None:
                self._mx_kbd_event('Preset %d %s' % (preset, name))
                self._mx_focus_map_device(preset, name)   # the synth of that preset's map gets the knobs
            else:
                self.log_message('MPKReborn keyboard preset %d %s: %s' % (preset, name, binascii.hexlify(body).decode('ascii')))
            return
        changed = [i for i in range(len(body)) if old[i] != body[i]]
        if not changed:
            return
        self.log_message('MPKReborn keyboard preset changed: %s' % ', '.join(
            '0x%02X %d->%d' % (i, old[i], body[i]) for i in changed))
        if 0x08 in changed or 0x09 in changed:
            self._mx_kbd_event('Tempo %d BPM' % ((body[0x08] << 7) | body[0x09]))
        if 0x0D in changed and body[0x0D] < len(self.TIME_DIVISIONS):
            self._mx_kbd_event('Time Div %s' % self.TIME_DIVISIONS[body[0x0D]])
        if 0x17 in changed:
            self._mx_kbd_event('Octave %+d' % (body[0x17] - 4))       # 4 = no shift (to verify)
        if 0x1C in changed:
            self._mx_kbd_event('Transpose %+d' % (body[0x1C] - 12))   # 12 = none (to verify)

    def _mx_preset_show(self, message, screen):
        self._mx_disp_event = (message, time.time())
        self._mx_disp_browse = None
        self.log_message('MPKReborn preset: ' + message)
        self.show_message('MPKReborn: ' + message)
        self._mx_send_screen(u'MPK249TEXT\t%s' % screen)

    def disconnect(self):
        sock = getattr(self, '_mx_kbd_socket', None)
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
            self._mx_kbd_socket = None
        if DISPLAY_FULL and FIRMWARE_UNLOCK:
            self._mx_release_display()
        elif DISPLAY_FULL:
            # The keyboard keeps the last picture until it is switched off: say why it froze.
            self._mx_send_lcd(self._mx_lcd('MPKReborn', 20) + self._mx_lcd('Live closed', 20) +
                              self._mx_lcd('Switch the keyboard', 20) + self._mx_lcd('off and on to reset', 20))
        self.song().view.remove_selected_track_listener(self._mx_on_selected_track_changed)
        if TRACK_MAP:
            self.song().remove_appointed_device_listener(self._mx_on_device_changed)
            self._mx_groove_knob.remove_value_listener(self._mx_on_groove)
            self._mx_root_knob.remove_value_listener(self._mx_on_root)
            self._mx_scale_knob.remove_value_listener(self._mx_on_scale_name)
            self._mx_drum_page_knob.remove_value_listener(self._mx_on_drum_page)
            self._mx_grid_page_knob.remove_value_listener(self._mx_on_preset_knob)
            for button in self._mx_select_buttons:
                button.remove_value_listener(self._mx_on_select)
            for button in self._mx_mute_buttons:
                button.remove_value_listener(self._mx_on_mute)
            for action, button in self._mx_function_buttons.items():
                button.remove_value_listener(getattr(self, '_mx_fn_' + action))
        for pads in self._mx_bank_pads:
            for pad in pads:
                pad.remove_value_listener(self._mx_on_grid_pad)
        if self._mx_roles_socket is not None:
            self._mx_roles_socket.close()
            self._mx_roles_socket = None
        if self._mx_socket is not None:
            self._mx_socket.close()
            self._mx_socket = None
        self._record_button.remove_value_listener(self._on_record_button_pressed)
        if LOOP_TRANSPORT:
            self._mx_play_button.remove_value_listener(self._mx_on_play)
            self._mx_stop_button.remove_value_listener(self._mx_on_stop)
        if REC_FOOTSWITCH:
            self._mx_rec_footswitch.remove_value_listener(self._mx_on_rec_footswitch)
        self._mx_enter_button.remove_value_listener(self._mx_on_enter)
        self._BackButton.remove_value_listener(self._on_arrangement_view_button_pressed)
        self._FwdButton.remove_value_listener(self._on_session_view_button_pressed)
        
        # Aggiunta la disconnessione per i pulsanti di navigazione
        self._UpButton.remove_value_listener(self._move_up)
        self._DownButton.remove_value_listener(self._move_down)
        self._LeftButton.remove_value_listener(self._move_left)
        self._RightButton.remove_value_listener(self._move_right)
        self._mx_preset_buttons[0].remove_value_listener(self._mx_preset_prev)
        self._mx_preset_buttons[1].remove_value_listener(self._mx_preset_next)
        self._loop_button.remove_value_listener(self._mx_on_loop)
        self._length_button.remove_value_listener(self._mx_on_length)

        super(MPKReborn, self).disconnect()