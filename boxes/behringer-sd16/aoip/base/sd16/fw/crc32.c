/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* CRC-32 of Ethernet. See crc32.h. */
#include "crc32.h"

uint32_t crc32_eth(const uint8_t *p, unsigned n)
{
    /* Bit by bit, without a table: 16 bytes for the number of a connection take 0.3 ms, once or twice for each. The longest turns are ten times that. */
    uint32_t c = 0xffffffffu;
    while (n--) {
        c ^= *p++;
        for (unsigned bit = 8; bit--; ) c = c >> 1 ^ (0xedb88320u & -(c & 1));
    }
    return ~c;
}
