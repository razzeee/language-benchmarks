#include <inttypes.h>

typedef struct {
    U handles, allocations, pending_bytes, transfers;
} Reservations;
static Reservations peak;
static int acquired, released, maximum;
#ifdef OBSERVE_STREAMS
static int copies[3];
int __real_fcntl(int, int, ...);
int __real_close(int);
int __wrap_fcntl(int fd, int op, ...) {
    if (op == F_GETFL) return __real_fcntl(fd, op);
    if (op != F_DUPFD_CLOEXEC || fd < 0 || fd > 2 || copies[fd]) abort();
    if (acquired && getenv("SPLIT_FAIL_SECOND")) {
        errno = EMFILE;
        return -1;
    }
    va_list args;
    va_start(args, op);
    int copy = __real_fcntl(fd, op, va_arg(args, int));
    va_end(args);
    if (copy >= 0) {
        copies[fd] = copy;
        acquired++;
        if (maximum < acquired - released) maximum = acquired - released;
    }
    return copy;
}
int __wrap_close(int fd) {
    for (int i = 0; i < 3; i++) {
        if (fd >= 3 && fd == copies[i]) {
            int status = __real_close(fd);
            if (!status) {
                released++;
                copies[i] = 0;
            }
            return status;
        }
    }
    abort();
}
#endif

static Reservations observe(void) {
    Reservations current = {0};
#ifdef GILT_IO_HANDLES
    current.handles = GILT_IO_HANDLES - io_available.handles;
    current.allocations = GILT_IO_ALLOCATIONS - io_available.allocations;
    current.pending_bytes = GILT_IO_PENDING_BYTES - io_available.bytes;
    current.transfers = GILT_IO_TRANSFERS - io_transfers;
#endif
    if (current.handles > peak.handles) peak.handles = current.handles;
    if (current.allocations > peak.allocations) peak.allocations = current.allocations;
    if (current.pending_bytes > peak.pending_bytes) peak.pending_bytes = current.pending_bytes;
    if (current.transfers > peak.transfers) peak.transfers = current.transfers;
    return current;
}

static void sample(void) {
    observe();
}

static void print_reservations(Reservations r) {
    fprintf(stderr, " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64,
            r.handles, r.allocations, r.pending_bytes, r.transfers);
}

static void report(void) {
    Reservations retained = observe();
    fputs("profile", stderr);
    print_reservations(peak);
    print_reservations(retained);
    fprintf(stderr, " %d %d %d %d\n", acquired, released, maximum, acquired - released);
}

int main(int argc, char **argv) {
    if (getenv("SPLIT_FAIL_SECOND") && atexit(report)) abort();
    int status = run_program(argc, argv);
    report();
    return status;
}
