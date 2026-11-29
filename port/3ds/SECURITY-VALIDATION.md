# Nintendo 3DS security and acceptance gates

This is a release gate, not a claim that a successful build is safe for daily use.

- Platform threading: libctru 2.7.x exposes native threads and experimental pthread support. The pinned toolchain needs the local newlib key backend until the four __syscall_tls_* hooks are present; a duplicate strong symbol must fail rather than silently overriding the maintained implementation. Recheck on toolchain upgrade.
- OpenSSL modifications: legacy resolver disabled on 3DS only, unavailable keepalive explicitly errors, ssl:C native entropy serialized and credited only on success, UID and allocation compatibility, ARM build target. No changes to cipher primitives. Independent review of the actual patch and upstream ARM crypto tests still required.
- Standalone security-test.3dsx: injected ssl:C RNG failure, public pthread key test, concurrent ephemeral Ed25519 mutual TLS 1.2/1.3, peer public-key fingerprints and data integrity. Fault-injection wrapper is linked only in the test, never in the browser. The emulator is not evidence of physical entropy quality.
- Browser fixture: first-use trust, rejection of changed self-signed certificate without sending Gemini application data or overwriting pin, navigation, storage, keyboard and zoom. Requires real hardware acceptance as well.
- Client identity scope/persistence and sync: still require a dedicated local sync fixture and an explicit opt-in test account using synthetic bookmarks and identities; never use real credentials or keys. Verify wrong password/corrupted archive, stale revision, trust prompts, successful round trip and persistence after relaunch.
- Performance: measure on original 3DS with menus open and during sustained scrolling; GPU presentation is not widget acceleration. Compare timestamps, heap and visual output to the previous hardware log.
