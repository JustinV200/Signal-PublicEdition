// Build file for the glasses bridge app: Android 10+ (minSdk 29), one APK, sideloaded.
plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
}

android {
    namespace = "io.github.justinv200.glasses"
    compileSdk = 35

    defaultConfig {
        applicationId = "io.github.justinv200.glasses"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        release {
            // Sideloaded personal app: no shrinking, so OkHttp needs no keep rules.
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    // WebSocket client for audiohub's /ws; the platform has none.
    implementation(libs.okhttp)
    testImplementation(libs.junit)
    testImplementation(libs.json)
}
