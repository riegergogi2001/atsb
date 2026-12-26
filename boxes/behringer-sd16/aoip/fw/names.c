/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Names given by a controller. See names.h. The rules for them: docs/interfaces.md, section 6. */
#include "names.h"
#include "dns.h"
#include "mdns.h"
#include "msg.h"
#include "udp.h"
#include "util.h"

static char label[TX_CHANNELS + RX_CHANNELS][NAME_MAX_LEN];              /* empty: the default */

int names_given(unsigned ch) { return label[ch][0] != 0; }

const char *names_label(unsigned ch, char *own)
{
    if (names_given(ch)) return label[ch];
    channel_name(ch < NAMES_OUT ? ch + 1 : ch + 1 - NAMES_OUT, own);
    return own;
}

/* ---- the unit */
int names_unit(const char *name)
{
    char old[NAME_MAX_LEN];
    unsigned n = 0;
    for (; name[n]; n++) {
        unsigned c = dns_lower((uint8_t)name[n]);
        if (c - 'a' > 25u && c - '0' > 9u && (c != '-' || !n || !name[n + 1])) return 0;
    }
    memcpy(old, dev.name, sizeof old);
    if (n) memcpy(dev.name, name, n + 1); else device_default_name();
    if (memcmp(old, dev.name, strlen(old) + 1)) mdns_renamed(0, old);
    return 1;
}

/* ---- the channels */

/* Capital letters count as small ones, as in the names of discovery. */
static int same(const char *a, const char *b)
{
    while (*a && dns_lower((uint8_t)*a) == dns_lower((uint8_t)*b)) { a++; b++; }
    return !*a && !*b;
}

/* No two of `count` channels from `base` on have the same name. The default of a channel stays its own when it has got another name: it
 * can still be asked for (mdns.c). */
static int all_differ(unsigned base, unsigned count)
{
    char own[3];
    for (unsigned i = 0; i < count; i++) if (names_given(base + i)) for (unsigned k = 0; k < count; k++) {
        if (k == i) continue;
        channel_name(k + 1, own);
        if (same(label[base + i], own) || same(label[base + i], label[base + k])) return 0;
    }
    return 1;
}

/* The text at offset `at`: a name, or nothing for the default. An offset right behind the request is nothing too: so a controller takes
 * a name back (docs/protocol-notes.md). */
static int name_at(char *d, const uint8_t *req, unsigned len, unsigned at)
{
    d[0] = 0;
    if (!at || at == len) return 1;
    if (!msg_copy_text(d, req, len, at) && (at > len || req[at])) return 0;
    for (; *d; d++) if (*d < ' ' || *d > '~' || *d == '=' || *d == '.' || *d == '@') return 0;
    return 1;
}

/* Where the names of before wait while the new ones are looked at. */
#if 64 + TX_CHANNELS * NAME_MAX_LEN <= PKT_MAX
#define BEFORE (char (*)[NAME_MAX_LEN])(void *)(udp_data() + 64)         /* in the packet buffer, behind the short answer */
#else                                    /* too many for that; a box with so many inputs has the RAM */
static char kept[TX_CHANNELS][NAME_MAX_LEN];
#define BEFORE kept
#endif

int names_list(const struct names_list *l, const uint8_t *req, unsigned len)
{
    unsigned count = l->base == NAMES_IN ? TX_CHANNELS : RX_CHANNELS, right = l->at + l->n * l->size <= len;
    char (*before)[NAME_MAX_LEN] = BEFORE, (*now)[NAME_MAX_LEN] = label + l->base;
    memcpy(before, now, count * NAME_MAX_LEN);
    for (unsigned i = 0; right && i < l->n; i++) {
        const uint8_t *item = req + l->at + i * l->size;
        unsigned ch = rd16(item + l->channel) - 1;
        right = ch < count && name_at(now[ch], req, len, rd16(item + l->size - 2));
    }
    if (!right || !all_differ(l->base, count)) { memcpy(now, before, count * NAME_MAX_LEN); return 0; }
    if (l->base == NAMES_IN) for (unsigned ch = 0; ch < count; ch++)
        if (memcmp(before[ch], now[ch], strlen(before[ch]) + 1)) mdns_renamed(ch + 1, before[ch]);
    return 1;
}

void names_clear(void)
{
    memset(label, 0, sizeof label);
    names_unit("");
}
