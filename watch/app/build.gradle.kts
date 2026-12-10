import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
}

/** The Samsung Health Sensor SDK AAR, if this build was given one (-PIRA_SAMSUNG_HEALTH_SDK_AAR=/path). */
val samsungHealthSdk: File? = (findProperty("IRA_SAMSUNG_HEALTH_SDK_AAR") as String?)?.trim()?.takeIf { it.isNotEmpty() }
    ?.let { file(it) }?.also { require(it.isFile) { "IRA_SAMSUNG_HEALTH_SDK_AAR: no file at $it" } }

android {
    namespace = "care.ira.watch"
    compileSdk = 35

    defaultConfig {
        applicationId = "care.ira.watch"
        minSdk = 30          // Wear OS 3: Galaxy Watch 4 and later
        targetSdk = 35
        // One version per release for the watch and the phone app: the VERSION file at the
        // repository root (docs/launch/RELEASE_NOTES.md). The release workflow sets
        // IRA_WATCH_VERSION_CODE from it (scripts/release/version.py); Play needs it to go up.
        versionCode = (System.getenv("IRA_WATCH_VERSION_CODE") ?: "1").toInt()
        versionName = rootProject.file("../VERSION").takeIf { it.exists() }?.readText()?.trim() ?: "0.1.0"
        // The backend the watch talks to. Set per build; the default is a
        // local development server reached from the emulator.
        buildConfigField("String", "CARE_API_BASE_URL", "\"http://10.0.2.2:8000\"")
    }

    // Release signing: a keystore the owner holds, named by environment variables
    // or a keystore.properties file next to this module. Neither is committed.
    // Without them the release build is unsigned (fine for CI; not installable).
    val keystoreProps = Properties().apply {
        val f = rootProject.file("keystore.properties")
        if (f.exists()) f.inputStream().use { load(it) }
    }
    fun secret(name: String): String? = System.getenv(name) ?: keystoreProps.getProperty(name)
    signingConfigs {
        create("release") {
            val path = secret("IRA_WATCH_KEYSTORE")
            if (path != null) {
                storeFile = file(path)
                storePassword = secret("IRA_WATCH_KEYSTORE_PASSWORD")
                keyAlias = secret("IRA_WATCH_KEY_ALIAS")
                keyPassword = secret("IRA_WATCH_KEY_PASSWORD")
            }
        }
    }
    // Two platforms, one app (phase 8). `wearos`: Google's Wear OS on development
    // boards and shop watches, readings through Health Services. `aosp`: our own
    // watch on plain Android (AOSP) with no Google service on it: readings straight
    // from the Android sensor framework (docs/hardware/SENSOR_HAL.md), speech
    // from whatever engine the build installs, push over our own server channel.
    // CI builds both and fails if the aosp flavour pulls in a Google dependency.
    flavorDimensions += "platform"
    productFlavors {
        create("wearos") {
            dimension = "platform"
            isDefault = true
            buildConfigField("String", "PLATFORM", "\"wearos\"")
        }
        create("aosp") {
            dimension = "platform"
            buildConfigField("String", "PLATFORM", "\"aosp\"")
        }
    }
    // Blood oxygen on a Galaxy Watch (D-142): only when the build is given the Samsung Health Sensor
    // SDK's AAR, which the owner downloads from Samsung under Samsung's own terms and never commits
    // (docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md). Without it, and always on the aosp flavour, the
    // watch has no blood oxygen and shows nothing about it.
    defaultConfig.buildConfigField("boolean", "SPO2", "false")
    productFlavors.getByName("wearos").buildConfigField("boolean", "SPO2", (samsungHealthSdk != null).toString())
    sourceSets.getByName("wearos").java.srcDir(if (samsungHealthSdk != null) "src/spo2/java" else "src/nospo2/java")
    sourceSets.getByName("aosp").java.srcDir("src/nospo2/java")
    // Simulated sensors (a scripted driver, no hardware) for the emulator, CI and the
    // presenter: IRA_WATCH_SIMULATED_SENSORS=1 at build time. Never on by default.
    defaultConfig.buildConfigField("boolean", "SIMULATED_SENSORS", (System.getenv("IRA_WATCH_SIMULATED_SENSORS") == "1").toString())
    // A pilot build says "Trial, not for sale" under About (D-144): IRA_PILOT_BUILD=1 at build time, so a
    // trial can run before the product is sold with the watch plainly marked. Never on by default.
    defaultConfig.buildConfigField("boolean", "PILOT_BUILD", (System.getenv("IRA_PILOT_BUILD") == "1").toString())
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (secret("IRA_WATCH_KEYSTORE") != null) signingConfig = signingConfigs.getByName("release")
            // The release workflow, before the owner has added the upload key as secrets, asks for
            // a debug-signed bundle (-PiraDebugSignRelease) so the run still yields an AAB to look at.
            // Play refuses a debug-signed upload, which is the point: it cannot reach anyone by mistake.
            else if (project.hasProperty("iraDebugSignRelease")) signingConfig = signingConfigs.getByName("debug")
            // The production backend, set at build time; never a default that points at a developer's machine.
            buildConfigField("String", "CARE_API_BASE_URL", "\"${secret("IRA_CARE_API_BASE_URL") ?: "https://care.example.invalid"}\"")
        }
        debug {
            applicationIdSuffix = ".debug"
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    packaging {
        resources.excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
    androidResources {
        // The model is memory-mapped from the assets: it must not be compressed.
        noCompress += "tflite"
    }
    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

// SisFall release gate (docs/datasets/LICENCES.md). SisFall's authors allow trained weights in the product, on
// condition that they are told in writing before a release. A release build that carries a fall model trained on
// SisFall (its spec's "trained_on" names it) fails unless SISFALL_RELEASE_NOTIFIED=true in gradle.properties,
// which the owner sets only after writing to Prof. J. D. Lopez. Debug builds are not gated.
val checkSisfallReleaseGate by tasks.registering {
    description = "Refuses a release that carries a SisFall-trained fall model before the authors are notified."
    val specs = fileTree("src") { include("*/assets/fall_model.json") }
    val notified = (findProperty("SISFALL_RELEASE_NOTIFIED") as String?)?.trim()?.lowercase() == "true"
    inputs.files(specs)
    inputs.property("notified", notified)
    doLast {
        val trained = specs.files.filter { Regex("sis\\s*fall", RegexOption.IGNORE_CASE).containsMatchIn(it.readText()) }
        if (trained.isNotEmpty() && !notified) {
            throw GradleException("SisFall-trained fall model in ${trained.joinToString()}: set SISFALL_RELEASE_NOTIFIED=true " +
                "in gradle.properties only after the SisFall authors have been told in writing (docs/datasets/LICENCES.md)")
        }
    }
}
// Dataset attribution in every release (docs/datasets/MODEL_CARD.md): each dataset the bundled fall model names in
// its spec's "trained_on" must have its citation (and, for WEDA-FALL, the ODC-By notice) in the flavour's
// THIRD_PARTY_NOTICES.txt, which the release carries and shows under About. A missing one fails the release build.
val fallDatasetAttribution = mapOf(
    "BITS-2" to listOf("10.5281/zenodo.10013090"),
    "UCI HAR" to listOf("10.24432/C54S4K"),
    "WEDA-FALL" to listOf("10.3390/s23031146", "Contains information from WEDA-FALL, which is made available under the ODC Attribution License"),
    "SisFall" to listOf("10.3390/s17010198"),
    "UMAFall" to listOf("10.6084/m9.figshare.4214283.v8", "Procedia Computer Science 110 (2017) 32-39"),
)
val checkFallModelAttribution by tasks.registering {
    description = "Refuses a release whose notices lack the attribution of a dataset the fall model was trained on."
    val specs = fileTree("src") { include("*/assets/fall_model.json") }
    val notices = fileTree("src") { include("*/assets/THIRD_PARTY_NOTICES.txt") }
    inputs.files(specs, notices)
    doLast {
        val named = specs.files.flatMap { spec ->
            val text = spec.readText()
            fallDatasetAttribution.keys.filter { Regex(Regex.escape(it).replace("\\ ", "\\s*"), RegexOption.IGNORE_CASE).containsMatchIn(text) }
        }.toSet()
        val missing = notices.files.flatMap { n ->
            val text = n.readText()
            named.flatMap { ds -> fallDatasetAttribution.getValue(ds).filter { it !in text }.map { "${n.path}: $ds needs \"$it\"" } }
        }
        if (notices.files.isEmpty() && named.isNotEmpty()) throw GradleException("no THIRD_PARTY_NOTICES.txt for the fall model's datasets $named")
        if (missing.isNotEmpty()) throw GradleException("fall model dataset attribution missing:\n" + missing.joinToString("\n"))
    }
}
// Samsung Health Sensor SDK release gate (D-142). Without Samsung's partner approval the SDK works only
// with Health Platform developer mode on: fine on the owner's own watch, not for anyone else. A release
// build made with the SDK fails unless SAMSUNG_HEALTH_PARTNER_APPROVED=true, which the owner sets only
// once Samsung has approved the partner request (docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md).
val checkSamsungHealthReleaseGate by tasks.registering {
    description = "Refuses a release built with the Samsung Health Sensor SDK before Samsung's partner approval."
    val withSdk = samsungHealthSdk != null
    val approved = (findProperty("SAMSUNG_HEALTH_PARTNER_APPROVED") as String?)?.trim()?.lowercase() == "true"
    inputs.property("withSdk", withSdk)
    inputs.property("approved", approved)
    doLast {
        if (withSdk && !approved) {
            throw GradleException("This release includes the Samsung Health Sensor SDK (blood oxygen). Set " +
                "SAMSUNG_HEALTH_PARTNER_APPROVED=true only after Samsung approves the partner request; until then " +
                "build a debug APK for the owner's own watch with Health Platform developer mode on.")
        }
    }
}
tasks.matching { it.name.startsWith("pre") && it.name.endsWith("ReleaseBuild") }.configureEach {
    dependsOn(checkSisfallReleaseGate, checkFallModelAttribution)
}
tasks.matching { it.name.startsWith("pre") && it.name.endsWith("ReleaseBuild") }.configureEach {
    dependsOn(checkSamsungHealthReleaseGate)
}

dependencies {
    // The Samsung Health Sensor SDK, only when given (blood oxygen, D-142); never from a repository.
    samsungHealthSdk?.let { "wearosImplementation"(files(it)) }
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.wear.compose:compose-material:1.4.0")
    implementation("androidx.wear.compose:compose-foundation:1.4.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-service:2.8.7")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.work:work-runtime-ktx:2.10.0")
    // Wear OS only: Health Services needs Google's Health Services app on the watch.
    "wearosImplementation"("androidx.health:health-services-client:1.0.0")
    "wearosImplementation"("com.google.guava:guava:33.3.1-android")
    "wearosImplementation"("org.jetbrains.kotlinx:kotlinx-coroutines-guava:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    // The trained fall model (round 3, phase 5) runs through TensorFlow Lite; the rule detector is the fallback.
    implementation("org.tensorflow:tensorflow-lite:2.16.1")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.9.0")
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
}
