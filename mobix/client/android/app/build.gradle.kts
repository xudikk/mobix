plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "uz.neocoder.mobix_client"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion   // Gradle strips Flutter's engine (165 MB with debug symbols) with the NDK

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
    // (mobixPrebuiltBridge=true): then CMake is not needed and nothing is compiled here.
    val noNdk = project.findProperty("mobixNoNdk") == "true"
    if (noNdk) {
        // Nothing here needs the Android NDK (more than 1 GB): the bridge is ready, and `mobix build`
        // takes the debug symbols out of the .so files itself. Flutter asks for the NDK unless a CMake
        // project is set, so one is named here and taken away again in finalizeDsl below.
        packaging { jniLibs { keepDebugSymbols += "**/*.so" } }
        externalNativeBuild { cmake { path = file("src/main/cpp/CMakeLists.txt") } }
    } else if (project.findProperty("mobixPrebuiltBridge") != "true") {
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

    // Mobix Preview runs everybody's app, so it may ask for all that Mobix can do. An app built with
    // `mobix build apk` gets only its own ANDROID_PERMISSIONS (written to src/release/AndroidManifest.xml).
    if (project.findProperty("mobixPreview") == "true") {
        sourceSets.getByName("release").manifest.srcFile("src/preview/AndroidManifest.xml")
    }

    // Firebase only in apps with PUSH_URL (`mobix build` passes mobixPush=true).
    sourceSets.getByName("main").java.srcDir(
        if (project.findProperty("mobixPush") == "true") "src/push/kotlin" else "src/nopush/kotlin")

    buildTypes {
        release {
            signingConfig = signingConfigs.getByName(if (keystore != null) "mobix" else "debug")
        }
    }
}

if (project.findProperty("mobixNoNdk") == "true") {
    androidComponents {
        finalizeDsl { it.externalNativeBuild.cmake.path = null }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

if (project.findProperty("mobixPush") == "true") {
    dependencies {
        add("implementation", "com.google.firebase:firebase-messaging:26.0.3")
    }
}

flutter {
    source = "../.."
}
