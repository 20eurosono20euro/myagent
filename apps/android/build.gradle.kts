// Plugins dichiarati qui e applicati nei moduli.
// AGP 9 ha il supporto Kotlin integrato: non si applica org.jetbrains.kotlin.android.
plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.kotlin.serialization) apply false
}
