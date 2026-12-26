/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The objects of the driver and their properties, as one table: the plug-in, one device, one
 * input and one output stream. Every answer to Core Audio about what exists, how large it is
 * and what it holds comes from the row of the property, so the answers cannot disagree.
 */
#include "driver.h"

#define GET(name) static UInt32 name(const atsb_query *q, void *out)
#define CONSTANT(name, type, value) \
    GET(name)                       \
    {                               \
        (void)q;                    \
        *(type *)out = (value);     \
        return sizeof(type);        \
    }

static bool is_input(const atsb_query *q)
{
    return q->object == ATSB_STREAM_IN || (q->object == ATSB_DEVICE && q->address->mScope == kAudioObjectPropertyScopeInput);
}

static UInt32 rate(void)
{
    return atomic_load(&atsb.rate);
}

static UInt32 channels(bool input)
{
    return atomic_load(input ? &atsb.channels_in : &atsb.channels_out);
}

static AudioClassID class_of(AudioObjectID object)
{
    return object == ATSB_DEVICE ? kAudioDeviceClassID : kAudioStreamClassID;
}

/* A list of objects, cut down to the classes that the qualifier names, if it names any. */
static UInt32 objects(const atsb_query *q, void *out, const AudioObjectID *list, UInt32 count)
{
    const AudioClassID *wanted = q->qualifier;
    UInt32 classes = wanted ? q->qualifier_bytes / sizeof(AudioClassID) : 0, n = 0;
    for (UInt32 i = 0; i < count; i++) {
        bool take = classes == 0;
        for (UInt32 c = 0; c < classes; c++)
            take = take || wanted[c] == class_of(list[i]) || wanted[c] == kAudioObjectClassID;
        if (take)
            ((AudioObjectID *)out)[n++] = list[i];
    }
    return n * sizeof(AudioObjectID);
}

/* Any object */
CONSTANT(base_class, AudioClassID, kAudioObjectClassID)
CONSTANT(maker, CFStringRef, CFSTR(ATSB_MAKER))
GET(nothing)
{
    (void)q, (void)out;
    return 0;
}

/* The plug-in */
CONSTANT(plugin_class, AudioClassID, kAudioPlugInClassID)
CONSTANT(plugin_owner, AudioObjectID, kAudioObjectUnknown)
CONSTANT(no_box, AudioObjectID, kAudioObjectUnknown)
CONSTANT(resource_bundle, CFStringRef, CFSTR(""))
GET(devices)
{
    return objects(q, out, (AudioObjectID[]){ATSB_DEVICE}, 1);
}
GET(device_of_uid)
{
    CFStringRef uid = q->qualifier && q->qualifier_bytes == sizeof(CFStringRef) ? *(const CFStringRef *)q->qualifier : NULL;
    bool ours = uid && CFStringCompare(uid, CFSTR(ATSB_DEVICE_UID), 0) == kCFCompareEqualTo;
    *(AudioObjectID *)out = ours ? ATSB_DEVICE : kAudioObjectUnknown;
    return sizeof(AudioObjectID);
}

/* The device */
CONSTANT(device_class, AudioClassID, kAudioDeviceClassID)
CONSTANT(device_owner, AudioObjectID, kAudioObjectPlugInObject)
CONSTANT(device_name, CFStringRef, CFSTR(ATSB_DEVICE_NAME))
CONSTANT(device_uid, CFStringRef, CFSTR(ATSB_DEVICE_UID))
CONSTANT(model_uid, CFStringRef, CFSTR(ATSB_MODEL_UID))
CONSTANT(transport, UInt32, kAudioDeviceTransportTypeVirtual)
CONSTANT(clock_domain, UInt32, 0)
CONSTANT(yes, UInt32, 1)
CONSTANT(no, UInt32, 0)
CONSTANT(is_running, UInt32, atomic_load(&atsb.starts) > 0)
CONSTANT(latency, UInt32, ATSB_LATENCY_FRAMES)
CONSTANT(safety_offset, UInt32, is_input(q) ? ATSB_IN_SAFETY(rate()) : ATSB_OUT_SAFETY(rate()))
CONSTANT(nominal_rate, Float64, rate())
CONSTANT(zero_period, UInt32, ATSB_ZERO_PERIOD)
CONSTANT(clock_algorithm, UInt32, kAudioDeviceClockAlgorithmRaw)
GET(related_devices)
{
    (void)q;
    *(AudioObjectID *)out = ATSB_DEVICE;
    return sizeof(AudioObjectID);
}
GET(streams)
{
    AudioObjectPropertyScope scope = q->address->mScope;
    if (scope == kAudioObjectPropertyScopeInput)
        return objects(q, out, (AudioObjectID[]){ATSB_STREAM_IN}, 1);
    if (scope == kAudioObjectPropertyScopeOutput)
        return objects(q, out, (AudioObjectID[]){ATSB_STREAM_OUT}, 1);
    return objects(q, out, (AudioObjectID[]){ATSB_STREAM_IN, ATSB_STREAM_OUT}, 2);
}
GET(available_rates)
{
    (void)q;
    AudioValueRange *r = out;
    r[0] = (AudioValueRange){48000, 48000};
    r[1] = (AudioValueRange){96000, 96000};
    return 2 * sizeof *r;
}
GET(stereo_pair)
{
    ((UInt32 *)out)[0] = 1;
    ((UInt32 *)out)[1] = channels(is_input(q)) > 1 ? 2 : 1;
    return 2 * sizeof(UInt32);
}
/* Left and right, then channels with a number only: a program that plays stereo uses the first
 * two, and nothing takes four channels for a surround set. */
GET(channel_layout)
{
    _Static_assert(offsetof(AudioChannelLayout, mChannelDescriptions) + ATSB_MAX_CHANNELS * sizeof(AudioChannelDescription) <= ATSB_VALUE_BYTES, "room for the longest layout");
    AudioChannelLayout *layout = out;
    UInt32 n = channels(is_input(q)), bytes = (UInt32)offsetof(AudioChannelLayout, mChannelDescriptions) + n * sizeof(AudioChannelDescription);
    memset(layout, 0, bytes);
    layout->mChannelLayoutTag = kAudioChannelLayoutTag_UseChannelDescriptions;
    layout->mNumberChannelDescriptions = n;
    for (UInt32 c = 0; c < n; c++)
        layout->mChannelDescriptions[c].mChannelLabel =
            c == 0 ? kAudioChannelLabel_Left : c == 1 ? kAudioChannelLabel_Right : (kAudioChannelLabel_Discrete_0 | c);
    return bytes;
}

/* A stream */
CONSTANT(stream_class, AudioClassID, kAudioStreamClassID)
CONSTANT(stream_owner, AudioObjectID, ATSB_DEVICE)
CONSTANT(direction, UInt32, is_input(q))
CONSTANT(terminal, UInt32, kAudioStreamTerminalTypeDigitalAudioInterface)

static AudioStreamBasicDescription format_at(UInt32 hz, bool input)
{
    UInt32 n = channels(input);
    return (AudioStreamBasicDescription){
        .mSampleRate = hz,
        .mFormatID = kAudioFormatLinearPCM,
        .mFormatFlags = kAudioFormatFlagIsFloat | kAudioFormatFlagsNativeEndian | kAudioFormatFlagIsPacked,
        .mBytesPerPacket = 4 * n,
        .mFramesPerPacket = 1,
        .mBytesPerFrame = 4 * n,
        .mChannelsPerFrame = n,
        .mBitsPerChannel = 32,
    };
}
CONSTANT(format, AudioStreamBasicDescription, format_at(rate(), is_input(q)))
GET(available_formats)
{
    AudioStreamRangedDescription *d = out;
    d[0] = (AudioStreamRangedDescription){format_at(48000, is_input(q)), {48000, 48000}};
    d[1] = (AudioStreamRangedDescription){format_at(96000, is_input(q)), {96000, 96000}};
    return 2 * sizeof *d;
}

enum { PLUGIN = kAudioObjectPlugInObject, DEVICE = ATSB_DEVICE, STREAM = ATSB_STREAM_IN, ID = sizeof(AudioObjectID), CF = 1, SET = 1 };

static const atsb_property table[] = {
    {PLUGIN, kAudioObjectPropertyBaseClass, base_class, 0, 0, 0},
    {PLUGIN, kAudioObjectPropertyClass, plugin_class, 0, 0, 0},
    {PLUGIN, kAudioObjectPropertyOwner, plugin_owner, 0, 0, 0},
    {PLUGIN, kAudioObjectPropertyManufacturer, maker, 0, CF, 0},
    {PLUGIN, kAudioObjectPropertyOwnedObjects, devices, ID, 0, 0},
    {PLUGIN, kAudioPlugInPropertyBoxList, nothing, ID, 0, 0},
    {PLUGIN, kAudioPlugInPropertyTranslateUIDToBox, no_box, 0, 0, 0},
    {PLUGIN, kAudioPlugInPropertyDeviceList, devices, ID, 0, 0},
    {PLUGIN, kAudioPlugInPropertyTranslateUIDToDevice, device_of_uid, 0, 0, 0},
    {PLUGIN, kAudioPlugInPropertyResourceBundle, resource_bundle, 0, CF, 0},

    {DEVICE, kAudioObjectPropertyBaseClass, base_class, 0, 0, 0},
    {DEVICE, kAudioObjectPropertyClass, device_class, 0, 0, 0},
    {DEVICE, kAudioObjectPropertyOwner, device_owner, 0, 0, 0},
    {DEVICE, kAudioObjectPropertyName, device_name, 0, CF, 0},
    {DEVICE, kAudioObjectPropertyManufacturer, maker, 0, CF, 0},
    {DEVICE, kAudioObjectPropertyOwnedObjects, streams, ID, 0, 0},
    {DEVICE, kAudioDevicePropertyDeviceUID, device_uid, 0, CF, 0},
    {DEVICE, kAudioDevicePropertyModelUID, model_uid, 0, CF, 0},
    {DEVICE, kAudioDevicePropertyTransportType, transport, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyRelatedDevices, related_devices, ID, 0, 0},
    {DEVICE, kAudioDevicePropertyClockDomain, clock_domain, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyDeviceIsAlive, yes, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyDeviceIsRunning, is_running, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyDeviceCanBeDefaultDevice, yes, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyDeviceCanBeDefaultSystemDevice, yes, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyLatency, latency, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyStreams, streams, ID, 0, 0},
    {DEVICE, kAudioObjectPropertyControlList, nothing, ID, 0, 0}, /* no volume: levels belong to the programs */
    {DEVICE, kAudioDevicePropertySafetyOffset, safety_offset, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyNominalSampleRate, nominal_rate, 0, 0, SET},
    {DEVICE, kAudioDevicePropertyAvailableNominalSampleRates, available_rates, sizeof(AudioValueRange), 0, 0},
    {DEVICE, kAudioDevicePropertyIsHidden, no, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyPreferredChannelsForStereo, stereo_pair, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyPreferredChannelLayout, channel_layout, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyZeroTimeStampPeriod, zero_period, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyClockAlgorithm, clock_algorithm, 0, 0, 0},
    {DEVICE, kAudioDevicePropertyClockIsStable, yes, 0, 0, 0},

    {STREAM, kAudioObjectPropertyBaseClass, base_class, 0, 0, 0},
    {STREAM, kAudioObjectPropertyClass, stream_class, 0, 0, 0},
    {STREAM, kAudioObjectPropertyOwner, stream_owner, 0, 0, 0},
    {STREAM, kAudioObjectPropertyOwnedObjects, nothing, ID, 0, 0},
    {STREAM, kAudioStreamPropertyIsActive, yes, 0, 0, 0},
    {STREAM, kAudioStreamPropertyDirection, direction, 0, 0, 0},
    {STREAM, kAudioStreamPropertyTerminalType, terminal, 0, 0, 0},
    {STREAM, kAudioStreamPropertyStartingChannel, yes, 0, 0, 0},
    {STREAM, kAudioStreamPropertyLatency, latency, 0, 0, 0},
    {STREAM, kAudioStreamPropertyVirtualFormat, format, 0, 0, SET},
    {STREAM, kAudioStreamPropertyPhysicalFormat, format, 0, 0, SET},
    {STREAM, kAudioStreamPropertyAvailableVirtualFormats, available_formats, sizeof(AudioStreamRangedDescription), 0, 0},
    {STREAM, kAudioStreamPropertyAvailablePhysicalFormats, available_formats, sizeof(AudioStreamRangedDescription), 0, 0},
};

const atsb_property *atsb_property_find(AudioObjectID object, const AudioObjectPropertyAddress *address, OSStatus *error)
{
    AudioObjectID kind = object == ATSB_STREAM_OUT ? STREAM : object;
    *error = kAudioHardwareBadObjectError;
    if (kind != PLUGIN && kind != DEVICE && kind != STREAM)
        return NULL;
    for (size_t i = 0; i < sizeof table / sizeof table[0]; i++)
        if (table[i].object == kind && table[i].selector == address->mSelector)
            return &table[i];
    *error = kAudioHardwareUnknownPropertyError;
    return NULL;
}

OSStatus atsb_property_set(const atsb_property *p, AudioObjectID object, UInt32 bytes, const void *data)
{
    if (p->selector == kAudioDevicePropertyNominalSampleRate)
        return bytes == sizeof(Float64) ? atsb_set_rate(*(const Float64 *)data) : kAudioHardwareBadPropertySizeError;
    /* The format of a stream: only its rate can be another one. The service sets the channels. */
    if (bytes != sizeof(AudioStreamBasicDescription))
        return kAudioHardwareBadPropertySizeError;
    const AudioStreamBasicDescription *wanted = data;
    AudioStreamBasicDescription ours = format_at((UInt32)wanted->mSampleRate, object == ATSB_STREAM_IN);
    ours.mSampleRate = wanted->mSampleRate;
    if (memcmp(wanted, &ours, sizeof ours) != 0)
        return kAudioDeviceUnsupportedFormatError;
    return atsb_set_rate(wanted->mSampleRate);
}
