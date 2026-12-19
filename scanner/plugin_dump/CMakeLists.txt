# plugin_dump: loads one VST3 or VST2 plug-in and prints its parameters as JSON.
# Used by mpk_synth_scan.py. Built on Windows by .github/workflows/scanner.yml.
cmake_minimum_required(VERSION 3.21)
project(plugin_dump CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(MSVC)
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()

include(FetchContent)
# Steinberg VST3 SDK (MIT licence since 3.8.0)
set(SMTG_ENABLE_VST3_PLUGIN_EXAMPLES OFF CACHE BOOL "" FORCE)
set(SMTG_ENABLE_VST3_HOSTING_EXAMPLES OFF CACHE BOOL "" FORCE)
set(SMTG_ENABLE_VSTGUI_SUPPORT OFF CACHE BOOL "" FORCE)
set(SMTG_RUN_VST_VALIDATOR OFF CACHE BOOL "" FORCE)
set(SMTG_CREATE_PLUGIN_LINK OFF CACHE BOOL "" FORCE)
FetchContent_Declare(vst3sdk
    GIT_REPOSITORY https://github.com/steinbergmedia/vst3sdk.git
    GIT_TAG v3.8.1_build_84
    GIT_SHALLOW TRUE
    GIT_SUBMODULES base cmake pluginterfaces public.sdk
)
FetchContent_MakeAvailable(vst3sdk)
set(SDK ${vst3sdk_SOURCE_DIR})
if(MSVC)
    # static C++ runtime everywhere, so plugin_dump.exe needs no Visual C++ redistributable
    set_property(TARGET sdk_hosting sdk_common base pluginterfaces
                 PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()

if(WIN32)
    set(MODULE_SRC ${SDK}/public.sdk/source/vst/hosting/module_win32.cpp)
elseif(APPLE)
    set(MODULE_SRC ${SDK}/public.sdk/source/vst/hosting/module_mac.mm)
else()
    set(MODULE_SRC ${SDK}/public.sdk/source/vst/hosting/module_linux.cpp)
endif()

add_executable(plugin_dump
    plugin_dump.cpp
    vst2_dump.cpp
    ${SDK}/public.sdk/source/vst/hosting/plugprovider.cpp
    ${MODULE_SRC}
)
target_link_libraries(plugin_dump PRIVATE sdk_hosting sdk_common base pluginterfaces)
if(NOT WIN32 AND NOT APPLE)
    target_link_libraries(plugin_dump PRIVATE dl stdc++fs)
endif()
