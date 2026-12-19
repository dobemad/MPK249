# MPK249 Layouts: VST3 / AU / Standalone plugin that puts layouts on an Akai MPK249 from the DAW.
# Build:  cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build --config Release
cmake_minimum_required(VERSION 3.22)
project(MPK249Layouts VERSION 0.1.0)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "")

include(FetchContent)
if(DEFINED JUCE_DIR)
    add_subdirectory(${JUCE_DIR} juce)
else()
    FetchContent_Declare(juce GIT_REPOSITORY https://github.com/juce-framework/JUCE.git GIT_TAG 8.0.4 GIT_SHALLOW ON)
    FetchContent_MakeAvailable(juce)
endif()

# Core protocol + its test: no JUCE needed.
add_library(mpk_core STATIC Source/MpkCore.cpp)
target_include_directories(mpk_core PUBLIC Source)
set_target_properties(mpk_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
add_executable(mpk_core_test tests/core_test.cpp)
target_link_libraries(mpk_core_test PRIVATE mpk_core)
enable_testing()
add_test(NAME core COMMAND mpk_core_test ${CMAKE_CURRENT_SOURCE_DIR}/..)

set(FORMATS VST3 Standalone)
if(APPLE)
    list(APPEND FORMATS AU)
endif()

juce_add_plugin(MPK249Layouts
    COMPANY_NAME "dobemad"
    PRODUCT_NAME "MPK249 Layouts"
    PLUGIN_MANUFACTURER_CODE Dbmd
    PLUGIN_CODE Mk49
    FORMATS ${FORMATS}
    IS_SYNTH TRUE                       # an instrument slot: every DAW feeds it MIDI (Ableton has no VST3 MIDI effects)
    NEEDS_MIDI_INPUT TRUE
    NEEDS_MIDI_OUTPUT FALSE
    IS_MIDI_EFFECT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS FALSE
    COPY_PLUGIN_AFTER_BUILD FALSE
    VST3_CATEGORIES Instrument Tools
    AU_MAIN_TYPE kAudioUnitType_MusicDevice
    BUNDLE_ID com.dobemad.mpk249layouts)

# The same plugin as an audio effect: goes after the synth on the track (no rack needed) and
# passes the audio through. No MIDI input, so no Program Change / CC layout selection.
set(FX_FORMATS VST3)
if(APPLE)
    list(APPEND FX_FORMATS AU)
endif()
juce_add_plugin(MPK249LayoutsFX
    COMPANY_NAME "dobemad"
    PRODUCT_NAME "MPK249 Layouts FX"
    PLUGIN_MANUFACTURER_CODE Dbmd
    PLUGIN_CODE Mk4F
    FORMATS ${FX_FORMATS}
    IS_SYNTH FALSE
    NEEDS_MIDI_INPUT FALSE
    NEEDS_MIDI_OUTPUT FALSE
    IS_MIDI_EFFECT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS FALSE
    COPY_PLUGIN_AFTER_BUILD FALSE
    VST3_CATEGORIES Fx Tools
    AU_MAIN_TYPE kAudioUnitType_Effect
    BUNDLE_ID com.dobemad.mpk249layoutsfx)

# Templates for "New layout" in the editor (BinaryData::Ableton_MPKReborn_syx ...).
juce_add_binary_data(MPKTemplates SOURCES templates/Ableton_MPKReborn.syx templates/Generic.syx)
set_target_properties(MPKTemplates PROPERTIES POSITION_INDEPENDENT_CODE ON)
# The MPKReborn Remote Script for Ableton Live, copied by the "Install / update the script..." button.
juce_add_binary_data(MPKAbletonScript HEADER_NAME AbletonScript.h NAMESPACE AbletonScript
    SOURCES ../ableton/MPKReborn/__init__.py ../ableton/MPKReborn/MPKReborn.py)
set_target_properties(MPKAbletonScript PROPERTIES POSITION_INDEPENDENT_CODE ON)
juce_add_binary_data(MPKAbletonPort4 HEADER_NAME AbletonPort4.h NAMESPACE AbletonPort4
    SOURCES ../ableton/MPKReborn_Port4/__init__.py ../ableton/MPKReborn_Port4/MPKReborn_Port4.py)
set_target_properties(MPKAbletonPort4 PROPERTIES POSITION_INDEPENDENT_CODE ON)
foreach(target MPK249Layouts MPK249LayoutsFX)
    target_sources(${target} PRIVATE Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/LayoutSender.cpp
                   Source/PresetEditor.cpp Source/KnobsView.cpp Source/MapEditor.cpp Source/FirmwarePatch.cpp)
    target_compile_definitions(${target} PUBLIC
        JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0 JUCE_DISPLAY_SPLASH_SCREEN=0
        # Without this JUCE adds 2048 hidden MIDI CC parameters to the VST3, and Live then
        # stops showing the plugin parameters ("Send now" included) to Remote Scripts.
        JUCE_VST3_EMULATE_MIDI_CC_WITH_PARAMETERS=0)
    target_link_libraries(${target}
        PRIVATE mpk_core MPKTemplates MPKAbletonScript MPKAbletonPort4 juce::juce_audio_utils juce::juce_cryptography
        PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags juce::juce_recommended_warning_flags)
endforeach()
target_compile_definitions(MPK249LayoutsFX PRIVATE MPK_EFFECT=1)

# Command-line check of the firmware patch (needs the Akai file, so it is not part of the CI tests):
# cmake -DMPK_FW_PATCH_TOOL=ON, then fw_patch <Akai .upd> <patched .upd>
option(MPK_FW_PATCH_TOOL "Build the fw_patch command-line tool" OFF)
if(MPK_FW_PATCH_TOOL)
    juce_add_console_app(fw_patch PRODUCT_NAME "fw_patch")
    target_sources(fw_patch PRIVATE Source/FirmwarePatch.cpp Source/FirmwarePatchTool.cpp)
    target_compile_definitions(fw_patch PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0)
    target_link_libraries(fw_patch PRIVATE juce::juce_core juce::juce_cryptography juce::juce_recommended_config_flags)
endif()

# Build stamp shown in the editor and in the log, so you can tell which build is installed.
string(TIMESTAMP MPK_BUILD_DATE "%Y-%m-%d %H:%M" UTC)
string(TIMESTAMP MPK_BUILD_ISO "%Y-%m-%dT%H:%M:%SZ" UTC)   # the scripts inside are at most this old
if(DEFINED ENV{MPK_SOURCE_SHA} AND NOT "$ENV{MPK_SOURCE_SHA}" STREQUAL "")
    string(SUBSTRING "$ENV{MPK_SOURCE_SHA}" 0 7 MPK_GIT_SHA)   # CI: the branch's commit, not the PR merge commit
else()
    execute_process(COMMAND git rev-parse --short=7 HEAD WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
                    OUTPUT_VARIABLE MPK_GIT_SHA OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
endif()
if(NOT MPK_GIT_SHA)
    set(MPK_GIT_SHA "local")
endif()
foreach(target MPK249Layouts MPK249LayoutsFX)
    target_compile_definitions(${target} PRIVATE MPK_BUILD="${MPK_BUILD_DATE} UTC ${MPK_GIT_SHA}"
                                                 MPK_BUILD_ISO="${MPK_BUILD_ISO}")
endforeach()
