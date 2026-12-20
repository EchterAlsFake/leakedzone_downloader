// Loaded by PythonActivity so FindClass uses the application's class loader.
// The same library is opened by ctypes on Qt's application thread.
#include <jni.h>
#include <stdlib.h>

static JavaVM *vm;
static jclass service;
static jmethodID update, install;

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *java, void *reserved) {
    JNIEnv *env;
    if ((*java)->GetEnv(java, (void **)&env, JNI_VERSION_1_6) != JNI_OK) return JNI_ERR;
    jclass local = (*env)->FindClass(env, "me/echteralsfake/leakedzone/DownloadService");
    if (!local) return JNI_ERR;
    service = (*env)->NewGlobalRef(env, local);
    if (!service) return JNI_ERR;
    update = (*env)->GetStaticMethodID(env, service, "update", "(I)Z");
    if (!update) return JNI_ERR;
    install = (*env)->GetStaticMethodID(env, service, "install", "(I)Z");
    if (!install) return JNI_ERR;
    vm = java;
    return JNI_VERSION_1_6;
}

static int invoke(jmethodID method, int command) {
    JNIEnv *env;
    if (!vm) return 0;
    jint status = (*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6);
    if (status == JNI_EDETACHED) {
        if ((*vm)->AttachCurrentThread(vm, &env, NULL) != JNI_OK) return 0;
    } else if (status != JNI_OK) {
        return 0;
    }
    int ok = (*env)->CallStaticBooleanMethod(env, service, method, command);
    if ((*env)->ExceptionCheck(env)) {
        (*env)->ExceptionClear(env);
        ok = 0;
    }
    if (status == JNI_EDETACHED) (*vm)->DetachCurrentThread(vm);
    return ok;
}

// On translated ARM builds Os.setenv only updates the host libc. The Python
// bootstrap also needs the variables in the same libc that runs its main().
JNIEXPORT void JNICALL Java_org_kivy_android_PythonActivity_setNativeEnvironment(
        JNIEnv *env, jclass type, jstring key, jstring value) {
    const char *name = (*env)->GetStringUTFChars(env, key, NULL);
    if (!name) return;
    const char *text = (*env)->GetStringUTFChars(env, value, NULL);
    if (text) {
        setenv(name, text, 1);
        (*env)->ReleaseStringUTFChars(env, value, text);
    }
    (*env)->ReleaseStringUTFChars(env, key, name);
}

JNIEXPORT int lz_queue(int command) { return invoke(update, command); }
JNIEXPORT int lz_install(int version) { return invoke(install, version); }
