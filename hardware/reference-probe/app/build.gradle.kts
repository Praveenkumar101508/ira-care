plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "care.ira.probe"
    compileSdk = 35

    defaultConfig {
        applicationId = "care.ira.probe"
        // Android 8.1 (API 27): the factory watches on ASR8601C boards run it.
        minSdk = 27
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        release {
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
    lint {
        // The probe runs on watches whose launchers and services vary; it is a test tool.
        abortOnError = true
        disable += setOf("ExpiredTargetSdkVersion")
    }
}

dependencies {
    // No libraries: the probe uses the Android framework only, so it installs on any Android 8.1+ watch.
    testImplementation("junit:junit:4.13.2")
}
