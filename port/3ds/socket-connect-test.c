/* Host-side deterministic coverage of the 3DS socket compatibility rule. */
#include <assert.h>
#include <errno.h>
#include <sys/socket.h>
#include <poll.h>
static int so_value, so_rc, retry_rc, retry_errno, retries, polls;
static int fake_getsockopt(int fd,int level,int option,void *p,socklen_t *len) {
    (void)fd;(void)level;(void)option;(void)len;
    *(int*)p=so_value; errno=EIO; return so_rc;
}
static int fake_connect(int fd,const struct sockaddr *a,socklen_t n) {
    (void)fd;(void)a;(void)n; ++retries; errno=retry_errno; return retry_rc;
}
static int fake_poll(struct pollfd *p,nfds_t n,int timeout) {
    (void)p;(void)n; assert(timeout>=0 && timeout<=100); ++polls; return 0;
}
#define getsockopt fake_getsockopt
#define connect fake_connect
#define poll fake_poll
#include "socket-connect.h"
#undef getsockopt
#undef connect
#undef poll
int main(void) {
    struct sockaddr a={0};
    assert(!lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS));
    retries=0;
    so_value=-26; retry_rc=-1; retry_errno=EISCONN;
    assert(!lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS) && retries==1);
    retry_errno=EALREADY;
    assert(lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS)==EALREADY);
    retry_errno=ECONNREFUSED;
    assert(lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS)==ECONNREFUSED);
    assert(lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_BAD_BITS|LAGRANGE_SOC_WRITE_BITS)==ECONNABORTED);
    assert(retries==3);
    so_value=-99; assert(lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS)==EIO);
    so_value=ECONNREFUSED; assert(lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS)==ECONNREFUSED);
    so_rc=-1; assert(lagrange_3ds_connect_error(1,&a,sizeof a,LAGRANGE_SOC_WRITE_BITS)==EIO);
    struct pollfd p={0}; assert(lagrange_3ds_poll_connect(&p,1,250)==0 && polls==3);
#ifdef LAGRANGE_TEST_SOC_FLAGS
    so_rc=0; so_value=-26; retry_rc=-1; retry_errno=EISCONN;
    assert(!lagrange_3ds_connect_error(1,&a,sizeof a,0x08));
    assert(!lagrange_3ds_connect_error(1,&a,sizeof a,0x10));
    assert(lagrange_3ds_connect_error(1,&a,sizeof a,0x28)==ECONNABORTED);
    so_value=0; retry_errno=ECONNREFUSED;
    assert(lagrange_3ds_connect_error(1,&a,sizeof a,0x08)==ECONNREFUSED);
#endif
    return 0;
}
