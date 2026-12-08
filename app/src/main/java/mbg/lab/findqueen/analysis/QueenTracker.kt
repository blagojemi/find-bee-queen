package mbg.lab.findqueen.analysis

import mbg.lab.findqueen.detection.ScoredBox
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/**
 * Follows queen detections across frames and shows a queen only once she has been seen
 * [confirmHits] times in about the same place (user feedback 2026-11-30: the queen moves
 * slowly, she can't be on the other side of the frame two seconds later; one-off boxes were
 * false). A single detection somewhere else is held back as a candidate and dropped if it
 * doesn't come back, which removes most false boxes.
 *
 * - A new candidate needs score >= [startScore]; an existing track also takes weaker
 *   detections (>= the detector's lower threshold), so a found queen isn't lost on a frame
 *   where she scores a bit lower.
 * - "Same place": the centre moved at most [gate] (one queen size, at least [minGatePart] of
 *   the frame), growing with the time since she was last seen, to allow for the queen walking
 *   and the phone moving a little.
 * - A confirmed queen missed by the latest queen check stays on screen as "held" ([Track.fresh]
 *   false, drawn dashed) for at most [maxHeldMisses] check and [holdMs], so the box doesn't
 *   blink on one missed frame but also doesn't linger where she no longer is (emulator test
 *   2026-11-30: a 1.5 s hold left boxes after the view had changed). A track not seen for
 *   [dropMs] is forgotten.
 *
 * Pure Kotlin: boxes are in image pixels, time in ms; unit-tested without Android.
 */
class QueenTracker(
    private val startScore: Float = START_SCORE,
    private val confirmHits: Int = CONFIRM_HITS,
    private val holdMs: Long = HOLD_MS,
    private val maxHeldMisses: Int = MAX_HELD_MISSES,
    private val dropMs: Long = DROP_MS,
    private val minGatePart: Float = MIN_GATE_PART,
    private val smoothing: Float = SMOOTHING,
) {
    /** A queen followed across frames. [hits]: frames she was found in; [box]: smoothed. */
    data class Track(
        val id: Int,
        val box: ScoredBox,
        val hits: Int,
        val bestScore: Float,
        val firstSeenMs: Long,
        val lastSeenMs: Long,
        val confirmed: Boolean,
        /** Queen checks since she was last found (0 = found in the latest one). */
        val misses: Int = 0,
    ) {
        val fresh: Boolean get() = misses == 0
    }

    /** [shown]: confirmed queens to draw; [newlyConfirmed]: a queen was confirmed on this update. */
    data class Update(val shown: List<Track>, val newlyConfirmed: Boolean, val candidates: Int)

    private val tracks = ArrayList<Track>()
    private var nextId = 1

    /**
     * Feed the detections of one frame (any score the detector returned) in a [imageWidth] x
     * [imageHeight] image, taken at [nowMs]. Frames where the detector did not run (no bees)
     * should not be fed: a missed frame then isn't counted, only the time since last seen.
     */
    fun update(detections: List<ScoredBox>, imageWidth: Int, imageHeight: Int, nowMs: Long): Update {
        tracks.removeAll { nowMs - it.lastSeenMs > dropMs }
        val minGate = minGatePart * max(imageWidth, imageHeight)
        var newlyConfirmed = false

        // Greedy matching: strongest detection first, each track takes at most one detection.
        val taken = HashSet<Int>()
        for (det in detections.sortedByDescending { it.score }) {
            val match = tracks
                .filter { it.id !in taken }
                .map { it to centreDistance(it.box, det) }
                .filter { (t, d) -> d <= gate(t, nowMs, minGate) }
                .minByOrNull { it.second }
                ?.first
            if (match != null) {
                taken += match.id
                val hits = match.hits + 1
                val confirmed = hits >= confirmHits
                if (confirmed && !match.confirmed) newlyConfirmed = true
                tracks[tracks.indexOf(match)] = match.copy(
                    box = blend(match.box, det),
                    hits = hits,
                    bestScore = max(match.bestScore, det.score),
                    lastSeenMs = nowMs,
                    confirmed = confirmed,
                    misses = 0,
                )
            } else if (det.score >= startScore) {
                val confirmed = confirmHits <= 1
                if (confirmed) newlyConfirmed = true
                val t = Track(nextId++, det, 1, det.score, nowMs, nowMs, confirmed)
                tracks += t
                taken += t.id
            }
        }
        for (i in tracks.indices) {
            if (tracks[i].id !in taken) tracks[i] = tracks[i].copy(misses = tracks[i].misses + 1)
        }
        return Update(shown(nowMs), newlyConfirmed, tracks.count { !it.confirmed })
    }

    /** Confirmed queens found in the latest check, or just missed (held), best first. */
    fun shown(nowMs: Long): List<Track> = tracks
        .filter { it.confirmed && it.misses <= maxHeldMisses && nowMs - it.lastSeenMs <= holdMs }
        .sortedByDescending { it.bestScore }

    /** Forget everything, e.g. on Stop. */
    fun reset() {
        tracks.clear()
    }

    private fun gate(t: Track, nowMs: Long, minGate: Float): Float {
        val size = max(max(t.box.right - t.box.left, t.box.bottom - t.box.top), minGate)
        val seconds = min((nowMs - t.lastSeenMs) / 1000f, MAX_GATE_SECONDS)
        return size * (1f + seconds)
    }

    private fun blend(old: ScoredBox, new: ScoredBox): ScoredBox {
        val a = smoothing
        return ScoredBox(
            left = old.left + a * (new.left - old.left),
            top = old.top + a * (new.top - old.top),
            right = old.right + a * (new.right - old.right),
            bottom = old.bottom + a * (new.bottom - old.bottom),
            score = new.score,
        )
    }

    companion object {
        /** Score a detection needs to start a new candidate (the old single-frame threshold). */
        const val START_SCORE = 0.40f
        /** Times seen before a queen is shown. With ~1-2 queen checks/s that is about 1-2 s. */
        const val CONFIRM_HITS = 2
        const val HOLD_MS = 1_500L
        const val MAX_HELD_MISSES = 1
        const val DROP_MS = 3_000L
        /** The gate is at least this part of the frame's long side (queen ~4-5 % of the frame). */
        const val MIN_GATE_PART = 0.06f
        const val SMOOTHING = 0.5f
        private const val MAX_GATE_SECONDS = 2f

        fun centreDistance(a: ScoredBox, b: ScoredBox): Float = hypot(
            (a.left + a.right) / 2f - (b.left + b.right) / 2f,
            (a.top + a.bottom) / 2f - (b.top + b.bottom) / 2f,
        )
    }
}
