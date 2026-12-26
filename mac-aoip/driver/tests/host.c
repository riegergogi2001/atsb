/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The test host: loads the driver bundle outside Core Audio through its CFPlugIn factory,
 * stands in for the host of Core Audio, and runs the tests.
 *
 *     host BUNDLE            a test build of the driver: everything
 *     host BUNDLE --release  the build that is installed: no test hook, so only what needs no service
 */
#include <CoreFoundation/CFPlugInCOM.h>
#include <dispatch/dispatch.h>
#include <string.h>

#include "host.h"

AudioServerPlugInDriverRef driver;
int failures;
uint64_t ticks_per_second;
void (*hook_endpoint)(xpc_endpoint_t);
void (*hook_look)(void);
pthread_mutex_t io_lock = PTHREAD_MUTEX_INITIALIZER;
bool io_started;
int performs;
int lose_requests;

static dispatch_queue_t host_queue;

static OSStatus properties_changed(AudioServerPlugInHostRef host, AudioObjectID object, UInt32 count,
                                   const AudioObjectPropertyAddress *addresses)
{
    (void)host, (void)object, (void)count, (void)addresses;
    return noErr;
}

static OSStatus copy_from_storage(AudioServerPlugInHostRef host, CFStringRef key, CFPropertyListRef *data)
{
    (void)host, (void)key;
    *data = NULL;
    return kAudioHardwareUnknownPropertyError;
}

static OSStatus write_to_storage(AudioServerPlugInHostRef host, CFStringRef key, CFPropertyListRef data)
{
    (void)host, (void)key, (void)data;
    return noErr;
}

static OSStatus delete_from_storage(AudioServerPlugInHostRef host, CFStringRef key)
{
    (void)host, (void)key;
    return noErr;
}

/* As Core Audio: on another thread, stop IO, let the driver change, start IO again. */
static OSStatus request_change(AudioServerPlugInHostRef host, AudioObjectID device, UInt64 action, void *info)
{
    (void)host;
    dispatch_async(host_queue, ^{
        pthread_mutex_lock(&io_lock);
        if (lose_requests > 0) {
            lose_requests--;
            pthread_mutex_unlock(&io_lock);
            return;
        }
        if (io_started)
            CHECK(DRIVER->StopIO(driver, device, 0) == noErr, "StopIO before a change");
        CHECK(DRIVER->PerformDeviceConfigurationChange(driver, device, action, info) == noErr, "perform");
        if (io_started)
            CHECK(DRIVER->StartIO(driver, device, 0) == noErr, "StartIO after a change");
        performs++;
        pthread_mutex_unlock(&io_lock);
    });
    return noErr;
}

static const AudioServerPlugInHostInterface host_interface = {properties_changed, copy_from_storage, write_to_storage,
                                                              delete_from_storage, request_change};

void host_start_io(void)
{
    pthread_mutex_lock(&io_lock);
    CHECK(DRIVER->StartIO(driver, ATSB_DEVICE, 0) == noErr, "StartIO");
    io_started = true;
    pthread_mutex_unlock(&io_lock);
}

void host_stop_io(void)
{
    pthread_mutex_lock(&io_lock);
    CHECK(DRIVER->StopIO(driver, ATSB_DEVICE, 0) == noErr, "StopIO");
    io_started = false;
    pthread_mutex_unlock(&io_lock);
}

int host_performs(void)
{
    pthread_mutex_lock(&io_lock);
    int n = performs;
    pthread_mutex_unlock(&io_lock);
    return n;
}

bool host_wait_perform(int before)
{
    for (int i = 0; i < 2500; i++) {
        if (host_performs() > before)
            return true;
        usleep(2000);
    }
    return false;
}

bool get(AudioObjectID object, AudioObjectPropertySelector selector, AudioObjectPropertyScope scope, void *value, UInt32 bytes)
{
    AudioObjectPropertyAddress address = {selector, scope, kAudioObjectPropertyElementMain};
    UInt32 used = 0;
    return DRIVER->GetPropertyData(driver, object, 0, &address, 0, NULL, bytes, &used, value) == noErr && used == bytes;
}

uint32_t device_rate(void)
{
    Float64 rate = 0;
    get(ATSB_DEVICE, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &rate, sizeof rate);
    return (uint32_t)rate;
}

uint32_t device_channels(AudioObjectID stream)
{
    AudioStreamBasicDescription format = {0};
    get(stream, kAudioStreamPropertyVirtualFormat, kAudioObjectPropertyScopeGlobal, &format, sizeof format);
    return format.mChannelsPerFrame;
}

/* The way Core Audio finds the driver: the factory of the plug-in type in the bundle's Info.plist. */
static CFPlugInRef load(const char *path)
{
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)path, (CFIndex)strlen(path), true);
    CFPlugInRef plugin = CFPlugInCreate(NULL, url);
    CFRelease(url);
    if (!plugin)
        return NULL;
    CFArrayRef factories = CFPlugInFindFactoriesForPlugInTypeInPlugIn(kAudioServerPlugInTypeUUID, plugin);
    if (factories && CFArrayGetCount(factories) == 1) {
        IUnknownVTbl **unknown = CFPlugInInstanceCreate(NULL, CFArrayGetValueAtIndex(factories, 0), kAudioServerPlugInTypeUUID);
        if (unknown)
            (*unknown)->QueryInterface(unknown, CFUUIDGetUUIDBytes(kAudioServerPlugInDriverInterfaceUUID), (LPVOID *)&driver);
    }
    if (factories)
        CFRelease(factories);
    return plugin;
}

int main(int argc, char **argv)
{
    bool release = argc == 3 && strcmp(argv[2], "--release") == 0;
    if (argc < 2 || (argc > 2 && !release)) {
        fprintf(stderr, "usage: host BUNDLE [--release]\n");
        return 2;
    }
    mach_timebase_info_data_t base;
    mach_timebase_info(&base);
    ticks_per_second = 1000000000ull * base.denom / base.numer;
    host_queue = dispatch_queue_create("host", DISPATCH_QUEUE_SERIAL);

    CFPlugInRef plugin = load(argv[1]);
    if (!plugin || !driver) {
        fprintf(stderr, "FAIL: no driver in %s\n", argv[1]);
        return 1;
    }
    hook_endpoint = CFBundleGetFunctionPointerForName(plugin, CFSTR("atsb_test_endpoint"));
    hook_look = CFBundleGetFunctionPointerForName(plugin, CFSTR("atsb_test_look"));
    CHECK(release == !hook_endpoint && release == !hook_look, "test hooks: a release build has none, a test build both");
    CHECK(DRIVER->AddRef(driver) > 0 && DRIVER->Release(driver) > 0, "reference counts");
    CHECK(DRIVER->Initialize(driver, &host_interface) == noErr, "Initialize");

    test_walk();
    test_own_clock();
    if (!release && hook_endpoint && hook_look) {
        test_exact();
        test_walk(); /* again, with the most channels in force: the longest values */
        test_zero_time_stamps();
        test_line_in_the_making();
        test_beat();
        test_wanted_rate();
        test_live();
        test_speed(argc == 2 && strstr(argv[1], "/fast/") != NULL);
    }
    printf("%s: %s, %d failed checks\n", argv[1], failures ? "FAILED" : "passed", failures);
    return failures != 0;
}
