/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The requests of the web that change something. See web_api.h. */
#include "box.h"
#include "web_api.h"
#include "net.h"
#include "net_choice.h"
#include "sg_gain.h"
#include "util.h"
#include "web_state.h"

/* Skips `word` at `*p` if it is there. */
static int api_skip(const char **p, const char *word)
{
    unsigned n = (unsigned)strlen(word);
    if (memcmp(*p, word, n)) return 0;
    *p += n;
    return 1;
}

/* The number of at most `most` digits at `*p`, 1000 without any. */
static unsigned api_digits(const char **p, unsigned most)
{
    unsigned v = 0, n = 0;
    for (unsigned c; n < most && (c = (unsigned)**p - '0') <= 9; n++, ++*p) v = (v << 3) + (v << 1) + c;
    return n ? v : 1000;
}

/* One or two digits at `*p`, and what follows them. 100 or more: none, or something else follows. */
static unsigned api_number(const char **p, char follows)
{
    unsigned v = api_digits(p, 2);
    return *(*p)++ == follows ? v : 100;
}

static unsigned api_48v(const char *p, unsigned ch)
{
    int on = api_skip(&p, "on");
    if (!on && !api_skip(&p, "off ")) return 400;
    if (on) {
        if (!api_skip(&p, "?confirm=yes ")) return 428;
        if (web_locked()) return 423;
    }
    sg_phantom_set(ch, on);
    return 200;
}

static unsigned api_gain(const char *p, unsigned ch, int step)
{
    int g;
    if (step) {
        g = web_gain(ch);
        if (api_skip(&p, "up ")) g++;
        else if (api_skip(&p, "down ")) g--;
        else return 400;
    } else {
        int below = api_skip(&p, "-");
        g = (int)api_number(&p, ' ');
        if (below) g = -g;
    }
    if (g < -3 || g > 60) return 400;
    if (web_locked()) return 423;
    sg_gain_want(ch, 2 * (unsigned)(g + 3));
    return 200;
}

/* auto, or an address with the length of its netmask. Refused: what no single host can have. */
static unsigned api_ip(const char *p)
{
    uint32_t ip = 0;
    if (api_skip(&p, "auto ")) { choice_set(0, 0); return 200; }
    for (unsigned i = 0; i < 4; i++) {
        unsigned v = api_digits(&p, 3);
        if (v > 255 || *p++ != (i < 3 ? '.' : '/')) return 400;
        ip = ip << 8 | v;
    }
    unsigned bits = api_number(&p, ' '), first = ip >> 24;
    if (bits < 8 || bits > 30 || !first || first == 127 || first > 223) return 400;
    uint32_t hosts = 0xffffffffu >> bits, host = ip & hosts;
    if (!host || host == hosts) return 400;              /* the network itself, and everybody in it */
    choice_set(swap16(ip) << 16 | swap16(ip >> 16), bits);
    return 200;
}

APART unsigned web_api(const char *p, uint32_t ms)
{
    static const char what[][6] = { "gain/", "48v/", "out/" };
    unsigned i = 0;
    int step = api_skip(&p, "PATCH /");
    if (!step && !api_skip(&p, "PUT /")) return 404;
    while (i < (step ? 1 : 3) && !api_skip(&p, what[i])) i++;
    if (step && i) return 404;
    if (i == 3) {
        if (api_skip(&p, "identify ")) sg_identify(net.dev, ms);
        else if (api_skip(&p, "clear ")) web_clear();
        else if (api_skip(&p, "ip/")) return api_ip(p);
        else return 404;
        return 200;
    }
    unsigned ch = api_number(&p, '/') - 1;
    if (ch >= (i < 2 ? BOX_INPUTS : SG_NXLR)) return 400;
    if (i == 0) return api_gain(p, ch, step);
    if (i == 1) return api_48v(p, ch);
    unsigned full = api_number(&p, ' ');
    if (full != 18 && full != 24) return 400;
    sg_out_full(ch, full == 24);
    return 200;
}
