package com.myagent.android

import android.graphics.Color
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.viewmodel.compose.viewModel
import com.myagent.android.onboarding.OnboardingViewModel
import com.myagent.android.ui.onboarding.OnboardingRoute
import com.myagent.android.ui.theme.MyAgentTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // L'app è sempre scura: icone di sistema chiare anche se il sistema è chiaro.
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        val deviceModel = Build.MODEL?.trim().orEmpty()
        val initialDeviceName = if (deviceModel.isEmpty()) {
            getString(R.string.device_name_fallback)
        } else {
            getString(R.string.device_name_android_model, deviceModel)
        }
        setContent {
            MyAgentTheme {
                OnboardingRoute(
                    viewModel = viewModel(
                        factory = OnboardingViewModel.factory(
                            initialDeviceName = initialDeviceName,
                            appVersion = BuildConfig.VERSION_NAME,
                        ),
                    ),
                )
            }
        }
    }
}
