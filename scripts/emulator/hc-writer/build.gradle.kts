// Test-only app: writes sample readings into Health Connect on an emulator (README.md). Never shipped.
plugins {
    id("com.android.application") version "8.7.3"
    id("org.jetbrains.kotlin.android") version "2.0.21"
}

android {
    namespace = "care.ira.testdata.healthconnect"
    compileSdk = 35
    defaultConfig {
        applicationId = "care.ira.testdata.healthconnect"
        minSdk = 34          // Health Connect is part of Android from 14
        targetSdk = 35
        versionCode = 1
        versionName = "1"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.health.connect:connect-client:1.1.0-alpha11")   // the last release that builds with AGP 8.7 and compileSdk 35
    implementation("androidx.activity:activity-ktx:1.9.3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
}
