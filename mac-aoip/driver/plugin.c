/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The entry of the plug-in: the factory that Core Audio calls through CFPlugIn, the driver
 * interface it gets back, and the calls of that interface that are not IO. The four property
 * calls are answered here from the rows of properties.c.
 */
#include <CoreFoundation/CFPlugInCOM.h>
#include <mach/mach_time.h>

#include "driver.h"

atsb_driver atsb = {.channels_out = 2, .channels_in = 2, .rate = 48000}; /* alone, without the service: 2 channels each way at 48000 Hz */

static AudioServerPlugInDriverInterface interface;
static AudioServerPlugInDriverInterface *interface_pointer = &interface;
#define DRIVER ((AudioServerPlugInDriverRef)&interface_pointer)

static HRESULT query_interface(void *driver, REFIID uuid, LPVOID *out)
{
    CFUUIDRef wanted = CFUUIDCreateFromUUIDBytes(NULL, uuid);
    bool ours = CFEqual(wanted, IUnknownUUID) || CFEqual(wanted, kAudioServerPlugInDriverInterfaceUUID);
    CFRelease(wanted);
    if (driver != DRIVER || !out || !ours)
        return E_NOINTERFACE;
    *out = DRIVER;
    return S_OK;
}

/* There is one driver for the life of the process: the counts are answered, nothing is freed. */
static ULONG add_ref(void *driver)
{
    (void)driver;
    return 1;
}

static OSStatus initialize(AudioServerPlugInDriverRef driver, AudioServerPlugInHostRef host)
{
    if (driver != DRIVER)
        return kAudioHardwareBadObjectError;
    if (atsb.host)
        return noErr;
    mach_timebase_info_data_t base;
    mach_timebase_info(&base);
    atsb.ticks_per_second = 1000000000ull * base.denom / base.numer;
    atsb.host = host;
    atsb_connection_start();
    return noErr;
}

static OSStatus create_device(AudioServerPlugInDriverRef driver, CFDictionaryRef description,
                              const AudioServerPlugInClientInfo *client, AudioObjectID *device)
{
    (void)driver, (void)description, (void)client, (void)device;
    return kAudioHardwareUnsupportedOperationError;
}

static OSStatus destroy_device(AudioServerPlugInDriverRef driver, AudioObjectID device)
{
    (void)driver, (void)device;
    return kAudioHardwareUnsupportedOperationError;
}

static OSStatus device_client(AudioServerPlugInDriverRef driver, AudioObjectID device, const AudioServerPlugInClientInfo *client)
{
    (void)driver, (void)client;
    return device == ATSB_DEVICE ? noErr : kAudioHardwareBadObjectError;
}

static OSStatus perform_change(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt64 action, void *info)
{
    (void)driver, (void)info;
    return device == ATSB_DEVICE ? atsb_perform_change(action) : kAudioHardwareBadObjectError;
}

static OSStatus abort_change(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt64 action, void *info)
{
    (void)driver, (void)action, (void)info;
    if (device != ATSB_DEVICE)
        return kAudioHardwareBadObjectError;
    atsb_abort_change();
    return noErr;
}

static Boolean has_property(AudioServerPlugInDriverRef driver, AudioObjectID object, pid_t client,
                            const AudioObjectPropertyAddress *address)
{
    OSStatus error;
    (void)driver, (void)client;
    return atsb_property_find(object, address, &error) != NULL;
}

static OSStatus is_property_settable(AudioServerPlugInDriverRef driver, AudioObjectID object, pid_t client,
                                     const AudioObjectPropertyAddress *address, Boolean *settable)
{
    OSStatus error;
    (void)driver, (void)client;
    const atsb_property *p = atsb_property_find(object, address, &error);
    if (!p)
        return error;
    *settable = p->settable;
    return noErr;
}

/* The value of a property into `value` (ATSB_VALUE_BYTES); its bytes, or an error. */
static OSStatus read_property(AudioObjectID object, const AudioObjectPropertyAddress *address, UInt32 qualifier_bytes,
                              const void *qualifier, const atsb_property **p, void *value, UInt32 *bytes)
{
    OSStatus error;
    *p = atsb_property_find(object, address, &error);
    if (!*p)
        return error;
    *bytes = (*p)->get(&(atsb_query){object, address, qualifier_bytes, qualifier}, value);
    return noErr;
}

static OSStatus get_property_data_size(AudioServerPlugInDriverRef driver, AudioObjectID object, pid_t client,
                                       const AudioObjectPropertyAddress *address, UInt32 qualifier_bytes, const void *qualifier,
                                       UInt32 *bytes)
{
    _Alignas(8) UInt8 value[ATSB_VALUE_BYTES];
    const atsb_property *p;
    (void)driver, (void)client;
    return read_property(object, address, qualifier_bytes, qualifier, &p, value, bytes);
}

static OSStatus get_property_data(AudioServerPlugInDriverRef driver, AudioObjectID object, pid_t client,
                                  const AudioObjectPropertyAddress *address, UInt32 qualifier_bytes, const void *qualifier,
                                  UInt32 room, UInt32 *bytes, void *data)
{
    _Alignas(8) UInt8 value[ATSB_VALUE_BYTES];
    const atsb_property *p;
    UInt32 whole;
    (void)driver, (void)client;
    OSStatus error = read_property(object, address, qualifier_bytes, qualifier, &p, value, &whole);
    if (error != noErr)
        return error;
    if (room < whole) {
        if (!p->list)
            return kAudioHardwareBadPropertySizeError;
        whole = room / p->list * p->list; /* a list: as many whole items as there is room for */
    }
    memcpy(data, value, whole);
    if (p->cf)
        CFRetain(*(CFTypeRef *)data);
    *bytes = whole;
    return noErr;
}

static OSStatus set_property_data(AudioServerPlugInDriverRef driver, AudioObjectID object, pid_t client,
                                  const AudioObjectPropertyAddress *address, UInt32 qualifier_bytes, const void *qualifier,
                                  UInt32 bytes, const void *data)
{
    OSStatus error;
    (void)driver, (void)client, (void)qualifier_bytes, (void)qualifier;
    const atsb_property *p = atsb_property_find(object, address, &error);
    if (!p)
        return error;
    return p->settable ? atsb_property_set(p, object, bytes, data) : kAudioHardwareUnsupportedOperationError;
}

static OSStatus begin_end_io_operation(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt32 client, UInt32 operation,
                                       UInt32 frames, const AudioServerPlugInIOCycleInfo *cycle)
{
    (void)driver, (void)client, (void)operation, (void)frames, (void)cycle;
    return device == ATSB_DEVICE ? noErr : kAudioHardwareBadObjectError;
}

static AudioServerPlugInDriverInterface interface = {
    NULL,
    query_interface,
    add_ref,
    add_ref, /* Release: the same answer */
    initialize,
    create_device,
    destroy_device,
    device_client, /* AddDeviceClient */
    device_client, /* RemoveDeviceClient */
    perform_change,
    abort_change,
    has_property,
    is_property_settable,
    get_property_data_size,
    get_property_data,
    set_property_data,
    atsb_start_io,
    atsb_stop_io,
    atsb_get_zero_time_stamp,
    atsb_will_do_io_operation,
    begin_end_io_operation,
    atsb_do_io_operation,
    begin_end_io_operation,
};

/** The factory named in Info.plist: Core Audio calls it once and gets the driver. */
__attribute__((visibility("default"))) void *atsb_driver_create(CFAllocatorRef allocator, CFUUIDRef type)
{
    (void)allocator;
    return CFEqual(type, kAudioServerPlugInTypeUUID) ? DRIVER : NULL;
}
