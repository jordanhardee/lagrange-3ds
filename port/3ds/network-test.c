/* Standalone, user-launched network diagnostic. No browser trust state is touched. */
#include <3ds.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/rand.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <poll.h>
#include <fcntl.h>
#include <unistd.h>
#include <malloc.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "socket-connect.h"

static FILE *logfile;
static void report(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    if (logfile) {
        va_start(ap, fmt);
        vfprintf(logfile, fmt, ap);
        va_end(ap);
        fflush(logfile);
    }
}
static void errors(void) {
    unsigned long code;
    char buf[256];
    while ((code = ERR_get_error()) != 0) {
        ERR_error_string_n(code, buf, sizeof buf);
        report("OpenSSL: %s\n", buf);
    }
}
static int wait_io(int fd, short events, u64 deadline) {
    while (osGetTime() < deadline) {
        u64 now = osGetTime();
        if (now >= deadline) break;
        struct pollfd p = { .fd = fd, .events = events };
        int rc = lagrange_3ds_poll_connect(&p, 1, (int)(deadline - now));
        if (rc > 0) return (p.revents & (events | POLLERR | POLLHUP)) != 0;
        if (rc == 0 || errno != EINTR) break;
    }
    return 0;
}
static int await_ssl(SSL *ssl, int rc, int fd, u64 deadline) {
    int saved = errno;
    int kind = SSL_get_error(ssl, rc);
    if (kind == SSL_ERROR_WANT_READ || kind == SSL_ERROR_WANT_WRITE) {
        if (wait_io(fd, kind == SSL_ERROR_WANT_READ ? POLLIN : POLLOUT, deadline))
            return 1;
        report("TLS I/O timed out or poll failed (errno=%d)\n", errno);
    } else {
        report("TLS failure: SSL_get_error=%d errno=%d\n", kind, saved);
        errors();
    }
    return 0;
}
static int diagnose(void) {
    const char *host = "geminiprotocol.net";
    const char request[] = "gemini://geminiprotocol.net/\r\n";
    struct addrinfo hints = {0}, *addresses = NULL;
    SSL_CTX *ctx = NULL;
    SSL *ssl = NULL;
    int fd = -1, status = 1;
    unsigned char random[32];
    if (RAND_bytes(random, sizeof random) != 1) {
        report("RNG FAIL\n"); errors(); goto done;
    }
    OPENSSL_cleanse(random, sizeof random);
    report("RNG OK\nDNS: %s\n", host);
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    int rc = getaddrinfo(host, "1965", &hints, &addresses);
    if (rc || !addresses) {
        report("DNS FAIL: %d errno=%d\n", rc, errno); goto done;
    }
    report("DNS OK\n");
    for (struct addrinfo *a = addresses; a; a = a->ai_next) {
        char ip[INET_ADDRSTRLEN];
        if (a->ai_family == AF_INET &&
            inet_ntop(AF_INET, &((struct sockaddr_in *)a->ai_addr)->sin_addr, ip, sizeof ip))
            report("IPv4: %s\n", ip);
    }
    for (struct addrinfo *a = addresses; a; a = a->ai_next) {
        fd = socket(a->ai_family, a->ai_socktype, a->ai_protocol);
        if (fd < 0) { report("socket errno=%d\n", errno); continue; }
        if (fcntl(fd, F_SETFL, O_NONBLOCK) != 0) {
            report("nonblocking errno=%d\n", errno); close(fd); fd=-1; continue;
        }
        u64 start = osGetTime();
        rc = connect(fd, a->ai_addr, a->ai_addrlen);
        if (rc != 0 && (errno == EINPROGRESS || errno == EWOULDBLOCK || errno == EAGAIN)) {
            struct pollfd pending = { .fd = fd, .events = POLLOUT };
            int ready = lagrange_3ds_poll_connect(&pending, 1, 10000);
            if (ready > 0) {
                int err = lagrange_3ds_connect_error(fd, a->ai_addr, a->ai_addrlen, pending.revents);
                if (!err) rc = 0;
                else { errno = err; report("TCP completion error=%d\n", err); }
            } else if (ready == 0) errno = ETIMEDOUT;
        }
        if (!rc) { report("TCP OK: %llu ms\n", (unsigned long long)(osGetTime()-start)); break; }
        report("TCP connect failed errno=%d\n", errno);
        close(fd); fd=-1;
    }
    if (fd < 0) { report("TCP FAIL\n"); goto done; }
    ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx || !SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION)) {
        report("TLS context FAIL\n"); errors(); goto done;
    }
    /* This probe measures transport, not identity. Never reuse its context
       or certificate in Lagrange; no credentials or private URLs are sent. */
    ssl = SSL_new(ctx);
    if (!ssl || !SSL_set_tlsext_host_name(ssl, host) || !SSL_set_fd(ssl, fd)) {
        report("TLS setup FAIL\n"); errors(); goto done;
    }
    report("TLS handshake (identity unverified)\n");
    u64 deadline = osGetTime() + 15000;
    do {
        ERR_clear_error(); rc = SSL_connect(ssl);
        if (rc == 1) break;
        if (!await_ssl(ssl, rc, fd, deadline)) goto done;
    } while (osGetTime() < deadline);
    if (rc != 1) { report("TLS FAIL: deadline\n"); goto done; }
    report("TLS OK: %s\n%s\n", SSL_get_version(ssl), SSL_get_cipher(ssl));
    X509 *cert = SSL_get1_peer_certificate(ssl);
    if (!cert) { report("No peer certificate\n"); goto done; }
    unsigned char fingerprint[EVP_MAX_MD_SIZE]; unsigned int n=0;
    if (X509_digest(cert, EVP_sha256(), fingerprint, &n) == 1) {
        report("Peer SHA256 (unverified):\n");
        for (unsigned i=0; i<n; ++i) report("%02x", fingerprint[i]);
        report("\n");
    }
    X509_free(cert);
    /* Request only a public root, not an authenticated browsing session. */
    deadline = osGetTime() + 15000;
    do {
        ERR_clear_error(); rc = SSL_write(ssl, request, sizeof request-1);
        if (rc > 0) break;
        if (!await_ssl(ssl, rc, fd, deadline)) goto done;
    } while (osGetTime() < deadline);
    if (rc != sizeof request-1) { report("Gemini write FAIL\n"); goto done; }
    unsigned char header[1027]; size_t used=0;
    deadline = osGetTime() + 15000;
    while (used < sizeof header && osGetTime() < deadline) {
        ERR_clear_error(); rc = SSL_read(ssl, header+used, 1);
        if (rc == 1) {
            ++used;
            if (used >= 2 && header[used-2] == '\r' && header[used-1] == '\n') break;
        } else if (!await_ssl(ssl, rc, fd, deadline)) goto done;
    }
    if (used < 5 || header[used-2] != '\r' || header[used-1] != '\n' ||
        header[0] < '1' || header[0] > '6' || header[1] < '0' ||
        header[1] > '9' || header[2] != ' ') {
        report("Gemini response header FAIL\n"); goto done;
    }
    report("Gemini response OK: %c%c\n", header[0], header[1]);
    status=0;
done:
    SSL_free(ssl); SSL_CTX_free(ctx);
    if (fd >= 0) close(fd);
    if (addresses) freeaddrinfo(addresses);
    return status;
}
int main(void) {
    gfxInitDefault();
    consoleInit(GFX_TOP, NULL);
    mkdir("sdmc:/3ds", 0777); mkdir("sdmc:/3ds/lagrange", 0777);
    logfile=fopen("sdmc:/3ds/lagrange/network-test.log","w");
    report("Lagrange 3DS network test\nPublic Gemini root; no login.\n");
    u32 *buffer=memalign(0x1000, 0x100000);
    int initialized=buffer && R_SUCCEEDED(socInit(buffer, 0x100000));
    if (initialized) {
        report("SOC OK\n");
        int result=diagnose();
        report("Result: %s\n", result ? "FAIL" : "transport OK (not trusted)");
        socExit();
    } else report("SOC FAIL\n");
    free(buffer);
    report("Log: /3ds/lagrange/network-test.log\nPress START to exit.\n");
    if (logfile) fclose(logfile);
    logfile=NULL;
    while (aptMainLoop()) {
        hidScanInput();
        if (hidKeysDown() & KEY_START) break;
        gfxFlushBuffers(); gfxSwapBuffers(); gspWaitForVBlank();
    }
    gfxExit();
    return 0;
}
