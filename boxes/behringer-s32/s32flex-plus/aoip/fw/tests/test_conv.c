/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * s32_conv.c: what the converters are told at single and at double speed. */
#include "s32_conv.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{

    static const uint8_t single[S32_CONV_CMDS][4] = {
        { 0, 3, 0x9E, 0x01 }, { 1, 3, 0x30, 0x02 }, { 1, 3, 0x30, 0x03 },
        { 1, 3, 0x30, 0x08 }, { 1, 3, 0x30, 0x02 }, { 1, 2, 0x40, 0 },
        { 1, 2, 0x41, 0 },
    };
    static const uint8_t single_tail[S32_CONV_CMDS] = { 0x8B, 0x81, 0xC0, 0x00, 0x80, 0xAD, 0x86 };
    static const uint8_t dual_tail[S32_CONV_CMDS] = { 0x9B, 0x81, 0xC1, 0x00, 0x80, 0xAE, 0x88 };
    struct s32_conv_cmd c[S32_CONV_CMDS];
    assert(S32_CONV_RESET_HOLD_MS == 500u);
    assert(S32_CONV_CONFIG_DELAY_MS == 250u);
    assert(s32_converter_cmds(0, c) == S32_CONV_CMDS);
    for (unsigned i = 0; i < S32_CONV_CMDS; i++) {
        assert(c[i].dac == single[i][0]);
        assert(c[i].len == single[i][1]);
        assert(c[i].bytes[0] == single[i][2]);
        if (c[i].len == 3) assert(c[i].bytes[1] == single[i][3]);
        assert(c[i].bytes[c[i].len - 1] == single_tail[i]);
    }
    assert(s32_converter_cmds(1, c) == S32_CONV_CMDS);
    for (unsigned i = 0; i < S32_CONV_CMDS; i++) {
        assert(c[i].dac == single[i][0]);
        assert(c[i].len == single[i][1]);
        assert(c[i].bytes[0] == single[i][2]);
        assert(c[i].bytes[c[i].len - 1] == dual_tail[i]);
    }
    puts("conv: commands of the converters right");
    return 0;
}
