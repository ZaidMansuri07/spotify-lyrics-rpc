// Thin JNI bridge between Kotlin (Bridge.kt) and Discord's C++ Social SDK.
// Presence only: no login, no voice. Everything is called from one Kotlin thread.
#define DISCORDPP_IMPLEMENTATION
#include "discordpp.h"

#include <jni.h>
#include <android/log.h>
#include <deque>
#include <memory>
#include <mutex>
#include <string>

namespace {
std::shared_ptr<discordpp::Client> gClient;
std::mutex gMutex;
std::deque<std::string> gEvents;  // "LOG <text>", "OK", "FAIL <text>"

void push(const std::string &event) {
    __android_log_print(ANDROID_LOG_INFO, "LyricsBridge", "%s", event.c_str());
    std::lock_guard<std::mutex> lock(gMutex);
    gEvents.push_back(event);
    if (gEvents.size() > 200) gEvents.pop_front();
}

std::string str(JNIEnv *env, jstring s) {
    if (!s) return {};
    const char *c = env->GetStringUTFChars(s, nullptr);
    std::string out(c);
    env->ReleaseStringUTFChars(s, c);
    return out;
}

std::optional<std::string> opt(JNIEnv *env, jstring s) {
    std::string v = str(env, s);
    if (v.empty()) return std::nullopt;
    return v;
}
}  // namespace

extern "C" {

JNIEXPORT void JNICALL
Java_com_djo022_spotifylyrics_Bridge_init(JNIEnv *, jclass, jlong appId) {
    if (!gClient) {
        gClient = std::make_shared<discordpp::Client>();
        gClient->AddLogCallback(
            [](std::string message, discordpp::LoggingSeverity) { push("LOG " + message); },
            discordpp::LoggingSeverity::Warning);
    }
    gClient->SetApplicationId(static_cast<uint64_t>(appId));
}

// type: 0 = Playing, 2 = Listening. display: 0 = app name, 1 = state, 2 = details.
JNIEXPORT void JNICALL
Java_com_djo022_spotifylyrics_Bridge_setActivity(
        JNIEnv *env, jclass, jint type, jint display, jstring details, jstring state,
        jstring largeImage, jstring largeText, jstring smallImage, jstring smallText,
        jlong startMs, jlong endMs) {
    if (!gClient) return;
    discordpp::Activity activity;
    activity.SetType(type == 2 ? discordpp::ActivityTypes::Listening
                               : discordpp::ActivityTypes::Playing);
    activity.SetStatusDisplayType(display == 2   ? discordpp::StatusDisplayTypes::Details
                                  : display == 1 ? discordpp::StatusDisplayTypes::State
                                                 : discordpp::StatusDisplayTypes::Name);
    activity.SetDetails(opt(env, details));
    activity.SetState(opt(env, state));

    discordpp::ActivityAssets assets;
    assets.SetLargeImage(opt(env, largeImage));
    assets.SetLargeText(opt(env, largeText));
    assets.SetSmallImage(opt(env, smallImage));
    assets.SetSmallText(opt(env, smallText));
    activity.SetAssets(assets);

    if (startMs > 0) {
        discordpp::ActivityTimestamps ts;
        ts.SetStart(static_cast<uint64_t>(startMs));
        if (endMs > 0) ts.SetEnd(static_cast<uint64_t>(endMs));
        activity.SetTimestamps(ts);
    }

    gClient->UpdateRichPresence(activity, [](discordpp::ClientResult result) {
        push(result.Successful() ? "OK" : "FAIL " + result.ToString());
    });
}

JNIEXPORT void JNICALL
Java_com_djo022_spotifylyrics_Bridge_clear(JNIEnv *, jclass) {
    if (gClient) gClient->ClearRichPresence();
}

JNIEXPORT void JNICALL
Java_com_djo022_spotifylyrics_Bridge_runCallbacks(JNIEnv *, jclass) {
    discordpp::RunCallbacks();
}

JNIEXPORT jstring JNICALL
Java_com_djo022_spotifylyrics_Bridge_pollEvent(JNIEnv *env, jclass) {
    std::lock_guard<std::mutex> lock(gMutex);
    if (gEvents.empty()) return nullptr;
    std::string e = gEvents.front();
    gEvents.pop_front();
    return env->NewStringUTF(e.c_str());
}

}  // extern "C"
