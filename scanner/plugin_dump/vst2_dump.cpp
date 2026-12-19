// VST2 part of plugin_dump. Uses only the binary interface that VST2 hosts and plug-ins share
// (the AEffect structure and a handful of opcodes), declared here from scratch.
#include "json_out.h"

#include <cstdint>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>

#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#ifdef _WIN32
#define VSTCALL __cdecl
#else
#define VSTCALL
#endif

struct Effect;
typedef intptr_t(VSTCALL* HostCallback)(Effect*, int32_t, int32_t, intptr_t, void*, float);
typedef intptr_t(VSTCALL* Dispatcher)(Effect*, int32_t, int32_t, intptr_t, void*, float);
typedef void(VSTCALL* ProcessFn)(Effect*, float**, float**, int32_t);
typedef void(VSTCALL* SetParamFn)(Effect*, int32_t, float);
typedef float(VSTCALL* GetParamFn)(Effect*, int32_t);
typedef Effect*(VSTCALL* EntryFn)(HostCallback);

struct Effect
{
    int32_t magic;  // 'VstP'
    Dispatcher dispatcher;
    ProcessFn process;
    SetParamFn setParameter;
    GetParamFn getParameter;
    int32_t numPrograms;
    int32_t numParams;
    int32_t numInputs;
    int32_t numOutputs;
    int32_t flags;
    intptr_t reserved1;
    intptr_t reserved2;
    int32_t initialDelay;
    int32_t realQualities;
    int32_t offQualities;
    float ioRatio;
    void* object;
    void* user;
    int32_t uniqueID;
    int32_t version;
    ProcessFn processReplacing;
    void* processDoubleReplacing;
    char future[56];
};

enum
{
    opOpen = 0, opClose = 1, opGetParamLabel = 6, opGetParamName = 8, opSetSampleRate = 10,
    opSetBlockSize = 11, opGetPlugCategory = 35, opGetEffectName = 45, opGetVendorString = 47,
    opGetProductString = 48,
    hostVersion = 1, hostCurrentId = 2, hostGetSampleRate = 16, hostGetBlockSize = 17,
    hostGetVendorString = 32, hostGetProductString = 33, hostGetVendorVersion = 34,
    flagIsSynth = 1 << 8, categorySynth = 2, categoryShell = 10
};

static intptr_t VSTCALL hostCallback(Effect*, int32_t opcode, int32_t, intptr_t, void* ptr, float)
{
    switch (opcode)
    {
        case hostVersion: return 2400;
        case hostGetSampleRate: return 44100;
        case hostGetBlockSize: return 512;
        case hostGetVendorString: if (ptr) strcpy((char*)ptr, "MPK Reborn"); return 1;
        case hostGetProductString: if (ptr) strcpy((char*)ptr, "Plugin Dump"); return 1;
        case hostGetVendorVersion: return 1;
        default: return 0;
    }
}

static std::string text(Effect* e, int32_t op, int32_t index = 0)
{
    char buf[512];
    memset(buf, 0, sizeof buf);
    e->dispatcher(e, op, index, 0, buf, 0.f);
    buf[sizeof buf - 1] = 0;
    return buf;
}

int dumpVst2(const std::string& path)
{
#ifdef _WIN32
    int wlen = MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, nullptr, 0);
    std::wstring wpath(wlen, 0);
    MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, &wpath[0], wlen);
    HMODULE lib = LoadLibraryW(wpath.c_str());
    auto sym = [&](const char* n) { return lib ? (void*)GetProcAddress(lib, n) : nullptr; };
#else
    void* lib = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
    auto sym = [&](const char* n) { return lib ? dlsym(lib, n) : nullptr; };
#endif
    if (!lib)
    {
        std::cout << "{\"format\": \"vst2\", \"error\": \"cannot load the library\"}\n";
        return 2;
    }
    EntryFn entry = (EntryFn)sym("VSTPluginMain");
    if (!entry) entry = (EntryFn)sym("main");
    if (!entry)
    {
        std::cout << "{\"format\": \"vst2\", \"error\": \"not a VST2 plug-in\"}\n";
        return 3;
    }
    Effect* e = entry(hostCallback);
    if (!e || e->magic != 0x56737450)
    {
        std::cout << "{\"format\": \"vst2\", \"error\": \"the plug-in did not start\"}\n";
        return 4;
    }
    e->dispatcher(e, opOpen, 0, 0, nullptr, 0.f);
    e->dispatcher(e, opSetSampleRate, 0, 0, nullptr, 44100.f);
    e->dispatcher(e, opSetBlockSize, 0, 512, nullptr, 0.f);
    intptr_t cat = e->dispatcher(e, opGetPlugCategory, 0, 0, nullptr, 0.f);
    bool synth = (e->flags & flagIsSynth) || cat == categorySynth;
    std::ostringstream out;
    std::string name = text(e, opGetEffectName);
    if (name.empty()) name = text(e, opGetProductString);
    out << "{\"format\": \"vst2\", \"plugins\": [\n {\"name\": " << jsonString(name)
        << ", \"vendor\": " << jsonString(text(e, opGetVendorString))
        << ", \"category\": " << jsonString(synth ? "instr" : (cat == categoryShell ? "shell" : "audiofx"))
        << ", \"uniqueId\": " << e->uniqueID << ", \"params\": [";
    for (int32_t i = 0; i < e->numParams; ++i)
    {
        if (i) out << ",";
        out << "\n  {\"index\": " << i << ", \"id\": " << i << ", \"title\": " << jsonString(text(e, opGetParamName, i))
            << ", \"label\": " << jsonString(text(e, opGetParamLabel, i)) << "}";
    }
    out << "]}]}\n";
    std::cout << out.str();
    e->dispatcher(e, opClose, 0, 0, nullptr, 0.f);
    return 0;
}
