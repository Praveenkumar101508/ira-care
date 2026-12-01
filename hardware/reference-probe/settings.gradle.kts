// IRA sensor probe: a standalone app for sample watches (docs/hardware/REFERENCE_WATCH_PROBE.md).
// Built with the watch project's Gradle wrapper: ../../watch/gradlew -p hardware/reference-probe assembleDebug
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "ira-sensor-probe"
include(":app")
