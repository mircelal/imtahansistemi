import java.util.Properties
import java.io.FileInputStream

plugins {
    id("com.android.application")
    id("kotlin-android")
    id("dev.flutter.flutter-gradle-plugin")
}

// Play AAB: BILIK_ANDROID_SIGNING=play → android/key-play.properties
val playKeyPropertiesFile = rootProject.file("key-play.properties")
val playKeyProperties = Properties()
if (playKeyPropertiesFile.exists()) {
    playKeyProperties.load(FileInputStream(playKeyPropertiesFile))
}
val hasPlayKeystore = playKeyPropertiesFile.exists() &&
    playKeyProperties["storeFile"] != null &&
    playKeyProperties["keyAlias"] != null &&
    playKeyProperties["storePassword"] != null &&
    playKeyProperties["keyPassword"] != null
val signingMode = (System.getenv("BILIK_ANDROID_SIGNING") ?: "debug").trim().lowercase()
val isPlayStoreBuild = signingMode == "play"

android {
    namespace = "az.imtahansistemi.student_app"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_17.toString()
    }

    defaultConfig {
        applicationId = "az.imtahansistemi.student_app"
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        multiDexEnabled = true
    }

    signingConfigs {
        if (hasPlayKeystore) {
            create("play") {
                keyAlias = playKeyProperties["keyAlias"] as String
                keyPassword = playKeyProperties["keyPassword"] as String
                storeFile = rootProject.file(playKeyProperties["storeFile"] as String)
                storePassword = playKeyProperties["storePassword"] as String
            }
        }
    }

    buildTypes {
        release {
            signingConfig = if (isPlayStoreBuild) {
                if (!hasPlayKeystore) {
                    throw GradleException(
                        "BILIK_ANDROID_SIGNING=play amma android/key-play.properties yoxdur. " +
                            "Əvvəlcə: .\\scripts\\create-play-upload-keystore.ps1"
                    )
                }
                signingConfigs.getByName("play")
            } else {
                signingConfigs.getByName("debug")
            }
        }
    }
}

flutter {
    source = "../.."
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
