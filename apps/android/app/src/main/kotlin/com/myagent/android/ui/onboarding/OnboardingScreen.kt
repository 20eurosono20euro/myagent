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
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.res.pluralStringResource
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
import com.myagent.android.api.ApiError
import com.myagent.android.api.NetworkFailure
import com.myagent.android.api.ServerUrlError
import com.myagent.android.onboarding.DeviceNameError
import com.myagent.android.onboarding.HealthCheckState
import com.myagent.android.onboarding.ONBOARDING_TOTAL_STEPS
import com.myagent.android.onboarding.OnboardingStep
import com.myagent.android.onboarding.OnboardingUiState
import com.myagent.android.onboarding.OnboardingViewModel
import com.myagent.android.onboarding.PairedVia
import com.myagent.android.onboarding.PairingCodeError
import com.myagent.android.onboarding.PairingIdError
import com.myagent.android.onboarding.PairingProgress
import com.myagent.android.onboarding.PairingStage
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
        onPairingIdChange = viewModel::onPairingIdChange,
        onContinue = viewModel::onContinue,
        onBack = viewModel::onBack,
        onRestart = viewModel::onRestart,
        onVerifyConnection = viewModel::onVerifyConnection,
        onCheckConfirmation = viewModel::onCheckConfirmation,
        onCancelPairing = viewModel::onCancelPairing,
    )
}

@Composable
internal fun OnboardingContent(
    state: OnboardingUiState,
    onServerUrlChange: (String) -> Unit,
    onDeviceNameChange: (String) -> Unit,
    onPairingCodeChange: (String) -> Unit,
    onPairingIdChange: (String) -> Unit,
    onContinue: () -> Unit,
    onBack: () -> Unit,
    onRestart: () -> Unit,
    onVerifyConnection: () -> Unit,
    onCheckConfirmation: () -> Unit,
    onCancelPairing: () -> Unit,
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
                    onPairingIdChange = onPairingIdChange,
                )
                OnboardingStep.VERIFICATION -> VerificationStep(
                    state = state,
                    onVerifyConnection = onVerifyConnection,
                    onCheckConfirmation = onCheckConfirmation,
                    onCancelPairing = onCancelPairing,
                )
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
                contentDescription = null, // decorativa: il testo accanto dice già "Anteprima locale"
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
    onPairingIdChange: (String) -> Unit,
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
            imeAction = ImeAction.Next,
            capitalization = KeyboardCapitalization.Characters,
        )
        Spacer(Modifier.height(8.dp))
        OnboardingTextField(
            value = state.pairingIdInput,
            onValueChange = onPairingIdChange,
            label = stringResource(R.string.onboarding_pairing_id_label),
            placeholder = stringResource(R.string.onboarding_pairing_id_placeholder),
            helperText = state.pairingIdError?.let { stringResource(it.messageRes()) }
                ?: stringResource(R.string.onboarding_pairing_id_helper),
            isError = state.pairingIdError != null,
            keyboardType = KeyboardType.Ascii,
            imeAction = ImeAction.Done,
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

private enum class CheckTone { OK, PENDING, ERROR }

@Composable
private fun VerificationStep(
    state: OnboardingUiState,
    onVerifyConnection: () -> Unit,
    onCheckConfirmation: () -> Unit,
    onCancelPairing: () -> Unit,
) {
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
                    tone = CheckTone.OK,
                    title = stringResource(R.string.onboarding_check_server_title),
                    detail = stringResource(
                        R.string.onboarding_check_server_detail,
                        state.normalizedServerUrl ?: state.serverUrlInput.trim(),
                    ),
                    statusText = stringResource(R.string.onboarding_check_status_local),
                )
                ChecklistRow(
                    tone = CheckTone.OK,
                    title = stringResource(R.string.onboarding_check_code_title),
                    detail = codeRowDetail(state),
                    statusText = stringResource(R.string.onboarding_check_status_local),
                )
                ChecklistRow(
                    tone = healthTone(state.health),
                    title = stringResource(R.string.onboarding_check_health_title),
                    detail = healthDetail(state.health),
                    statusText = healthStatus(state.health),
                )
                ChecklistRow(
                    tone = pairingTone(state.pairing),
                    title = stringResource(R.string.onboarding_check_admin_title),
                    detail = pairingDetail(state),
                    statusText = pairingStatus(state.pairing),
                )
                ChecklistRow(
                    tone = claimTone(state.pairing),
                    title = stringResource(R.string.onboarding_check_claim_title),
                    detail = claimDetail(state.pairing),
                    statusText = claimStatus(state.pairing),
                )
            }
        }
        Spacer(Modifier.height(16.dp))
        ConnectionActions(
            state = state,
            onVerifyConnection = onVerifyConnection,
            onCheckConfirmation = onCheckConfirmation,
            onCancelPairing = onCancelPairing,
        )
        Spacer(Modifier.height(16.dp))
        InfoCard(
            title = stringResource(
                if (state.isPreviewOnly) {
                    R.string.onboarding_verification_banner_title
                } else {
                    R.string.onboarding_verification_paired_banner_title
                },
            ),
            body = stringResource(
                if (state.isPreviewOnly) {
                    R.string.onboarding_verification_banner_body
                } else {
                    R.string.onboarding_verification_paired_banner_body
                },
            ),
        )
    }
}

@Composable
private fun ConnectionActions(
    state: OnboardingUiState,
    onVerifyConnection: () -> Unit,
    onCheckConfirmation: () -> Unit,
    onCancelPairing: () -> Unit,
) {
    val busy = state.isCheckingConnection
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(
            onClick = onVerifyConnection,
            enabled = !busy && state.normalizedServerUrl != null,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp),
            shape = RoundedCornerShape(12.dp),
        ) {
            Text(
                text = stringResource(R.string.action_verify_connection),
                style = MaterialTheme.typography.labelLarge,
            )
        }
        if (state.pairing.stage == PairingStage.WAITING_CONFIRMATION) {
            OutlinedButton(
                onClick = onCheckConfirmation,
                enabled = !busy,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp),
                shape = RoundedCornerShape(12.dp),
            ) {
                Text(
                    text = stringResource(R.string.action_check_confirmation),
                    style = MaterialTheme.typography.labelLarge,
                )
            }
            OutlinedButton(
                onClick = onCancelPairing,
                enabled = !busy,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp),
                shape = RoundedCornerShape(12.dp),
            ) {
                Text(
                    text = stringResource(R.string.action_cancel_pairing),
                    style = MaterialTheme.typography.labelLarge,
                )
            }
            state.pairing.error?.let { error ->
                ConnectionErrorCard(error)
            }
        }
    }
}

@Composable
private fun ConnectionErrorCard(error: ApiError) {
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
                imageVector = Icons.Default.Warning,
                contentDescription = null, // lo stato è scritto nel testo
                tint = MaterialTheme.colorScheme.error,
                modifier = Modifier.size(20.dp),
            )
            Spacer(Modifier.width(10.dp))
            Text(
                text = error.userMessage(),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        }
    }
}

@Composable
private fun codeRowDetail(state: OnboardingUiState): String = when (state.pairing.stage) {
    PairingStage.SUBMITTING,
    PairingStage.WAITING_CONFIRMATION,
    PairingStage.PAIRED,
    -> stringResource(R.string.onboarding_check_code_detail_sent)
    PairingStage.FAILED -> stringResource(R.string.onboarding_check_code_detail_attempted)
    else -> stringResource(R.string.onboarding_check_code_detail_not_sent)
}

@Composable
private fun healthTone(health: HealthCheckState): CheckTone = when (health) {
    HealthCheckState.NotChecked, HealthCheckState.Checking -> CheckTone.PENDING
    is HealthCheckState.Available -> CheckTone.OK
    is HealthCheckState.Failed -> CheckTone.ERROR
}

@Composable
private fun healthDetail(health: HealthCheckState): String = when (health) {
    HealthCheckState.NotChecked -> stringResource(R.string.onboarding_check_health_detail)
    HealthCheckState.Checking -> stringResource(R.string.onboarding_check_health_detail_checking)
    is HealthCheckState.Available -> stringResource(
        R.string.onboarding_check_health_detail_ok,
        health.version,
        health.apiVersion,
    )
    is HealthCheckState.Failed -> health.error.userMessage()
}

@Composable
private fun healthStatus(health: HealthCheckState): String = when (health) {
    HealthCheckState.NotChecked -> stringResource(R.string.onboarding_check_status_not_run)
    HealthCheckState.Checking -> stringResource(R.string.onboarding_check_status_checking)
    is HealthCheckState.Available -> stringResource(R.string.onboarding_check_status_ok)
    is HealthCheckState.Failed -> stringResource(R.string.onboarding_check_status_failed)
}

@Composable
private fun pairingTone(progress: PairingProgress): CheckTone = when (progress.stage) {
    PairingStage.PAIRED -> CheckTone.OK
    PairingStage.FAILED -> CheckTone.ERROR
    else -> CheckTone.PENDING
}

@Composable
private fun pairingDetail(state: OnboardingUiState): String {
    val progress = state.pairing
    return when (progress.stage) {
        PairingStage.IDLE -> if (state.pairingIdInput.isBlank()) {
            stringResource(R.string.onboarding_check_admin_detail_no_id)
        } else {
            stringResource(R.string.onboarding_check_admin_detail)
        }
        PairingStage.SUBMITTING -> stringResource(R.string.onboarding_check_admin_detail_submitting)
        PairingStage.WAITING_CONFIRMATION -> progress.expiresAt?.let { expiresAt ->
            stringResource(R.string.onboarding_check_admin_detail_waiting_expires, expiresAt)
        } ?: stringResource(R.string.onboarding_check_admin_detail_waiting)
        PairingStage.PAIRED -> stringResource(
            R.string.onboarding_check_admin_detail_paired,
            progress.deviceId ?: stringResource(R.string.onboarding_check_status_confirmed),
        )
        PairingStage.FAILED -> progress.error?.userMessage()
            ?: stringResource(R.string.onboarding_check_status_failed)
        PairingStage.CANCELLED -> stringResource(R.string.onboarding_check_admin_detail_cancelled)
    }
}

@Composable
private fun pairingStatus(progress: PairingProgress): String = when (progress.stage) {
    PairingStage.IDLE -> stringResource(R.string.onboarding_check_status_not_run)
    PairingStage.SUBMITTING -> stringResource(R.string.onboarding_check_status_checking)
    PairingStage.WAITING_CONFIRMATION -> stringResource(R.string.onboarding_check_status_pending)
    PairingStage.PAIRED -> stringResource(R.string.onboarding_check_status_confirmed)
    PairingStage.FAILED -> stringResource(R.string.onboarding_check_status_failed)
    PairingStage.CANCELLED -> stringResource(R.string.onboarding_check_status_cancelled)
}

@Composable
private fun claimTone(progress: PairingProgress): CheckTone = when (progress.stage) {
    PairingStage.PAIRED -> CheckTone.OK
    PairingStage.FAILED -> CheckTone.ERROR
    else -> CheckTone.PENDING
}

@Composable
private fun claimDetail(progress: PairingProgress): String = when {
    progress.stage == PairingStage.PAIRED && progress.pairedVia == PairedVia.COMPLETE ->
        stringResource(R.string.onboarding_check_claim_detail_not_needed)
    progress.stage == PairingStage.PAIRED ->
        stringResource(R.string.onboarding_check_claim_detail_ok)
    progress.stage == PairingStage.WAITING_CONFIRMATION && progress.isRequestInFlight ->
        stringResource(R.string.onboarding_check_claim_detail_claiming)
    progress.stage == PairingStage.WAITING_CONFIRMATION ->
        stringResource(R.string.onboarding_check_claim_detail_waiting)
    else -> stringResource(R.string.onboarding_check_claim_detail)
}

@Composable
private fun claimStatus(progress: PairingProgress): String = when {
    progress.stage == PairingStage.PAIRED && progress.pairedVia == PairedVia.COMPLETE ->
        stringResource(R.string.onboarding_check_status_not_needed)
    progress.stage == PairingStage.PAIRED ->
        stringResource(R.string.onboarding_check_status_claimed)
    progress.stage == PairingStage.WAITING_CONFIRMATION && progress.isRequestInFlight ->
        stringResource(R.string.onboarding_check_status_checking)
    progress.stage == PairingStage.WAITING_CONFIRMATION && progress.error != null ->
        stringResource(R.string.onboarding_check_status_claim_failed)
    progress.stage == PairingStage.WAITING_CONFIRMATION ->
        stringResource(R.string.onboarding_check_status_claim_waiting)
    else -> stringResource(R.string.onboarding_check_status_not_run)
}

@Composable
private fun ChecklistRow(
    tone: CheckTone,
    title: String,
    detail: String,
    statusText: String,
) {
    val tint = when (tone) {
        CheckTone.OK -> StatusColors.Mint
        CheckTone.PENDING -> StatusColors.Amber
        CheckTone.ERROR -> MaterialTheme.colorScheme.error
    }
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        Icon(
            imageVector = if (tone == CheckTone.OK) Icons.Default.Check else Icons.Default.Warning,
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
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        }
    }
}

@Composable
private fun SummaryStep(state: OnboardingUiState) {
    if (state.isPreviewOnly) {
        PreviewSummaryStep(state)
    } else {
        PairedSummaryStep(state)
    }
}

@Composable
private fun PreviewSummaryStep(state: OnboardingUiState) {
    val headlineRes = when (state.pairing.stage) {
        PairingStage.WAITING_CONFIRMATION -> R.string.onboarding_summary_headline_waiting
        PairingStage.FAILED -> R.string.onboarding_summary_headline_failed
        PairingStage.CANCELLED -> R.string.onboarding_summary_headline_cancelled
        else -> R.string.onboarding_summary_headline
    }
    val statusRes = when (state.pairing.stage) {
        PairingStage.WAITING_CONFIRMATION -> R.string.onboarding_summary_status_waiting
        PairingStage.FAILED -> R.string.onboarding_summary_status_failed
        PairingStage.CANCELLED -> R.string.onboarding_summary_status_cancelled
        else -> R.string.onboarding_summary_status_value
    }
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
                        text = stringResource(headlineRes),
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
                    value = stringResource(statusRes),
                    valueColor = StatusColors.Amber,
                )
                state.pairing.error?.let { error ->
                    Spacer(Modifier.height(12.dp))
                    SummaryRow(
                        label = stringResource(R.string.onboarding_summary_error_label),
                        value = error.userMessage(),
                        valueColor = MaterialTheme.colorScheme.error,
                    )
                }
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
private fun PairedSummaryStep(state: OnboardingUiState) {
    Column {
        StepHeading(
            title = stringResource(R.string.onboarding_summary_paired_title),
            body = stringResource(R.string.onboarding_summary_paired_body),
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
                        imageVector = Icons.Default.Check,
                        contentDescription = null, // il testo accanto è già l'esito
                        tint = StatusColors.Mint,
                        modifier = Modifier.size(22.dp),
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        text = stringResource(R.string.onboarding_summary_paired_headline),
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
                    value = stringResource(R.string.onboarding_summary_paired_code_value),
                )
                Spacer(Modifier.height(12.dp))
                SummaryRow(
                    label = stringResource(R.string.onboarding_summary_status_label),
                    value = stringResource(R.string.onboarding_summary_paired_status_value),
                    valueColor = StatusColors.Mint,
                )
            }
        }
        Spacer(Modifier.height(16.dp))
        InfoCard(
            title = stringResource(R.string.onboarding_summary_paired_missing_title),
            body = stringResource(R.string.onboarding_summary_paired_missing_body),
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

private fun PairingIdError.messageRes(): Int = when (this) {
    PairingIdError.TOO_LONG -> R.string.onboarding_pairing_id_error_length
    PairingIdError.INVALID_CHARACTERS -> R.string.onboarding_pairing_id_error_characters
}

@Composable
private fun ApiError.userMessage(): String = when (this) {
    is ApiError.Network -> when (failure) {
        NetworkFailure.OFFLINE -> stringResource(R.string.onboarding_error_offline)
        NetworkFailure.TIMEOUT -> stringResource(R.string.onboarding_error_timeout)
        NetworkFailure.TLS -> stringResource(R.string.onboarding_error_tls)
        NetworkFailure.CLEARTEXT_BLOCKED -> stringResource(R.string.onboarding_error_cleartext)
        NetworkFailure.UNKNOWN -> stringResource(R.string.onboarding_error_network)
    }
    is ApiError.InvalidResponse -> if (status != null) {
        stringResource(R.string.onboarding_error_invalid_response_status, status)
    } else {
        stringResource(R.string.onboarding_error_invalid_response)
    }
    is ApiError.InvalidConfiguration -> stringResource(R.string.onboarding_error_config)
    is ApiError.Problem -> problemMessage()
}

@Composable
private fun ApiError.Problem.problemMessage(): String {
    val retryAfter = retryAfterSeconds
    val known: String? = when (code) {
        "pairing_expired" -> stringResource(R.string.onboarding_error_pairing_expired)
        "pairing_rate_limited", "rate_limited" -> if (retryAfter != null) {
            val seconds = retryAfter.coerceIn(0, Int.MAX_VALUE.toLong()).toInt()
            pluralStringResource(R.plurals.onboarding_error_rate_limited_retry, seconds, seconds)
        } else {
            stringResource(R.string.onboarding_error_rate_limited)
        }
        "idempotency_conflict" -> stringResource(R.string.onboarding_error_idempotency)
        "unauthenticated" -> stringResource(R.string.onboarding_error_unauthenticated)
        "forbidden" -> stringResource(R.string.onboarding_error_forbidden)
        "validation_error" -> stringResource(R.string.onboarding_error_validation)
        "pairing_not_confirmed", "pairing_pending" ->
            stringResource(R.string.onboarding_check_admin_detail_waiting)
        else -> null
    }
    val head = known
        ?: detail?.takeIf { it.isNotBlank() }
        ?: title?.takeIf { it.isNotBlank() }
        ?: stringResource(R.string.onboarding_error_server, status)
    val serverDetail = detail
    return if (known != null && !serverDetail.isNullOrBlank() && serverDetail != known) {
        "$head\n$serverDetail"
    } else {
        head
    }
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
            onPairingIdChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
            onVerifyConnection = {},
            onCheckConfirmation = {},
            onCancelPairing = {},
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
            onPairingIdChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
            onVerifyConnection = {},
            onCheckConfirmation = {},
            onCancelPairing = {},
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
                pairingIdInput = "pair_01HZX",
            ),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onPairingIdChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
            onVerifyConnection = {},
            onCheckConfirmation = {},
            onCancelPairing = {},
        )
    }
}

@Preview(name = "3 · Verifica in attesa admin", showBackground = true, backgroundColor = 0xFF15120F, widthDp = 390, heightDp = 844)
@Composable
private fun PreviewVerificationWaiting() {
    MyAgentTheme {
        OnboardingContent(
            state = OnboardingUiState(
                step = OnboardingStep.VERIFICATION,
                normalizedServerUrl = "http://127.0.0.1:8765",
                deviceNameInput = "Android · Pixel 8",
                pairingCodeInput = "K7M2-Q9XD",
                pairingIdInput = "pair_01HZX",
                health = HealthCheckState.Available(version = "0.1.0-preview", apiVersion = "1", uptimeSeconds = 42),
                pairing = PairingProgress(
                    stage = PairingStage.WAITING_CONFIRMATION,
                    pairingId = "pair_01HZX",
                    expiresAt = "2026-12-21T12:00:00Z",
                ),
            ),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onPairingIdChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
            onVerifyConnection = {},
            onCheckConfirmation = {},
            onCancelPairing = {},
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
            onPairingIdChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
            onVerifyConnection = {},
            onCheckConfirmation = {},
            onCancelPairing = {},
        )
    }
}

@Preview(name = "Riepilogo collegato", showBackground = true, backgroundColor = 0xFF15120F, widthDp = 390, heightDp = 844)
@Composable
private fun PreviewPairedSummary() {
    MyAgentTheme {
        OnboardingContent(
            state = OnboardingUiState(
                step = OnboardingStep.SUMMARY,
                normalizedServerUrl = "http://127.0.0.1:8765",
                deviceNameInput = "Android · Pixel 8",
                pairingCodeInput = "K7M2-Q9XD",
                pairingIdInput = "pair_01HZX",
                health = HealthCheckState.Available(version = "0.1.0-preview", apiVersion = "1", uptimeSeconds = 42),
                pairing = PairingProgress(
                    stage = PairingStage.PAIRED,
                    pairingId = "pair_01HZX",
                    deviceId = "dev_01",
                    pairedVia = PairedVia.CLAIM,
                ),
            ),
            onServerUrlChange = {},
            onDeviceNameChange = {},
            onPairingCodeChange = {},
            onPairingIdChange = {},
            onContinue = {},
            onBack = {},
            onRestart = {},
            onVerifyConnection = {},
            onCheckConfirmation = {},
            onCancelPairing = {},
        )
    }
}
