// Starts the app's Python inside the Android app, with CPython's official Android build.
#include <jni.h>
#include <stdlib.h>
#include <string.h>
#include <android/log.h>
#include <Python.h>

#define LOG(...) __android_log_print(ANDROID_LOG_INFO, "mobix", __VA_ARGS__)

static wchar_t *wide(JNIEnv *env, jstring s) {
    const char *utf = (*env)->GetStringUTFChars(env, s, NULL);
    wchar_t *w = Py_DecodeLocale(utf, NULL);
    (*env)->ReleaseStringUTFChars(env, s, utf);
    return w;
}

static void check(PyStatus status, const char *what) {
    if (PyStatus_Exception(status)) {
        LOG("%s failed: %s", what, status.err_msg ? status.err_msg : "?");
    }
}

// home: where lib/python3.x is; paths: ':'-separated sys.path; code: Python run as __main__.
JNIEXPORT jint JNICALL
Java_uz_neocoder_mobix_1client_PythonRunner_run(JNIEnv *env, jclass cls, jstring home, jstring paths,
                                                  jstring code) {
    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.write_bytecode = 1;   // compiled once on the phone (files/mobix/.../__pycache__), then reused
    config.buffered_stdio = 0;
#if defined(__ANDROID__) && PY_VERSION_HEX >= 0x030E0000
    config.use_system_logger = 1;   // print() and tracebacks go to logcat (python.stdout / python.stderr)
#endif
    check(PyConfig_SetString(&config, &config.home, wide(env, home)), "home");

    const char *p = (*env)->GetStringUTFChars(env, paths, NULL);
    char *copy = strdup(p);
    (*env)->ReleaseStringUTFChars(env, paths, p);
    config.module_search_paths_set = 1;
    for (char *part = strtok(copy, ":"); part != NULL; part = strtok(NULL, ":")) {
        wchar_t *w = Py_DecodeLocale(part, NULL);
        check(PyWideStringList_Append(&config.module_search_paths, w), "path");
        PyMem_RawFree(w);
    }
    free(copy);

    PyStatus status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        LOG("Python failed to start: %s", status.err_msg ? status.err_msg : "?");
        return 1;
    }
    const char *src = (*env)->GetStringUTFChars(env, code, NULL);
    int rc = PyRun_SimpleString(src);
    (*env)->ReleaseStringUTFChars(env, code, src);
    LOG("Python finished (%d)", rc);
    return rc;
}
