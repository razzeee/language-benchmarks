#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char *packet(char **fields, const unsigned offsets[2]) {
    unsigned char *bytes = calloc(3, 1);
    if (!bytes) abort();
    for (int i = 0; i < 2; i++) {
        unsigned long value = strtoul(fields[i], NULL, 10);
        if (value > 255) {
#ifdef PACKET_STORAGE_V1
            fputs("gilt: index out of range\n", stderr);
#else
            fprintf(stderr, "gilt: invalid byte %lu at offset %u\n", value, offsets[i]);
#endif
            exit(2);
        }
        bytes[i] = value;
    }
    return bytes;
}

int main(int argc, char **argv) {
    if (argc != 8) return 1;
    unsigned char *left = packet(argv + 2, (unsigned[]){57, 83});
    unsigned char *right = packet(argv + 4, (unsigned[]){141, 172});
    int first = atoi(argv[1]);
    if (first) {
        free(right);
        right = NULL;
    }
    size_t available = 11 - (first ? 3 : 6);
    unsigned long padding = strtoul(argv[6], NULL, 10);
    if (padding > available - 3) padding = 1;
    size_t length = 3 + padding;
    unsigned char *reply = calloc(length, 1);
    if (!reply) abort();
    memcpy(reply, first ? left : right, 2);
    free(left);
    free(right);
    reply[2] = reply[0] + reply[1];
    if (!atoi(argv[7])) {
        fputc(reply[1], stdout);
        fputc(reply[0], stdout);
        for (size_t i = 2; i < length; i++) fputc(reply[i], stdout);
    }
    free(reply);
    return fflush(stdout) != 0;
}
