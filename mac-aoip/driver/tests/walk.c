/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * Walks every object and property of the driver the way Core Audio does: from the plug-in down
 * through the owned objects, asking each property with HasProperty, IsPropertySettable,
 * GetPropertyDataSize and GetPropertyData, which must agree; and asks wrongly (short buffers,
 * unknown selectors and objects), which must give errors, not crashes.
 */
#include <CoreAudio/CoreAudio.h>
#include <string.h>

#include "host.h"

#define S(s) kAudio##s
static const AudioObjectPropertySelector plugin_has[] = {
    S(ObjectPropertyBaseClass), S(ObjectPropertyClass), S(ObjectPropertyOwner), S(ObjectPropertyManufacturer),
    S(ObjectPropertyOwnedObjects), S(PlugInPropertyBoxList), S(PlugInPropertyTranslateUIDToBox), S(PlugInPropertyDeviceList),
    S(PlugInPropertyTranslateUIDToDevice), S(PlugInPropertyResourceBundle), 0};
static const AudioObjectPropertySelector device_has[] = {
    S(ObjectPropertyBaseClass), S(ObjectPropertyClass), S(ObjectPropertyOwner), S(ObjectPropertyName),
    S(ObjectPropertyManufacturer), S(ObjectPropertyOwnedObjects), S(DevicePropertyDeviceUID), S(DevicePropertyModelUID),
    S(DevicePropertyTransportType), S(DevicePropertyRelatedDevices), S(DevicePropertyClockDomain),
    S(DevicePropertyDeviceIsAlive), S(DevicePropertyDeviceIsRunning), S(DevicePropertyDeviceCanBeDefaultDevice),
    S(DevicePropertyDeviceCanBeDefaultSystemDevice), S(DevicePropertyLatency), S(DevicePropertyStreams),
    S(ObjectPropertyControlList), S(DevicePropertySafetyOffset), S(DevicePropertyNominalSampleRate),
    S(DevicePropertyAvailableNominalSampleRates), S(DevicePropertyIsHidden), S(DevicePropertyPreferredChannelsForStereo),
    S(DevicePropertyPreferredChannelLayout), S(DevicePropertyZeroTimeStampPeriod), S(DevicePropertyClockAlgorithm),
    S(DevicePropertyClockIsStable), 0};
static const AudioObjectPropertySelector stream_has[] = {
    S(ObjectPropertyBaseClass), S(ObjectPropertyClass), S(ObjectPropertyOwner), S(ObjectPropertyOwnedObjects),
    S(StreamPropertyIsActive), S(StreamPropertyDirection), S(StreamPropertyTerminalType), S(StreamPropertyStartingChannel),
    S(StreamPropertyLatency), S(StreamPropertyVirtualFormat), S(StreamPropertyPhysicalFormat),
    S(StreamPropertyAvailableVirtualFormats), S(StreamPropertyAvailablePhysicalFormats), 0};
/* Asked by Core Audio and by programs, and not there: no volume, no mute, no names of channels, no icon. */
static const AudioObjectPropertySelector absent[14] = {
    S(ObjectPropertyElementName), S(DevicePropertyIcon), S(DevicePropertyConfigurationApplication), S(DevicePropertyJackIsConnected),
    S(DevicePropertyVolumeScalar), S(DevicePropertyMute), S(DevicePropertyDataSource), S(DevicePropertyBufferFrameSize),
    S(ObjectPropertyIdentify), S(ObjectPropertySerialNumber), S(ObjectPropertyCustomPropertyInfoList), 'xxxx', 0, 0xFFFFFFFF};
#undef S

static bool is_list(AudioObjectPropertySelector s)
{
    return s == kAudioObjectPropertyOwnedObjects || s == kAudioPlugInPropertyBoxList || s == kAudioPlugInPropertyDeviceList ||
           s == kAudioDevicePropertyRelatedDevices || s == kAudioDevicePropertyStreams || s == kAudioObjectPropertyControlList ||
           s == kAudioDevicePropertyAvailableNominalSampleRates || s == kAudioStreamPropertyAvailableVirtualFormats ||
           s == kAudioStreamPropertyAvailablePhysicalFormats;
}

static bool is_cf(AudioObjectPropertySelector s)
{
    return s == kAudioObjectPropertyName || s == kAudioObjectPropertyManufacturer || s == kAudioDevicePropertyDeviceUID ||
           s == kAudioDevicePropertyModelUID || s == kAudioPlugInPropertyResourceBundle;
}

static bool is_settable(AudioObjectPropertySelector s)
{
    return s == kAudioDevicePropertyNominalSampleRate || s == kAudioStreamPropertyVirtualFormat ||
           s == kAudioStreamPropertyPhysicalFormat;
}

/* One property that must be there, in one scope. */
static void present(AudioObjectID object, AudioObjectPropertySelector selector, AudioObjectPropertyScope scope)
{
    AudioObjectPropertyAddress a = {selector, scope, kAudioObjectPropertyElementMain};
    CFStringRef uid = CFSTR(ATSB_DEVICE_UID);
    bool translate = selector == kAudioPlugInPropertyTranslateUIDToDevice || selector == kAudioPlugInPropertyTranslateUIDToBox;
    UInt32 qualifier_bytes = translate ? sizeof uid : 0;
    const void *qualifier = translate ? &uid : NULL;
    UInt8 value[ATSB_VALUE_BYTES + 64];
    Boolean settable = 2;
    UInt32 bytes = 0xdead, used = 0xdead;
#define WHERE "object %u '%.4s'", (unsigned)object, (const char *)&(UInt32){CFSwapInt32HostToBig(selector)}

    CHECK(DRIVER->HasProperty(driver, object, 0, &a), WHERE);
    CHECK(DRIVER->IsPropertySettable(driver, object, 0, &a, &settable) == noErr && settable == is_settable(selector), WHERE);
    CHECK(DRIVER->GetPropertyDataSize(driver, object, 0, &a, qualifier_bytes, qualifier, &bytes) == noErr, WHERE);
    CHECK(bytes <= ATSB_VALUE_BYTES, WHERE);
    if (bytes > ATSB_VALUE_BYTES)
        return;

    memset(value, 0xA5, sizeof value);
    CHECK(DRIVER->GetPropertyData(driver, object, 0, &a, qualifier_bytes, qualifier, bytes, &used, value) == noErr && used == bytes,
          WHERE);
    for (UInt32 i = bytes; i < sizeof value; i++)
        if (value[i] != 0xA5) {
            CHECK(false, "wrote past the size it named, " WHERE);
            break;
        }
    if (is_cf(selector)) {
        CFTypeRef string = *(CFTypeRef *)(void *)value;
        CHECK(bytes == sizeof(CFStringRef) && string && CFGetTypeID(string) == CFStringGetTypeID(), WHERE);
        if (string)
            CFRelease(string);
    }
    /* More room than needed: the same value and size. */
    UInt8 again[sizeof value];
    CHECK(DRIVER->GetPropertyData(driver, object, 0, &a, qualifier_bytes, qualifier, sizeof again, &used, again) == noErr &&
              used == bytes && memcmp(again, value, bytes) == 0,
          WHERE);
    if (is_cf(selector) && used == sizeof(CFStringRef))
        CFRelease(*(CFTypeRef *)(void *)again);
    /* Less room: a list is cut to whole items, anything else is an error. */
    if (bytes > 0) {
        used = 0xdead;
        OSStatus status = DRIVER->GetPropertyData(driver, object, 0, &a, qualifier_bytes, qualifier, bytes - 1, &used, again);
        if (is_list(selector))
            CHECK(status == noErr && used < bytes, WHERE);
        else
            CHECK(status == kAudioHardwareBadPropertySizeError, WHERE);
    }
    if (!is_settable(selector))
        CHECK(DRIVER->SetPropertyData(driver, object, 0, &a, 0, NULL, bytes, value) != noErr, WHERE);
    else
        CHECK(DRIVER->SetPropertyData(driver, object, 0, &a, 0, NULL, bytes ? bytes - 1 : 0, value) != noErr, WHERE);
}

static void missing(AudioObjectID object, AudioObjectPropertySelector selector)
{
    AudioObjectPropertyAddress a = {selector, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain};
    UInt8 value[64];
    Boolean settable;
    UInt32 bytes = 0;
    CHECK(!DRIVER->HasProperty(driver, object, 0, &a), WHERE);
    CHECK(DRIVER->IsPropertySettable(driver, object, 0, &a, &settable) != noErr, WHERE);
    CHECK(DRIVER->GetPropertyDataSize(driver, object, 0, &a, 0, NULL, &bytes) != noErr, WHERE);
    CHECK(DRIVER->GetPropertyData(driver, object, 0, &a, 0, NULL, sizeof value, &bytes, value) != noErr, WHERE);
    CHECK(DRIVER->SetPropertyData(driver, object, 0, &a, 0, NULL, sizeof value, value) != noErr, WHERE);
}

static void walk_object(AudioObjectID object, const AudioObjectPropertySelector *has)
{
    static const AudioObjectPropertyScope scopes[] = {kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyScopeInput,
                                                      kAudioObjectPropertyScopeOutput};
    for (int i = 0; has[i]; i++)
        for (int s = 0; s < 3; s++)
            present(object, has[i], scopes[s]);
    for (size_t i = 0; i < sizeof absent / sizeof absent[0]; i++)
        missing(object, absent[i]);
    /* What belongs to another kind of object is not there either. */
    const AudioObjectPropertySelector *other = has == stream_has ? device_has : stream_has;
    for (int i = 0; other[i]; i++) {
        bool own = false;
        for (int j = 0; has[j]; j++)
            own = own || has[j] == other[i];
        if (!own)
            missing(object, other[i]);
    }
}

static bool text_is(AudioObjectID object, AudioObjectPropertySelector selector, CFStringRef wanted)
{
    CFStringRef text = NULL;
    bool same = get(object, selector, kAudioObjectPropertyScopeGlobal, &text, sizeof text) && text && CFEqual(text, wanted);
    if (text)
        CFRelease(text);
    return same;
}

/* The values that the contract and the README name. */
static void values(void)
{
    AudioObjectID ids[4] = {0};
    AudioClassID stream_class = kAudioStreamClassID;
    AudioObjectPropertyAddress owned = {kAudioObjectPropertyOwnedObjects, kAudioObjectPropertyScopeGlobal, 0};
    UInt32 used = 0, number = 0, rate = device_rate();
    CFStringRef uid = CFSTR(ATSB_DEVICE_UID), stranger = CFSTR("somebody else");

    /* Down the tree, as Core Audio finds the objects. */
    CHECK(get(kAudioObjectPlugInObject, kAudioObjectPropertyOwnedObjects, kAudioObjectPropertyScopeGlobal, ids, 4) && ids[0] == ATSB_DEVICE,
          "the plug-in owns the device");
    CHECK(get(ATSB_DEVICE, kAudioObjectPropertyOwnedObjects, kAudioObjectPropertyScopeGlobal, ids, 8) && ids[0] == ATSB_STREAM_IN &&
              ids[1] == ATSB_STREAM_OUT,
          "the device owns two streams");
    CHECK(DRIVER->GetPropertyData(driver, ATSB_DEVICE, 0, &owned, sizeof stream_class, &stream_class, 16, &used, ids) == noErr && used == 8,
          "owned objects of the class of streams");
    stream_class = kAudioControlClassID;
    CHECK(DRIVER->GetPropertyData(driver, ATSB_DEVICE, 0, &owned, sizeof stream_class, &stream_class, 16, &used, ids) == noErr && used == 0,
          "no controls");
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyStreams, kAudioObjectPropertyScopeInput, ids, 4) && ids[0] == ATSB_STREAM_IN, "input stream");
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyStreams, kAudioObjectPropertyScopeOutput, ids, 4) && ids[0] == ATSB_STREAM_OUT, "output stream");
    AudioObjectPropertyAddress translate = {kAudioPlugInPropertyTranslateUIDToDevice, kAudioObjectPropertyScopeGlobal, 0};
    CHECK(DRIVER->GetPropertyData(driver, 1, 0, &translate, sizeof uid, &uid, 4, &used, ids) == noErr && ids[0] == ATSB_DEVICE, "UID to device");
    CHECK(DRIVER->GetPropertyData(driver, 1, 0, &translate, sizeof uid, &stranger, 4, &used, ids) == noErr && ids[0] == kAudioObjectUnknown,
          "a UID of somebody else");

    CHECK(text_is(ATSB_DEVICE, kAudioObjectPropertyName, CFSTR("ATSB VSC")), "name of the device");
    CHECK(text_is(ATSB_DEVICE, kAudioObjectPropertyManufacturer, CFSTR("ATSB")), "maker");
    CHECK(text_is(ATSB_DEVICE, kAudioDevicePropertyDeviceUID, CFSTR("com.riegergeri.atsb.aoip.device")), "UID");
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertySafetyOffset, kAudioObjectPropertyScopeInput, &number, 4) && number == 3 * rate / 1000,
          "input safety offset is 3 ms");
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertySafetyOffset, kAudioObjectPropertyScopeOutput, &number, 4) && number == rate / 1000,
          "output safety offset is 1 ms");
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyZeroTimeStampPeriod, kAudioObjectPropertyScopeGlobal, &number, 4) && number >= 10923,
          "zero time stamp period is at least what Apple's header allows");
    CHECK(get(ATSB_STREAM_IN, kAudioStreamPropertyDirection, kAudioObjectPropertyScopeGlobal, &number, 4) && number == 1, "direction in");
    CHECK(get(ATSB_STREAM_OUT, kAudioStreamPropertyDirection, kAudioObjectPropertyScopeGlobal, &number, 4) && number == 0, "direction out");

    for (AudioObjectID stream = ATSB_STREAM_IN; stream <= ATSB_STREAM_OUT; stream++) {
        AudioStreamBasicDescription f = {0};
        AudioStreamRangedDescription available[2];
        UInt32 channels = device_channels(stream);
        CHECK(get(stream, kAudioStreamPropertyVirtualFormat, kAudioObjectPropertyScopeGlobal, &f, sizeof f) && f.mSampleRate == rate &&
                  f.mFormatID == kAudioFormatLinearPCM && (f.mFormatFlags & kAudioFormatFlagIsFloat) &&
                  !(f.mFormatFlags & kAudioFormatFlagIsNonInterleaved) && f.mBitsPerChannel == 32 && f.mChannelsPerFrame == channels &&
                  f.mBytesPerFrame == 4 * channels,
              "32-bit float, interleaved");
        CHECK(get(stream, kAudioStreamPropertyAvailablePhysicalFormats, kAudioObjectPropertyScopeGlobal, available, sizeof available) &&
                  available[0].mFormat.mSampleRate == 48000 && available[1].mFormat.mSampleRate == 96000 &&
                  available[1].mFormat.mChannelsPerFrame == channels,
              "both rates with the channels in force");
    }
    UInt8 room[ATSB_VALUE_BYTES];
    AudioChannelLayout *layout = (AudioChannelLayout *)(void *)room;
    UInt32 pair[2] = {0};
    UInt32 channels = device_channels(ATSB_STREAM_IN); /* asked for the direction with other channels, if there is one */
    UInt32 layout_bytes = (UInt32)offsetof(AudioChannelLayout, mChannelDescriptions) + channels * sizeof(AudioChannelDescription);
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyPreferredChannelLayout, kAudioObjectPropertyScopeInput, room, layout_bytes) &&
              layout->mNumberChannelDescriptions == channels && layout->mChannelDescriptions[0].mChannelLabel == kAudioChannelLabel_Left &&
              layout->mChannelDescriptions[1].mChannelLabel == kAudioChannelLabel_Right,
          "layout: left, right, then numbered channels");
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyPreferredChannelsForStereo, kAudioObjectPropertyScopeOutput, pair, 8) && pair[0] == 1 && pair[1] == 2,
          "stereo is channels 1 and 2");
}

void test_walk(void)
{
    int before = failures;
    walk_object(kAudioObjectPlugInObject, plugin_has);
    walk_object(ATSB_DEVICE, device_has);
    walk_object(ATSB_STREAM_IN, stream_has);
    walk_object(ATSB_STREAM_OUT, stream_has);
    AudioObjectPropertyAddress a = {kAudioObjectPropertyClass, kAudioObjectPropertyScopeGlobal, 0};
    UInt32 bytes = 0;
    for (AudioObjectID stranger = 0; stranger < 9; stranger += stranger == 0 ? 5 : 1) {
        CHECK(!DRIVER->HasProperty(driver, stranger, 0, &a), "object %u does not exist", (unsigned)stranger);
        CHECK(DRIVER->GetPropertyDataSize(driver, stranger, 0, &a, 0, NULL, &bytes) == kAudioHardwareBadObjectError, "bad object");
    }
    values();
    printf("walk: every object and property, %u out, %u in at %u Hz: %s\n", device_channels(ATSB_STREAM_OUT), device_channels(ATSB_STREAM_IN), device_rate(),
           failures == before ? "ok" : "FAILED");
}
