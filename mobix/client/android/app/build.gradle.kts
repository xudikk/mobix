plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "uz.neocoder.mobix_client"
    compileSdk = flutter.compileSdkVersion
    val prebuiltBridge = project.findProperty("mobixPrebuiltBridge") == "true"
    if (!prebuiltBridge) {
        ndkVersion = flutter.ndkVersion
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // `mobix build apk` passes the app's own id and name (settings.APP_ID / APP_NAME).
        applicationId = (project.findProperty("mobixAppId") as String?) ?: "uz.neocoder.mobix_client"
        manifestPlaceholders["appLabel"] = (project.findProperty("mobixAppName") as String?) ?: "Mobix"
        manifestPlaceholders["mobixPreview"] = (project.findProperty("mobixPreview") as String?) ?: "false"
        minSdk = maxOf(24, flutter.minSdkVersion)   // CPython's Android build needs Android 7.0+
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // The C bridge to Python. `mobix build` usually puts a ready libmobixpy.so in jniLibs
    // (mobixPrebuiltBridge=true): then no NDK and no CMake are needed, a 1 GB+ download saved.
    // The .so files are already stripped (Flutter's, python.org's and the bridge), so Gradle
    // need not strip them, which is the other thing it would fetch the NDK for.
    if (prebuiltBridge) {
        packaging {
            jniLibs {
                keepDebugSymbols += "**/*.so"
            }
        }
    } else {
        externalNativeBuild {
            cmake {
                path = file("src/main/cpp/CMakeLists.txt")
            }
        }
    }

    // `mobix build` passes the app's upload key (made by `mobix sign`) through the environment;
    // without one the APK gets a debug signature, fine for testing on a phone.
    val keystore = System.getenv("MOBIX_SIGN_STORE")
    signingConfigs {
        if (keystore != null) {
            create("mobix") {
                storeFile = file(keystore)
                storePassword = System.getenv("MOBIX_SIGN_PASSWORD")
                keyAlias = System.getenv("MOBIX_SIGN_ALIAS")
                keyPassword = System.getenv("MOBIX_SIGN_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            signingConfig = signingConfigs.getByName(if (keystore != null) "mobix" else "debug")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
