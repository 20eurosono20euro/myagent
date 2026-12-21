package com.myagent.android.ui.onboarding

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.myagent.android.R
import com.myagent.android.onboarding.DeviceNameError
import com.myagent.android.onboarding.ONBOARDING_TOTAL_STEPS
import com.myagent.android.onboarding.OnboardingStep
import com.myagent.android.onboarding.OnboardingUiState
import com.myagent.android.onboarding.OnboardingViewModel
import com.myagent.android.onboarding.PairingCodeError
import com.myagent.android.onboarding.ServerUrlError
import com.myagent.android.ui.theme.MyAgentMonoStyle
import com.myagent.android.ui.theme.MyAgentTheme
import com.myagent.android.ui.theme.StatusColors

/**
 * Collega il [OnboardingViewModel] alla UI. Il ViewModel viene creato
 * dall'Activity con il nome dispositivo `Android · <modello>`.
 */
@Composable
fun OnboardingRoute(viewModel: OnboardingViewModel) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()

    BackHandler(enabled = state.step != OnboardingStep.SERVER) {
        viewModel.onBack()
    }

    OnboardingContent(
        state = state,
        onServerUrlChange = viewModel::onServerUrlChange,
        onDeviceNameChange = viewModel::onDeviceNameChange,
        onPairingCodeChange = viewModel::onPairingCodeChange,
        onContinue = viewModel::onContinue,
        onBack = viewModel::onBack,
        onRestart = viewModel::onRestart,
    )
}

@Composable
internal fun OnboardingContent(
    state: OnboardingUiState,
    onServerUrlChange: (String) -> Unit,
    onDeviceNameChange: (String) -> Unit,
    onPairingCodeChange: (String) -> Unit,
    onContinue: () -> Unit,
    onBack: () -> Unit,
    onRestart: () -> Unit,
) {
    val showBack = state.step != OnboardingStep.SERVER

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = {
            OnboardingBottomBar(
                step = state.step,
                onContinue = onContinue,
                onRestart = onRestart,
            )
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
        ) {
            OnboardingHeader(step = state.step, showBack = showBack, onBack = onBack)
            Spacer(Modifier.height(16.dp))
            PreviewNotice()
            Spacer(Modifier.height(20.dp))
            when (state.step) {
                OnboardingStep.SERVER -> ServerStep(
                    state = state,
                    onServerUrlChange = onServerUrlChange,
                )
                OnboardingStep.PAIRING -> PairingStep(
                    state = state,
                    onDeviceNameChange = onDeviceNameChange,
                    onPairingCodeChange = onPairingCodeChange,
                )
                OnboardingStep.VERIFICATION -> VerificationStep(state = state)
                OnboardingStep.SUMMARY -> SummaryStep(state = state)
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun OnboardingHeader(
    step: OnboardingStep,
    showBack: Boolean,
    onBack: () -> Unit,
) {
    Column {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (showBack) {
                IconButton(
                    onClick = onBack,
                    modifier = Modifier.size(48.dp),
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                        contentDescription = stringResource(R.string.action_back),
                        tint = MaterialTheme.colorScheme.onSurface,
                    )
                }
                Spacer(Modifier.width(4.dp))
            }
            Text(
                text = stringResource(R.string.brand_name),
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.weight(1f),
            )
            PreviewBadge()
        }
        Spacer(Modifier.height(16.dp))
        StepIndicator(step = step)
    }
}

@Composable
private fun PreviewBadge() {
    Surface(
        shape = RoundedCornerShape(999.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Default.Info,
                contentDescription = null, // decorativa: il testo accanto dice già "Anteprima offline"
                tint = StatusColors.Amber,
                modifier = Modifier.size(16.dp),
            )
            Spacer(Modifier.width(6.dp))
            Text(
                text = stringResource(R.string.onboarding_preview_badge),
                style = MaterialTheme.typography.labelMedium,
                color = StatusColors.Amber,
            )
        }
    }
}

@Composable
private fun StepIndicator(step: OnboardingStep) {
    val current = step.number
    Column {
        Text(
            text = if (current == null) {
                stringResource(R.string.onboarding_summary_step_label)
            } else {
                stringResource(
                    R.string.onboarding_step_label,
                    current,
                    ONBOARDING_TOTAL_STEPS,
                )
            },
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (current != null) {
            Spacer(Modifier.height(8.dp))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clearAndSetSemantics { }, // le barre sono decorative: il testo sopra dà il passo
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                for (index in 1..ONBOARDING_TOTAL_STEPS) {
                    val isCurrent = index == current
                    val isReached = index <= current
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(4.dp)
                            .background(
                                color = when {
                                    isCurrent -> MaterialTheme.colorScheme.secondary
                                    isReached -> MaterialTheme.colorScheme.secondaryContainer
                                    else -> MaterialTheme.colorScheme.outlineVariant
                                },
                                shape = RoundedCornerShape(999.dp),
                            ),
                    )
                }
            }
        }
    }
}

@Composable
private fun PreviewNotice() {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
            verticalAlignment = Alignment.Top,
        ) {
            Icon(
                imageVector = Icons.Default.Info,
                contentDescription = null, // decorativa: segue il testo dello stato
                tint = StatusColors.Amber,
                modifier = Modifier.size(20.dp),
            )
            Spacer(Modifier.width(10.dp))
            Column {
                Text(
                    text = stringResource(R.string.onboarding_preview_badge),
                    style = MaterialTheme.typography.titleSmall,
                    color = StatusColors.Amber,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = stringResource(R.string.onboarding_preview_notice),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun StepHeading(title: String, body: String) {
    Column {
        Text(
            text = title,
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.semantics { heading() },
        )
        Spacer(Modifier.height(8.dp))
        Text(
            text = body,
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun ServerStep(
    state: OnboardingUiState,
    onServerUrlChange: (String) -> Unit,
) {
    Column {
        StepHeading(
            title = stringResource(R.string.onboarding_step_title_server),
            body = stringResource(R.string.onboarding_step_body_server),
        )
        Spacer(Modifier.height(16.dp))
        OnboardingTextField(
            value = state.serverUrlInput,
            onValueChange = onServerUrlChange,
            label = stringResource(R.string.onboarding_server_label),
            placeholder = stringResource(R.string.onboarding_server_placeholder),
            helperText = state.serverUrlError?.let { stringResource(it.messageRes()) }
                ?: stringResource(R.string.onboarding_server_helper),
            isError = state.serverUrlError != null,
            keyboardType = KeyboardType.Uri,
            imeAction = ImeAction.Done,
        )
    }
}

@Composable
private fun PairingStep(
    state: OnboardingUiState,
    onDeviceNameChange: (String) -> Unit,
    onPairingCodeChange: (String) -> Unit,
) {
    Column {
        StepHeading(
            title = stringResource(R.string.onboarding_pairing_title),
            body = stringResource(R.string.onboarding_pairing_body),
        )
        Spacer(Modifier.height(16.dp))
        OnboardingTextField(
            value = state.deviceNameInput,
            onValueChange = onDeviceNameChange,
            label = stringResource(R.string.onboarding_device_name_label),
            placeholder = stringResource(R.string.onboarding_device_name_placeholder),
            helperText = state.deviceNameError?.let { stringResource(it.messageRes()) }
                ?: stringResource(R.string.onboarding_device_name_helper),
            isError = state.deviceNameError != null,
            keyboardType = KeyboardType.Text,
            imeAction = ImeAction.Next,
        )
        Spacer(Modifier.height(8.dp))
        OnboardingTextField(
            value = state.pairingCodeInput,
            onValueChange = onPairingCodeChange,
            label = stringResource(R.string.onboarding_pairing_code_label),
            placeholder = stringResource(R.string.onboarding_pairing_code_placeholder),
            helperText = state.pairingCodeError?.let { stringResource(it.messageRes()) }
                ?: stringResource(R.string.onboarding_pairing_code_helper),
            isError = state.pairingCodeError != null,
            keyboardType = KeyboardType.Ascii,
            imeAction = ImeAction.Done,
            capitalization = KeyboardCapitalization.Characters,
        )
        Spacer(Modifier.height(16.dp))
        InfoCard(
            title = stringResource(R.string.onboarding_qr_title),
            body = stringResource(R.string.onboarding_qr_body),
        )
        Spacer(Modifier.height(12.dp))
        InfoCard(
            title = stringResource(R.string.onboarding_security_title),
            body = stringResource(R.string.onboarding_security_body),
        )
    }
}

@Composable
private fun VerificationStep(state: OnboardingUiState) {
    Column {
        StepHeading(
            title = stringResource(R.string.onboarding_verification_title),
            body = stringResource(R.string.onboarding_verification_body),
        )
        Spacer(Modifier.height(16.dp))
        Surface(
            shape = RoundedCornerShape(16.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                ChecklistRow(
                    completed = true,
                    title = stringResource(R.string.onboarding_check_server_title),
                    detail = stringResource(
                        R.string.onboarding_check_server_detail,
                        state.normalizedServerUrl ?: state.serverUrlInput.trim(),
                    ),
                    statusText = stringResource(R.string.onboarding_check_status_local),
                )
                ChecklistRow(
                    completed = true,
                    title = stringResource(R.string.onboarding_check_code_title),
                    detail = stringResource(R.string.onboarding_check_code_detail),
                    statusText = stringResource(R.string.onboarding_check_status_local),
                )
                ChecklistRow(
                    completed = false,
                    title = stringResource(R.string.onboarding_check_health_title),
                    detail = stringResource(R.string.onboarding_check_health_detail),
                    statusText = stringResource(R.string.onboarding_check_status_not_run),
                )
                ChecklistRow(
                    completed = false,
                    title = stringResource(R.string.onboarding_check_admin_title),
                    detail = stringResource(R.string.onboarding_check_admin_detail),
                    statusText = stringResource(R.string.onboarding_check_status_not_run),
                )
                ChecklistRow(
                    completed = false,
                    title = stringResource(R.string.onboarding_check_claim_title),
                    detail = stringResource(R.string.onboarding_check_claim_detail),
                    statusText = stringResource(R.string.onboarding_check_status_not_run),
                )
            }
        }
        Spacer(Modifier.height(16.dp))
        InfoCard(
            title = stringResource(R.string.onboarding_verification_banner_title),
            body = stringResource(R.string.onboarding_verification_banner_body),
        )
    }
}

@Composable
private fun ChecklistRow(
    completed: Boolean,
    title: String,
    detail: String,
    statusText: String,
) {
    val tint = if (completed) StatusColors.Mint else StatusColors.Amber
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        Icon(
            imageVector = if (completed) Icons.Default.Check else Icons.Default.Warning,
            contentDescription = null, // lo stato è scritto per esteso in statusText
            tint = tint,
            modifier = Modifier.size(20.dp),
        )
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = detail,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                text = statusText,
                style = MaterialTheme.typography.labelMedium,
                color = tint,
            )
        }
    }
}

@Composable
private fun SummaryStep(state: OnboardingUiState) {
    Column {
        StepHeading(
            title = stringResource(R.string.onboarding_summary_title),
            body = stringResource(R.string.onboarding_summary_body),
        )
        Spacer(Modifier.height(16.dp))
        Surface(
            shape = RoundedCornerShape(16.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
            ) {
                Row(verticalAlignment = Alignment.Top) {
                    Icon(
                        imageVector = Icons.Default.Warning,
                        contentDescription = null, // il testo accanto è già l'avviso
                        tint = StatusColors.Amber,
                        modifier = Modifier.size(22.dp),
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        text = stringResource(R.string.onboarding_summary_headline),
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier
                            .weight(1f)
                            .semantics { heading() },
                    )
                }
                Spacer(Modifier.height(16.dp))
                SummaryRow(
                    label = stringResource(R.string.onboarding_summary_server_label),
                    value = state.normalizedServerUrl ?: state.serverUrlInput.trim(),
                    monospace = true,
                )
                Spacer(Modifier.height(12.dp))
                SummaryRow(
                    label = stringResource(R.string.onboarding_summary_device_label),
                    value = state.deviceNameInput.trim().ifEmpty {
                        stringResource(R.string.device_name_fallback)
                    },
                )
                Spacer(Modifier.height(12.dp))
                SummaryRow(
                    label = stringResource(R.string.onboarding_summary_code_label),
                    value = stringResource(R.string.onboarding_summary_code_value),
                )
                Spacer(Modifier.height(12.dp))
                SummaryRow(
                    label = stringResource(R.string.onboarding_summary_status_label),
                    value = stringResource(R.string.onboarding_summary_status_value),
                    valueColor = StatusColors.Amber,
                )
            }
        }
        Spacer(Modifier.height(16.dp))
        InfoCard(
            title = stringResource(R.string.onboarding_summary_missing_title),
            body = stringResource(R.string.onboarding_summary_missing_body),
        )
    }
}

@Composable
private fun SummaryRow(
    label: String,
    value: String,
    monospace: Boolean = false,
    valueColor: Color = MaterialTheme.colorScheme.onSurface,
) {
    Column(Modifier.fillMaxWidth()) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(2.dp))
        Text(
            text = value,
            style = if (monospace) MyAgentMonoStyle else MaterialTheme.typography.bodyLarge,
            color = valueColor,
        )
    }
}

@Composable
private fun InfoCard(title: String, body: String) {
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
            verticalAlignment = Alignment.Top,
        ) {
            Icon(
                imageVector = Icons.Default.Info,
                contentDescription = null, // decorativa: il testo del titolo dà il significato
                tint = StatusColors.Amber,
                modifier = Modifier.size(20.dp),
            )
            Spacer(Modifier.width(10.dp))
            Column {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    text = body,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun OnboardingTextField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    placeholder: String,
    helperText: String,
    isError: Boolean,
    keyboardType: KeyboardType,
    imeAction: ImeAction,
    capitalization: KeyboardCapitalization = KeyboardCapitalization.None,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = Modifier.fillMaxWidth(),
        label = { Text(label) },
        placeholder = { Text(placeholder) },
        supportingText = {
            Text(
                text = helperText,
                modifier = if (isError) {
                    Modifier.semantics { liveRegion = LiveRegionMode.Polite }
                } else {
                    Modifier
                },
            )
        },
        isError = isError,
        singleLine = true,
        shape = RoundedCornerShape(12.dp),
        keyboardOptions = KeyboardOptions(
            capitalization = capitalization,
            keyboardType = keyboardType,
            imeAction = imeAction,
        ),
        colors = OutlinedTextFieldDefaults.colors(
            focusedTextColor = MaterialTheme.colorScheme.onSurface,
            unfocusedTextColor = MaterialTheme.colorScheme.onSurface,
            focusedContainerColor = MaterialTheme.colorScheme.surface,
            unfocusedContainerColor = MaterialTheme.colorScheme.surface,
            focusedBorderColor = MaterialTheme.colorScheme.secondary,
            unfocusedBorderColor = MaterialTheme.colorScheme.outline,
            errorBorderColor = MaterialTheme.colorScheme.error,
            focusedLabelColor = MaterialTheme.colorScheme.secondary,
            unfocusedLabelColor = MaterialTheme.colorScheme.onSurfaceVariant,
            cursorColor = MaterialTheme.colorScheme.secondary,
            focusedPlaceholderColor = MaterialTheme.colorScheme.onSurfaceVariant,
            unfocusedPlaceholderColor = MaterialTheme.colorScheme.onSurfaceVariant,
            focusedSupportingTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
            unfocusedSupportingTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
        ),
    )
}

@Composable
private fun OnboardingBottomBar(
    step: OnboardingStep,
    onContinue: () -> Unit,
    onRestart: () -> Unit,
) {
    Surface(color = MaterialTheme.colorScheme.background) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .imePadding()
                .padding(horizontal = 20.dp, vertical = 12.dp),
        ) {
            if (step == OnboardingStep.SUMMARY) {
                PrimaryActionButton(
                    text = stringResource(R.string.action_restart),
                    onClick = onRestart,
                )
            } else {
                PrimaryActionButton(
                    text = stringResource(R.string.action_continue),
                    onClick = onContinue,
                )
            }
        }
    }
}

@Composable
private fun PrimaryActionButton(text: String, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 52.dp),
        shape = RoundedCornerShape(12.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = MaterialTheme.colorScheme.primary,
            contentColor = MaterialTheme.colorScheme.onPrimary,
        ),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 14.dp),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelLarge,
        )
    }
}

private fun ServerUrlError.messageRes(): Int = when (this) {
    ServerUrlError.EMPTY -> R.string.onboarding_server_error_empty
    ServerUrlError.INVALID_FORMAT -> R.string.onboarding_server_error_format
    ServerUrlError.INVALID_SCHEME -> R.string.onboarding_server_error_scheme
    ServerUrlError.MISSING_HOST -> R.string.onboarding_server_error_missing_host
    ServerUrlError.USER_INFO_NOT_ALLOWED -> R.string.onboarding_server_error_user_info
    ServerUrlError.QUERY_OR_FRAGMENT_NOT_ALLOWED -> R.string.onboarding_server_error_query
    ServerUrlError.INSECURE_REMOTE -> R.string.onboarding_server_error_insecure
    ServerUrlError.INVALID_PORT -> R.string.onboarding_server_error_port
}

private fun PairingCodeError.messageRes(): Int = when (this) {
    PairingCodeError.EMPTY -> R.string.onboarding_pairing_code_error_empty
    PairingCodeError.INVALID_LENGTH -> R.string.onboarding_pairing_code_error_length
    PairingCodeError.INVALID_CHARACTERS -> R.string.onboarding_pairing_code_error_characters
}

private fun DeviceNameError.messageRes(): Int = when (this) {
    DeviceNameError.EMPTY -> R.string.onboarding_device_name_error_empty
    DeviceNameError.TOO_LONG -> R.string.onboarding_device_name_error_too_long
}

@Preview(name = "1 · Server", showBackground = true, backgroundColor = 0xFF15120F, widthDp = 390, heightDp = 844)
@Composable
private fun PreviewServer() {
    MyAgentTheme {
        OnboardingContent(
            state = OnboardingUiState(),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
        )
    }
}

@Preview(name = "2 · Pairing", showBackground = true, backgroundColor = 0xFF15120F, widthDp = 390, heightDp = 844)
@Composable
private fun PreviewPairing() {
    MyAgentTheme {
        OnboardingContent(
            state = OnboardingUiState(
                step = OnboardingStep.PAIRING,
                normalizedServerUrl = "http://127.0.0.1:8765",
                deviceNameInput = "Android · Pixel 8",
            ),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
        )
    }
}

@Preview(name = "3 · Verifica", showBackground = true, backgroundColor = 0xFF15120F, widthDp = 390, heightDp = 844)
@Composable
private fun PreviewVerification() {
    MyAgentTheme {
        OnboardingContent(
            state = OnboardingUiState(
                step = OnboardingStep.VERIFICATION,
                normalizedServerUrl = "http://127.0.0.1:8765",
                deviceNameInput = "Android · Pixel 8",
                pairingCodeInput = "K7M2-Q9XD",
            ),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
        )
    }
}

@Preview(name = "Riepilogo anteprima", showBackground = true, backgroundColor = 0xFF15120F, widthDp = 390, heightDp = 844)
@Composable
private fun PreviewSummary() {
    MyAgentTheme {
        OnboardingContent(
            state = OnboardingUiState(
                step = OnboardingStep.SUMMARY,
                normalizedServerUrl = "http://127.0.0.1:8765",
                deviceNameInput = "Android · Pixel 8",
                pairingCodeInput = "K7M2-Q9XD",
            ),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
        )
    }
}
