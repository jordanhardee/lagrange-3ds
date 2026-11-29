/* Separate target-only security regression program, never linked into browser.
 * Generated identities are ephemeral; no network or user data is used. */
#include <3ds.h>
#include <3ds/services/sslc.h>
#include <openssl/ssl.h>
#include <openssl/rand.h>
#include <openssl/err.h>
#include <openssl/x509.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <stdarg.h>

static FILE *logfile;
static void report(const char *fmt, ...) {
    va_list ap; va_start(ap,fmt); vprintf(fmt,ap); va_end(ap);
    if (logfile) {
        va_start(ap,fmt); vfprintf(logfile,fmt,ap); va_end(ap); fflush(logfile);
    }
}
static int force_entropy_failure, injected;
extern Result __real_sslcGenerateRandomData(u8 *, u32);
Result __wrap_sslcGenerateRandomData(u8 *buf, u32 size) {
    if (force_entropy_failure) {
        ++injected;
        memset(buf,0,size);
        return (Result)-1;
    }
    return __real_sslcGenerateRandomData(buf,size);
}
static int fail_closed(void) {
    OSSL_LIB_CTX *ctx=OSSL_LIB_CTX_new();
    unsigned char out[32]={0};
    if (!ctx) return 0;
    force_entropy_failure=1;
    int rc=RAND_bytes_ex(ctx,out,sizeof out,0);
    force_entropy_failure=0;
    OSSL_LIB_CTX_free(ctx);
    OPENSSL_cleanse(out,sizeof out);
    ERR_clear_error();
    return injected>0 && rc!=1;
}
static X509 *identity(EVP_PKEY **key, const char *name) {
    *key=EVP_PKEY_Q_keygen(NULL,NULL,"ED25519");
    X509 *x=X509_new();
    if (!*key || !x) goto fail;
    X509_NAME *subject=X509_get_subject_name(x);
    if (!subject || !X509_set_version(x,2) ||
        !ASN1_INTEGER_set(X509_get_serialNumber(x),1) ||
        !X509_gmtime_adj(X509_getm_notBefore(x),-3600) ||
        !X509_gmtime_adj(X509_getm_notAfter(x),86400) ||
        !X509_set_pubkey(x,*key) ||
        !X509_NAME_add_entry_by_txt(subject,"CN",MBSTRING_ASC,
                                    (const unsigned char *)name,-1,-1,0) ||
        !X509_set_issuer_name(x,subject) || X509_sign(x,*key,NULL)<=0) goto fail;
    return x;
fail: X509_free(x); EVP_PKEY_free(*key); *key=NULL; return NULL;
}
static int same_peer(SSL *ssl, X509 *expected) {
    X509 *peer=SSL_get1_peer_certificate(ssl);
    unsigned char a[EVP_MAX_MD_SIZE], b[EVP_MAX_MD_SIZE];
    unsigned int an=0,bn=0;
    int ok=peer && X509_pubkey_digest(peer,EVP_sha256(),a,&an) &&
        X509_pubkey_digest(expected,EVP_sha256(),b,&bn) &&
        an==32 && bn==32 && CRYPTO_memcmp(a,b,32)==0 &&
        SSL_get_verify_result(ssl)==X509_V_OK;
    X509_free(peer); return ok;
}
static int advance(SSL *s) {
    if (SSL_is_init_finished(s)) return 1;
    int rc=SSL_do_handshake(s);
    if (rc==1) return 1;
    int err=SSL_get_error(s,rc);
    return err==SSL_ERROR_WANT_READ || err==SSL_ERROR_WANT_WRITE;
}
static int exchange(int version) {
    int ok=0;
    EVP_PKEY *sk=NULL,*ck=NULL;
    X509 *sc=identity(&sk,"fixture.invalid"),*cc=identity(&ck,"client.invalid");
    SSL_CTX *server=SSL_CTX_new(TLS_server_method()),*client=SSL_CTX_new(TLS_client_method());
    SSL *s=NULL,*c=NULL;
    BIO *sb=NULL,*cb=NULL;
    if (!sc || !cc || !server || !client) goto done;
    if (!SSL_CTX_set_min_proto_version(server,version) || !SSL_CTX_set_max_proto_version(server,version) ||
        !SSL_CTX_set_min_proto_version(client,version) || !SSL_CTX_set_max_proto_version(client,version) ||
        !SSL_CTX_use_certificate(server,sc) || !SSL_CTX_use_PrivateKey(server,sk) ||
        !SSL_CTX_use_certificate(client,cc) || !SSL_CTX_use_PrivateKey(client,ck) ||
        !X509_STORE_add_cert(SSL_CTX_get_cert_store(client),sc) ||
        !X509_STORE_add_cert(SSL_CTX_get_cert_store(server),cc)) goto done;
    SSL_CTX_set_verify(client,SSL_VERIFY_PEER,NULL);
    SSL_CTX_set_verify(server,SSL_VERIFY_PEER|SSL_VERIFY_FAIL_IF_NO_PEER_CERT,NULL);
    s=SSL_new(server); c=SSL_new(client);
    if (!s || !c || !SSL_set1_host(c,"fixture.invalid") ||
        !BIO_new_bio_pair(&sb,0,&cb,0)) goto done;
    SSL_set_bio(s,sb,sb); sb=NULL;
    SSL_set_bio(c,cb,cb); cb=NULL;
    SSL_set_accept_state(s); SSL_set_connect_state(c);
    for (int i=0;i<256 && (!SSL_is_init_finished(c)||!SSL_is_init_finished(s));++i)
        if (!advance(c)||!advance(s)) goto done;
    if (!SSL_is_init_finished(c)||!SSL_is_init_finished(s)||
        !same_peer(c,sc)||!same_peer(s,cc)||
        SSL_version(c)!=version || SSL_version(s)!=version) goto done;
    const char message[]="synthetic TLS test";
    char received[sizeof message]={0};
    if (SSL_write(c,message,sizeof message)!=(int)sizeof message ||
        SSL_read(s,received,sizeof received)!=(int)sizeof received ||
        memcmp(message,received,sizeof message)!=0) goto done;
    ok=1;
done:
    BIO_free(sb); BIO_free(cb); SSL_free(s); SSL_free(c);
    SSL_CTX_free(server); SSL_CTX_free(client);
    X509_free(sc); X509_free(cc); EVP_PKEY_free(sk); EVP_PKEY_free(ck);
    ERR_clear_error();
    return ok;
}
typedef struct { int success; } Worker;
static void worker(void *arg) {
    Worker *w=arg;
    unsigned char random[32];
    for (int i=0;i<3;++i) {
        if (RAND_bytes(random,sizeof random)!=1) return;
        OPENSSL_cleanse(random,sizeof random);
        if (!exchange(TLS1_2_VERSION)||!exchange(TLS1_3_VERSION)) return;
    }
    w->success=1;
    /* Thread return deliberately exercises the port's destructor wrapper. */
}
extern int lagrange_3ds_tsd_selftest(void);
int main(void) {
    gfxInitDefault(); consoleInit(GFX_TOP,NULL);
    mkdir("sdmc:/3ds",0777); mkdir("sdmc:/3ds/lagrange",0777);
    logfile=fopen("sdmc:/3ds/lagrange/security-test.log","w");
    int entropy=fail_closed();
    report("ENTROPY_FAIL_CLOSED %s calls=%d\n",entropy?"PASS":"FAIL",injected);
    int tsd=lagrange_3ds_tsd_selftest()==0;
    report("TSD %s\n",tsd?"PASS":"FAIL");
    int ok=entropy && tsd;
    for (int round=0;round<2;++round) {
        Worker workers[3]={{0}}; Thread threads[3]={0};
        for (int i=0;i<3;++i) {
            threads[i]=threadCreate(worker,&workers[i],96*1024,0x30,0,false);
            if (!threads[i]) ok=0;
        }
        for (int i=0;i<3;++i) {
            if (!threads[i]) continue;
            threadJoin(threads[i],UINT64_MAX);
            threadFree(threads[i]);
            if (!workers[i].success) ok=0;
            report("ROUND %d WORKER %d TLS12_TLS13_MTLS %s\n",round,i,
                   workers[i].success?"PASS":"FAIL");
        }
    }
    report("SECURITY_PROBE %s\n",ok?"PASS":"FAIL");
    if (logfile) fclose(logfile);
    report("Press START to exit.\n");
    logfile=NULL;
    while(aptMainLoop()) { hidScanInput(); if(hidKeysDown()&KEY_START) break;
        gfxFlushBuffers(); gfxSwapBuffers(); gspWaitForVBlank(); }
    gfxExit(); return ok?0:1;
}
