// plugin_dump <plugin path>
//
// Loads one plug-in (a .vst3 bundle/file, or a VST2 .dll), creates every instrument or effect
// class it holds and prints its parameters as JSON on stdout:
//   {"format": "vst3", "plugins": [{"name", "vendor", "category", "subCategories", "uid",
//     "uidInts": [4 x uint32], "params": [{"index", "id", "title", "shortTitle", "flags",
//     "stepCount"}]}]}
// The plug-in's editor is never opened and no audio is processed. One plug-in per process,
// so a plug-in that crashes or hangs only stops its own run (the scanner uses a timeout).
#include "json_out.h"

#include "public.sdk/source/vst/hosting/hostclasses.h"
#include "public.sdk/source/vst/hosting/module.h"
#include "public.sdk/source/vst/hosting/plugprovider.h"
#include "public.sdk/source/vst/utility/stringconvert.h"
#include "pluginterfaces/base/funknown.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"

#include <cstdint>
#include <iostream>
#include <sstream>

using namespace Steinberg;
using namespace Steinberg::Vst;

static std::string u16(const String128 s)
{
    return VST3::StringConvert::convert(s);
}

// Ableton writes VST3 ids in Default.appc as the class id's four 32-bit words in hex:
// "d39d5b69-d6af-42fa-1234-567844695661" for words D39D5B69 D6AF42FA 12345678 44695661.
static std::string liveUid(const uint32 w[4])
{
    char b[40];
    snprintf(b, sizeof b, "%08x-%04x-%04x-%04x-%04x%08x", (unsigned)w[0], (unsigned)(w[1] >> 16),
             (unsigned)(w[1] & 0xffff), (unsigned)(w[2] >> 16), (unsigned)(w[2] & 0xffff), (unsigned)w[3]);
    return b;
}

static int dumpVst3(const std::string& path)
{
    std::string error;
    auto module = VST3::Hosting::Module::create(path, error);
    if (!module)
    {
        std::cout << "{\"format\": \"vst3\", \"error\": " << jsonString("cannot load: " + error) << "}\n";
        return 2;
    }
    HostApplication host;
    PluginContextFactory::instance().setPluginContext(&host);
    auto factory = module->getFactory();
    std::ostringstream out;
    out << "{\"format\": \"vst3\", \"factoryVendor\": " << jsonString(factory.info().vendor())
        << ", \"plugins\": [";
    bool first = true;
    for (auto& info : factory.classInfos())
    {
        if (info.category() != kVstAudioEffectClass)
            continue;
        if (!first) out << ",";
        first = false;
        FUID fuid = FUID::fromTUID(info.ID().data());
        uint32 w[4];
        fuid.to4Int(w[0], w[1], w[2], w[3]);
        out << "\n {\"name\": " << jsonString(info.name()) << ", \"vendor\": " << jsonString(info.vendor())
            << ", \"category\": " << jsonString(info.category())
            << ", \"subCategories\": " << jsonString(info.subCategoriesString())
            << ", \"uid\": " << jsonString(liveUid(w)) << ", \"uidInts\": [" << w[0] << ", " << w[1]
            << ", " << w[2] << ", " << w[3] << "]";
        auto provider = owned(new PlugProvider(factory, info, true));
        if (!provider->initialize())
        {
            out << ", \"error\": \"cannot create the plug-in\", \"params\": []}";
            continue;
        }
        IPtr<IEditController> controller = provider->getControllerPtr();
        out << ", \"params\": [";
        if (controller)
        {
            int32 n = controller->getParameterCount();
            for (int32 i = 0; i < n; ++i)
            {
                ParameterInfo p {};
                if (controller->getParameterInfo(i, p) != kResultOk)
                    continue;
                if (i) out << ",";
                out << "\n  {\"index\": " << i << ", \"id\": " << p.id << ", \"title\": " << jsonString(u16(p.title))
                    << ", \"shortTitle\": " << jsonString(u16(p.shortTitle)) << ", \"flags\": " << p.flags
                    << ", \"stepCount\": " << p.stepCount << "}";
            }
        }
        out << "]}";
        provider.reset();
    }
    out << "]}\n";
    std::cout << out.str();
    PluginContextFactory::instance().setPluginContext(nullptr);
    return 0;
}

int main(int argc, char* argv[])
{
    if (argc < 2)
    {
        std::cerr << "usage: plugin_dump <plugin.vst3 | plugin.dll>\n";
        return 1;
    }
    std::string path = argv[1];
    std::string lower = path;
    for (auto& c : lower) c = (char)tolower((unsigned char)c);
    bool vst3 = lower.size() >= 5 && lower.compare(lower.size() - 5, 5, ".vst3") == 0;
    return vst3 ? dumpVst3(path) : dumpVst2(path);
}
