package lab.mgb.findqueen.camera

import android.os.SystemClock
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import lab.mgb.findqueen.analysis.BeeVerdict.Outcome
import lab.mgb.findqueen.analysis.FrameReport
import lab.mgb.findqueen.analysis.QueenTracker
import lab.mgb.findqueen.analysis.report
import lab.mgb.findqueen.debug.DebugRecord
import lab.mgb.findqueen.debug.DebugSession
import lab.mgb.findqueen.detection.BeeCheckResult
import lab.mgb.findqueen.detection.BeeChecker
import lab.mgb.findqueen.detection.Detection
import lab.mgb.findqueen.detection.FrameResult
import lab.mgb.findqueen.detection.QueenDetector
import lab.mgb.findqueen.detection.ScoredBox
import android.graphics.RectF

/**
 * Result of checking one live frame. [bees] is null if the frame was unusable or there is no
 * bee model; [queens] (raw detector boxes of this frame) is null if the queen detector did not
 * run (no bees, or no queen model). [shownQueens] are the queens confirmed across frames by
 * [QueenTracker]: only these are drawn; [newQueen] is true on the frame a queen got confirmed.
 */
class LiveResult(
    val report: FrameReport,
    val bees: BeeCheckResult?,
    val queens: FrameResult?,
    val shownQueens: FrameResult?,
    val newQueen: Boolean,
    /** Places seen once that are waiting for a second sighting. */
    val queenCandidates: Int,
    /** Frames checked per second, measured between consecutive results. */
    val fps: Float,
)

/**
 * Live mode: runs the frame check, the bee check and, where there are (or may be) bees, the
 * queen detector on camera frames as fast as the phone can. ImageAnalysis keeps only the latest frame, so slow phones skip frames instead of
 * queueing them. Bound only while the user has pressed Start. If [debugSession] is set,
 * every result is also written to the debug log (with a thumbnail about once a second).
 */
class BeeAnalyzer(
    private val checker: BeeChecker?,
    private val queenDetector: QueenDetector?,
    private val onResult: (LiveResult) -> Unit,
) : ImageAnalysis.Analyzer {
    private var lastResultAt = 0L
    private val tracker = QueenTracker()

    /** Forget followed queens, e.g. on Stop. */
    fun reset() = synchronized(tracker) { tracker.reset() }

    /** Set on Start, cleared on Stop; written from the camera thread. */
    @Volatile
    var debugSession: DebugSession? = null

    override fun analyze(image: ImageProxy) {
        val frame = image.use {
            val rotation = it.imageInfo.rotationDegrees
            GrabbedFrame(it.toBitmap().rotate(rotation), rotation, captureMs = 0)
        }
        val report = frame.report()
        // The checker may already be closed if the screen is leaving; treat that as "no result".
        val bees = if (report.stats.problem == null) runCatching { checker?.check(frame.bitmap) }.getOrNull() else null
        // Queen detection also on UNSURE: frames full of bees seen from a distance often score
        // only "unsure" (video test 2026-10-15), and that is exactly where the queen is hardest to find.
        val outcome = bees?.verdict?.outcome
        val queens = if (outcome == Outcome.BEES || outcome == Outcome.UNSURE) {
            runCatching { queenDetector?.detect(frame.bitmap) }.getOrNull()
        } else null

        val now = SystemClock.uptimeMillis()
        val w = frame.bitmap.width
        val h = frame.bitmap.height
        // Frames where the detector didn't run are not fed: they are not evidence of "no queen".
        val update = synchronized(tracker) {
            if (queens != null) {
                tracker.update(queens.detections.map { it.toScoredBox() }, w, h, now)
            } else {
                QueenTracker.Update(tracker.shown(now), newlyConfirmed = false, candidates = 0)
            }
        }
        val shown = if (queenDetector == null) null else FrameResult(
            detections = update.shown.map { Detection(QueenDetector.LABEL, it.bestScore, it.box.toRectF(), fresh = it.fresh) },
            imageWidth = w,
            imageHeight = h,
            inferenceMs = queens?.inferenceMs ?: 0,
        )

        val fps = if (lastResultAt == 0L) 0f else 1000f / (now - lastResultAt).coerceAtLeast(1)
        lastResultAt = now
        val result = LiveResult(report, bees, queens, shown, update.newlyConfirmed, update.candidates, fps)
        debugSession?.let { log(it, result, frame) }
        onResult(result)
    }

    private fun log(session: DebugSession, result: LiveResult, frame: GrabbedFrame) {
        val stats = result.report.stats
        val bees = result.bees
        session.frame(
            DebugRecord(
                tMs = session.elapsedMs(),
                fps = result.fps,
                width = result.report.width,
                height = result.report.height,
                rotation = result.report.rotationDegrees,
                brightness = stats.brightness,
                sharpness = stats.sharpness,
                problem = stats.problem,
                beeScore = bees?.verdict?.beeScore,
                outcome = when {
                    stats.problem != null -> "SKIPPED"
                    bees == null -> "NO_MODEL"
                    else -> bees.verdict.outcome.name
                },
                statsMs = result.report.analysisMs,
                beeMs = bees?.inferenceMs,
                thumb = session.maybeThumb(frame.bitmap),
                fullScore = bees?.fullScore,
                cropScore = bees?.cropScore,
                queens = result.queens?.detections?.size,
                queenScore = result.queens?.detections?.maxOfOrNull { it.score },
                queenMs = result.queens?.inferenceMs,
                queensShown = result.shownQueens?.detections?.size,
            ),
        )
    }
}

private fun Detection.toScoredBox() = ScoredBox(box.left, box.top, box.right, box.bottom, score)

private fun ScoredBox.toRectF() = RectF(left, top, right, bottom)
