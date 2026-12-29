static U peak[4];

static void observe(U current[4]) {
#ifdef GILT_IO_HANDLES
    current[0] = GILT_IO_HANDLES - io_available.handles;
    current[1] = GILT_IO_ALLOCATIONS - io_available.allocations;
    current[2] = GILT_IO_PENDING_BYTES - io_available.bytes;
    current[3] = GILT_IO_TRANSFERS - io_transfers;
#endif
    for (int i = 0; i < 4; i++)
        if (current[i] > peak[i]) peak[i] = current[i];
}

int main(int argc, char **argv) {
    int status = run_program(argc, argv);
    U retained[4] = {0};
    observe(retained);
    fputs("profile", stderr);
    for (int i = 0; i < 4; i++) fprintf(stderr, " %llu", (unsigned long long)peak[i]);
    for (int i = 0; i < 4; i++) fprintf(stderr, " %llu", (unsigned long long)retained[i]);
    fputc('\n', stderr);
    return status;
}
