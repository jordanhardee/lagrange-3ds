/* Original synthesized interface click, not Nintendo audio.
 * Main-thread only. SDL consumes the queued sample asynchronously. */
#include <SDL3/SDL.h>
#include <stdint.h>
#include <math.h>
extern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);
enum { clickRate = 22050, clickSamples = 484 };
static SDL_AudioStream *clickStream;
static int16_t clickPcm[clickSamples];
static bool audioInitialized, traced, activationTraced;
void lagrange_3ds_click_init(void) {
    if (audioInitialized) return;
    audioInitialized = SDL_InitSubSystem(SDL_INIT_AUDIO);
    if (!audioInitialized) {
        lagrange_3ds_debug("UI_CLICK_AUDIO_UNAVAILABLE", 0, 0, 0);
        return;
    }
    const SDL_AudioSpec spec = { .format = SDL_AUDIO_S16, .channels = 1, .freq = clickRate };
    clickStream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, NULL, NULL);
    if (!clickStream) {
        lagrange_3ds_debug("UI_CLICK_AUDIO_UNAVAILABLE", 1, 0, 0);
        return;
    }
    for (int i = 0; i < clickSamples; ++i) {
        const float t = (float)i / clickRate;
        const float attack = i < 18 ? (float)i / 18 : 1.0f;
        const float release = (float)(clickSamples-i) / clickSamples;
        const float env = attack * release * release * release;
        clickPcm[i] = (int16_t)(env * (2700.0f * sinf(6.2831853f * 1280.0f * t)
                                      + 850.0f * sinf(6.2831853f * 2110.0f * t)));
    }
    if (!SDL_ResumeAudioStreamDevice(clickStream)) {
        SDL_DestroyAudioStream(clickStream);
        clickStream = NULL;
        lagrange_3ds_debug("UI_CLICK_AUDIO_UNAVAILABLE", 2, 0, 0);
        return;
    }
    lagrange_3ds_debug("UI_CLICK_AUDIO_READY", clickRate, clickSamples, 0);
}
void lagrange_3ds_click(void) {
    if (!activationTraced) {
        activationTraced = true;
        lagrange_3ds_debug("UI_CLICK_ACTIVATED", 0, 0, 0);
    }
    /* Never queue a long train of old clicks or wait for audio to finish. */
    if (!clickStream || SDL_GetAudioStreamQueued(clickStream) >= (int)sizeof clickPcm) return;
    if (SDL_PutAudioStreamData(clickStream, clickPcm, sizeof clickPcm) && !traced) {
        traced = true;
        lagrange_3ds_debug("UI_CLICK_QUEUED", 0, 0, 0);
    }
}
void lagrange_3ds_click_exit(void) {
    if (clickStream) SDL_DestroyAudioStream(clickStream);
    clickStream = NULL;
    if (audioInitialized) SDL_QuitSubSystem(SDL_INIT_AUDIO);
    audioInitialized = false;
}
