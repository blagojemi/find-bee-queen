package lab.mgb.findqueen.ui

import android.media.AudioManager
import android.media.ToneGenerator
import android.content.Context
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.os.SystemClock
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.RadioButton
import androidx.compose.material3.TextButton
import lab.mgb.findqueen.camera.CameraResolution
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import lab.mgb.findqueen.analysis.BeeVerdict.Outcome
import lab.mgb.findqueen.analysis.BeeVerdict
import lab.mgb.findqueen.analysis.BeepGate
import lab.mgb.findqueen.analysis.FrameStats
import lab.mgb.findqueen.analysis.QueenTracker
import lab.mgb.findqueen.camera.BeeAnalyzer
import lab.mgb.findqueen.camera.CameraPreview
import lab.mgb.findqueen.camera.LiveResult
import lab.mgb.findqueen.debug.DebugLog
import lab.mgb.findqueen.debug.DebugSession
import lab.mgb.findqueen.detection.BeeChecker
import lab.mgb.findqueen.detection.QueenClassifier
import lab.mgb.findqueen.detection.QueenDetector
import java.util.Locale

private val Warn = Color(0xFFFFE082)
private val BeeGreen = Color(0xFF2E7D32)
private val NoBeeRed = Color(0xFFC62828)

private const val BEEP_VOLUME = 90 // 0..100
private const val BEEP_MS = 200
private val QueenAmber = Color(0xFFFFB300)
/** At most one queen buzz this often, even if queens keep getting confirmed. */
private const val QUEEN_BUZZ_EVERY_MS = 3000L

/**
 * How the latest live result is marked: a border colour around the stream, and a badge
 * only when bees are found (then the app moves on to scanning the frame). No / unsure
 * results show no badge, just the border.
 */
private data class Marker(val color: Color, val badge: String?)

private fun LiveResult.marker(hasModel: Boolean): Marker {
    val bees = bees
    val queenCount = shownQueens?.detections?.size ?: 0
    return when {
        queenCount > 0 -> Marker(QueenAmber, if (queenCount == 1) "QUEEN" else "QUEEN ×$queenCount")
        report.stats.problem != null -> Marker(Color.Gray, null)
        !hasModel -> Marker(Warn, "No bee model")
        bees == null -> Marker(Color.Gray, null)
        else -> when (bees.verdict.outcome) {
            Outcome.BEES -> Marker(BeeGreen, "SCANNING…")
            Outcome.NO_BEES -> Marker(NoBeeRed, null)
            Outcome.UNSURE -> Marker(Warn, null)
        }
    }
}

/** Small bee-percentage line just above the Start/Stop button. */
private fun LiveResult.statusLine(): String {
    val problem = report.stats.problem
    val bees = bees
    return when {
        problem != null -> "Frame $problem"
        bees == null -> "No bee check"
        else -> "Bees ${(bees.verdict.beeScore * 100).toInt()}%"
    }
}

/**
 * Live scan. The camera is off until Start. After Start the camera streams and every frame
 * the phone can keep up with goes through the frame check and the bee check; a border around
 * the stream shows the latest result (green bees / red no bees / amber unsure / grey unusable
 * frame) and "SCANNING…" appears when bees are found. Stop turns the camera off again. A short
 * beep plays when bees are found (scanning). Where there are (or may be) bees, the queen
 * detector runs too; a queen seen at least twice in about the same place (QueenTracker) is
 * boxed over the stream, the border turns amber with "QUEEN" and the phone vibrates.
 * (The screen stays on while the app is open: MainActivity.)
 */
@Composable
fun ScanScreen() {
    val context = LocalContext.current
    val beeChecker = remember { BeeChecker.create(context) }
    DisposableEffect(beeChecker) { onDispose { beeChecker?.close() } }
    val queenDetector = remember { QueenDetector.create(context) }
    DisposableEffect(queenDetector) { onDispose { queenDetector?.close() } }
    val queenClassifier = remember { QueenClassifier.create(context) }
    DisposableEffect(queenClassifier) { onDispose { queenClassifier?.close() } }
    var lastQueenBuzz by remember { mutableStateOf(0L) }
    val vibrator = remember { context.vibrator() }

    var running by remember { mutableStateOf(false) }
    var latest by remember { mutableStateOf<LiveResult?>(null) }
    var debugSession by remember { mutableStateOf<DebugSession?>(null) }
    // Debug logging is opt-in (checkbox under Start) and remembered between app starts.
    var debugEnabled by remember { mutableStateOf(DebugLog.isEnabled(context)) }
    var resolution by remember { mutableStateOf(DebugLog.cameraResolution(context)) }
    var settingsOpen by remember { mutableStateOf(false) }

    // ToneGenerator can fail on some devices; then live mode just runs without sound.
    val tone = remember { runCatching { ToneGenerator(AudioManager.STREAM_MUSIC, BEEP_VOLUME) }.getOrNull() }
    DisposableEffect(tone) { onDispose { tone?.release() } }
    val beepGate = remember { BeepGate() }

    val analyzer = remember(beeChecker, queenDetector, queenClassifier) {
        val main = ContextCompat.getMainExecutor(context)
        BeeAnalyzer(beeChecker, queenDetector, queenClassifier) { result ->
            main.execute {
                if (!running) return@execute
                latest = result
                val now = SystemClock.uptimeMillis()
                if (result.newQueen && now - lastQueenBuzz >= QUEEN_BUZZ_EVERY_MS) {
                    lastQueenBuzz = now
                    vibrator?.queenBuzz()
                    debugSession?.event("queen")
                }
                if (beepGate.onResult(result.bees?.verdict?.outcome, now)) {
                    tone?.startTone(ToneGenerator.TONE_PROP_BEEP, BEEP_MS)
                    debugSession?.event("beep")
                }
            }
        }
    }

    // With Debug checked, every Start..Stop run is logged to logcat (tag FindQueen) and the
    // app's debug folder; debug/collect_logs.sh (not in git) picks both up over adb.
    // Unchecked: nothing is logged.
    fun startDebugSession() {
        if (!debugEnabled) return
        debugSession = DebugLog.startSession(
            context,
            mapOf(
                "bee_model" to if (beeChecker != null) BeeChecker.MODEL_FILE else "missing",
                "queen_model" to if (queenDetector != null) QueenDetector.MODEL_FILE else "missing",
                "queen_input" to (queenDetector?.inputSize ?: 0),
                "queen_threshold" to QueenDetector.SCORE_THRESHOLD,
                "queen_start_score" to QueenTracker.START_SCORE,
                "queen_confirm_hits" to QueenTracker.CONFIRM_HITS,
                "queen_threads" to QueenDetector.THREADS,
                "crop_model" to if (queenClassifier != null) QueenClassifier.MODEL_FILE else "missing",
                "crop_input" to (queenClassifier?.inputSize ?: 0),
                "crop_threshold" to QueenClassifier.THRESHOLD,
                "camera_resolution" to "${resolution.name} ${resolution.width}x${resolution.height}",
                "crop_fraction" to BeeChecker.CROP_FRACTION,
                "bees_above" to BeeVerdict.BEES_ABOVE,
                "no_bees_below" to BeeVerdict.NO_BEES_BELOW,
                "dark_limit" to FrameStats.DARK_LIMIT,
                "bright_limit" to FrameStats.BRIGHT_LIMIT,
                "blur_limit" to FrameStats.BLUR_LIMIT,
            ),
        )
        analyzer.debugSession = debugSession
    }

    fun stopDebugSession() {
        analyzer.debugSession = null
        debugSession?.close()
        debugSession = null
    }
    DisposableEffect(Unit) { onDispose { stopDebugSession() } }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        if (running) {
            // Only composed while running: leaving composition unbinds the camera.
            CameraPreview(analyzer = analyzer, modifier = Modifier.fillMaxSize(), resolution = resolution)
        } else {
            Text(
                "Press Start, then point the camera at a hive frame.",
                color = Color.LightGray,
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.align(Alignment.Center).padding(32.dp),
            )
        }

        val result = latest
        if (running && result != null) {
            val marker = result.marker(hasModel = beeChecker != null)
            Box(Modifier.fillMaxSize().border(12.dp, marker.color))
            // Top bar (black above the picture on a tall phone): badge, then the stats panel, so
            // neither covers the frame. The badge slot keeps its height so the panel doesn't jump.
            Column(
                Modifier
                    .align(Alignment.TopCenter)
                    .safeDrawingPadding()
                    .padding(horizontal = 16.dp, vertical = 12.dp)
                    .fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Box(Modifier.height(48.dp), contentAlignment = Alignment.Center) {
                    marker.badge?.let { badge ->
                        Text(
                            badge,
                            color = if (marker.color == Warn || marker.color == QueenAmber) Color.Black else Color.White,
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier
                                .background(marker.color, RoundedCornerShape(12.dp))
                                .padding(horizontal = 20.dp, vertical = 6.dp),
                        )
                    }
                }
                Panel { LiveStats(result, hasQueenModel = queenDetector != null) }
            }
        }

        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .safeDrawingPadding()
                .padding(16.dp)
                .fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (running) {
                Text(
                    result?.statusLine() ?: "Starting camera…",
                    color = Color.White,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier
                        .background(Color.Black.copy(alpha = 0.5f), RoundedCornerShape(8.dp))
                        .padding(horizontal = 10.dp, vertical = 4.dp),
                )
            }
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Button(
                    onClick = {
                        running = !running
                        latest = null
                        beepGate.reset()
                        analyzer.reset()
                        lastQueenBuzz = 0L
                        if (running) startDebugSession() else stopDebugSession()
                    },
                    colors = if (running) {
                        ButtonDefaults.buttonColors(containerColor = Color.DarkGray, contentColor = Color.White)
                    } else {
                        ButtonDefaults.buttonColors()
                    },
                    modifier = Modifier.weight(1f).height(64.dp),
                ) {
                    // With the settings this run uses (or will use), e.g. "Start (highest, debug)".
                    val settings = resolution.label.lowercase() + if (debugEnabled) ", debug" else ""
                    Text(
                        "${if (running) "Stop" else "Start"} ($settings)",
                        style = MaterialTheme.typography.titleLarge,
                        maxLines = 1,
                    )
                }
                // "⋯" next to Start opens Settings (Debug, camera resolution) directly. Locked
                // while running: both take effect at the next Start.
                Button(
                    onClick = { settingsOpen = true },
                    enabled = !running,
                    colors = ButtonDefaults.buttonColors(containerColor = Color.DarkGray, contentColor = Color.White),
                    contentPadding = PaddingValues(0.dp),
                    modifier = Modifier.size(64.dp),
                ) {
                    Text("⋯", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                }
            }
        }

        if (settingsOpen && !running) {
            AlertDialog(
                onDismissRequest = { settingsOpen = false },
                confirmButton = { TextButton(onClick = { settingsOpen = false }) { Text("Close") } },
                title = { Text("Settings") },
                text = {
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        // Changing it takes effect at the next Start, so it is locked while running.
                        Row(
                            Modifier.toggleable(
                                value = debugEnabled,
                                enabled = !running,
                                role = Role.Checkbox,
                                onValueChange = {
                                    debugEnabled = it
                                    DebugLog.setEnabled(context, it)
                                },
                            ).padding(end = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Checkbox(
                                checked = debugEnabled,
                                onCheckedChange = null,
                                enabled = !running,
                            )
                            Text(
                                "Debug",
                                style = MaterialTheme.typography.titleMedium,
                            )
                        }
                        Text(
                            "Camera resolution",
                            style = MaterialTheme.typography.titleMedium,
                            modifier = Modifier.padding(top = 12.dp),
                        )
                        for (level in CameraResolution.entries) {
                            Row(
                                Modifier
                                    .fillMaxWidth()
                                    .selectable(
                                        selected = level == resolution,
                                        role = Role.RadioButton,
                                        onClick = {
                                            resolution = level
                                            DebugLog.setCameraResolution(context, level)
                                        },
                                    )
                                    .padding(vertical = 4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                RadioButton(selected = level == resolution, onClick = null)
                                Column(Modifier.padding(start = 8.dp)) {
                                    Text("${level.label}  ${level.sizeText}", style = MaterialTheme.typography.bodyLarge)
                                    Text(level.hint, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                        }
                    }
                },
            )
        }

        // Drawn last, so a queen box stays visible even where it falls behind the panel or button.
        if (running) latest?.let { DetectionOverlay(it.shownQueens, Modifier.fillMaxSize()) }
    }
}

@Composable
private fun Panel(content: @Composable () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .background(Color.Black.copy(alpha = 0.6f), RoundedCornerShape(12.dp))
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) { content() }
}

@Composable
private fun LiveStats(result: LiveResult, hasQueenModel: Boolean) {
    val stats = result.report.stats
    val beeMs = result.bees?.inferenceMs?.let { "$it ms" } ?: "–"
    Line("Frame ${result.report.width} × ${result.report.height}, %.1f checks/s".format(Locale.US, result.fps))
    Line("Brightness %.0f, sharpness %.0f".format(Locale.US, stats.brightness, stats.sharpness))
    Line("Frame check ${result.report.analysisMs} ms, bee check $beeMs")
    val queens = result.queens
    val shown = result.shownQueens?.detections?.size ?: 0
    Line(
        when {
            !hasQueenModel -> "Queen: No model"
            queens == null -> "Queen: skipped (no bees)" + if (shown > 0) ", $shown shown" else ""
            else -> "Queen: $shown shown, ${result.queenCandidates} to confirm, ${queens.inferenceMs} ms"
        },
    )
}

@Composable
private fun Line(text: String) {
    Text(text, color = Color.White, style = MaterialTheme.typography.bodySmall)
}

private fun Context.vibrator(): Vibrator? = runCatching {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        (getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as VibratorManager).defaultVibrator
    } else {
        @Suppress("DEPRECATION")
        getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
    }
}.getOrNull()?.takeIf { it.hasVibrator() }

/** Two long buzzes: easy to feel through gloves, distinct from the bee beep. */
private fun Vibrator.queenBuzz() {
    runCatching { vibrate(VibrationEffect.createWaveform(longArrayOf(0, 400, 150, 400), -1)) }
}
