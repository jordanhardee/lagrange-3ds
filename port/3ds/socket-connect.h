/* libctru #412: SO_ERROR may retain raw -26 (EINPROGRESS) after POLLOUT.
 * Never accept that value as success by itself. Confirm with connect/EISCONN.
 * Other errors stay failures; do not pass raw negative SOC codes to strerror. */
#pragma once
#include <errno.h>
#include <sys/socket.h>
#include <poll.h>

static inline int lagrange_3ds_connect_error(int fd, const struct sockaddr *addr,
                                              socklen_t len, short revents)
{
    int err = 0;
    socklen_t size = sizeof(err);
    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &size) != 0)
        return errno > 0 ? errno : EIO;
    if (err == -26 || err == EINPROGRESS || err == EALREADY) {
        if (!(revents & POLLOUT) || (revents & (POLLERR | POLLHUP | POLLNVAL)))
            return ECONNABORTED;
        if (connect(fd, addr, len) == 0 || errno == EISCONN)
            return 0;
        return errno > 0 ? errno : EIO;
    }
    if (err != 0) return err > 0 ? err : EIO;
    if (!(revents & POLLOUT) || (revents & (POLLERR | POLLHUP | POLLNVAL)))
        return ECONNABORTED;
    return 0;
}

/* SOC poll may sleep for its whole requested interval, even after readiness.
 * Preserve cancellation descriptors and the overall timeout. */
static inline int lagrange_3ds_poll_connect(struct pollfd *fds, nfds_t count, int timeout)
{
    if (timeout < 0) return poll(fds, count, timeout);
    do {
        const int slice = timeout < 100 ? timeout : 100;
        int rc = poll(fds, count, slice);
        if (rc != 0) {
            if (rc < 0 && errno == EINTR && timeout > 0) {
                timeout -= slice;
                continue;
            }
            return rc;
        }
        timeout -= slice;
    } while (timeout > 0);
    return 0;
}
