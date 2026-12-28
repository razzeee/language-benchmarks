#define main generated_main
#include "program.c"
#undef main
#include <string.h>
#include <time.h>

static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
    return t.tv_sec * UINT64_C(1000000000) + t.tv_nsec;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "startup")) return 0;
    if (argc != 4) return 2;
    uint64_t inputs[90000];
    size_t n = 0;
    uint64_t x;
    while (number(&x)) {
        if (n == sizeof(inputs) / sizeof(*inputs)) return 2;
        inputs[n++] = x;
    }
    int scalar = !strcmp(argv[2], "scalar");
    int option = !strcmp(argv[2], "option");
    int immediate = !strcmp(argv[3], "immediate");
    int timed = !strcmp(argv[1], "time");
    if (immediate || scalar) {
        uint64_t (*call)(uint64_t) = !immediate ? f0 : scalar ? f3 : option ? f4 : f5;
        uint64_t *values = malloc(n * sizeof(*values));
        if (!values) return 2;
        for (int pass = 0; pass <= 5; pass++) {
            uint64_t start = timed && pass == 5 ? now() : 0;
            for (size_t i = 0; i < n; i++) values[i] = call(inputs[i]);
            if (start) answer(now() - start);
        }
        for (size_t i = 0; i < n; i++) answer(values[i]);
        free(values);
    } else {
        Tagged (*call)(uint64_t) = option ? f1 : f2;
        Tagged *values = malloc(n * sizeof(*values));
        if (!values) return 2;
        for (int pass = 0; pass <= 5; pass++) {
            uint64_t start = timed && pass == 5 ? now() : 0;
            for (size_t i = 0; i < n; i++) values[i] = call(inputs[i]);
            if (start) answer(now() - start);
        }
        for (size_t i = 0; i < n; i++)
            printf("%" PRIu64 " %" PRIu64 "\n", values[i].tag, values[i].payload);
        free(values);
    }
}
