#include <stdio.h>
#include <stdlib.h>

void *__real_calloc(size_t, size_t);
void __real_free(void *);
void *__real_memcpy(void *, const void *, size_t);
int __real_fputc(int, FILE *);

static struct {
    void *ptr;
    size_t bytes;
} slots[3];
static size_t allocations, copies, copied, live, peak, output;

void *__wrap_calloc(size_t n, size_t size) {
    void *ptr = __real_calloc(n, size);
    if (!ptr) abort();
    for (size_t i = 0; i < 3; i++) {
        if (slots[i].ptr) continue;
        slots[i].ptr = ptr;
        slots[i].bytes = n * size;
        live += slots[i].bytes;
        if (live > peak) peak = live;
        allocations++;
        return ptr;
    }
    abort();
}

void __wrap_free(void *ptr) {
    if (!ptr) return;
    for (size_t i = 0; i < 3; i++) {
        if (slots[i].ptr != ptr) continue;
        live -= slots[i].bytes;
        slots[i].ptr = NULL;
        __real_free(ptr);
        return;
    }
    abort();
}

void *__wrap_memcpy(void *dest, const void *src, size_t size) {
    copies++;
    copied += size;
    return __real_memcpy(dest, src, size);
}

int __wrap_fputc(int byte, FILE *stream) {
    if (stream == stdout && !output) output = live;
    return __real_fputc(byte, stream);
}

__attribute__((destructor)) static void report(void) {
    fprintf(stderr, "profile %zu %zu %zu %zu %zu %zu\n",
            allocations, copies, copied, peak, output, live);
}
