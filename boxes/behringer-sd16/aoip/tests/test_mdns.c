/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/mdns.c: when the unit announces itself. What it says, and to which questions: test_control.py. */
#include "device.h"
#include "dns.h"
#include "mdns.h"
#include "names.h"
#include "platform.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Packets sent in the `ms` milliseconds from `from`. */
static unsigned packets(uint32_t from, uint32_t ms)
{
    unsigned n = 0;
    for (uint32_t t = from; t != from + ms; t++) { while (mdns_tick(t)) n++; sent_n = 0; }
    return n;
}

/* Hears the datagram `d`, in memory of its exact size for the sanitizers. Returns the packets of the answer. */
static unsigned heard(const uint8_t *d, unsigned len)
{
    uint8_t *exact = malloc(len);
    memcpy(exact, d, len);
    udp_in_t in = from(0x0101fea9, 5353, 5353, exact, len);
    mdns_query(&in, 1000);
    free(exact);
    return packets(1000, 1);
}

static unsigned question(const char *name)
{
    uint8_t d[128] = { [5] = 1 };                        /* one question */
    return heard(d, DNS_HEAD + dns_put(d + DNS_HEAD, name) + 4);
}

/* What stands before the label of a question may be nothing at all, however long our own names are: it is not read. */
static void short_labels(void)
{
    uint8_t req[18 + NAME_MAX_LEN] = { [10] = 1, [11] = 1, [15] = 1, [17] = 18 };
    const struct names_list in = { NAMES_IN, 12, 1, 6, 2 };
    memset(req + 18, 'x', NAME_MAX_LEN - 1);
    assert(names_list(&in, req, sizeof req));            /* input 1 */
    while (packets(900, 1)) ;
    assert(question("02@" BOX_NAME "-a00bff._netaudio-chan._udp.local") == 1);
    assert(question("99@" BOX_NAME "-a00bff._netaudio-chan._udp.local") == 0);
    assert(question(BOX_NAME "-a00bff._netaudio-arc._udp.local") == 1);
    /* A name that goes on in the head of the datagram, where the first two bytes are the label "B", our name. */
    static const uint8_t head[DNS_HEAD + 6] = { 1, 'B', [5] = 1, [DNS_HEAD] = 0xc0 };
    assert(names_unit("B"));
    while (packets(900, 1)) ;
    assert(heard(head, sizeof head) == 0);
    names_unit(""); names_clear();
    while (packets(900, 1)) ;
}

enum { ALL = TX_CHANNELS + 4 + (TX_CHANNELS > 16) };

int main(void)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff };
    static const uint32_t later[] = { 86400000u, 30u * 86400000u, 0xfffff000u };   /* a day; 30 days; where the counter wraps */
    device_init(mac, OUT_1_8);
    assert(!packets(5000, 100));
    short_labels();
    /* The packets of an announcement: one for each input, both services, and the lists of channels, which needs two for 32, and services. All at once, and twice more a second apart. */
    mdns_announce();
    assert(packets(5100, 1) == ALL && !packets(5101, 999) && packets(6100, 1) == ALL && packets(6101, 1000) == ALL && !packets(7101, 5000));
    /* A new address long after the last announcement is announced at once all the same: the date of the next one was compared
     * with a counter that had gone half round, and for 25 days nothing was sent. */
    for (unsigned k = 0; k < 3; k++) {
        mdns_announce();
        assert(packets(5000 + later[k], 1) == ALL && packets(5001 + later[k], 2500) == 2 * ALL && !packets(7501 + later[k], 3000));
    }
    puts("mdns: three announcements a second apart, at once after any time; questions with labels shorter than our names");
    return 0;
}
