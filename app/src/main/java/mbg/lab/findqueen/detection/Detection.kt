package mbg.lab.findqueen.detection

import android.graphics.RectF

/** A single detection in upright image pixel coordinates. */
data class Detection(
    val label: String,
    val score: Float,
    val box: RectF,
    /** False for a queen missed by the latest check but kept on screen briefly (drawn dashed). */
    val fresh: Boolean = true,
)

/** Result of analysing one camera frame. */
data class FrameResult(
    val detections: List<Detection>,
    val imageWidth: Int,
    val imageHeight: Int,
    val inferenceMs: Long,
)
